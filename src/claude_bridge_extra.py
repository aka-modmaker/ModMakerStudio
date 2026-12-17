"""Claude / Codex tools for the screens the first tools did not reach: country setup, shared focuses,
advisor traits, standard states, the Mod folder's files, the localisation preview, and deleting
national spirits / characters.

Like the other tools, each one edits a copy, checks it with the screen's own rules and only then puts it
back, so a refused call leaves the project untouched."""
from __future__ import annotations

import re
from pathlib import Path

import hoi4modstudio as core
from claude_bridge import ToolError

ID_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
TAG_RE = re.compile(r'[A-Z][A-Z0-9]{2}')


def _text(value):
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, (list, tuple)):
        return ' '.join(str(item) for item in value)
    return str(value)


# --- National spirits: delete, equipment bonus ---------------------------------------------------------

def tool_delete_idea(app, id):
    app.save_current_idea_slot()
    slots = app.idea_slots_data
    index = next((i for i, s in enumerate(slots) if s.get('id', '').strip() == id), None)
    if index is None:
        raise ToolError(f'国民精神 {id} はありません。')
    slots[index] = app._empty_idea_slot()
    app.load_idea_slot(app.current_idea_slot)
    if hasattr(app, 'idea_list'):
        app.idea_list.refresh()
    app.generate_idea_code()
    return dict(deleted=id, remaining=sum(1 for s in slots if s.get('id', '').strip()))


def tool_set_idea_equipment(app, id, equipment_bonus):
    """equipment_bonus = {group: {stat: value}} replaces the spirit's whole equipment bonus."""
    if not isinstance(equipment_bonus, dict):
        raise ToolError('equipment_bonus は {"armor": {"soft_attack": 0.1}} のような形で指定してください。')
    app.save_current_idea_slot()
    slot = next((s for s in app.idea_slots_data if s.get('id', '').strip() == id), None)
    if slot is None:
        raise ToolError(f'国民精神 {id} はありません。先に upsert_idea で作ってください。')
    form = {key: '' for key in app.idea_eqs}
    extra = {}
    form_groups = {'armor': {'soft_attack', 'hard_attack', 'defense', 'maximum_speed', 'build_cost_ic'},
                   'air_equipment': {'ground_attack', 'air_attack', 'air_defence'}}
    for group, stats in equipment_bonus.items():
        if not ID_RE.fullmatch(str(group)) or not isinstance(stats, dict):
            raise ToolError(f'装備グループ {group} の指定が不正です（例 infantry_equipment・armor・air_equipment・capital_ship）。')
        for stat, value in stats.items():
            if not ID_RE.fullmatch(str(stat)) or not re.fullmatch(r'-?\d+(\.\d+)?', str(value)):
                raise ToolError(f'{group} の {stat} = {value} が不正です（数値で指定してください）。')
            if stat in form_groups.get(group, ()) and stat in form:
                form[stat] = str(value)
            else:
                extra.setdefault(str(group), {})[str(stat)] = str(value)
    slot['equipment'], slot['import_equipment_extra'] = form, extra
    app.load_idea_slot(app.current_idea_slot)
    app.generate_idea_code()
    return dict(id=id, equipment_bonus=equipment_bonus)


# --- Characters: delete -----------------------------------------------------------------------------------

def tool_delete_character(app, id):
    builder = app.character_builder
    row = next((r for r in builder.items if r['id'] == id), None)
    if row is None:
        raise ToolError(f'キャラクター {id} はありません。')
    if getattr(builder, 'editing_id', None) != id and hasattr(builder, 'commit'):
        builder.commit()
    builder.items.remove(row)
    if hasattr(builder, 'leader_installations'):
        builder.leader_installations = {tag: cid for tag, cid in builder.leader_installations.items() if cid != id}
    if getattr(builder, 'editing_id', None) == id:
        builder.editing_id = builder.items[0]['id'] if builder.items else None
        if hasattr(builder, 'load_draft'):
            builder.load_draft(builder.current() if builder.items else core.CHARACTER_DEFAULTS)
    builder.refresh()
    return dict(deleted=id, remaining=len(builder.items))


# --- Country setup ------------------------------------------------------------------------------------------

def tool_get_country(app):
    data = app.collect_country_data()
    return dict(country=data, fields=sorted(core.COUNTRY_DEFAULTS))


def tool_set_country(app, **fields):
    unknown = set(fields) - set(core.COUNTRY_DEFAULTS)
    if unknown:
        raise ToolError('未対応の項目です: ' + ', '.join(sorted(unknown)) + '（使える項目: ' + ', '.join(sorted(core.COUNTRY_DEFAULTS)) + '）')
    data = app.collect_country_data()
    data.update({key: _text(value) for key, value in fields.items() if value is not None})
    if 'tag' in fields and fields['tag'] is not None:
        data['tag'] = data['tag'].strip().upper()
    try:
        core.build_country_files(data)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    app.country_data = data
    app.load_country_form()
    try:
        app.generate_country_code(show_errors=False)
    except Exception:
        pass  # the preview is rebuilt when the country screen is shown
    return dict(country={key: data[key] for key in fields})


# --- Shared focus branches --------------------------------------------------------------------------------

def _shared(app):
    builder = getattr(app, 'shared_focus_builder', None)
    if builder is None:
        raise ToolError('共有NFの機能がありません。')
    return builder


def _branch(data, file):
    branch = next((b for b in data['branches'] if b['file'] == file), None)
    if branch is None:
        raise ToolError(f'共有ツリー {file} はありません（list_shared_focuses でファイル名を確認してください）。')
    return branch


def _put_shared(app, builder, data, before):
    import shared_focus as sf
    tree = [f['id'] for f in app.focuses]
    # A new branch is empty until its first focus is added; that is not a reason to refuse it.
    found = [message for message in sf.problems(data, tree) if message not in before and 'NFがありません' not in message]
    if found:
        raise ToolError(' / '.join(found[:5]))
    builder.restore(data)


def tool_list_shared_focuses(app):
    import shared_focus as sf
    data = _shared(app).snapshot()
    return [dict(file=b['file'], label=b['label'], include_in_project_tree=b['include'] == 'yes', roots=sf.roots(b),
                 offsets=b['offsets'], focuses=[dict(id=f.get('id', ''), name=f.get('name', ''), x=f.get('x', '0'), y=f.get('y', '0'),
                                                     relative_to=f.get('relativeId', ''), prerequisites=f.get('prereqs', []), cost=f.get('cost', ''))
                                                for f in b['focuses']])
            for b in data['branches']]


def tool_upsert_shared_branch(app, file, label=None, include_in_project_tree=None, offsets=None):
    import shared_focus as sf
    builder = _shared(app)
    data = builder.snapshot()
    before = set(sf.problems(data, [f['id'] for f in app.focuses]))
    branch = next((b for b in data['branches'] if b['file'] == file), None)
    created = branch is None
    if created:
        branch = sf.new_branch(str(file))
        data['branches'].append(branch)
    if label is not None:
        branch['label'] = str(label)
    if include_in_project_tree is not None:
        branch['include'] = 'yes' if include_in_project_tree else 'no'
    if offsets is not None:
        rows = []
        for entry in offsets:
            if not isinstance(entry, dict) or not entry.get('tree'):
                raise ToolError('offsets は {tree, x, y} の配列です（tree は focus_tree の ID）。')
            rows.append(dict(tree=str(entry['tree']), x=str(entry.get('x', 0)), y=str(entry.get('y', 0))))
        branch['offsets'] = rows
    _put_shared(app, builder, data, before)
    return dict(created=created, branch=dict(file=branch['file'], label=branch['label'], include=branch['include'], offsets=branch['offsets']))


def tool_upsert_shared_focus(app, file, id, name=None, desc=None, icon=None, x=None, y=None, relative_to=None, prerequisites=None,
                             mutually_exclusive=None, cost=None, available=None, reward_script=None):
    import shared_focus as sf
    builder = _shared(app)
    data = builder.snapshot()
    before = set(sf.problems(data, [f['id'] for f in app.focuses]))
    branch = _branch(data, file)
    focus = next((f for f in branch['focuses'] if f.get('id') == id), None)
    created = focus is None
    if created:
        focus = dict(id=id, name=id, desc='', icon='GFX_goal_unknown', x='0', y='0', relativeId='', cost='10',
                     prereqs=[], mutualExclusives=[], rewards=[], available='')
        branch['focuses'].append(focus)
    for key, value in (('name', name), ('desc', desc), ('icon', icon), ('available', available)):
        if value is not None:
            focus[key] = str(value)
    for key, value in (('x', x), ('y', y), ('cost', cost)):
        if value is not None:
            focus[key] = str(value)
    if relative_to is not None:
        focus['relativeId'] = str(relative_to)
    if prerequisites is not None:
        focus['prereqs'] = [str(p) for p in prerequisites]
    if mutually_exclusive is not None:
        focus['mutualExclusives'] = [str(p) for p in mutually_exclusive]
    if reward_script is not None:
        focus['rewards'] = [dict(type='custom', params={}, custom=str(reward_script))] if str(reward_script).strip() else []
    if reward_script is not None and str(reward_script).strip():
        try:
            core.parse_script(str(reward_script))
        except ValueError as exc:
            raise ToolError(f'reward_script の構文エラー: {exc}') from None
    _put_shared(app, builder, data, before)
    return dict(created=created, file=file, focus=dict(id=id, name=focus['name'], x=focus['x'], y=focus['y'], relative_to=focus['relativeId'],
                                                    prerequisites=focus['prereqs']))


def tool_delete_shared_focus(app, file, id):
    builder = _shared(app)
    data = builder.snapshot()
    branch = _branch(data, file)
    focus = next((f for f in branch['focuses'] if f.get('id') == id), None)
    if focus is None:
        raise ToolError(f'共有ツリー {file} に {id} はありません。')
    branch['focuses'].remove(focus)
    for other in branch['focuses']:
        other['prereqs'] = [p for p in other.get('prereqs', []) if p != id]
        other['mutualExclusives'] = [p for p in other.get('mutualExclusives', []) if p != id]
        if other.get('relativeId') == id:
            other['relativeId'] = focus.get('relativeId', '')
    builder.restore(data)
    return dict(deleted=id, remaining=len(branch['focuses']))


def tool_delete_shared_branch(app, file):
    builder = _shared(app)
    data = builder.snapshot()
    branch = _branch(data, file)
    data['branches'].remove(branch)
    builder.restore(data)
    return dict(deleted=file, remaining=len(data['branches']))


# --- Advisor traits --------------------------------------------------------------------------------------------

def _traits(app):
    builder = getattr(app, 'advisor_trait_builder', None)
    if builder is None:
        raise ToolError('政治顧問の特性の機能がありません。')
    return builder


def tool_list_advisor_traits(app):
    import advisor_traits as at
    data = _traits(app).snapshot()
    return dict(file=data['file'], items=[dict(item, tooltip=re.sub(r'§.', '', at.tooltip_text(item))) for item in data['items']])


def tool_upsert_advisor_trait(app, id, name=None, desc=None, random=None, modifiers=None, extra=None, file=None):
    import advisor_traits as at
    builder = _traits(app)
    data = builder.snapshot()
    before = set(at.problems(data))
    item = next((row for row in data['items'] if row['id'] == id), None)
    created = item is None
    if created:
        item = at.new_item(id)
        data['items'].append(item)
    for key, value in (('name', name), ('desc', desc), ('extra', extra)):
        if value is not None:
            item[key] = str(value)
    if random is not None:
        item['random'] = 'yes' if random else 'no'
    if modifiers is not None:
        if not isinstance(modifiers, dict):
            raise ToolError('modifiers は {"political_power_factor": 0.1} のような形で指定してください。')
        item['modifiers'] = {str(k): str(v) for k, v in modifiers.items()}
    if file is not None:
        data['file'] = str(file).strip()
    found = [message for message in at.problems(data) if message not in before]
    if found:
        raise ToolError(' / '.join(found[:5]))
    builder.restore(data)
    builder.selected = data['items'].index(item)
    builder.load(); builder.refresh()
    return dict(created=created, trait=item, advisor_example=at.advisor_code(item))


def tool_delete_advisor_trait(app, id):
    builder = _traits(app)
    data = builder.snapshot()
    item = next((row for row in data['items'] if row['id'] == id), None)
    if item is None:
        raise ToolError(f'政治顧問の特性 {id} はありません。')
    data['items'].remove(item)
    builder.restore(data)
    users = [r['id'] for r in getattr(getattr(app, 'character_builder', None), 'items', []) if id in r.get('traits', '').split()]
    return dict(deleted=id, remaining=len(data['items']), characters_still_using=users)


# --- Standard states (bundled history/states) -------------------------------------------------------------------

def _state_editor(app):
    editor = getattr(app, 'embedded_state_editor', None)
    if editor is None:
        raise ToolError('ステート編集の機能がありません。')
    if not editor.ensure_builtin():
        raise ToolError('標準ステートを読み込めませんでした: ' + str(getattr(editor, 'builtin_error', '')))
    return editor


def _province_ids(nodes):
    """provinces = { 3838 9851 } is a list of bare numbers (the parser gives them as values without a key)."""
    ids = []
    for node in nodes:
        text = str(node.key if node.key is not None else node.value or '').strip()
        if text.isdigit():
            ids.append(int(text))
    return ids


def _state_row(path, item):
    history = core.block_nodes(item['state'], 'history')
    provinces = core.block_nodes(item['state'], 'provinces')
    resources = core.block_nodes(item['state'], 'resources')
    return dict(id=int(core.scalar(item['state'], 'id', '0') or 0), name_key=core.scalar(item['state'], 'name', ''), file=path.name,
                owner=core.scalar(history, 'owner', ''), controller=core.scalar(history, 'controller', ''),
                cores=sorted({core.node_value(n).upper() for n in history if n.key == 'add_core_of'}),
                manpower=core.scalar(item['state'], 'manpower', ''), category=core.scalar(item['state'], 'state_category', ''),
                provinces=_province_ids(provinces),
                resources={n.key: core.node_value(n) for n in resources if n.key},
                buildings=_state_buildings(history),
                changed=item['source'] != item.get('baseline', item['source']))


def _state_buildings(history):
    """{'infrastructure': '3', ..., 'provinces': {'1234': {'naval_base': '2'}}} from the initial history."""
    result, by_province = {}, {}
    for node in core.block_nodes(history, 'buildings'):
        if not node.key:
            continue
        if str(node.key).isdigit() and node.value is None:
            by_province[str(node.key)] = {c.key: core.node_value(c) for c in node.children if c.key}
        elif node.value is not None:
            result[node.key] = core.node_value(node)
    if by_province:
        result['provinces'] = by_province
    return result


def tool_list_states(app, owner=None, ids=None, changed_only=False, limit=200, province_ids=None, query=None):
    editor = _state_editor(app)
    owner = str(owner).strip().upper() if owner else None
    wanted = {int(i) for i in ids} if ids else None
    provinces = {int(i) for i in province_ids} if province_ids else None
    query = str(query).strip().casefold() if query else None
    rows, found = [], {}
    for path, item in editor.builtin.items():
        row = _state_row(path, item)
        if provinces is not None:
            hits = provinces.intersection(row['provinces'])
            if not hits:
                continue
            for province in hits:
                found[province] = row['id']
        if (owner and row['owner'] != owner) or (wanted and row['id'] not in wanted) or (changed_only and not row['changed']):
            continue
        if query and query not in f"{row['id']} {row['name_key']} {row['file']} {row['owner']}".casefold():
            continue
        rows.append(row)
    rows.sort(key=lambda r: r['id'])
    result = dict(total=len(rows), states=rows[:max(1, int(limit))])
    if provinces is not None:
        result['province_to_state'] = {str(p): found.get(p) for p in sorted(provinces)}
    return result


STATE_CATEGORIES = ('wasteland', 'enclave', 'tiny_island', 'pastoral', 'small_island', 'rural', 'town', 'large_town',
                    'city', 'large_city', 'metropolis', 'megalopolis')
RESOURCES = ('oil', 'aluminium', 'rubber', 'tungsten', 'steel', 'chromium')
STATE_BUILDINGS = ('infrastructure', 'arms_factory', 'industrial_complex', 'dockyard', 'air_base', 'anti_air_building',
                   'synthetic_refinery', 'fuel_silo', 'radar_station', 'rocket_site', 'nuclear_reactor', 'nuclear_reactor_heavy_water',
                   'mass_media', 'commercial_building', 'stronghold_network', 'dam', 'dam_upgrade')
PROVINCE_BUILDINGS = ('naval_base', 'bunker', 'coastal_bunker', 'supply_node', 'rail_way', 'floating_harbor', 'landmark_building')
KEY_RE = re.compile(r'[a-z][a-z0-9_]*')


def _level(value, label):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ToolError(f'{label} は数値で指定してください（消すときは 0 か null）。') from None
    if number < 0:
        raise ToolError(f'{label} は0以上にしてください。')
    if number == 0:
        return None
    return str(int(number)) if number == int(number) else str(number)


def tool_set_state_details(app, id, manpower=None, category=None, resources=None, buildings=None, province_buildings=None):
    """Change a standard state's manpower, category, resources and buildings (0 or null removes an entry)."""
    editor = _state_editor(app)
    path = next((p for p, item in editor.builtin.items() if int(core.scalar(item['state'], 'id', '0') or 0) == int(id)), None)
    if path is None:
        raise ToolError(f'標準ステートにないIDです: {id}')
    notes, changes, history = [], {}, {}
    if manpower is not None:
        value = _level(manpower, 'manpower')
        if value is None or '.' in value:
            raise ToolError('manpower は1以上の整数で指定してください。')
        changes['manpower'] = value
    if category is not None:
        if category not in STATE_CATEGORIES:
            raise ToolError('category は次のどれかです: ' + ', '.join(STATE_CATEGORIES))
        changes['state_category'] = category
    if resources is not None:
        block = {}
        for key, value in resources.items():
            if not KEY_RE.fullmatch(key):
                raise ToolError(f'資源の名前が不正です: {key}')
            if key not in RESOURCES:
                notes.append(f'{key} はゲーム本体にない資源名です（Modで追加した資源なら問題ありません）。')
            block[key] = _level(value, f'resources.{key}')
        changes['resources'] = block
    building_block = {}
    for key, value in (buildings or {}).items():
        if not KEY_RE.fullmatch(key):
            raise ToolError(f'建物の名前が不正です: {key}')
        if key in PROVINCE_BUILDINGS:
            raise ToolError(f'{key} はプロビンスごとの建物です。province_buildings で {{"プロビンスID": {{"{key}": 段階}}}} のように指定してください。')
        if key not in STATE_BUILDINGS:
            notes.append(f'{key} はゲーム本体にない建物名です（Modで追加した建物なら問題ありません）。')
        building_block[key] = _level(value, f'buildings.{key}')
    if province_buildings:
        item = editor.builtin[path]
        own = {str(p) for p in _province_ids(core.block_nodes(item['state'], 'provinces'))}
        for province, entries in province_buildings.items():
            province = str(province).strip()
            if province not in own:
                raise ToolError(f'プロビンス {province} はステート {id} に含まれていません（list_states の province_ids で探せます）。')
            if not isinstance(entries, dict):
                raise ToolError('province_buildings は {"プロビンスID": {"naval_base": 3}} の形で指定してください。')
            inner = {}
            for key, value in entries.items():
                if not KEY_RE.fullmatch(key):
                    raise ToolError(f'建物の名前が不正です: {key}')
                if key in STATE_BUILDINGS:
                    raise ToolError(f'{key} はステート全体の建物です。buildings で指定してください。')
                inner[key] = _level(value, f'province_buildings.{province}.{key}')
            building_block[province] = inner
    if building_block:
        history['buildings'] = building_block
    if history:
        changes['history'] = history
    if not changes:
        raise ToolError('manpower・category・resources・buildings・province_buildings のどれかを指定してください。')
    if not editor.show_builtin(path):
        raise ToolError('ステート編集を標準ステートに切り替えられませんでした（保存していない別フォルダーの変更がないか確認してください）。')
    if not editor.stage_current():
        raise ToolError('ステート編集の入力内容に問題があります。アプリの画面を確認してください。')
    item = editor.states[path]
    try:
        source = core.patch_state_block(item['source'], item['state_node'], changes)
        node = core.find_node(core.parse_script(source), 'state')
    except (ValueError, RecursionError) as exc:
        raise ToolError(f'ステートを書き換えられませんでした: {exc}') from None
    if node is None or node.value is not None:
        raise ToolError('ステートを書き換えられませんでした（state ブロックが壊れます）。')
    item.update(source=source, state_node=node, state=node.children)
    if editor.current_path == path:
        editor.show_state(path)
    editor.refresh_files()
    return dict(state=_state_row(path, item), notes=notes,
                note='変更はプロジェクトに保存されます。Modへはステート編集の「変更した州だけ書き出す」か export_mod で出力します。')


def tool_set_state_owner(app, ids, owner=None, cores=None, cores_mode=None, controller=True):
    editor = _state_editor(app)
    modes = {None: '変更しない', 'keep': '変更しない', 'add': '追加', 'remove': '削除', 'replace': '置き換え'}
    if cores_mode not in modes:
        raise ToolError('cores_mode は add（追加）・remove（削除）・replace（置き換え）です。')
    mode = modes[cores_mode] if cores is not None or cores_mode else '変更しない'
    index = {}
    for path, item in editor.builtin.items():
        index[int(core.scalar(item['state'], 'id', '0') or 0)] = path
    missing = [i for i in ids if int(i) not in index]
    if missing:
        raise ToolError('標準ステートにないIDです: ' + ', '.join(map(str, missing)))
    paths = [index[int(i)] for i in ids]
    if not editor.show_builtin(paths[0]):
        raise ToolError('ステート編集を標準ステートに切り替えられませんでした（保存していない別フォルダーの変更がないか確認してください）。')
    try:
        done = editor.apply_ownership_changes(paths, owner or '', mode, _text(cores or ''), bool(controller))
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if not done:
        raise ToolError('変更できませんでした。ステート編集の入力内容を確認してください。')
    viewer = getattr(app, 'map_viewer', None)
    if viewer is not None and hasattr(viewer, 'sync_builtin_owners'):
        viewer.sync_builtin_owners()
    return dict(states=[_state_row(path, editor.builtin[path]) for path in paths],
                note='変更はプロジェクトに保存されます。Modへ出すには、ステート編集の「変更した州だけ書き出す」を使ってください。')


# --- Mod folder files ------------------------------------------------------------------------------------------

TEXT_SUFFIXES = {'.txt', '.yml', '.gui', '.gfx', '.mod', '.asset', '.csv', '.lua', '.json', '.md'}


def _mod_root(app):
    root = getattr(app, 'workspace_root', None)
    if not root:
        raise ToolError('Modフォルダーが開かれていません。アプリの「Modファイル」画面でフォルダーを開いてください。')
    return Path(root).resolve()


def _mod_path(app, path):
    root = _mod_root(app)
    target = (root / str(path)).resolve()
    if target != root and root not in target.parents:
        raise ToolError('Modフォルダーの外は扱えません。Modフォルダーからの相対パスで指定してください（例 common/ideas/my_ideas.txt）。')
    return root, target


def tool_list_mod_files(app, folder='', pattern='*'):
    root, target = _mod_path(app, folder or '.')
    if not target.is_dir():
        raise ToolError(f'フォルダー {folder} はありません。')
    files = sorted(p for p in target.rglob(pattern or '*') if p.is_file())
    return dict(root=str(root), total=len(files),
                files=[dict(path=p.relative_to(root).as_posix(), size=p.stat().st_size) for p in files[:500]])


def tool_read_mod_file(app, path):
    root, target = _mod_path(app, path)
    if not target.is_file():
        raise ToolError(f'ファイル {path} はありません。')
    if target.suffix.lower() not in TEXT_SUFFIXES:
        raise ToolError('文字のファイル（.txt・.yml・.gui・.gfx など）だけ読めます。')
    if target.stat().st_size > 2_000_000:
        raise ToolError('2MBを超えるファイルは読めません。')
    raw = target.read_bytes()
    return dict(path=target.relative_to(root).as_posix(), bom=raw.startswith(b'\xef\xbb\xbf'), text=raw.decode('utf-8-sig', errors='replace'))


def tool_write_mod_file(app, path, text, check_script=True):
    root, target = _mod_path(app, path)
    if target.suffix.lower() not in TEXT_SUFFIXES:
        raise ToolError('文字のファイル（.txt・.yml・.gui・.gfx など）だけ書けます。')
    text = str(text)
    if check_script and target.suffix.lower() in {'.txt', '.gui', '.gfx'}:
        problems = core.inspect_hoi4_script(text)['problems']
        if problems:
            raise ToolError('構文エラーがあるため書き込みませんでした: ' + ' / '.join(f'{l}行{c}列 {m}' for l, c, m in problems[:5]))
    # The game wants localisation files in UTF-8 with BOM; other files keep whatever they had.
    bom = target.suffix.lower() == '.yml' or (target.suffix.lower() != '.txt' and target.is_file() and target.read_bytes().startswith(b'\xef\xbb\xbf'))
    created = not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    core.atomic_write_text(target, ('﻿' if bom and not text.startswith('﻿') else '') + text, encoding='utf-8', backup=True)
    if hasattr(app, 'refresh_workspace_tree'):
        try:
            app.refresh_workspace_tree()
        except Exception:
            pass
    return dict(path=target.relative_to(root).as_posix(), created=created, bom=bom,
                backup=None if created else f'元の内容を {target.parent.relative_to(root).as_posix()}/.studio_backups/ に残しました')


# --- Localisation preview ---------------------------------------------------------------------------------------

def tool_get_localisation(app):
    app.generate_loc_code()
    return dict(text=app.txt_loc.get('1.0', 'end-1c'),
                note='国家方針の名前・説明から作った翻訳です。名前を変えるには upsert_focus、ほかのファイルは read_mod_file / write_mod_file を使ってください。')


# --- Export to the Mod folder (asks in the app first) ---------------------------------------------------------

def tool_export_mod(app, directory=None):
    """Write everything into the Mod folder, but only after the user says yes in the app."""
    import project_check
    from tkinter import messagebox
    division_builder = getattr(app, 'division_builder', None)
    if division_builder:
        division_builder.capture()
    files, problems = project_check.project_files(app)
    errors = [f'{label}：{message}' for level, label, message in problems if level == 'エラー']
    if errors:
        raise ToolError('次の問題があるため出力できません。直してからやり直してください。\n' + '\n'.join(errors[:30]))
    if not files:
        raise ToolError('出力する内容がありません。')
    directory = directory or getattr(app, '_last_mod_export_dir', None) or app.workspace_root
    if not directory:
        raise ToolError('出力先のModフォルダーが決まっていません。directory を指定するか、アプリで一度「すべてをModへ出力」してください。')
    root = Path(directory).expanduser().resolve()
    if not root.is_dir():
        raise ToolError(f'Modフォルダーがありません: {root}')
    if (root / 'hoi4.exe').exists():
        raise ToolError('HOI4本体ではなくModフォルダーを指定してください。')
    existing = [path for path in files if (root / path).exists()]
    try:
        app.deiconify(); app.lift(); app.focus_force()
    except Exception:
        pass
    question = (f'Claude・Codex から「すべてをModへ出力」を頼まれました。\n\n出力先: {root}\n{len(files)}ファイルを出力します。'
                + (f'\nうち {len(existing)}ファイルを上書きします（変更前のファイルは .studio_backups に残します）:\n'
                   + '\n'.join(existing[:15]) + (f'\nほか {len(existing) - 15}ファイル' if len(existing) > 15 else '') if existing else '')
                + '\n\n出力しますか？')
    if not messagebox.askyesno('AI からの出力の依頼', question, parent=app):
        raise ToolError('アプリで「いいえ」が選ばれたので、出力しませんでした。')
    if not app.export_whole_mod(directory=str(root), quiet=True):
        raise ToolError('出力しませんでした。アプリに表示された理由を確認してください。')
    record = getattr(app, 'last_mod_export', {}) or {}
    warnings = [f'{label}：{message}' for level, label, message in problems if level != 'エラー']
    return dict(directory=str(root), files=len(record.get('files', files)), overwritten=len(existing),
                flags=len(record.get('flags', [])), warnings=warnings[:30],
                test_errors=record.get('test_errors', [])[:30], test_warnings=record.get('test_warnings', [])[:30])


# --- Super events -----------------------------------------------------------------------------------

def _super_builder(app):
    builder = getattr(app, 'super_event_builder', None)
    if builder is None:
        raise ToolError('このアプリにはスーパーイベントの画面がありません。')
    return builder


def _super_summary(item):
    import super_events as se
    kind = se._sound_kind(item)
    return dict(item, call=f'{item["id"]}_show = yes' if item.get('id') else '',
                sound_kind={'sfx': '効果音', 'song': '音楽'}.get(kind, 'なし'))


def tool_list_super_events(app):
    data = _super_builder(app).snapshot()
    return dict(file=data['file'], items=[_super_summary(item) for item in data['items']])


def tool_upsert_super_event(app, id, title=None, quote=None, author=None, button=None, picture=None, sound=None, volume=None, audience=None, size=None, file=None):
    import super_events as se
    builder = _super_builder(app)
    data = builder.snapshot()
    before = set(se.problems(data))
    item = next((row for row in data['items'] if row['id'] == id), None)
    created = item is None
    if created:
        item = se.new_item(id)
        data['items'].append(item)
    if audience is not None and audience not in ('all', 'self'):
        raise ToolError('audience は all（全プレイヤー）か self（実行した国のプレイヤーだけ）です。')
    for key, value in (('title', title), ('quote', quote), ('author', author), ('button', button), ('picture', picture),
                       ('sound', sound), ('volume', volume), ('audience', audience), ('size', size)):
        if value is not None:
            if key == 'size' and isinstance(value, float) and value.is_integer():
                value = int(value)
            item[key] = str(value).strip() if key in ('picture', 'sound', 'volume', 'size') else str(value)
    if file is not None:
        data['file'] = str(file).strip()
    found = [message for message in se.problems(data) if message not in before]
    if found:
        raise ToolError(' / '.join(found[:5]))
    index = data['items'].index(item)
    builder.restore(data)
    builder.selected = index
    builder.load()
    if hasattr(app, 'navigate'):
        app.navigate('superevents')
    return dict(created=created, super_event=_super_summary(item))


def tool_delete_super_event(app, id):
    builder = _super_builder(app)
    data = builder.snapshot()
    item = next((row for row in data['items'] if row['id'] == id), None)
    if item is None:
        raise ToolError(f'スーパーイベント {id} はありません。')
    data['items'].remove(item)
    builder.restore(data)
    return dict(deleted=id, remaining=len(data['items']))


EXTRA_TOOLS = {
    'list_super_events': tool_list_super_events, 'upsert_super_event': tool_upsert_super_event, 'delete_super_event': tool_delete_super_event,
    'delete_idea': tool_delete_idea, 'set_idea_equipment': tool_set_idea_equipment, 'delete_character': tool_delete_character,
    'get_country': tool_get_country, 'set_country': tool_set_country,
    'list_shared_focuses': tool_list_shared_focuses, 'upsert_shared_branch': tool_upsert_shared_branch,
    'upsert_shared_focus': tool_upsert_shared_focus, 'delete_shared_focus': tool_delete_shared_focus, 'delete_shared_branch': tool_delete_shared_branch,
    'list_advisor_traits': tool_list_advisor_traits, 'upsert_advisor_trait': tool_upsert_advisor_trait, 'delete_advisor_trait': tool_delete_advisor_trait,
    'list_states': tool_list_states, 'set_state_owner': tool_set_state_owner, 'set_state_details': tool_set_state_details,
    'export_mod': tool_export_mod,
    'list_mod_files': tool_list_mod_files, 'read_mod_file': tool_read_mod_file, 'write_mod_file': tool_write_mod_file,
    'get_localisation': tool_get_localisation,
}
