"""Pro: whole-Mod consistency check (duplicate IDs, broken references, missing GFX / translations, syntax).

The game is indexed once and cached; Mod files that replace game files (same path or replace_path) hide them."""
from __future__ import annotations
import bisect
import csv
import json
import queue
import re
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core
import remake_support as support

KINDS = ('focus', 'idea', 'event', 'decision', 'character', 'sprite')
KIND_LABELS = {'focus': '国家方針', 'idea': '国民精神', 'event': 'イベント', 'decision': 'ディシジョン', 'character': 'キャラクター', 'sprite': '画像（GFX）'}
EVENT_TYPES = {'country_event', 'news_event', 'state_event', 'unit_leader_event', 'operative_leader_event'}
FOCUS_BLOCKS = {'focus', 'shared_focus', 'joint_focus'}
SCRIPT_DIRS = ('common', 'events', 'history', 'interface')
LEVELS = ('エラー', '警告', '情報')
LOC_LINE = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"')
SPRITE_NAME = re.compile(r'\bname\s*=\s*"?(GFX_[A-Za-z0-9_.\-]+)')
CACHE_VERSION = 5
COLOR_PREFIX = re.compile(r'\b(?:rgb|hsv|hsv360)\s*(?=\{)', re.IGNORECASE)


def _clean(value):
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value


SCOPES = ('ROOT', 'PREV', 'THIS', 'FROM', 'OWNER', 'CONTROLLER')


def _dynamic(value):
    return (not value or any(char in value for char in ':@[]$') or value in ('yes', 'no')
            or value.split('.')[0] in SCOPES)


class FileScan:
    """Token walk that records definitions, references and translation keys of one script file."""

    def __init__(self, relpath, text, index, refs, loc_needed):
        self.relpath, self.text = relpath, text
        self.index, self.refs, self.loc_needed = index, refs, loc_needed
        self.newlines = [m.start() for m in re.finditer('\n', text)]
        top = relpath.split('/', 2)
        self.area = top[0] if top[0] != 'common' else 'common/' + (top[1] if len(top) > 1 else '')

    def line(self, pos):
        return bisect.bisect_left(self.newlines, pos) + 1

    def define(self, kind, name, pos):
        if not _dynamic(name):
            self.index[kind].setdefault(name, []).append(f'{self.relpath}:{self.line(pos)}')
            if kind in ('focus', 'idea', 'decision') and self.loc_needed is not None:
                self.loc_needed.append((name, self.relpath, self.line(pos), f'{KIND_LABELS[kind]} {name} の名前'))

    def define_token(self, name, pos):
        """Advisor idea_token: usable with has_idea / add_ideas like a national spirit."""
        if not _dynamic(name):
            self.index['token'].setdefault(name, []).append(f'{self.relpath}:{self.line(pos)}')

    def refer(self, kind, name, pos):
        if self.refs is not None and not _dynamic(name):
            self.refs.append((kind, name, self.relpath, self.line(pos)))

    def need_loc(self, key, pos, what):
        if self.loc_needed is not None and key and not _dynamic(key) and re.fullmatch(r'[A-Za-z0-9_.\-]+', key):
            self.loc_needed.append((key, self.relpath, self.line(pos), what))

    def scalar(self, stack, key, value, pos):
        area, parent = self.area, stack[-1] if stack else None
        if area == 'common/national_focus' and parent in FOCUS_BLOCKS:
            if key == 'id':
                self.define('focus', value, pos)
            elif key == 'icon' and value.startswith('GFX_'):
                self.refer('sprite', value, pos)
            elif key == 'relative_position_id':
                self.refer('focus', value, pos)
        if area == 'common/national_focus' and parent in ('prerequisite', 'mutually_exclusive') and key == 'focus':
            self.refer('focus', value, pos)
        if area == 'events' and len(stack) == 1 and stack[0] in EVENT_TYPES:
            if key == 'id':
                self.define('event', value, pos)
            elif key == 'picture' and value.startswith('GFX_'):
                self.refer('sprite', value, pos)
            elif key in ('title', 'desc'):
                self.need_loc(value, pos, f'イベントの{"タイトル" if key == "title" else "本文"}')
        elif area == 'events' and len(stack) == 2 and stack[0] in EVENT_TYPES and parent == 'option' and key == 'name':
            self.need_loc(value, pos, 'イベントの選択肢')
        elif parent in EVENT_TYPES and key == 'id':
            self.refer('event', value, pos)
        if area == 'common/ideas' and len(stack) == 3 and stack[0] == 'ideas' and key == 'picture':
            self.refer('sprite', value if value.startswith('GFX_') else 'GFX_idea_' + value, pos)
        if area == 'common/decisions' and len(stack) == 2 and key == 'icon':
            category = stack[0] == 'decision_categories' or '/categories/' in self.relpath
            self.refer('sprite', value if value.startswith('GFX_') else ('GFX_decision_category_' if category else 'GFX_decision_') + value, pos)
        if key in EVENT_TYPES and '.' in value:
            self.refer('event', value, pos)
        elif key in ('has_completed_focus', 'complete_national_focus', 'unlock_national_focus'):
            self.refer('focus', value, pos)
        elif key in ('add_ideas', 'remove_ideas', 'has_idea') or (parent == 'swap_ideas' and key in ('add_idea', 'remove_idea')):
            self.refer('idea', value, pos)
        elif key in ('activate_decision', 'activate_mission'):
            self.refer('decision', value, pos)
        elif key in ('recruit_character', 'retire_character'):
            self.refer('character', value, pos)
        if area == 'common/characters' and key == 'idea_token':
            self.define_token(value, pos)

    def block(self, stack, key, pos):
        area = self.area
        if area == 'common/ideas' and len(stack) == 2 and stack[0] == 'ideas':
            self.define('idea', key, pos)
        elif area == 'common/decisions' and len(stack) == 1 and stack[0] != 'decision_categories' and '/categories/' not in self.relpath:
            self.define('decision', key, pos)
        elif area == 'common/characters' and stack == ['characters']:
            self.define('character', key, pos)

    def bare(self, stack, value, pos):
        if stack and stack[-1] in ('add_ideas', 'remove_ideas'):
            self.refer('idea', value, pos)

    def run(self):
        tokens = [(m.group(), m.start()) for m in core.TOKEN_RE.finditer(self.text) if not m.group().startswith('#')]
        stack, i, n = [], 0, len(tokens)
        while i < n:
            token, pos = tokens[i]
            if token == '}':
                if stack:
                    stack.pop()
                i += 1
            elif token == '{':
                stack.append(None)
                i += 1
            elif i + 2 < n and tokens[i + 1][0] == '=':
                key, value = _clean(token), tokens[i + 2][0]
                if value == '{':
                    self.block(stack, key, pos)
                    stack.append(key)
                elif value not in ('}', '='):
                    self.scalar(stack, key, _clean(value), pos)
                i += 3
            else:
                self.bare(stack, _clean(token), pos)
                i += 1


def _new_index():
    return {kind: {} for kind in KINDS} | {'loc': {}, 'token': {}}


def _loaded_by_game(parts):
    """The game reads files directly inside each folder; deeper folders (backups etc.) are ignored."""
    if parts[0] == 'interface':
        return True  # sprite files are read from subfolders too
    if parts[0] == 'events':
        return len(parts) == 2
    if parts[:3] == ('common', 'decisions', 'categories'):
        return len(parts) == 4
    return len(parts) == 3


def _script_files(root):
    for folder in SCRIPT_DIRS:
        base = root / folder
        if base.is_dir():
            for path in base.rglob('*'):
                if path.suffix.lower() in ('.txt', '.gfx') and path.is_file() and _loaded_by_game(path.relative_to(root).parts):
                    yield path


def _read(path):
    return path.read_text(encoding='utf-8-sig', errors='replace')


def _index_tree(root, index, refs=None, loc_needed=None, cancel=None, progress=None, problems=None):
    files = list(_script_files(root))
    for number, path in enumerate(files, 1):
        if cancel is not None and cancel.is_set():
            raise InterruptedError
        relpath = path.relative_to(root).as_posix()
        text = _read(path)
        if progress and number % 25 == 0:
            progress(f'{root.name}: {number}/{len(files)} ファイルを解析中…')
        if path.suffix.lower() == '.gfx':
            newlines = [m.start() for m in re.finditer('\n', text)]
            for match in SPRITE_NAME.finditer(text):
                index['sprite'].setdefault(match[1], []).append(f'{relpath}:{bisect.bisect_left(newlines, match.start()) + 1}')
        if problems is not None:
            # `color = rgb { 1 2 3 }` is valid game syntax that the generic parser does not know.
            found = [row for row in core.inspect_hoi4_script(COLOR_PREFIX.sub('', text))['problems'] if '重複' not in row[2]]
            for line, column, message in found[:5]:
                problems.append(('エラー', '構文', message, relpath, line))
        if relpath.startswith(('common/', 'events/', 'history/')):
            FileScan(relpath, text, index, refs, loc_needed).run()
    return files


def _index_localisation(root, index, problems=None):
    folder = root / 'localisation'
    if not folder.is_dir():
        return 0
    japanese = 0
    seen = {}
    for path in sorted(folder.rglob('*.yml')):
        relpath = path.relative_to(root).as_posix()
        language = next((part for part in path.relative_to(folder).parts[:-1] if part != 'replace'), '')
        is_japanese = language == 'japanese' or path.name.endswith('_l_japanese.yml')
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        text = raw.decode('utf-8-sig', errors='replace')
        if problems is not None and text.strip():
            if not raw.startswith(b'\xef\xbb\xbf'):
                problems.append(('エラー', '翻訳ファイル', 'UTF-8（BOM付き）で保存されていません。ゲームが読み込みません。', relpath, 1))
            first = next((line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith('#')), '')
            if not re.fullmatch(r'l_[a-z_]+:', first):
                problems.append(('エラー', '翻訳ファイル', f'先頭行が「l_japanese:」のような言語指定ではありません（{first[:30]}）。', relpath, 1))
            if is_japanese and not path.name.endswith('_l_japanese.yml'):
                problems.append(('警告', '翻訳ファイル', 'ファイル名の末尾を「_l_japanese.yml」にしてください。', relpath, 1))
        if not is_japanese:
            continue
        japanese += 1
        for number, line in enumerate(text.splitlines(), 1):
            match = LOC_LINE.match(line)
            if match:
                key = match[1]
                if problems is not None and key in seen and seen[key][0] != relpath + str(number) and '/replace/' not in relpath:
                    problems.append(('警告', '翻訳の重複', f'翻訳キー {key} が複数あります（{seen[key][1]}）。', relpath, number))
                seen.setdefault(key, (relpath + str(number), f'{relpath}:{number}'))
                index['loc'].setdefault(key, f'{relpath}:{number}')
    return japanese


def game_index(game, progress=None, cancel=None):
    """Definitions of the game (cached per game install and exe timestamp)."""
    game = Path(game)
    try:
        stamp = f'{game.resolve()}|{(game / "hoi4.exe").stat().st_mtime_ns}|{CACHE_VERSION}'
    except OSError:
        stamp = f'{game.resolve()}|nostamp|{CACHE_VERSION}'
    cache = support.data_dir() / 'game_index.json'
    try:
        data = json.loads(cache.read_text(encoding='utf-8'))
        if data.get('stamp') == stamp:
            return data['index']
    except (OSError, ValueError, KeyError):
        pass
    index = _new_index()
    if progress:
        progress('ゲーム本体の定義を読み込み中（初回のみ・1分ほどかかります）…')
    _index_tree(game, index, cancel=cancel, progress=progress)
    _index_localisation(game, index)
    try:
        cache.write_text(json.dumps({'stamp': stamp, 'index': index}, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass
    return index


def replaced_paths(mod):
    descriptor = mod / 'descriptor.mod'
    try:
        nodes = core.parse_script(descriptor.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, UnicodeError):
        return []
    return [core.node_value(node).replace('\\', '/').strip('/') + '/' for node in nodes if node.key == 'replace_path']


def check_mod(mod, game=None, progress=None, cancel=None):
    """Return a list of (level, category, message, relative path, line)."""
    mod = Path(mod)
    if not mod.is_dir():
        raise ValueError('Modフォルダーが見つかりません。')
    problems, refs, loc_needed = [], [], []
    mod_index = _new_index()
    if progress:
        progress('Modのファイルを解析中…')
    files = _index_tree(mod, mod_index, refs, loc_needed, cancel, progress, problems)
    japanese_files = _index_localisation(mod, mod_index, problems)
    shadowed = {path.relative_to(mod).as_posix().casefold() for path in files}
    shadowed |= {path.relative_to(mod).as_posix().casefold() for path in (mod / 'localisation').rglob('*.yml')} if (mod / 'localisation').is_dir() else set()
    replaced = [prefix.casefold() for prefix in replaced_paths(mod)]
    base = _new_index()
    if game:
        loaded = game_index(game, progress, cancel)
        for kind, entries in loaded.items():
            for name, places in entries.items():
                places = places if isinstance(places, list) else [places]
                kept = [p for p in places if p.rsplit(':', 1)[0].casefold() not in shadowed and not p.casefold().startswith(tuple(replaced))]
                if kept:
                    base[kind][name] = kept
    if cancel is not None and cancel.is_set():
        raise InterruptedError
    if progress:
        progress('参照・重複・翻訳を照合中…')
    effective = {kind: {name: list(base[kind].get(name, [])) for name in base[kind]} for kind in KINDS + ('token',)}
    for kind in KINDS + ('token',):
        for name, places in mod_index[kind].items():
            effective[kind].setdefault(name, []).extend(places)
    for kind in ('focus', 'idea', 'event', 'decision', 'character'):
        for name, places in mod_index[kind].items():
            everywhere = effective[kind][name]
            if len(everywhere) > 1:
                where = ' / '.join(everywhere[:4])
                path, line = places[0].rsplit(':', 1)
                problems.append(('エラー', 'ID重複', f'{KIND_LABELS[kind]}のID「{name}」が{len(everywhere)}か所で定義されています: {where}', path, int(line)))
    reported = set()
    for kind, name, path, line in refs:
        if name in effective[kind] or (kind == 'idea' and name in effective['token']) or (kind, name, path) in reported:
            continue
        reported.add((kind, name, path))
        level = '警告' if kind == 'sprite' else 'エラー'
        category = '画像の未定義' if kind == 'sprite' else '参照切れ'
        problems.append((level, category, f'{KIND_LABELS[kind]}「{name}」が定義されていません。', path, line))
    if japanese_files == 0:
        problems.append(('情報', '翻訳', 'Modに日本語の翻訳ファイル（localisation/japanese）がありません。翻訳抜けの確認は省略しました。', '', 0))
    else:
        known = set(base['loc']) | set(mod_index['loc'])
        needed = {key for key, *_ in loc_needed}
        missing = needed - known
        if needed and len(missing) > 300 and len(missing) > len(needed) / 2:
            problems.append(('情報', '翻訳', f'日本語翻訳がほとんどありません（必要な{len(needed)}件中{len(missing)}件が未翻訳）。日本語化を別Modで提供している場合は問題ありません。', '', 0))
        else:
            reported_keys = set()
            for key, path, line, what in loc_needed:
                if key in missing and key not in reported_keys:
                    reported_keys.add(key)
                    problems.append(('警告', '翻訳抜け', f'{what}の日本語翻訳「{key}」がありません（ゲームではIDのまま表示されます）。', path, line))
    counts = {kind: len(mod_index[kind]) for kind in KINDS}
    problems.append(('情報', '概要', f"Modの定義: 国家方針 {counts['focus']} / 国民精神 {counts['idea']} / イベント {counts['event']} / ディシジョン {counts['decision']} / キャラクター {counts['character']} / 画像 {counts['sprite']}・ファイル {len(files)}", '', 0))
    if not game:
        problems.append(('情報', '概要', 'HOI4本体が見つからないため、ゲーム側の定義を使わずに確認しました（参照切れが多めに出ます）。', '', 0))
    order = {level: i for i, level in enumerate(LEVELS)}
    problems.sort(key=lambda row: (order[row[0]], row[1], row[3], row[4]))
    return problems


class ModCheckPage(ttk.Frame):
    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio = studio
        self.rows = []
        self.messages = queue.Queue()
        self.cancel = None
        self.game = core.find_hoi4_install()
        self.prefix_rows, self.project_files, self.checked_project = [], {}, False
        target = ttk.Frame(self)
        target.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(target, text='調べる対象').pack(side=tk.LEFT)
        self.mode = tk.StringVar(value='project')
        ttk.Radiobutton(target, text='現在のプロジェクト（各画面の内容をModに出力したものとして調べます）', value='project', variable=self.mode).pack(side=tk.LEFT, padx=(8, 12))
        ttk.Radiobutton(target, text='Modフォルダー', value='folder', variable=self.mode).pack(side=tk.LEFT)
        self.include_mod = tk.BooleanVar(value=True)
        ttk.Checkbutton(target, text='「Modファイル」で開いているModの定義も参照する', variable=self.include_mod).pack(side=tk.RIGHT)
        top = ttk.Frame(self)
        top.pack(fill=tk.X)
        ttk.Label(top, text='Modフォルダー').pack(side=tk.LEFT)
        self.folder = ttk.Entry(top)
        self.folder.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        ttk.Button(top, text='選択…', command=self.choose).pack(side=tk.LEFT)
        self.run_button = ttk.Button(top, text='チェック開始', command=self.start, style='Accent.TButton')
        self.run_button.pack(side=tk.LEFT, padx=6)
        self.stop_button = ttk.Button(top, text='中止', command=self.stop, state=tk.DISABLED)
        self.stop_button.pack(side=tk.LEFT)
        self.status = tk.StringVar(value='「チェック開始」で、現在のプロジェクトを調べます。Modフォルダーを調べる場合は「Modフォルダー」を選んでフォルダーを指定してください。'
                                         + ('' if self.game else '\nHOI4本体が見つからないため、ゲーム側の定義なしで確認します。'))
        ttk.Label(self, textvariable=self.status, wraplength=1000).pack(fill=tk.X, pady=6)
        filters = ttk.Frame(self)
        filters.pack(fill=tk.X, pady=(0, 6))
        self.level = ttk.Combobox(filters, state='readonly', width=10, values=('すべて',) + LEVELS)
        self.level.set('すべて')
        self.category = ttk.Combobox(filters, state='readonly', width=16, values=('すべての分類',))
        self.category.set('すべての分類')
        for widget in (self.level, self.category):
            widget.pack(side=tk.LEFT, padx=(0, 6))
            widget.bind('<<ComboboxSelected>>', lambda _e: self.render())
        ttk.Label(filters, text='検索').pack(side=tk.LEFT)
        self.query = tk.StringVar()
        ttk.Entry(filters, textvariable=self.query, width=28).pack(side=tk.LEFT, padx=6)
        self.query.trace_add('write', lambda *_: self.render())
        ttk.Button(filters, text='結果を保存（CSV）…', command=self.save_csv).pack(side=tk.RIGHT)
        self.summary = tk.StringVar()
        ttk.Label(filters, textvariable=self.summary, style='RemakeMuted.TLabel').pack(side=tk.RIGHT, padx=10)
        frame = ttk.Frame(self)
        frame.pack(fill=tk.BOTH, expand=True)
        self.table = ttk.Treeview(frame, columns=('level', 'category', 'message', 'file', 'line'), show='headings')
        for key, title, width in (('level', '種類', 60), ('category', '分類', 100), ('message', '内容', 560), ('file', 'ファイル', 260), ('line', '行', 50)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=40, stretch=key == 'message')
        bar = ttk.Scrollbar(frame, command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        self.table.pack(fill=tk.BOTH, expand=True)
        self.table.tag_configure('エラー', foreground='#e07a6a')
        self.table.tag_configure('警告', foreground='#d9b45a')
        self.table.bind('<Double-1>', self.open_selected)
        self.table.bind('<Return>', self.open_selected)
        ttk.Label(self, text='ダブルクリックで該当ファイルの行を「Modファイル」画面で開きます。', style='RemakeMuted.TLabel').pack(anchor='w', pady=(4, 0))
        self.bind('<Map>', self._prefill, add='+')

    def _prefill(self, _event=None):
        if not self.folder.get() and self.studio.workspace_root:
            self.folder.insert(0, str(self.studio.workspace_root))

    def choose(self):
        chosen = filedialog.askdirectory(title='チェックするModフォルダー', initialdir=self.folder.get() or None, parent=self)
        if chosen:
            self.folder.delete(0, 'end')
            self.folder.insert(0, chosen)

    TITLE = 'Mod整合性チェック'

    def run_check(self, mod, extra, progress, cancel):
        return check_mod(mod, self.game, progress, cancel)

    def start(self):
        self.prefix_rows, self.project_files, extra = [], {}, []
        self.checked_project = self.mode.get() == 'project'
        if self.checked_project:
            import project_check
            self.status.set('現在のプロジェクトを書き出しています…'); self.update_idletasks()
            try:
                mod, extra, problems, self.project_files = project_check.stage_project(self.studio, self.include_mod.get())
            except Exception as exc:  # reported to the user; the page stays usable
                messagebox.showerror(self.TITLE, f'プロジェクトを書き出せませんでした。\n{exc}', parent=self)
                return False
            self.prefix_rows = project_check.project_rows(self.studio, problems)
        else:
            mod = Path(self.folder.get().strip())
            if not self.folder.get().strip() or not mod.is_dir():
                messagebox.showinfo(self.TITLE, 'Modフォルダーを選んでください。', parent=self)
                return False
            if self.game and mod.resolve() == Path(self.game).resolve():
                messagebox.showerror(self.TITLE, 'HOI4本体ではなくModフォルダーを選んでください。', parent=self)
                return False
        self.cancel = threading.Event()
        self.run_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.NORMAL)
        cancel = self.cancel

        def work():
            try:
                rows = self.run_check(mod, extra, lambda text: self.messages.put(('progress', text)), cancel)
                self.messages.put(('done', (mod, rows)))
            except InterruptedError:
                self.messages.put(('stopped', None))
            except Exception as exc:  # reported to the user; the page stays usable
                self.messages.put(('error', str(exc)))
        threading.Thread(target=work, daemon=True).start()
        self.after(100, self.poll)
        return True

    def stop(self):
        if self.cancel:
            self.cancel.set()

    def poll(self):
        try:
            while True:
                kind, data = self.messages.get_nowait()
                if kind == 'progress':
                    self.status.set(data)
                    continue
                self.run_button.configure(state=tk.NORMAL)
                self.stop_button.configure(state=tk.DISABLED)
                if kind == 'done':
                    self.show_results(*data)
                elif kind == 'stopped':
                    self.status.set('チェックを中止しました。')
                else:
                    self.status.set('チェックできませんでした。')
                    messagebox.showerror(self.TITLE, data, parent=self)
                return
        except queue.Empty:
            self.after(100, self.poll)

    def show_results(self, mod, rows):
        if self.checked_project:
            known = set(self.project_files)
            rows = self.prefix_rows + [row for row in rows if not row[3] or row[3] in known]
            self.prefix_rows = []
        self.mod, self.rows = Path(mod), rows
        categories = sorted({row[1] for row in rows})
        self.category.configure(values=('すべての分類', *categories))
        errors = sum(row[0] == 'エラー' for row in rows)
        warnings = sum(row[0] == '警告' for row in rows)
        self.status.set(f'チェック完了: エラー {errors}件・警告 {warnings}件。' + ('問題は見つかりませんでした。' if not errors and not warnings else 'ダブルクリックで該当箇所を開けます。'))
        self.render()

    def render(self):
        self.table.delete(*self.table.get_children())
        level, category, query = self.level.get(), self.category.get(), self.query.get().strip().casefold()
        shown = 0
        for index, row in enumerate(self.rows):
            if (level != 'すべて' and row[0] != level) or (category != 'すべての分類' and row[1] != category):
                continue
            if query and query not in ' '.join(map(str, row)).casefold():
                continue
            self.table.insert('', 'end', iid=str(index), values=(row[0], row[1], row[2], row[3], row[4] or ''), tags=(row[0],))
            shown += 1
        self.summary.set(f'表示 {shown} / {len(self.rows)}件')

    def open_selected(self, _event=None):
        selected = self.table.selection()
        if not selected:
            return
        level, category, message, relpath, line = self.rows[int(selected[0])]
        if self.checked_project:
            import project_check
            screen, item = project_check.label_item(self.studio, category)
            if relpath:
                screen, item = project_check.screen_for(relpath), project_check.item_at(self.project_files.get(relpath, ''), line)
            screen = screen or project_check.screen_for_label(category)
            if screen and hasattr(self.studio, 'navigate'):
                self.studio.navigate(screen)
                shown = project_check.show_item(self.studio, screen, item)
                self.studio.set_status((f'{item} を開きました：' if shown else '') + message[:80]
                                       + (f'（出力ファイル {relpath} の{line}行目）' if relpath and line else ''))
            else:
                self.status.set('この項目に対応する画面はありません。')
            return
        if not relpath:
            return
        doc = self.studio.open_workspace_document(self.mod / relpath)
        if doc:
            self.studio.navigate('workspace') if hasattr(self.studio, 'navigate') else self.studio.notebook.select(self.studio.tab_workspace)
            if line:
                self.studio._goto_code_position(doc, line)

    def save_csv(self):
        if not self.rows:
            messagebox.showinfo('結果を保存', '先にチェックを実行してください。', parent=self)
            return
        target = filedialog.asksaveasfilename(title='チェック結果を保存', defaultextension='.csv', initialfile='mod_check.csv', filetypes=[('CSV', '*.csv')], parent=self)
        if not target:
            return
        try:
            with open(target, 'w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(('種類', '分類', '内容', 'ファイル', '行'))
                writer.writerows(self.rows)
        except OSError as exc:
            messagebox.showerror('結果を保存', str(exc), parent=self)
            return
        self.status.set(f'結果を保存しました: {target}')
