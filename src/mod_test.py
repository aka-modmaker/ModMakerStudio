"""Mod test: find the errors HOI4 would write to error.log when it loads the Mod, without starting the game.

On top of the whole-Mod check (syntax, duplicate IDs, broken references, translations) it looks at what the
game itself complains about while loading: descriptor.mod / launcher registration, file encodings, event
namespaces, effects / triggers / modifiers the game does not know (from the game's own documentation),
country tag files, image files and DDS headers, and malformed translation lines.
It can also read a real error.log and keep only the lines about this Mod's files."""
from __future__ import annotations
import csv
import json
import os
import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core
from mod_checker import ModCheckPage, check_mod, LEVELS

TITLE = 'Modテスト'
DOC_ITEM = re.compile(r'^\* \[([^\]]+)\]', re.M)
LOC_KEY_LINE = re.compile(r'^\s+[A-Za-z0-9_.\-]+:\d*\s*".*"\s*(?:#.*)?$')
TAG = re.compile(r'[A-Z][A-Z0-9]{2}')
# blocks whose children are effects again (scopes and flow control); other effects take parameters
EFFECT_FLOW = {'if', 'else', 'else_if', 'hidden_effect', 'effect_tooltip', 'random_list', 'while_loop_effect', 'for_loop_effect',
               'for_each_loop', 'for_each_scope_loop', 'random', 'meta_effect'}
TRIGGER_FLOW = {'limit', 'AND', 'OR', 'NOT', 'if', 'else', 'else_if', 'count_triggers', 'custom_trigger_tooltip', 'hidden_trigger', 'all_of', 'any_of'}
SCOPE_WORDS = {'ROOT', 'FROM', 'PREV', 'THIS', 'OWNER', 'CONTROLLER', 'CAPITAL', 'overlord', 'faction_leader', 'owner', 'controller', 'capital_scope'}
EXTRA_KEYS = {'limit', 'and', 'or', 'not', 'tooltip', 'custom_effect_tooltip', 'custom_trigger_tooltip', 'count_triggers', 'amount',
              'else', 'else_if', 'log', 'debug_message', 'modifier', 'factor', 'add', 'base', 'prioritize',
              # used by the game's own files but missing from its documentation
              'division_has_majority_template', 'add_divisional_commander_xp', 'add_history_entry', 'change_division_template',
              'set_unit_organization', 'division_has_battalion_in_template', 'has_volunteers'}
# parameters of scope changes and loops (every_owned_state = { display_individual_scopes = no ... })
SCOPE_PARAMETERS = {'tooltip', 'display_individual_scopes', 'random_select_amount', 'include_invisible', 'array', 'value', 'index', 'target',
                    'original_tag_to_check', 'province', 'building', 'collection', 'end', 'start', 'break', 'text', 'count', 'percent',
                    'size', 'name', 'random_select', 'compare', 'step', 'operation', 'var', 'source', 'type', 'id', 'days', 'hours',
                    'weight', 'scope', 'effect', 'trigger', 'state', 'character', 'country', 'chance', 'visible_when_empty', 'input'}
CHARACTER_SCOPE = re.compile(r'[A-Z][A-Z0-9]{1,}_\S+')  # GER_wilhelm_ii, AUS_arthur_seyss-inquart, IA_emma_goldman, SKODA_OPT
OPTION_META = {'name', 'ai_chance', 'trigger', 'original_recipient_only', 'highlight_map_tooltip', 'is_bad', 'log'}
# context of a block by file kind: (block path, kind) — kind is 'effect' or 'trigger'
FOCUS_BLOCKS = {'completion_reward': 'effect', 'select_effect': 'effect', 'available': 'trigger', 'bypass': 'trigger',
                'allow_branch': 'trigger', 'cancel': 'trigger'}
DECISION_BLOCKS = {'complete_effect': 'effect', 'remove_effect': 'effect', 'timeout_effect': 'effect', 'cancel_effect': 'effect',
                   'available': 'trigger', 'visible': 'trigger', 'allowed': 'trigger', 'activation': 'trigger', 'cancel_trigger': 'trigger'}
EVENT_TYPES = {'country_event', 'news_event', 'state_event', 'unit_leader_event', 'operative_leader_event'}
_VOCAB = {}
_FILES = {}
CACHE_VERSION = 1  # raise when what the caches on disk hold changes


def _walk(base, prefix=''):
    """Lower-case relative paths of the files under `base` (os.walk: no extra file-system call per file)."""
    found = set()
    base = str(base)
    for folder, _dirs, names in os.walk(base):
        relative = os.path.relpath(folder, base).replace('\\', '/')
        relative = prefix + ('' if relative == '.' else relative + '/')
        found.update((relative + name).casefold() for name in names)
    return found


def _game_stamp(game, extra=''):
    """Changes when the game is updated or a DLC is added / removed: the key of the caches on disk."""
    game = Path(game)
    parts = [str(game.resolve())]
    for path in [game / 'hoi4.exe', game / 'launcher-settings.json']:
        try:
            parts.append(str(path.stat().st_mtime_ns))
        except OSError:
            parts.append('-')
    for base in ('dlc', 'integrated_dlc'):
        try:
            parts += sorted(f'{p.name}:{p.stat().st_mtime_ns}' for p in (game / base).iterdir())
        except OSError:
            continue
    return '|'.join(parts + [extra, str(CACHE_VERSION)])


def _disk_cache(name, game, build):
    """`build()` (JSON-able) cached in the app's data folder for this game install; rebuilt after a game update."""
    stamp = _game_stamp(game, name)
    try:
        import remake_support as support
        cache = Path(support.data_dir()) / f'{name}.json'
    except Exception:  # no data folder: build every time
        return build()
    try:
        data = json.loads(cache.read_text(encoding='utf-8'))
        if data.get('stamp') == stamp:
            return data['value']
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    value = build()
    try:
        temporary = cache.with_suffix('.tmp')
        temporary.write_text(json.dumps({'stamp': stamp, 'value': value}, ensure_ascii=False), encoding='utf-8')
        os.replace(temporary, cache)
    except OSError:
        pass
    return value


def file_index(root, game=False):
    """Lower-case relative paths of every file the game can read under `root`: for the game also the DLC folders
    and DLC zips (dlc/*/gfx/..., integrated_dlc/*/...), which the game mounts over its own folders. The game's list
    is cached (in memory and on disk); a Mod's list is read again every time, so files added since are seen."""
    root = Path(root)
    if not game:
        return _walk(root)
    key = str(root)
    if key in _FILES:
        return _FILES[key]

    def build():
        found = set()
        for folder in ('gfx', 'interface', 'common/countries'):
            if (root / folder).is_dir():
                found |= _walk(root / folder, folder + '/')
        for pack in [p for base in ('dlc', 'integrated_dlc') if (root / base).is_dir() for p in (root / base).iterdir() if p.is_dir()]:
            found |= _walk(pack)
            for archive in pack.glob('*.zip'):
                try:
                    import zipfile
                    with zipfile.ZipFile(archive) as bundle:
                        found.update(name.casefold() for name in bundle.namelist() if not name.endswith('/'))
                except (OSError, zipfile.BadZipFile):
                    continue
        return sorted(found)
    _FILES[key] = set(_disk_cache('game_files', root, build))
    return _FILES[key]


def documents_mod_folders(home=None):
    home = Path(home) if home is not None else Path.home()
    return sorted({p for base in (home, home / 'OneDrive') for p in base.glob('*/Paradox Interactive/Hearts of Iron IV/mod') if p.is_dir()})


def error_log_candidates(home=None):
    return [folder.parent / 'logs' / 'error.log' for folder in documents_mod_folders(home) if (folder.parent / 'logs' / 'error.log').is_file()]


def game_version(game):
    try:
        import json
        return json.loads((Path(game) / 'launcher-settings.json').read_text(encoding='utf-8')).get('rawVersion', '')
    except (OSError, ValueError):
        return ''


def _scripted_names(root):
    scripted = {'effect': set(), 'trigger': set()}
    for kind, folder in (('effect', 'scripted_effects'), ('trigger', 'scripted_triggers')):
        for path in (Path(root) / 'common' / folder).glob('*.txt'):
            try:
                scripted[kind].update(n.key for n in core.parse_script(path.read_text(encoding='utf-8-sig', errors='replace')) if n.key and n.value is None)
            except (OSError, ValueError):
                continue
    return scripted


def _game_vocabulary(game):
    """The game's part of `vocabulary`, read once per game install (cached in memory and on disk)."""
    key = str(game)
    if key in _VOCAB:
        return _VOCAB[key]

    def build():
        docs = Path(game) / 'documentation'
        def items(name):
            try:
                return sorted(set(DOC_ITEM.findall((docs / name).read_text(encoding='utf-8', errors='replace'))))
            except OSError:
                return []
        scripted = _scripted_names(game)
        return dict(effects=items('effects_documentation.md'), triggers=items('triggers_documentation.md'),
                    modifiers=items('modifiers_documentation.md'), used=sorted(used_modifiers(game)),
                    scripted={kind: sorted(names) for kind, names in scripted.items()})
    raw = _disk_cache('game_vocabulary', game, build)
    modifiers = raw['modifiers']
    # <Template> names: only the specific ones (a bare "<ModifierStat>_factor" would accept every typo)
    patterns = [re.compile('^' + re.sub(r'<[^>]+>', '[a-z0-9_]+', re.escape(m.casefold()).replace(r'\<', '<').replace(r'\>', '>')) + '$')
                for m in modifiers if '<' in m and len(re.sub(r'<[^>]+>', '', m)) >= 10]
    effects, triggers = set(raw['effects']), set(raw['triggers'])
    result = dict(effects=effects, triggers=triggers, modifiers={m for m in modifiers if '<' not in m} | set(raw['used']), patterns=patterns,
                  scripted={kind: set(names) for kind, names in raw['scripted'].items()}, ready=bool(effects and triggers))
    _VOCAB[key] = result
    return result


def vocabulary(game, mod=None):
    """Names the game knows: effects, triggers, modifiers (exact + <Template> patterns), scripted effects / triggers.
    The game's part is read once; the Mod's own ideologies and scripted effects / triggers are added each time."""
    base = _game_vocabulary(game)
    if not mod:
        return base
    scripted = _scripted_names(mod)
    return dict(base, modifiers=base['modifiers'] | used_modifiers(None, mod),
                scripted={kind: base['scripted'][kind] | scripted[kind] for kind in ('effect', 'trigger')})


def used_modifiers(game, mod=None):
    """Modifier names the game's own files use (valid by definition), plus <ideology>_drift / _acceptance for the
    ideologies of the game and the Mod."""
    names = set()
    def keys(block):
        return {child.key for child in block.children if child.key and child.value is not None}
    if game:
        for folder in ('ideas', 'country_leader', 'dynamic_modifiers', 'static_modifiers', 'technologies'):
            for path in (Path(game) / 'common' / folder).glob('*.txt'):
                try:
                    pending = core.parse_script(path.read_text(encoding='utf-8-sig', errors='replace'))
                except (OSError, ValueError):
                    continue
                while pending:
                    node = pending.pop()
                    if node.value is not None:
                        continue
                    if node.key == 'modifier' or folder in ('dynamic_modifiers', 'static_modifiers'):
                        names |= keys(node)
                    pending.extend(node.children)
    for root in [r for r in (game, mod) if r]:
        for path in (Path(root) / 'common' / 'ideologies').glob('*.txt'):
            try:
                tops = core.parse_script(path.read_text(encoding='utf-8-sig', errors='replace'))
            except (OSError, ValueError):
                continue
            for ideology in (n for top in tops if top.key == 'ideologies' and top.value is None for n in top.children if n.value is None):
                names |= {f'{ideology.key}_drift', f'{ideology.key}_acceptance'}
                for sub in (n for n in ideology.children if n.key == 'types' and n.value is None):
                    names |= {f'{t.key}_drift' for t in sub.children if t.key}
    return names


class Tester:
    def __init__(self, mod, game, cancel=None, progress=None, extra_roots=(), project=False):
        self.mod, self.game, self.cancel, self.progress = Path(mod), game, cancel, progress
        self.extra_roots, self.project = [Path(r) for r in extra_roots], project
        self.rows = []
        self._indexes = {}  # file lists of the Mod folders, read once per test
        self.vocab = vocabulary(game, mod) if game else dict(ready=False)

    def add(self, level, category, message, path='', line=0):
        self.rows.append((level, category, message, path, line))

    def rel(self, path):
        return Path(path).relative_to(self.mod).as_posix()

    def stop_if_cancelled(self):
        if self.cancel is not None and self.cancel.is_set():
            raise InterruptedError

    def exists(self, relative):
        """A file of the Mod, the game or its DLC (case-insensitive like the game)."""
        relative = re.sub(r'/+', '/', relative.replace('\\', '/')).lstrip('/').casefold()
        for root in (self.mod, *self.extra_roots):
            if root not in self._indexes:
                self._indexes[root] = file_index(root)
            if relative in self._indexes[root]:
                return True
        return bool(self.game) and relative in file_index(self.game, game=True)

    # --- descriptor ------------------------------------------------------------------------------

    def descriptor(self):
        path = self.mod / 'descriptor.mod'
        if not path.is_file():
            self.add('エラー', 'Modの登録', 'descriptor.mod がありません。ランチャーにModが表示されません。')
            return
        text = path.read_text(encoding='utf-8-sig', errors='replace')
        values = dict(re.findall(r'^\s*([a-z_]+)\s*=\s*"([^"]*)"', text, re.M))
        if not values.get('name'):
            self.add('エラー', 'Modの登録', 'descriptor.mod に name（Modの名前）がありません。', 'descriptor.mod', 1)
        supported = values.get('supported_version', '')
        version = game_version(self.game) if self.game else ''
        line = next((i for i, l in enumerate(text.splitlines(), 1) if 'supported_version' in l), 1)
        if not supported:
            self.add('警告', 'Modの登録', 'supported_version（対応するゲームのバージョン）がありません。ランチャーで警告が出ます。', 'descriptor.mod', 1)
        elif not re.fullmatch(r'v?\d+(\.(\d+|\*))*', supported):
            self.add('エラー', 'Modの登録', f'supported_version「{supported}」の書き方が正しくありません（例: 1.16.*）。ゲームのerror.logに Invalid supported_version と出ます。', 'descriptor.mod', line)
        elif version:
            wanted = supported.lstrip('v').split('.')
            have = version.split('.')
            if any(w != '*' and (i >= len(have) or w != have[i]) for i, w in enumerate(wanted)):
                self.add('警告', 'Modの登録', f'supported_version「{supported}」がゲームのバージョン {version} と合っていません。ランチャーで「互換性がない」と表示されます。', 'descriptor.mod', line)
        registered = False
        for folder in documents_mod_folders():
            for entry in folder.glob('*.mod'):
                try:
                    found = re.search(r'^\s*path\s*=\s*"([^"]+)"', entry.read_text(encoding='utf-8-sig', errors='replace'), re.M)
                    if found and Path(found[1]).resolve() == self.mod.resolve():
                        registered = True
                except (OSError, ValueError):
                    continue
        if documents_mod_folders() and not registered and 'workshop' not in str(self.mod).lower():
            self.add('情報', 'Modの登録', 'ドキュメントの Paradox Interactive/Hearts of Iron IV/mod に、このModを指す .mod ファイルがありません（ランチャーで有効にできない場合があります）。')

    # --- files -----------------------------------------------------------------------------------

    def script_files(self):
        for folder in ('common', 'events', 'history', 'interface'):
            base = self.mod / folder
            if base.is_dir():
                yield from sorted(p for p in base.rglob('*') if p.suffix.lower() in ('.txt', '.gfx', '.gui') and p.is_file())

    def read(self, path):
        raw = path.read_bytes()
        try:
            return raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            self.add('エラー', '文字コード', 'UTF-8 で保存されていません。日本語などの文字が化けたり、読み込まれなかったりします。', self.rel(path), 1)
            return raw.decode('cp1252', errors='replace')

    def scripts(self):
        namespaces, events = set(), []
        for path in self.script_files():
            self.stop_if_cancelled()
            relative = self.rel(path)
            text = self.read(path)
            try:
                nodes = core.parse_script(text)
            except ValueError:
                continue  # reported as a syntax error by the whole-Mod check
            line = lambda node: text.count('\n', 0, node.start) + 1
            top = relative.split('/')[:2]
            if relative.startswith('events/'):
                for node in nodes:
                    if node.key == 'add_namespace' and node.value is not None:
                        namespaces.add(core.node_value(node).casefold())
                    elif node.key in EVENT_TYPES and node.value is None:
                        event_id = core.node_value(core.find_node(node.children, 'id'))
                        if event_id:
                            events.append((event_id, relative, line(node)))
                        self.event_blocks(node, relative, line)
            elif top == ['common', 'national_focus']:
                for tree in nodes:
                    if tree.key in ('shared_focus', 'joint_focus') and tree.value is None:  # shared branch files
                        self.context_blocks(tree, FOCUS_BLOCKS, relative, line)
                        continue
                    for focus in tree.children if tree.value is None else []:
                        if focus.key in ('focus', 'shared_focus', 'joint_focus') and focus.value is None:
                            self.context_blocks(focus, FOCUS_BLOCKS, relative, line)
            elif top == ['common', 'decisions'] and '/categories' not in relative:
                for category in nodes:
                    for decision in category.children if category.value is None else []:
                        if decision.value is None:
                            self.context_blocks(decision, DECISION_BLOCKS, relative, line)
            elif top == ['common', 'ideas']:
                for group in (n for root in nodes if root.key == 'ideas' and root.value is None for n in root.children if n.value is None):
                    for idea in group.children if group.value is None else []:
                        if idea.value is None:
                            for block in idea.children:
                                if block.key == 'modifier' and block.value is None:
                                    self.modifiers(block, relative, line)
                                elif block.key in ('allowed', 'available', 'visible', 'allowed_to_remove', 'cancel') and block.value is None:
                                    self.check_block(block, 'trigger', relative, line)
                                elif block.key == 'on_add' and block.value is None:
                                    self.check_block(block, 'effect', relative, line)
            elif top == ['common', 'on_actions']:
                for action in (n for root in nodes if root.key == 'on_actions' and root.value is None for n in root.children if n.value is None):
                    self.context_blocks(action, {'effect': 'effect'}, relative, line)
            elif top == ['common', 'scripted_effects']:
                for node in nodes:
                    if node.value is None:
                        self.check_block(node, 'effect', relative, line)
            elif top == ['common', 'scripted_triggers']:
                for node in nodes:
                    if node.value is None:
                        self.check_block(node, 'trigger', relative, line)
            elif top == ['common', 'country_tags']:
                for node in nodes:
                    if node.value is not None and TAG.fullmatch(node.key or ''):
                        target = 'common/' + core.node_value(node).strip('"')
                        if not self.exists(target):
                            self.add('エラー', '国家タグ', f'国家タグ {node.key} の国家定義ファイル {target} がありません（ゲームが起動時に止まることがあります）。', relative, line(node))
            elif relative.startswith('interface/') and path.suffix.lower() == '.gfx':
                for match in re.finditer(r'texturefile\s*=\s*"([^"]+)"', text, re.I):
                    if not self.exists(match[1]):
                        self.add('エラー', '画像ファイル', f'画像ファイル {match[1]} がありません（ゲームでは画像が表示されません）。', relative, text.count('\n', 0, match.start()) + 1)
        for event_id, relative, number in events:
            space = event_id.split('.', 1)[0]
            if '.' in event_id and space.casefold() not in namespaces:
                self.add('エラー', 'イベント', f'イベント {event_id} の名前空間 {space} が add_namespace で宣言されていません（イベントが読み込まれません）。', relative, number)

    def event_blocks(self, event, relative, line):
        for block in event.children:
            if block.value is not None:
                continue
            if block.key == 'immediate':
                self.check_block(block, 'effect', relative, line)
            elif block.key == 'trigger':
                self.check_block(block, 'trigger', relative, line)
            elif block.key == 'option':
                for child in block.children:
                    if child.key == 'trigger' and child.value is None:
                        self.check_block(child, 'trigger', relative, line)
                    elif child.key not in OPTION_META:
                        self.check_node(child, 'effect', relative, line)

    def context_blocks(self, owner, blocks, relative, line):
        for block in owner.children:
            if block.value is None and block.key in blocks:
                self.check_block(block, blocks[block.key], relative, line)

    # --- effects / triggers / modifiers -------------------------------------------------------------

    def known(self, key, kind):
        # the game reads script keys without regard to case (IF, has_DLC, OVERLORD)
        names = self.vocab.setdefault('casefolded', {
            name.casefold() for name in (*self.vocab['effects'], *self.vocab['triggers'], *self.vocab['scripted']['effect'],
                                         *self.vocab['scripted']['trigger'], *EXTRA_KEYS, *SCOPE_WORDS, *SCOPE_PARAMETERS)})
        folded = key.casefold()
        if folded in names:
            return True
        return bool(TAG.fullmatch(key) or CHARACTER_SCOPE.fullmatch(key) or key.isdigit() or any(c in key for c in ':@$.[')
                    or folded.startswith(('var', 'event_target', 'every_', 'random_', 'any_', 'all_', 'for_each')))

    def check_block(self, block, kind, relative, line):
        for child in block.children:
            self.check_node(child, kind, relative, line)

    def check_node(self, node, kind, relative, line):
        if not self.vocab.get('ready') or not node.key:
            return
        key = node.key
        if not self.known(key, kind):
            what = '効果' if kind == 'effect' else '条件'
            self.add('警告', f'未知の{what}', f'「{key}」はゲームの{what}一覧にありません（綴りの誤りの可能性。ゲームでは Unknown {"effect" if kind == "effect" else "trigger"} のエラーになります）。', relative, line(node))
            return
        if node.value is not None:
            return
        folded = key.casefold()
        if folded in ('limit', 'and', 'or', 'not', 'count_triggers', 'custom_trigger_tooltip', 'hidden_trigger') or folded.startswith(('any_', 'all_')):
            self.check_block(node, 'trigger', relative, line)
        elif (folded in {k.casefold() for k in EFFECT_FLOW | TRIGGER_FLOW | SCOPE_WORDS} or TAG.fullmatch(key) or key.isdigit()
              or folded.startswith(('every_', 'random_', 'var:', 'event_target:'))) and folded not in ('random_select', 'modifier'):
            if folded == 'random_list':
                for weight in node.children:
                    if weight.value is None:
                        self.check_block(weight, kind, relative, line)
            else:
                self.check_block(node, kind, relative, line)

    def modifiers(self, block, relative, line):
        vocab = self.vocab
        if not vocab.get('ready') or not vocab['modifiers']:
            return
        for child in block.children:
            key = child.key
            if not key or key in ('custom_modifier_tooltip', 'hidden_modifier') or child.value is None:
                continue
            folded = vocab.setdefault('modifiers_folded', {m.casefold() for m in vocab['modifiers']})
            if key.casefold() in folded or any(p.match(key.casefold()) for p in vocab['patterns']) or any(c in key for c in '$@['):
                continue
            self.add('警告', '未知の補正', f'補正「{key}」はゲームの補正一覧にありません（綴りの誤りの可能性。ゲームでは効果がありません）。', relative, line(child))

    # --- localisation line format ----------------------------------------------------------------

    def localisation(self):
        base = self.mod / 'localisation'
        for path in sorted(base.rglob('*.yml')) if base.is_dir() else []:
            self.stop_if_cancelled()
            try:
                lines = path.read_bytes().decode('utf-8-sig').splitlines()
            except (OSError, UnicodeDecodeError):
                self.add('エラー', '翻訳ファイル', 'UTF-8 で保存されていません。', self.rel(path), 1)
                continue
            header = False
            for number, text in enumerate(lines, 1):
                stripped = text.strip()
                if not stripped or stripped.startswith('#'):
                    continue
                if not header:
                    header = True
                    continue
                if '\t' in text.split('"', 1)[0]:
                    self.add('警告', '翻訳ファイル', 'キーの前にタブ文字があります。半角スペースにしてください（読み込まれないことがあります）。', self.rel(path), number)
                elif not LOC_KEY_LINE.match(text):
                    self.add('警告', '翻訳ファイル', f'翻訳の行の書き方が正しくありません（例: ␣KEY:0 "テキスト"）: {stripped[:50]}', self.rel(path), number)

    # --- DDS images ------------------------------------------------------------------------------

    def images(self):
        base = self.mod / 'gfx'
        for path in sorted(base.rglob('*.dds')) if base.is_dir() else []:
            self.stop_if_cancelled()
            try:
                with open(path, 'rb') as stream:
                    head = stream.read(4)
            except OSError:
                continue
            if head != b'DDS ':
                kind = ('PNG' if head.startswith(b'\x89PNG') else 'JPEG' if head.startswith(b'\xff\xd8') else
                        'Paint.NET の保存形式（.pdn）' if head.startswith(b'PDN') else 'TGA などの別の形式')
                self.add('エラー', '画像ファイル', f'拡張子は .dds ですが中身は{kind}です。ゲームでは表示されません（DDSに変換してください）。', self.rel(path), 0)

    def run(self, deep=True):
        say = self.progress or (lambda _text: None)
        if not self.project:  # a project has no descriptor.mod of its own
            say('descriptor.mod を確認中…'); self.descriptor()
        say('スクリプトを確認中（効果・条件・補正・名前空間・国家タグ・画像）…'); self.scripts()
        say('翻訳ファイルを確認中…'); self.localisation()
        say('画像ファイルを確認中…'); self.images()
        if not self.vocab.get('ready'):
            self.add('情報', '概要', 'HOI4本体の documentation フォルダーが見つからないため、未知の効果・条件・補正の確認は省略しました。')
        if deep:
            self.rows.extend(check_mod(self.mod, self.game, self.progress, self.cancel))
        seen, rows = set(), []
        for row in self.rows:
            if row[:4] not in seen:
                seen.add(row[:4])
                rows.append(row)
        order = {level: i for i, level in enumerate(LEVELS)}
        rows.sort(key=lambda r: (order.get(r[0], 9), r[1], r[3], r[4] or 0))
        return rows


def run_mod_test(mod, game=None, progress=None, cancel=None, deep=True, extra_roots=(), project=False):
    """[(level, category, message, relative path, line)] of what would go wrong when the game loads the Mod.
    `extra_roots` are other folders the Mod relies on (images are looked up there too); `project` skips the
    descriptor checks for a project written to a temporary folder."""
    mod = Path(mod)
    if not mod.is_dir():
        raise ValueError('Modフォルダーが見つかりません。')
    return Tester(mod, game, cancel, progress, extra_roots, project).run(deep)


# --- error.log ---------------------------------------------------------------------------------------

LOG_LINE = re.compile(r'^\[[^\]]*\]\[[^\]]*\]:\s?(.*)$')
LOG_PLACES = (re.compile(r'file:\s*"?([^"]+?\.(?:txt|yml|gfx|gui|mod))"?\s*(?:near\s+)?line:\s*(\d+)', re.I),
              re.compile(r'(?:^|\s)((?:common|events|history|interface|localisation|gfx|map)/[^\s:\'"]+?\.(?:txt|yml|gfx|gui)):(\d+)', re.I),
              re.compile(r'in\s+((?:common|events|history|interface|localisation|gfx|map)/\S+?\.(?:txt|yml|gfx|gui))\s+line\s*:\s*(\d+)', re.I),
              re.compile(r'[\'"]((?:common|events|history|interface|localisation|gfx|map)/[^\'"]+?\.(?:txt|yml|gfx|gui|dds|tga))[\'"]', re.I),
              re.compile(r'(?:^|\s)((?:common|events|history|interface|localisation|gfx|map)/\S+?\.(?:txt|yml|gfx|gui|dds|tga))', re.I))
LOG_CATEGORIES = (('Unexpected token|Unknown .*type|Unexpected|Missing.*bracket|syntax', '構文'), ('BOM|encoding|Localization|localisation', '翻訳'),
                  ('Invalid Scope|scope', 'スコープ'), ('texture|sprite|Texture|gfx|entity|Entity', '画像'),
                  ('not A valid|not a valid|does not exist|Invalid|Unknown|Failed to find', '参照'))


def read_error_log(path, mod=None, only_mod=True):
    """[(level, category, message, relative path, line)] from a game error.log; with `mod`, lines are kept when they
    name a file that exists in that Mod (or its descriptor)."""
    rows = []
    mod = Path(mod) if mod else None
    name = mod.name.casefold() if mod else ''
    for raw in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        match = LOG_LINE.match(raw)
        message = (match[1] if match else raw).strip()
        if not message:
            continue
        place, number = '', 0
        for pattern in LOG_PLACES:
            found = pattern.search(message)
            if found:
                place = found[1].replace('\\', '/').lstrip('/')
                number = int(found[2]) if found.lastindex and found.lastindex >= 2 else 0
                break
        mine = bool(mod and place and (mod / place).is_file()) or bool(name and f'mod/{name}' in message.casefold())
        if only_mod and mod and not mine:
            continue
        category = next((label for words, label in LOG_CATEGORIES if re.search(words, message)), 'その他')
        rows.append(('エラー' if mine or not mod else '情報', f'ゲーム: {category}', message, place if mine else '', number if mine else 0))
    counted = {}
    for row in rows:
        counted.setdefault(row, 0); counted[row] += 1
    return [(level, category, message + (f'（{n}回）' if n > 1 else ''), place, line) for (level, category, message, place, line), n in counted.items()]


class ModTestPage(ModCheckPage):
    def __init__(self, parent, studio):
        super().__init__(parent, studio)
        self.run_button.configure(text='テスト開始')
        self.status.set('「テスト開始」で、現在のプロジェクトをModに出力したものとして、ゲームを起動せずに'
                        'ゲームが読み込むときに出るエラー（構文・文字コード・翻訳・未知の効果や補正・画像・名前空間など）を調べます。'
                        + ('' if self.game else '\nHOI4本体が見つからないため、ゲーム側の定義なしで確認します。'))
        extra = ttk.Frame(self)
        extra.pack(fill=tk.X, pady=(0, 6), before=self.table.master)
        self.deep = tk.BooleanVar(value=True)
        ttk.Checkbutton(extra, text='参照切れ・ID重複・翻訳抜けも調べる（ゲームの定義を読み込むため少し時間がかかります）', variable=self.deep).pack(side=tk.LEFT)
        ttk.Button(extra, text='ゲームの error.log を読む…', command=self.load_error_log).pack(side=tk.RIGHT)
        self.only_mod = tk.BooleanVar(value=True)
        ttk.Checkbutton(extra, text='このModに関係する行だけ', variable=self.only_mod).pack(side=tk.RIGHT, padx=8)
        for child in self.winfo_children():
            for button in child.winfo_children():
                if isinstance(button, ttk.Button) and str(button.cget('text')).startswith('結果を保存'):
                    button.configure(text='結果を保存（CSV・テキスト）…')

    TITLE = TITLE

    def start(self):
        self._deep = self.deep.get()  # Tk variables are read here, not in the worker thread
        return super().start()

    def run_check(self, mod, extra, progress, cancel):
        return run_mod_test(mod, self.game, progress, cancel, self._deep, extra, self.checked_project)

    def load_error_log(self, path=None):
        mod = Path(self.folder.get().strip()) if self.folder.get().strip() else None
        if path is None:
            candidates = error_log_candidates()
            path = filedialog.askopenfilename(title='ゲームの error.log を選択', parent=self,
                                              initialdir=str(candidates[0].parent) if candidates else None,
                                              initialfile='error.log', filetypes=[('ログ', '*.log'), ('すべて', '*.*')])
            if not path:
                return False
        if self.only_mod.get() and not (mod and mod.is_dir()):
            messagebox.showinfo(TITLE, '「このModに関係する行だけ」を使うには、先にModフォルダーを選んでください。', parent=self)
            return False
        try:
            rows = read_error_log(path, mod if mod and mod.is_dir() else None, self.only_mod.get())
        except OSError as exc:
            messagebox.showerror(TITLE, str(exc), parent=self)
            return False
        self.checked_project = False
        self.show_results(mod or Path('.'), rows)
        self.status.set(f'error.log を読み込みました（{len(rows)}件）: {path}' + ('。このModのファイルに関係する行だけを表示しています。' if self.only_mod.get() else ''))
        return True

    def open_selected(self, _event=None):
        selected = self.table.selection()
        if not selected:
            return
        relpath = self.rows[int(selected[0])][3]
        if relpath and not (self.mod / relpath).is_file():
            self.status.set(f'{relpath} はこのModにないファイルです（ゲーム本体のファイルなどは開けません）。')
            return
        super().open_selected()

    def save_csv(self):
        if not self.rows:
            messagebox.showinfo('結果を保存', '先にテストを実行してください。', parent=self)
            return False
        target = filedialog.asksaveasfilename(title='テスト結果を保存', defaultextension='.csv', initialfile='mod_test.csv',
                                              filetypes=[('CSV', '*.csv'), ('テキスト', '*.txt')], parent=self)
        if not target:
            return False
        return self.write_results(target)

    def write_results(self, target):
        try:
            if str(target).lower().endswith('.txt'):
                lines = [f'Modテストの結果: {getattr(self, "mod", "")}', '']
                lines += [f'[{level}] {category}  {path}{f":{line}" if line else ""}\n    {message}' for level, category, message, path, line in self.rows]
                Path(target).write_text('\n'.join(lines) + '\n', encoding='utf-8-sig')
            else:
                with open(target, 'w', encoding='utf-8-sig', newline='') as stream:
                    writer = csv.writer(stream)
                    writer.writerow(('種類', '分類', '内容', 'ファイル', '行'))
                    writer.writerows(self.rows)
        except OSError as exc:
            messagebox.showerror('結果を保存', str(exc), parent=self)
            return False
        self.status.set(f'結果を保存しました: {target}')
        return True
