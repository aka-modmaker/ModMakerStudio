"""Pro: local bridge between the running app and Claude (through the MCP server in mcp_server.py).

The app listens on 127.0.0.1 only, with a random token stored in the per-user data folder.
Requests are queued and executed on the Tk thread, so tools can use the editors safely."""
from __future__ import annotations

import copy
import hmac
import json
import os
import queue
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import hoi4modstudio as core
import event_model as model
import remake_support as support

BRIDGE_FILE = 'bridge.json'
ID_RE = re.compile(r'[A-Za-z0-9_.\-]+')
ROLE_ALIASES = {'country_leader': '国家指導者', 'leader': '国家指導者', 'general': '将軍', 'corps_commander': '将軍',
                'field_marshal': '元帥', 'admiral': '提督', 'navy_leader': '提督', 'advisor': '顧問'}


class ToolError(ValueError):
    """Reported to Claude as a readable error message."""


def bridge_path():
    return support.data_dir() / BRIDGE_FILE


# --- Tools (run on the Tk thread) -----------------------------------------------------------------

def _focus(app, focus_id):
    return next((row for row in app.focuses if row.get('id') == focus_id), None)


def _focus_summary(row):
    custom = [r.get('custom', '') for r in row.get('rewards', []) if r.get('type') == 'custom']
    return dict(id=row['id'], name=row.get('name', ''), desc=row.get('desc', ''), x=row.get('x', '0'), y=row.get('y', '0'),
                relative_to=row.get('relativeId', ''), prerequisites=row.get('prereqs', []), mutually_exclusive=row.get('mutualExclusives', []),
                cost=row.get('cost', ''), icon=row.get('icon', ''), available=row.get('available', ''), ai_never=bool(row.get('ai_never', False)),
                ai_factor=row.get('ai_factor', ''), ai_modifiers=row.get('ai_modifiers', ''),
                reward_types=[r.get('type') for r in row.get('rewards', [])], reward_script='\n'.join(custom))


def tool_status(app):
    events = getattr(app, 'event_editor', None)
    slots = getattr(app, 'country_slot_panel', None)
    return dict(app='Mod Maker Studio', project=app.project_path or '（未保存）',
                unsaved_changes=app.project_dirty_var.get() != '保存済み', page=app.feature_for_tab(),
                tag=app.ent_tag.get(), focus_tree_id=app.ent_tree_id.get(), focuses=len(app.focuses),
                events=len(events.events) if events else 0,
                ideas=sum(1 for slot in app.idea_slots_data if slot.get('id', '').strip()),
                characters=len(app.character_builder.items), countries=len(slots.slots) if slots else 1,
                decisions=len(app.decision_builder.items),
                division_templates=len(app.division_builder.state.get('templates', [])) if hasattr(app, 'division_builder') else 0,
                manual_focus_code=app.is_code_edited)


def tool_list_focuses(app):
    return [dict(id=r['id'], name=r.get('name', ''), x=r.get('x'), y=r.get('y'), relative_to=r.get('relativeId', ''),
                 prerequisites=r.get('prereqs', []), cost=r.get('cost', '')) for r in app.focuses]


def tool_get_focus(app, id):
    row = _focus(app, id)
    if row is None:
        raise ToolError(f'国家方針 {id} はありません。')
    return _focus_summary(row)


def tool_upsert_focus(app, id, name=None, desc=None, x=None, y=None, relative_to=None, prerequisites=None,
                      mutually_exclusive=None, cost=None, icon=None, available=None, reward_script=None, ai_never=None, ai_factor=None, ai_modifiers=None):
    if app.is_code_edited:
        raise ToolError('国家方針の生成コードが手動編集されています。アプリで保存・再読込してからやり直してください。')
    if not ID_RE.fullmatch(id or ''):
        raise ToolError('IDは英数字・_・.・- で指定してください。')
    known = {r['id'] for r in app.focuses}
    for value in (prerequisites or []) + (mutually_exclusive or []) + ([relative_to] if relative_to else []):
        if value not in known or value == id:
            raise ToolError(f'国家方針 {value} がありません（先に追加してください）。')
    if relative_to and _focus(app, id) is not None and app.creates_relative_cycle(id, relative_to):
        raise ToolError('配置基準が循環します。別の国家方針を指定してください。')
    for label, value in (('x', x), ('y', y)):
        if value is not None and not re.fullmatch(r'-?\d+(\.\d+)?', str(value)):
            raise ToolError(f'{label} は数値で指定してください。')
    if cost is not None and not re.fullmatch(r'\d+(\.\d+)?', str(cost)):
        raise ToolError('cost は0以上の数値で指定してください（日数は cost×7）。')
    for script, label in ((reward_script, '報酬'), (available, '実行条件')):
        if script:
            try:
                core.parse_script(script)
            except ValueError as exc:
                raise ToolError(f'{label}のスクリプトを解析できません: {exc}') from None
    row = _focus(app, id)
    created = row is None
    if created:
        row = dict(id=id, name=id, desc='', icon='GFX_goal_unknown', x='0', y='0', relativeId='', cost='5', prereqs=[],
                   mutualExclusives=[], rewards=[], independent_only=False, available='')
        app.focuses.append(row)
    for key, value in (('name', name), ('desc', desc), ('icon', icon), ('available', available)):
        if value is not None:
            row[key] = value
    for key, value in (('x', x), ('y', y), ('cost', cost)):
        if value is not None:
            row[key] = str(value)
    if ai_never is not None:
        row['ai_never'] = bool(ai_never)
    if ai_factor is not None or ai_modifiers is not None:
        from ai_editor import focus_ai, fmt, number
        never, factor, modifiers = focus_ai(app, row)
        if ai_modifiers is not None:
            try:
                core.parse_script(ai_modifiers)
            except ValueError as exc:
                raise ToolError(f'ai_modifiers のスクリプトを解析できません: {exc}') from None
            modifiers = ai_modifiers.strip()
        value = number(ai_factor, -1) if ai_factor is not None else (0.0 if never else number(factor))
        if value < 0:
            raise ToolError('ai_factor は0以上の数値で指定してください（0＝選ばない、1＝標準）。')
        never = value == 0 and not modifiers
        row.update(ai_never=never, ai_factor='' if never or value == 1 else fmt(value), ai_modifiers=modifiers)
    if relative_to is not None:
        row['relativeId'] = relative_to
    if prerequisites is not None:
        row['prereqs'] = list(dict.fromkeys(prerequisites))
    if mutually_exclusive is not None:
        old = set(row.get('mutualExclusives', []))
        row['mutualExclusives'] = list(dict.fromkeys(mutually_exclusive))
        for other in app.focuses:
            if other is row:
                continue
            if other['id'] in row['mutualExclusives'] and id not in other.setdefault('mutualExclusives', []):
                other['mutualExclusives'].append(id)
            elif other['id'] in old - set(row['mutualExclusives']):
                other['mutualExclusives'] = [v for v in other.get('mutualExclusives', []) if v != id]
    if reward_script is not None:
        row['rewards'] = [dict(type='custom', params={}, custom=reward_script, label_jp='カスタム (手動記述)')] if reward_script.strip() else []
    app.update_outputs()
    return dict(created=created, focus=_focus_summary(row))


def tool_delete_focus(app, id):
    row = _focus(app, id)
    if row is None:
        raise ToolError(f'国家方針 {id} はありません。')
    app.focuses.remove(row)
    for other in app.focuses:
        other['prereqs'] = [v for v in other.get('prereqs', []) if v != id]
        other['mutualExclusives'] = [v for v in other.get('mutualExclusives', []) if v != id]
        if other.get('relativeId') == id:
            # Keep the child where it was: its position becomes relative to the deleted focus's parent.
            other['relativeId'] = row.get('relativeId', '')
            for axis in ('x', 'y'):
                try:
                    other[axis] = str(float(other.get(axis, 0)) + float(row.get(axis, 0))).removesuffix('.0')
                except ValueError:
                    pass
    if app.editing_nf_id == id:
        app.clear_nf_form(confirm=False)
    app.update_outputs()
    return dict(deleted=id, remaining=len(app.focuses))


def _events(app):
    editor = getattr(app, 'event_editor', None)
    if editor is None:
        raise ToolError('イベント画面がありません。')
    editor.commit()
    return editor


def _event_summary(event):
    return dict(id=event['id'], type=event.get('type', 'country_event'), title=event.get('title', ''), desc=event.get('desc', ''),
                picture=event.get('picture', ''), is_triggered_only=event.get('is_triggered_only', True),
                fire_only_once=event.get('fire_only_once', False), hidden=event.get('hidden', False),
                trigger=event.get('trigger', ''), mean_time_to_happen=event.get('mtth', ''), immediate=event.get('immediate', ''),
                options=[dict(name=o.get('name', ''), effects=o.get('effects', ''), trigger=o.get('trigger', ''), ai_chance=o.get('ai_chance', ''))
                         for o in event.get('options', [])])


def tool_list_events(app):
    return [dict(id=e['id'], type=e.get('type'), title=e.get('title', ''), options=len(e.get('options', []))) for e in _events(app).events]


def tool_get_event(app, id):
    event = next((e for e in _events(app).events if e['id'] == id), None)
    if event is None:
        raise ToolError(f'イベント {id} はありません。')
    return _event_summary(event)


def tool_upsert_event(app, id=None, title=None, desc=None, picture=None, type=None, is_triggered_only=None, fire_only_once=None,
                      hidden=None, trigger=None, mean_time_to_happen=None, immediate=None, options=None, namespace=None):
    editor = _events(app)
    if type is not None and type not in model.EVENT_TYPES:
        raise ToolError('type は country_event か news_event です。')
    event = next((e for e in editor.events if e['id'] == id), None) if id else None
    created = event is None
    if created:
        if id and not model.EVENT_ID_RE.fullmatch(id):
            raise ToolError('イベントIDは 名前空間.番号（例 MY_events.1）で指定してください。')
        event = model.new_event(editor.events, namespace=(id.rsplit('.', 1)[0] if id else namespace or 'MY_events'))
        if id:
            event.update(id=id, title_key=f'{id}.t', desc_key=f'{id}.d')
            event['options'] = [model.new_option(id)]
    candidate = copy.deepcopy(event)
    for key, value in (('title', title), ('desc', desc), ('picture', picture), ('type', type), ('trigger', trigger),
                       ('mtth', mean_time_to_happen), ('immediate', immediate)):
        if value is not None:
            candidate[key] = value
    for key, value in (('is_triggered_only', is_triggered_only), ('fire_only_once', fire_only_once), ('hidden', hidden)):
        if value is not None:
            candidate[key] = bool(value)
    if options is not None:
        rows = []
        for index, item in enumerate(options):
            base = candidate['options'][index] if index < len(candidate['options']) else model.new_option(candidate['id'], index)
            base = copy.deepcopy(base)
            for key in ('name', 'effects', 'trigger', 'ai_chance'):
                if key in item and item[key] is not None:
                    base[key] = str(item[key])
            rows.append(base)
        candidate['options'] = rows
    errors = [i['message'] for i in model.validate_events([candidate]) if i['severity'] in ('error', 'エラー')]
    if errors:
        raise ToolError('イベントを確認してください: ' + ' / '.join(errors[:5]))
    if created:
        editor.events.append(candidate)
        index = len(editor.events) - 1
    else:
        index = editor.events.index(event)
        editor.events[index] = candidate
    editor.selected, editor.selected_option = index, 0
    editor.search.set('')
    editor.load_current()
    warnings = [i['message'] for i in model.validate_events([candidate]) if i['severity'] not in ('error', 'エラー')]
    return dict(created=created, event=_event_summary(candidate), warnings=warnings)


def tool_delete_event(app, id):
    editor = _events(app)
    index = next((i for i, e in enumerate(editor.events) if e['id'] == id), None)
    if index is None:
        raise ToolError(f'イベント {id} はありません。')
    editor.events.pop(index)
    editor.selected = min(editor.selected, len(editor.events) - 1)
    editor.selected_option = 0
    editor.load_current()
    return dict(deleted=id, remaining=len(editor.events))


def tool_list_ideas(app):
    app.save_current_idea_slot()
    return [dict(id=s.get('id', ''), name=s.get('name', ''), picture=s.get('picture', ''),
                 modifiers={k: v for k, v in {**s.get('modifiers', {}), **s.get('import_modifier_extra', {})}.items() if v})
            for s in app.idea_slots_data if s.get('id', '').strip()]


def tool_upsert_idea(app, id, name=None, desc=None, picture=None, modifiers=None, unavailable_if_puppet=None):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', id or ''):
        raise ToolError('国民精神のIDは英数字と _ で指定してください。')
    app.save_current_idea_slot()
    slots = app.idea_slots_data
    index = next((i for i, s in enumerate(slots) if s.get('id', '').strip() == id), None)
    created = index is None
    if created:
        index = next((i for i, s in enumerate(slots) if not s.get('id', '').strip() and not s.get('name', '').strip()), None)
        if index is None:
            if len(slots) >= 100:
                raise ToolError('国民精神は最大100件です。使わないものを削除してください。')
            slots.append(app._empty_idea_slot())
            index = len(slots) - 1
        slots[index] = dict(app._empty_idea_slot(), id=id, name=id, modifiers={k: '' for k in app.idea_mods}, equipment={k: '' for k in app.idea_eqs})
    slot = slots[index]
    for key, value in (('name', name), ('desc', desc), ('picture', picture)):
        if value is not None:
            slot[key] = value
    if unavailable_if_puppet is not None:
        slot['unavailable_if_puppet'] = bool(unavailable_if_puppet)
    if modifiers is not None:
        known = {k: '' for k in app.idea_mods}
        extra = {}
        for key, value in modifiers.items():
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key) or not re.fullmatch(r'-?\d+(\.\d+)?', str(value)):
                raise ToolError(f'補正 {key} = {value} が不正です（数値で指定してください）。')
            (known if key in known else extra)[key] = str(value)
        slot['modifiers'], slot['import_modifier_extra'] = known, extra
    app._refresh_idea_slot_controls()
    app.load_idea_slot(app.current_idea_slot)
    app.generate_idea_code()
    return dict(created=created, idea=dict(id=slot['id'], name=slot.get('name', ''), picture=slot.get('picture', '')))


def tool_list_characters(app):
    return [dict(id=r['id'], name=r.get('name', ''), tag=r.get('tag', ''), role=r.get('role', '')) for r in app.character_builder.items]


def tool_upsert_character(app, id, name=None, tag=None, role=None, **fields):
    builder = app.character_builder
    if not ID_RE.fullmatch(id or ''):
        raise ToolError('キャラクターIDは英数字・_ で指定してください。')
    unknown = set(fields) - set(core.CHARACTER_DEFAULTS)
    if unknown:
        raise ToolError('未対応の項目です: ' + ', '.join(sorted(unknown)) + '（使える項目: ' + ', '.join(sorted(core.CHARACTER_DEFAULTS)) + '）')
    existing = next((r for r in builder.items if r['id'] == id), None)
    row = dict(core.CHARACTER_DEFAULTS, **(existing or {}))
    row.update({k: str(v) for k, v in fields.items() if v is not None})
    row['id'] = id
    if name is not None:
        row['name'] = name
    if tag is not None:
        row['tag'] = tag.upper()
    if role is not None:
        row['role'] = ROLE_ALIASES.get(role, role)
    if row['role'] not in core.CHARACTER_ROLES:
        raise ToolError('role は 国家指導者・将軍・元帥・提督・顧問（または country_leader / general など）です。')
    row = core.normalise_character(row)
    trial = [r for r in builder.items if r['id'] != id] + [row]
    try:
        core.build_character_files(trial)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if existing:
        builder.items[builder.items.index(existing)] = row
    else:
        builder.items.append(row)
    builder.refresh()
    if hasattr(builder, 'reload_current'):
        builder.reload_current()
    return dict(created=existing is None, character=dict(id=row['id'], name=row['name'], tag=row['tag'], role=row['role']))


def tool_check_project(app):
    rows = core.project_problems(json.loads(app._project_snapshot()))
    return [dict(level=r[0], target=r[1], message=r[2]) for r in rows]


def tool_save_project(app, path=None):
    if path:
        if not str(path).lower().endswith('.json'):
            raise ToolError('プロジェクトのファイル名は .json で指定してください。')
        app.project_path = str(path)
    if not app.project_path:
        raise ToolError('まだ保存先がありません。path（.json の保存先）を指定してください。')
    if not app.save_project():
        raise ToolError('保存できませんでした。アプリの表示を確認してください。')
    return dict(saved=app.project_path)


def tool_open_page(app, page):
    keys = [row[0] for row in getattr(__import__('hoi4modstudio_remake'), 'FEATURES', [])]
    if page not in keys:
        raise ToolError('page は次のいずれかです: ' + ', '.join(keys))
    app.navigate(page)
    return dict(page=page)


LIVE_TOOLS = {
    'studio_status': tool_status, 'list_focuses': tool_list_focuses, 'get_focus': tool_get_focus,
    'upsert_focus': tool_upsert_focus, 'delete_focus': tool_delete_focus,
    'list_events': tool_list_events, 'get_event': tool_get_event, 'upsert_event': tool_upsert_event, 'delete_event': tool_delete_event,
    'list_ideas': tool_list_ideas, 'upsert_idea': tool_upsert_idea,
    'list_characters': tool_list_characters, 'upsert_character': tool_upsert_character,
    'check_project': tool_check_project, 'save_project': tool_save_project, 'open_page': tool_open_page,
}
from claude_bridge_more import MORE_TOOLS  # noqa: E402  (needs ToolError from this module)

_JSON_TYPES = {'string': (str,), 'number': (int, float), 'integer': (int,), 'boolean': (bool,), 'array': (list,), 'object': (dict,)}


def _matches(value, schema):
    kinds = schema.get('type')
    kinds = kinds if isinstance(kinds, list) else [kinds] if kinds else []
    if not kinds:
        return True
    for kind in kinds:
        if kind in ('number', 'integer') and isinstance(value, bool):
            continue
        if isinstance(value, _JSON_TYPES.get(kind, (object,))):
            if kind == 'array' and isinstance(schema.get('items'), dict):
                return all(_matches(item, schema['items']) for item in value)
            return True
    return False


def checked_arguments(name, arguments):
    """Check the arguments against the tool's input schema before running it, so a wrong type is
    refused with a clear message instead of reaching (and corrupting) the project.
    A number given for a string is accepted as text (e.g. an event ID typed as 12)."""
    from mcp_server import TOOLS
    if not isinstance(arguments, dict):
        raise ToolError('引数はオブジェクト（名前つきの値）で指定してください。')
    schema = next((t['inputSchema'] for t in TOOLS if t['name'] == name), None)
    if schema is None:
        return arguments
    properties = schema.get('properties', {})
    result = {}
    for key, value in arguments.items():
        rule = properties.get(key)
        if rule is None:
            if schema.get('additionalProperties', True) is False:
                raise ToolError(f'{key} はこの操作では使えません（使える引数: {", ".join(properties) or "なし"}）。')
            result[key] = value
            continue
        if value is None:
            result[key] = value
            continue
        kinds = rule.get('type')
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if 'string' in kinds and not _matches(value, rule) and isinstance(value, (int, float)) and not isinstance(value, bool):
            value = str(value)
        if not _matches(value, rule):
            expected = '・'.join({'string': '文字列', 'number': '数値', 'integer': '整数', 'boolean': 'true/false', 'array': '配列', 'object': 'オブジェクト'}.get(k, k) for k in kinds)
            raise ToolError(f'{key} は{expected}で指定してください。')
        result[key] = value
    missing = [key for key in schema.get('required', []) if result.get(key) in (None, '')]
    if missing:
        raise ToolError(f'{"・".join(missing)} を指定してください。')
    return result
LIVE_TOOLS.update(MORE_TOOLS)
from claude_bridge_extra import EXTRA_TOOLS  # noqa: E402
LIVE_TOOLS.update(EXTRA_TOOLS)
# Tools that wait for the user to answer a question in the app, so they may take minutes.
ASKS_USER = {'export_mod'}
ASK_TIMEOUT = 600


# --- HTTP bridge ------------------------------------------------------------------------------

class Bridge:
    def __init__(self, app):
        self.app = app
        self.server = None
        self.thread = None
        self.token = None
        self.requests = queue.Queue()
        self._job = None
        self.calls = 0

    @property
    def running(self):
        return self.server is not None

    @property
    def port(self):
        return self.server.server_address[1] if self.server else None

    def start(self):
        if self.server:
            return True
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != '/call' or not hmac.compare_digest(self.headers.get('X-Studio-Token', ''), bridge.token or ''):
                    self.send_error(403)
                    return
                try:
                    length = min(int(self.headers.get('Content-Length', '0')), 5_000_000)
                    body = json.loads(self.rfile.read(length).decode('utf-8'))
                    reply = bridge.dispatch(body.get('tool', ''), body.get('arguments') or {})
                except (ValueError, json.JSONDecodeError) as exc:
                    reply = dict(ok=False, error=f'要求を読み取れません: {exc}')
                data = json.dumps(reply, ensure_ascii=False).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.token = secrets.token_urlsafe(32)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, name='claude-bridge', daemon=True)
        self.thread.start()
        info = dict(port=self.port, token=self.token, pid=os.getpid())
        path = bridge_path()
        path.write_text(json.dumps(info), encoding='utf-8')
        self._job = self.app.after(25, self._pump)
        return True

    def stop(self):
        if self._job:
            try:
                self.app.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        try:
            info = json.loads(bridge_path().read_text(encoding='utf-8'))
            if info.get('pid') == os.getpid():
                bridge_path().unlink()
        except (OSError, ValueError):
            pass

    def dispatch(self, name, arguments, timeout=60):
        """Called from the HTTP thread: run the tool on the Tk thread and wait for the answer."""
        if name not in LIVE_TOOLS:
            return dict(ok=False, error=f'未対応の操作です: {name}')
        done = threading.Event()
        box = {}
        self.requests.put((name, arguments, box, done))
        asks_user = name in ASKS_USER
        if not done.wait(ASK_TIMEOUT if asks_user else timeout):
            if asks_user:
                return dict(ok=False, error='アプリの確認画面に答えがありませんでした（あとで「はい」を押すと、その時点で出力されます）。')
            return dict(ok=False, error='アプリが応答しません（ダイアログが開いていないか確認してください）。')
        return box['reply']

    def _pump(self):
        try:
            while True:
                name, arguments, box, done = self.requests.get_nowait()
                try:
                    arguments = checked_arguments(name, arguments)
                    switch = getattr(self.app, 'main_focus_context', None)
                    if switch is not None and getattr(self.app, 'focus_context', None) is not None:
                        with switch():  # tools work on the project's own tree, not a shared branch on the NF screen
                            result = LIVE_TOOLS[name](self.app, **arguments)
                    else:
                        result = LIVE_TOOLS[name](self.app, **arguments)
                    box['reply'] = dict(ok=True, result=result)
                    self.calls += 1
                    self.app.set_status(f'Claude: {name} を実行しました')
                except ToolError as exc:
                    box['reply'] = dict(ok=False, error=str(exc))
                except TypeError as exc:
                    box['reply'] = dict(ok=False, error=f'引数を確認してください: {exc}')
                except Exception as exc:  # reported to Claude; the app keeps running
                    support.log_exception(type(exc), exc, exc.__traceback__, f'claude tool {name}')
                    box['reply'] = dict(ok=False, error=f'実行中にエラーが発生しました: {exc}')
                done.set()
        except queue.Empty:
            pass
        self._job = self.app.after(25, self._pump)
