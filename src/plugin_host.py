"""Plugins: extra screens (tabs) written in Python, put in the app's plugins folder.

A plugin is one file `<id>.py`, or a folder `<id>/plugin.py` (with its own modules / pictures), in
%LOCALAPPDATA%\\ModMakerStudio\\plugins. It declares

    PLUGIN = {'id': 'my_tool', 'name': '画面の名前', 'version': '1.0', 'author': '作者', 'description': '説明'}

    def create_page(parent, api):
        ...build widgets in `parent` (a ttk.Frame), or return one widget to be packed...

The returned widget may have snapshot() -> JSON data and restore(data): that data is saved in the project,
and export_files() -> {'events/x.txt': text, ...}: those files go into 「すべてをModへ出力」 and the checks.

Plugins are programs that run on the PC, so nothing runs until the user says yes: a plugin added through the
manager is confirmed there, one copied into the folder by hand stays off until it is turned on, and a plugin
whose files changed after it was turned on is off again until confirmed. `PLUGIN` is read without running the
file (ast), so the manager can show the name and author first."""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import os
import re
import shutil
import sys
import traceback
import zipfile
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import remake_support as support

API_VERSION = 2
ID_RE = re.compile(r'[a-z][a-z0-9_]{1,39}')
# where a plugin may write text files of the Mod (export_files)
EXPORT_FOLDERS = ('common', 'events', 'history', 'interface', 'localisation', 'gfx', 'map', 'music', 'sound', 'portraits')
EXPORT_SUFFIXES = ('.txt', '.yml', '.gfx', '.gui', '.asset')


def checked_export(files):
    """{relative path: text} returned by a plugin's export_files(), checked: text only, inside the Mod's own
    folders (no absolute paths, no ..), known text file kinds. Raises ValueError with the reason."""
    if files is None:
        return {}
    if not isinstance(files, dict):
        raise ValueError('export_files() は {"ファイルの場所": "中身"} の辞書を返してください。')
    checked = {}
    for path, text in files.items():
        if not isinstance(path, str) or not isinstance(text, str):
            raise ValueError('export_files() の場所と中身は、どちらも文字にしてください。')
        relative = path.replace('\\', '/').strip()
        parts = relative.split('/')
        if (not relative or relative.startswith('/') or ':' in relative or any(p in ('', '.', '..') for p in parts)
                or len(parts) < 2 or parts[0] not in EXPORT_FOLDERS):
            raise ValueError(f'出力先「{path}」は使えません。Modの中の {", ".join(EXPORT_FOLDERS)} のどれかのフォルダーから書いてください（例 events/my_events.txt）。')
        if not relative.lower().endswith(EXPORT_SUFFIXES):
            raise ValueError(f'出力先「{path}」：出力できるのは {" ".join(EXPORT_SUFFIXES)} のファイルです。')
        if relative.lower().endswith('.yml') and not relative.lower().endswith('_l_japanese.yml') and '/japanese/' in relative.lower():
            raise ValueError(f'出力先「{path}」：日本語の翻訳ファイルの名前は _l_japanese.yml で終わる必要があります。')
        checked[relative] = text
    return checked
TITLE = 'プラグイン'
SAMPLES = Path(__file__).resolve().with_name('sample_plugins')  # bundled with the app (see ModMakerStudio.spec)
WARNING = ('プラグインは、このPCの上で自由に動くプログラムです（ファイルの読み書きなども行えます）。'
           '作者を信頼できるものだけを入れてください。')


def plugins_dir():
    folder = Path(support.data_dir()) / 'plugins'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@dataclass
class PluginInfo:
    id: str
    name: str
    version: str
    author: str
    description: str
    entry: Path          # the .py file that is run
    root: Path           # what is deleted with the plugin (the file, or its folder)
    digest: str          # of every .py file of the plugin: a change needs a new confirmation
    problem: str = ''    # why it cannot be used (no PLUGIN, wrong id…)
    error: str = ''      # what went wrong while running it
    state: str = ''      # 有効 / 無効 / 未確認 / 変更あり / エラー


def read_manifest(entry):
    """PLUGIN = {...} of a plugin file, read without running it. Raises ValueError when missing or not literal."""
    try:
        tree = ast.parse(Path(entry).read_text(encoding='utf-8-sig'), filename=str(entry))
    except (OSError, UnicodeError) as exc:
        raise ValueError(f'ファイルを読めません：{exc}') from exc
    except SyntaxError as exc:
        raise ValueError(f'{exc.lineno}行目に文法の誤りがあります：{exc.msg}') from exc
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PLUGIN' for t in node.targets):
            try:
                value = ast.literal_eval(node.value)
            except ValueError as exc:
                raise ValueError('PLUGIN = {...} には文字や数字だけを書いてください。') from exc
            if not isinstance(value, dict):
                raise ValueError('PLUGIN は {...}（辞書）で書いてください。')
            manifest = {key: str(value.get(key, '')).strip() for key in ('id', 'name', 'version', 'author', 'description')}
            if not ID_RE.fullmatch(manifest['id']):
                raise ValueError('PLUGIN の id は、半角英小文字で始まる英小文字・数字・_ の2～40文字にしてください（例 my_tool）。')
            manifest['name'] = manifest['name'] or manifest['id']
            if not any(isinstance(n, ast.FunctionDef) and n.name == 'create_page' for n in tree.body):
                raise ValueError('create_page(parent, api) がありません。')
            return manifest
    raise ValueError('PLUGIN = {...}（id・名前など）がありません。')


def digest_of(root):
    root = Path(root)
    files = [root] if root.is_file() else sorted(p for p in root.rglob('*.py') if p.is_file())
    hasher = hashlib.sha256()
    for path in files:
        hasher.update(path.relative_to(root.parent if root.is_file() else root).as_posix().encode('utf-8') + b'\0')
        hasher.update(path.read_bytes())
    return hasher.hexdigest()


def _info(entry, root):
    try:
        manifest = read_manifest(entry)
        problem = ''
    except ValueError as exc:
        manifest = dict(id=Path(root).stem, name=Path(root).stem, version='', author='', description='')
        problem = str(exc)
    try:
        digest = digest_of(root)
    except OSError:
        digest = ''
    return PluginInfo(manifest['id'], manifest['name'], manifest['version'], manifest['author'], manifest['description'],
                      Path(entry), Path(root), digest, problem)


def discover(folder=None):
    """Every plugin in the plugins folder, sorted by name."""
    folder = Path(folder) if folder else plugins_dir()
    found = []
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        if path.is_file() and path.suffix.lower() == '.py' and not path.name.startswith(('_', '.')):
            found.append(_info(path, path))
        elif path.is_dir() and (path / 'plugin.py').is_file() and not path.name.startswith(('_', '.')):
            found.append(_info(path / 'plugin.py', path))
    seen = set()
    for info in found:
        if info.id in seen and not info.problem:
            info.problem = f'同じ id「{info.id}」のプラグインがほかにもあります。'
        seen.add(info.id)
    return sorted(found, key=lambda i: i.name.casefold())


class PluginAPI:
    """What a plugin gets as `api`. Kept small and stable (api_version)."""
    api_version = API_VERSION

    def __init__(self, host, info):
        self._host, self.id, self.name = host, info.id, info.name
        self.studio = host.app          # the main window (Mod Maker Studio itself)
        self.plugin_folder = info.root if info.root.is_dir() else info.root.parent

    @property
    def app_version(self):
        from changelog import APP_VERSION
        return APP_VERSION

    def data_folder(self):
        """A folder of this plugin's own (settings, caches…), kept when the plugin is updated."""
        folder = Path(support.data_dir()) / 'plugin_data' / self.id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def status(self, text):
        """Show a line in the app's status bar."""
        setter = getattr(self.studio, 'set_status', None)
        if setter:
            setter(f'{self.name}：{text}')

    def mod_folder(self):
        """The Mod folder open in the app (Modファイル画面), or None."""
        root = getattr(self.studio, 'workspace_root', None)
        return Path(root) if root else None

    @staticmethod
    def check_script(text):
        """[(line, column, message)] of structural mistakes in HOI4 script text (brackets, quotes…); [] when fine."""
        import hoi4modstudio as core
        return list(core.inspect_hoi4_script(text or '')['problems'])

    @staticmethod
    def localisation(entries, language='japanese'):
        """The text of a localisation file (l_japanese:) for {key: text}; quotes and line breaks are escaped."""
        lines = [f'l_{language}:']
        for key, value in entries.items():
            if not re.fullmatch(r'[A-Za-z0-9_.\-]+', str(key)):
                raise ValueError(f'翻訳キー「{key}」に使えない文字があります。')
            text = str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\r', '').replace('\n', '\\n')
            lines.append(f' {key}:0 "{text}"')
        return '\n'.join(lines) + '\n'


@contextlib.contextmanager
def _own_modules(root):
    """While a folder plugin is loaded, its own helper files (helper.py next to plugin.py) win over modules of the
    same name; afterwards the app's and the other plugins' modules are back, so nobody gets another one's file."""
    root = Path(root)
    if not root.is_dir():
        yield
        return
    names = {p.stem if p.is_file() else p.name for p in root.iterdir()
             if (p.suffix == '.py' and p.name != 'plugin.py') or (p.is_dir() and any(p.glob('*.py')))} - set(sys.stdlib_module_names)

    def ours():
        return {key: module for key, module in list(sys.modules.items()) if key.split('.')[0] in names}
    folder = str(root)
    others = ours()
    for key in others:
        del sys.modules[key]
    sys.modules.update(_PLUGIN_MODULES.get(folder, {}))
    sys.path.insert(0, folder)
    importlib.invalidate_caches()
    try:
        yield
    finally:
        _PLUGIN_MODULES[folder] = ours()
        for key in _PLUGIN_MODULES[folder]:
            del sys.modules[key]
        sys.modules.update(others)
        sys.path.remove(folder)
        if folder not in sys.path:
            sys.path.append(folder)  # imports inside functions still find the plugin's files, after the app's own


_PLUGIN_MODULES = {}  # plugin folder -> its helper modules


class PluginHost:
    """Loads the plugins that are turned on into the main window and keeps their project data."""

    def __init__(self, app):
        self.app = app
        self.infos = []
        self.pages = {}      # id -> widget returned by create_page
        self.stored = {}     # project data of every plugin, also of those not loaded now (kept as it is)
        self.features = []   # (key, title, description, tab attribute) of the screens added
        self.loaded = {}     # id -> (info, module, tab) of the plugins that run
        self.unreadable = {} # id -> name: the open project's data could not be given to the plugin (see restore)

    # --- settings ---------------------------------------------------------------------------------
    def _settings(self):
        settings = getattr(self.app, 'settings', None)
        if settings is None:
            settings = self.app.settings = support.load_settings()
        return settings.setdefault('plugins', {})

    def _save_settings(self):
        support.save_settings(self.app.settings)

    def state_of(self, info):
        if info.problem:
            return '使えません'
        record = self._settings().get(info.id) or {}
        if not record.get('enabled'):
            return '未確認' if not record else '無効'
        if record.get('digest') != info.digest:
            return '変更あり（確認が必要）'
        return 'エラー' if info.error else '有効'

    def enable(self, info):
        self._settings()[info.id] = dict(enabled=True, digest=info.digest)
        self._save_settings()

    def disable(self, info):
        self._settings()[info.id] = dict(enabled=False, digest=info.digest)
        self._save_settings()

    # --- loading ----------------------------------------------------------------------------------
    def load_all(self):
        """Run the plugins that are turned on; each gets a screen. Returns the features added."""
        self.infos = discover()
        for info in self.infos:
            if self.state_of(info) == '有効':
                self._load(info)
            info.state = self.state_of(info)
        return self.features

    def _load(self, info):
        name = f'mms_plugin_{info.id}'
        tab = None
        try:
            spec = importlib.util.spec_from_file_location(name, info.entry)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            with _own_modules(info.root):
                spec.loader.exec_module(module)
            tab = ttk.Frame(self.app.notebook, padding=4)
            self.app.notebook.add(tab, text=info.name)
            attribute = f'tab_plugin_{info.id}'
            setattr(self.app, attribute, tab)
            self.loaded[info.id] = (info, module, tab)
            page = self._create_page(info.id)
            if info.id in self.stored and hasattr(page, 'restore'):
                page.restore(self.stored[info.id])
            self.features.append((f'plugin_{info.id}', info.name, info.description or f'プラグイン（{info.author or "作者不明"}）', attribute))
        except Exception:  # a broken plugin must not stop the app: shown in the manager and on its screen
            info.error = traceback.format_exc(limit=6)
            support.log_exception(*sys.exc_info(), context=f'plugin {info.id}')
            self.pages.pop(info.id, None)
            self.loaded.pop(info.id, None)
            if tab is not None:
                for child in tab.winfo_children():
                    child.destroy()
                ttk.Label(tab, text=f'プラグイン「{info.name}」でエラーが起きました。\n\n{info.error[-1500:]}', justify='left',
                          wraplength=900).pack(anchor='nw', padx=12, pady=12)
                self.features.append((f'plugin_{info.id}', info.name, 'エラーで動いていないプラグイン', f'tab_plugin_{info.id}'))

    def _create_page(self, plugin_id):
        """(Re)build the plugin's screen in its tab."""
        info, module, tab = self.loaded[plugin_id]
        self.pages.pop(plugin_id, None)
        for child in tab.winfo_children():
            child.destroy()
        with _own_modules(info.root):
            page = module.create_page(tab, PluginAPI(self, info))
        if isinstance(page, tk.Widget) and not page.winfo_manager():
            page.pack(fill=tk.BOTH, expand=True)
        self.pages[plugin_id] = page
        return page

    def exporters(self):
        """[(label, make)] of the loaded plugins that write Mod files; make() returns checked {path: text}."""
        names = {info.id: info.name for info in self.infos}
        def unreadable():
            raise ValueError('このプロジェクトに保存されているデータを、プラグインが読めませんでした。プラグインの画面を確かめてください。')
        return [(names.get(plugin_id, plugin_id), lambda page=page: checked_export(page.export_files()))
                for plugin_id, page in self.pages.items() if callable(getattr(page, 'export_files', None))
                ] + [(names.get(plugin_id, plugin_id), unreadable) for plugin_id, writes in self.unreadable.items() if writes]

    # --- project data -----------------------------------------------------------------------------
    def snapshot(self):
        """{plugin id: data} for the project (asked twice a second for the unsaved-changes mark: keep it cheap)."""
        data = dict(self.stored)
        for plugin_id, page in self.pages.items():
            if hasattr(page, 'snapshot'):
                try:
                    data[plugin_id] = page.snapshot()
                except Exception:  # a failing plugin keeps what was saved before
                    pass
        return data

    def restore(self, data):
        self.stored = dict(data) if isinstance(data, dict) else {}
        self.unreadable = {}
        for plugin_id in list(self.loaded):
            self._restore_page(plugin_id)

    def _restore_page(self, plugin_id):
        """Give the opened project's data to a plugin. One that fails must not keep showing (and then save or
        export) the previous project's data: its screen is built again, and when it still cannot read the data,
        the screen shows why and the data stays in the project as it is."""
        page = self.pages.get(plugin_id)
        data = self.stored.get(plugin_id)
        try:
            if page is None:
                page = self._create_page(plugin_id)
            if hasattr(page, 'restore'):
                page.restore(data)
            return
        except Exception:
            support.log_exception(*sys.exc_info(), context=f'plugin {plugin_id} restore')
        try:
            page = self._create_page(plugin_id)
            if data is None or not hasattr(page, 'restore'):
                return  # a new, empty screen is what a project without data needs
            page.restore(data)
        except Exception:
            support.log_exception(*sys.exc_info(), context=f'plugin {plugin_id} restore')
            info, _module, tab = self.loaded[plugin_id]
            self.pages.pop(plugin_id, None)
            self.unreadable[plugin_id] = callable(getattr(page, 'export_files', None))
            for child in tab.winfo_children():
                child.destroy()
            ttk.Label(tab, text=f'「{info.name}」は、このプロジェクトに保存されているデータを読めませんでした。\n'
                      f'データはプロジェクトにそのまま残します。プラグインの版を確かめてください。\n\n{traceback.format_exc(limit=4)[-1200:]}',
                      justify='left', wraplength=900).pack(anchor='nw', padx=12, pady=12)


# --- installing ----------------------------------------------------------------------------------

def _safe_extract(bundle, target):
    for member in bundle.namelist():
        path = (target / member).resolve()
        if not str(path).startswith(str(target.resolve()) + os.sep) and path != target.resolve():
            raise ValueError(f'ZIPの中に、フォルダーの外を指す名前があります：{member}')
    bundle.extractall(target)


def unpack(source, work):
    """(entry .py, plugin root) of a .py file or a .zip (plugin.py at the top, or in one top folder) unpacked in `work`."""
    source = Path(source)
    if source.suffix.lower() == '.py':
        return source, source
    if source.suffix.lower() != '.zip':
        raise ValueError('プラグインは .py か .zip のファイルを選んでください。')
    work = Path(work)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        with zipfile.ZipFile(source) as bundle:
            _safe_extract(bundle, work)
    except zipfile.BadZipFile as exc:
        raise ValueError('ZIPファイルを開けません。') from exc
    if (work / 'plugin.py').is_file():
        return work / 'plugin.py', work
    tops = [p for p in work.iterdir() if p.is_dir() and not p.name.startswith(('_', '.'))]
    if len(tops) == 1 and (tops[0] / 'plugin.py').is_file():
        return tops[0] / 'plugin.py', tops[0]
    raise ValueError('ZIPの中に plugin.py がありません（一番上か、ひとつのフォルダーの中に置いてください）。')


def _delete(path):
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def install(source, folder=None, work=None):
    """Copy a plugin into the plugins folder as <id>.py or <id>/. Returns the PluginInfo of the copy."""
    folder = Path(folder) if folder else plugins_dir()
    work = Path(work) if work else Path(support.data_dir()) / 'plugin_install'
    folder.mkdir(parents=True, exist_ok=True)
    entry, root = unpack(source, work)
    manifest = read_manifest(entry)
    target = folder / (manifest['id'] + '.py' if root.is_file() else manifest['id'])
    # Copy first, then swap: the chosen file may itself be in the plugins folder, and a failed copy must leave
    # the installed plugin as it was. Names starting with _ are not listed as plugins.
    fresh = folder / f'_new_{target.name}'
    _delete(fresh)
    if root.is_file():
        shutil.copyfile(root, fresh)
    else:
        shutil.copytree(root, fresh, ignore=shutil.ignore_patterns('__pycache__'))
    moved = []
    try:
        for old in (folder / (manifest['id'] + '.py'), folder / manifest['id']):
            if old.exists():
                aside = folder / f'_old_{old.name}'
                _delete(aside)
                os.replace(old, aside)
                moved.append((old, aside))
        os.replace(fresh, target)
    except OSError:
        for old, aside in moved:
            if not old.exists():
                os.replace(aside, old)
        _delete(fresh)
        raise
    for _old, aside in moved:
        _delete(aside)
    if root.is_file() and root.exists() and root.resolve().parent == folder.resolve() and root.resolve() != target.resolve():
        root.unlink()  # chosen inside the plugins folder under another name: now it is <id>.py
    shutil.rmtree(work, ignore_errors=True)
    return _info(target if root.is_file() else target / 'plugin.py', target)


def remove(info):
    if info.root.is_dir():
        shutil.rmtree(info.root)
    elif info.root.exists():
        info.root.unlink()


SAMPLE = '''"""見本プラグイン：プロジェクトごとのメモ帳。Mod Maker Studio のプラグインの作り方の見本です。"""
import tkinter as tk
from tkinter import ttk

# アプリが最初に（実行せずに）読む情報。id は半角英小文字・数字・_ （ほかのプラグインと重ならない名前）
PLUGIN = {
    'id': 'sample_memo',
    'name': 'メモ帳（見本）',
    'version': '1.0',
    'author': 'Mod Maker Studio',
    'description': 'プロジェクトごとにメモを残せる見本のプラグイン。プロジェクトと一緒に保存されます。',
}


class MemoPage(ttk.Frame):
    def __init__(self, parent, api):
        super().__init__(parent)
        self.api = api
        ttk.Label(self, text='このプロジェクトのメモ（プロジェクトと一緒に保存されます）').pack(anchor='w', pady=(0, 6))
        self.text = tk.Text(self, wrap='word', height=20, font=('Yu Gothic UI', 11))
        self.text.pack(fill='both', expand=True)
        row = ttk.Frame(self)
        row.pack(fill='x', pady=(6, 0))
        ttk.Button(row, text='文字数を数える', command=self.count).pack(side='left')

    def count(self):
        self.api.status(f'{len(self.text.get("1.0", "end-1c"))} 文字です')

    # プロジェクトに保存するデータ（文字・数字・リスト・辞書だけ）。何度も呼ばれるので軽くしてください
    def snapshot(self):
        return {'memo': self.text.get('1.0', 'end-1c')}

    # プロジェクトを開いたときに呼ばれます（データがないときは None）
    def restore(self, data):
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', (data or {}).get('memo', ''))


def create_page(parent, api):
    return MemoPage(parent, api)
'''

GUIDE = f'''Mod Maker Studio プラグインの作り方（プラグインAPI 第{API_VERSION}版）

■ プラグインとは
アプリに画面（タブ）を足す Python のファイルです。足した画面は「その他」メニューと「全機能」の「プラグイン」に並びます。

■ 置く場所
  %LOCALAPPDATA%\\ModMakerStudio\\plugins
  ・ファイル1つなら  <id>.py
  ・画像やほかのファイルも使うなら  <id>\\plugin.py （フォルダーごと。配るときはフォルダーをZIPにします）
「プラグイン」画面の「プラグインを追加…」で .py か .zip を選ぶと、ここに入ります。

■ 最低限の中身
  PLUGIN = {{'id': 'my_tool', 'name': '画面の名前', 'version': '1.0', 'author': '作者名', 'description': '説明'}}

  def create_page(parent, api):
      # parent（ttk.Frame）に部品を並べるか、部品を1つ返す（返した部品は画面いっぱいに広がります）
      ...

  ・id は半角英小文字で始まる、英小文字・数字・_ の2～40文字。ほかのプラグインと重ならない名前にします。
  ・PLUGIN には文字だけを書きます（アプリは実行する前に、ここから名前や作者を読みます）。

■ プロジェクトに保存する
create_page が返した部品に snapshot() と restore(data) があると、
  snapshot()  … 保存するデータ（文字・数字・リスト・辞書）を返す。0.5秒ごとに呼ばれるので軽くする
  restore(data) … プロジェクトを開いたときに呼ばれる（データがなければ None）
データはプロジェクトファイルの "plugins" に、プラグインの id ごとに入ります。
プラグインを無効にしても、データはプロジェクトに残ります。

■ Modのコードを作る（NF作成などと同じように出力する）
create_page が返した部品に export_files() があると、
  export_files() … {{"events/my_events.txt": "中身", "localisation/japanese/my_events_l_japanese.yml": "中身"}} を返す
返したファイルは「すべてをModへ出力」に入り、出力前のテスト・チェック画面・Claude連携からの出力にも入ります。
・出力先は Mod の中の common / events / history / interface / localisation / gfx / map / music / sound / portraits のどれか。
  .txt .yml .gfx .gui .asset の文字のファイルだけです（画像などは出せません）。
・ほかの画面と同じファイルには出力できません（エラーになります）。プラグイン専用の名前にしてください。
・まだ何も入力していないとき（見本のままのとき）は {{}} を返してください。入れただけで Mod にファイルが増えたり、出力が止まったりしないようにするためです。
・入力に誤りがあるときは ValueError("理由") を起こすと、アプリが「出力できません：理由」と表示して出力を止めます。
・日本語の翻訳ファイルの名前は _l_japanese.yml で終わる必要があります（BOM付きでの保存はアプリが行います）。

■ api でできること
  api.studio        … アプリ本体（上級者向け。中の作りは版によって変わることがあります）
  api.app_version   … アプリの版（例 "1.3"）
  api.data_folder() … このプラグイン専用のフォルダー（設定などの保存用。更新しても消えません）
  api.plugin_folder … プラグイン自身のフォルダー（画像などを読むとき）
  api.mod_folder()  … アプリで開いているModフォルダー（なければ None）
  api.status("…")   … アプリの下の行に文字を出す
  api.check_script(text) … HOI4のコードの括弧・引用符などの誤り [(行, 列, 内容)]。なければ []
  api.localisation({{"キー": "文"}}) … 日本語の翻訳ファイルの中身を作る（" や改行は自動で書き換え）
  api.api_version   … このAPIの版（{API_VERSION}）

■ 使えるもの
Python の標準の機能（tkinter など）と、アプリに入っているものだけです。pip で入れるものは使えません。

■ 安全のしくみ
・フォルダーに直接置いたプラグインは「未確認」で、「有効にする」を押すまで動きません。
・有効にした後でファイルが書き換わると「変更あり」になり、もう一度確認するまで動きません。
・プラグインでエラーが起きても、アプリは止まりません（その画面にエラーの内容が出ます）。
・有効・無効・追加・削除は、アプリを開き直すと反映されます。

■ 見本
「プラグイン」画面の「見本を書き出す」で、次の見本が plugins フォルダーに入ります（「有効にする」まで動きません）。
  sample_memo.py   … メモ帳。プロジェクトへの保存の見本
  nf_inspector.py  … NF点検。プロジェクトのNFを読む・NF画面へ移動する見本
  simple_events.py … かんたんイベント作成。Modのコードを作って「すべてをModへ出力」に入れる見本
'''


class PluginManagerPage(ttk.Frame):
    """The プラグイン screen: add, turn on / off and delete plugins."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        ttk.Label(self, text=WARNING + '\n追加・有効・無効・削除は、アプリを開き直すと反映されます。', wraplength=900,
                  foreground='#b5651d').pack(anchor='w', pady=(0, 8))
        buttons = ttk.Frame(self)
        buttons.pack(fill=tk.X, pady=(0, 6))
        for text, command in (('プラグインを追加…', self.add), ('有効にする', self.turn_on), ('無効にする', self.turn_off), ('削除', self.delete)):
            ttk.Button(buttons, text=text, command=command).pack(side=tk.LEFT, padx=(0, 6))
        for text, command in (('作り方（説明書）', self.show_guide), ('見本を書き出す', self.write_sample), ('フォルダーを開く', self.open_folder)):
            ttk.Button(buttons, text=text, command=command).pack(side=tk.RIGHT, padx=(6, 0))
        columns = ('version', 'author', 'state')
        self.table = ttk.Treeview(self, columns=columns, height=10, selectmode='browse')
        self.table.heading('#0', text='名前')
        for key, title, width in (('version', '版', 80), ('author', '作者', 180), ('state', '状態', 180)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, stretch=False)
        self.table.column('#0', width=320)
        self.table.pack(fill=tk.BOTH, expand=True)
        self.table.bind('<<TreeviewSelect>>', lambda _e: self.show_detail())
        self.detail = tk.Text(self, height=9, wrap='word', relief='solid', bd=1, font=('Yu Gothic UI', 10))
        self.detail.pack(fill=tk.X, pady=(8, 0))
        self.detail.configure(state='disabled')
        self.refresh()

    @property
    def host(self):
        return self.app.plugin_host

    def refresh(self, select=None):
        loaded = {info.id: info for info in self.host.infos}
        self.infos = discover()
        for info in self.infos:
            info.error = loaded[info.id].error if info.id in loaded and loaded[info.id].digest == info.digest else ''
            info.state = self.host.state_of(info)
            running = info.id in self.host.loaded or bool(info.id in loaded and loaded[info.id].error)
            if (info.state in ('有効', 'エラー')) != running:
                info.state += '（開き直すと反映）'
        self.table.delete(*self.table.get_children())
        for index, info in enumerate(self.infos):
            self.table.insert('', 'end', iid=str(index), text=info.name, values=(info.version, info.author, info.state))
        if not self.infos:
            self.table.insert('', 'end', iid='none', text='（プラグインはまだありません）', values=('', '', ''))
        chosen = next((str(i) for i, info in enumerate(self.infos) if info.id == select), None)
        if chosen:
            self.table.selection_set(chosen)
        self.show_detail()

    def selected(self):
        choice = self.table.selection()
        if not choice or choice[0] == 'none':
            return None
        return self.infos[int(choice[0])]

    def show_detail(self):
        info = self.selected()
        text = ''
        if info:
            text = (f'{info.name}（id: {info.id}）  版 {info.version or "-"}  作者 {info.author or "-"}\n'
                    f'{info.description}\n場所: {info.root}\n状態: {info.state}')
            if info.problem:
                text += f'\n使えない理由: {info.problem}'
            if info.error:
                text += f'\n\nエラー:\n{info.error[-1200:]}'
        self.detail.configure(state='normal')
        self.detail.delete('1.0', 'end')
        self.detail.insert('1.0', text or 'プラグインを選ぶと、詳しい情報が出ます。')
        self.detail.configure(state='disabled')

    def _confirm(self, info, verb):
        return messagebox.askyesno(TITLE, f'次のプラグインを{verb}か？\n\n名前: {info.name}\n作者: {info.author or "（書かれていません）"}\n'
                                   f'版: {info.version or "-"}\n説明: {info.description or "-"}\n\n{WARNING}',
                                   icon='warning', default='no', parent=self)

    def add(self, path=None):
        path = path or filedialog.askopenfilename(title='プラグインを選ぶ', parent=self,
                                                  filetypes=[('プラグイン', '*.py *.zip'), ('すべて', '*.*')])
        if not path:
            return False
        work = Path(support.data_dir()) / 'plugin_install'
        try:
            entry, _root = unpack(path, work)
            manifest = read_manifest(entry)
        except (OSError, ValueError) as exc:
            shutil.rmtree(work, ignore_errors=True)
            messagebox.showerror(TITLE, f'このファイルはプラグインとして使えません。\n{exc}', parent=self)
            return False
        preview = PluginInfo(manifest['id'], manifest['name'], manifest['version'], manifest['author'], manifest['description'],
                             Path(entry), Path(entry), '')
        exists = any(info.id == manifest['id'] for info in discover())
        if not self._confirm(preview, '入れて有効にします' if not exists else '入れ替えて（更新して）有効にします'):
            shutil.rmtree(work, ignore_errors=True)
            return False
        try:
            installed = install(path, work=work)
        except (OSError, ValueError) as exc:
            messagebox.showerror(TITLE, f'プラグインを入れられませんでした。\n{exc}', parent=self)
            return False
        self.host.enable(installed)
        self.refresh(installed.id)
        messagebox.showinfo(TITLE, f'「{installed.name}」を入れました。アプリを開き直すと画面が増えます（「その他」メニューの「プラグイン」）。', parent=self)
        return True

    def turn_on(self):
        info = self.selected()
        if not info:
            return False
        if info.problem:
            messagebox.showerror(TITLE, f'このプラグインは使えません。\n{info.problem}', parent=self)
            return False
        if not self._confirm(info, '有効にします'):
            return False
        self.host.enable(info)
        self.refresh(info.id)
        return True

    def turn_off(self):
        info = self.selected()
        if not info:
            return False
        self.host.disable(info)
        self.refresh(info.id)
        return True

    def delete(self):
        info = self.selected()
        if not info:
            return False
        if not messagebox.askyesno(TITLE, f'プラグイン「{info.name}」のファイルを削除しますか？元に戻せません。\n{info.root}\n\n'
                                   'プロジェクトに保存したこのプラグインのデータは残ります。', icon='warning', default='no', parent=self):
            return False
        try:
            remove(info)
        except OSError as exc:
            messagebox.showerror(TITLE, f'削除できませんでした（アプリを開き直してからもう一度試してください）。\n{exc}', parent=self)
            return False
        self.host._settings().pop(info.id, None)
        self.host._save_settings()
        self.refresh()
        return True

    def write_sample(self):
        samples = {'sample_memo.py': SAMPLE}
        for path in sorted(SAMPLES.glob('*.py')) if SAMPLES.is_dir() else []:
            samples[path.name] = path.read_text(encoding='utf-8')
        folder = plugins_dir()
        existing = [name for name in samples if (folder / name).exists()]
        if existing and not messagebox.askyesno(TITLE, '次の見本はすでにあります。書き直しますか？\n' + '\n'.join(existing), parent=self):
            return False
        for name, text in samples.items():
            (folder / name).write_text(text, encoding='utf-8')
        self.refresh('sample_memo')
        messagebox.showinfo(TITLE, f'見本を {len(samples)}個 書き出しました。\n{folder}\n\n' + '\n'.join(samples)
                            + '\n\n使うときは、一覧で選んで「有効にする」を押し、アプリを開き直してください。', parent=self)
        return True

    def open_folder(self):
        try:
            os.startfile(plugins_dir())  # noqa: S606 (Windows only, the user's own folder)
        except (OSError, AttributeError) as exc:
            messagebox.showinfo(TITLE, f'フォルダー: {plugins_dir()}\n{exc}', parent=self)

    def show_guide(self):
        window = tk.Toplevel(self)
        window.title('プラグインの作り方')
        window.geometry('820x640')
        text = tk.Text(window, wrap='word', font=('Yu Gothic UI', 10))
        text.pack(fill=tk.BOTH, expand=True)
        text.insert('1.0', GUIDE)
        text.configure(state='disabled')
        return window
