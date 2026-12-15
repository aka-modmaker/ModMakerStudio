"""More Claude tools: decisions, balance of power, division templates / deployments, country selection screen.

Every tool edits a copy of the editor's data, validates it with the editor's own checks and only then
puts it back, so a refused call leaves the project untouched."""
from __future__ import annotations

import copy
import re

import hoi4modstudio as core
from claude_bridge import ToolError

SIDES = {'left': '左', 'center': '中立', 'centre': '中立', 'neutral': '中立', 'right': '右', '左': '左', '中立': '中立', '右': '右'}
KIND_ALIASES = {'formable': 'formable', '国家形成': 'formable', 'decision': 'decision', 'ディシジョン': 'decision',
                'mission': 'mission', 'ミッション': 'mission'}


def _text(value):
    """Lists become space separated IDs, booleans yes/no; everything is stored as text."""
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, (list, tuple)):
        return ' '.join(str(item) for item in value)
    return str(value)


# --- Decisions / formable nations ----------------------------------------------------------------

def tool_list_decisions(app):
    return [dict(id=row.get('id', ''), name=row.get('name', ''), kind=row.get('kind', ''), tag=row.get('tag', ''), cost=row.get('cost', ''))
            for row in app.decision_builder.items]


def tool_get_decision(app, id):
    row = next((r for r in app.decision_builder.items if r.get('id') == id), None)
    if row is None:
        raise ToolError(f'ディシジョン {id} はありません。')
    return dict(core.DECISION_DEFAULTS, **row)


def tool_upsert_decision(app, id, **fields):
    builder = app.decision_builder
    unknown = set(fields) - set(core.DECISION_DEFAULTS)
    if unknown:
        raise ToolError('未対応の項目です: ' + ', '.join(sorted(unknown)) + '（使える項目: ' + ', '.join(core.DECISION_DEFAULTS) + '）')
    existing = next((r for r in builder.items if r.get('id') == id), None)
    row = dict(core.DECISION_DEFAULTS, **(existing or {}))
    row.update({key: _text(value) for key, value in fields.items() if value is not None})
    row['id'] = id
    if row['kind'] not in KIND_ALIASES:
        raise ToolError('kind は formable（国家形成）・decision（ディシジョン）・mission（期限つきミッション）です。')
    row['kind'] = KIND_ALIASES[row['kind']]
    if existing is None and 'kind' not in fields:
        row['kind'] = 'decision'
    try:
        core.build_decision_files([r for r in builder.items if r.get('id') != id] + [row])
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if existing is None:
        builder.items.append(row)
    else:
        builder.items[builder.items.index(existing)] = row
    builder.refresh()
    if builder.editing_id == id:
        builder.load_draft(row)
    return dict(created=existing is None, decision=row)


def tool_delete_decision(app, id):
    builder = app.decision_builder
    row = next((r for r in builder.items if r.get('id') == id), None)
    if row is None:
        raise ToolError(f'ディシジョン {id} はありません。')
    builder.items.remove(row)
    if builder.editing_id == id:
        builder.new()
    builder.refresh()
    return dict(deleted=id, remaining=len(builder.items))


# --- Balance of power ------------------------------------------------------------------------------

def tool_get_balance_of_power(app):
    return app.bop_builder.snapshot()


def tool_set_balance_of_power(app, ranges=None, **fields):
    from balance_of_power import default_balance, new_range, validate_balance
    builder = app.bop_builder
    data = builder.snapshot()
    allowed = set(default_balance()) - {'ranges'}
    unknown = set(fields) - allowed
    if unknown:
        raise ToolError('未対応の項目です: ' + ', '.join(sorted(unknown)) + '（使える項目: ' + ', '.join(sorted(allowed)) + '・ranges）')
    data.update({key: _text(value) for key, value in fields.items() if value is not None})
    if ranges is not None:
        rows = []
        for index, item in enumerate(ranges):
            if not isinstance(item, dict):
                raise ToolError('ranges は段階（key・name・side・min・max・modifier・on_activate・on_deactivate）の配列です。')
            row = new_range(index)
            extra = set(item) - set(row)
            if extra:
                raise ToolError('段階に未対応の項目があります: ' + ', '.join(sorted(extra)))
            row.update({key: _text(value) for key, value in item.items() if value is not None})
            if row['side'] not in SIDES:
                raise ToolError('side は left・center・right（または 左・中立・右）です。')
            row['side'] = SIDES[row['side']]
            rows.append(row)
        data['ranges'] = rows
    try:
        validate_balance(data)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    builder.restore(data)
    return dict(balance_of_power=builder.snapshot())


# --- Division templates and starting deployments ---------------------------------------------------

def _division_state(app):
    builder = getattr(app, 'division_builder', None)
    if builder is None:
        raise ToolError('初期師団の機能がありません。')
    state = builder.snapshot()
    state.pop('editing', None)
    return builder, state


def _put_division_state(app, builder, state):
    from division_builder import build_oob
    try:
        build_oob('AAA', state)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    builder.restore(state)
    try:
        app.generate_country_code(show_errors=False)
    except Exception:
        pass  # the country preview is refreshed again when its screen is shown


def _template_summary(row):
    from division_builder import grid_from_template
    try:
        grid = grid_from_template(row, allow_empty=True)
    except ValueError:
        return dict(name=row['name'], regiments=row.get('regiments', ''), support=row.get('support', ''))
    counts = {}
    for unit in grid['regiments']:
        if unit:
            counts[unit] = counts.get(unit, 0) + 1
    return dict(name=row['name'], regiments=counts, support=[unit for unit in grid['support'] if unit])


def tool_list_divisions(app):
    _, state = _division_state(app)
    return dict(templates=[_template_summary(row) for row in state['templates']],
                deployments=[{key: row[key] for key in ('name', 'template', 'province', 'count', 'experience', 'equipment')} for row in state['deployments']])


def tool_upsert_division_template(app, name, regiments, support=None):
    from division_builder import parse_template
    builder, state = _division_state(app)
    name = str(name).strip()
    if isinstance(regiments, dict):
        regiments = '\n'.join(f'{unit} = {count}' for unit, count in regiments.items())
    if isinstance(support, (list, tuple)):
        support = '\n'.join(str(unit) for unit in support)
    existing = next((r for r in state['templates'] if r['name'].strip() == name), None)
    row = dict(name=name, regiments=str(regiments).strip(),
               support=str(support).strip() if support is not None else (existing or {}).get('support', ''))
    try:
        parse_template(row)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if existing is None:
        state['templates'].append(row)
    else:
        state['templates'][state['templates'].index(existing)] = row
    _put_division_state(app, builder, state)
    return dict(created=existing is None, template=_template_summary(row))


def tool_delete_division_template(app, name):
    builder, state = _division_state(app)
    row = next((r for r in state['templates'] if r['name'].strip() == str(name).strip()), None)
    if row is None:
        raise ToolError(f'師団編成「{name}」はありません。')
    users = [d['name'] for d in state['deployments'] if d['template'].strip() == row['name'].strip()]
    if users:
        raise ToolError('この編成を使う初期配備があります。先に削除してください: ' + '、'.join(users))
    state['templates'].remove(row)
    _put_division_state(app, builder, state)
    return dict(deleted=name, remaining=len(state['templates']))


def tool_upsert_deployment(app, name, template=None, province=None, count=None, experience=None, equipment=None):
    from division_builder import deployment_draft, parse_deployment
    builder, state = _division_state(app)
    name = str(name).strip()
    existing = next((r for r in state['deployments'] if r['name'].strip() == name), None)
    row = dict(deployment_draft(), **(existing or {}))
    row['name'] = name
    for key, value in (('template', template), ('province', province), ('count', count), ('experience', experience), ('equipment', equipment)):
        if value is not None:
            row[key] = str(value).strip()
    try:
        parse_deployment(row, [r['name'].strip() for r in state['templates']])
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if existing is None:
        state['deployments'].append(row)
    else:
        state['deployments'][state['deployments'].index(existing)] = row
    _put_division_state(app, builder, state)
    return dict(created=existing is None, deployment=row)


def tool_delete_deployment(app, name):
    builder, state = _division_state(app)
    row = next((r for r in state['deployments'] if r['name'].strip() == str(name).strip()), None)
    if row is None:
        raise ToolError(f'初期配備「{name}」はありません。')
    state['deployments'].remove(row)
    _put_division_state(app, builder, state)
    return dict(deleted=name, remaining=len(state['deployments']))


# --- Country selection screen (bookmark) -----------------------------------------------------------

def _bookmark_summary(data):
    texts = data.get('texts', {})
    return dict(file=data['file'], name=texts.get(data['name_key'], ''), desc=texts.get(data['desc_key'], ''), date=data['date'],
                picture=data['picture'], default_country=data['default_country'],
                countries=[dict(tag=row['tag'], kind=row['kind'], ideology=row.get('ideology', ''), ideas=row.get('ideas', []),
                                focuses=row.get('focuses', []), description=texts.get(row.get('history', ''), '')) for row in data['countries']])


def _put_bookmark(app, data, select=0):
    from bookmark_editor import validate_bookmark
    try:
        validate_bookmark(data)
    except (ValueError, KeyError, TypeError) as exc:
        raise ToolError(str(exc)) from None
    builder = app.bookmark_builder
    builder.restore(data)
    builder.select(select)
    return _bookmark_summary(builder.snapshot())


def tool_get_bookmark(app):
    return _bookmark_summary(app.bookmark_builder.snapshot())


def tool_set_bookmark(app, name=None, desc=None, date=None, picture=None, default_country=None, file=None):
    data = app.bookmark_builder.snapshot()
    for key, value in (('date', date), ('picture', picture), ('file', file)):
        if value is not None:
            data[key] = str(value).strip()
    if default_country is not None:
        data['default_country'] = str(default_country).strip().upper()
    for key, value in ((data['name_key'], name), (data['desc_key'], desc)):
        if value is not None:
            data['texts'][key] = str(value)
    return dict(bookmark=_put_bookmark(app, data, app.bookmark_builder.current or 0))


def tool_upsert_bookmark_country(app, tag, kind=None, ideology=None, ideas=None, focuses=None, description=None, position=None):
    from bookmark_editor import KINDS, new_country
    data = app.bookmark_builder.snapshot()
    tag = str(tag).strip().upper()
    if kind is not None and kind not in KINDS:
        raise ToolError('kind は major（大国）・minor（小国）・other（その他の国家）です。')
    other = tag == '---' or kind == 'other'
    rows = data['countries']
    row = next((r for r in rows if (r['kind'] == 'other' if other else r['tag'] == tag and r['kind'] != 'other')), None)
    created = row is None
    if created:
        row = new_country('other' if other else kind or 'major', '---' if other else tag)
        if other:
            row['history'] = 'OTHER_STUDIO_BOOKMARK_DESC'
        rows.append(row)
    elif kind is not None and not other:
        row['kind'] = kind
    if ideology is not None:
        row['ideology'] = str(ideology).strip()
    for key, value in (('ideas', ideas), ('focuses', focuses)):
        if value is not None:
            if not isinstance(value, (list, tuple)):
                value = re.split(r'[,\s]+', str(value).strip())
            row[key] = [str(item) for item in value if str(item)]
    if description is not None:
        if not row.get('history'):
            row['history'] = f'{tag}_STUDIO_BOOKMARK_DESC'
        data['texts'][row['history']] = str(description)
    if position is not None:
        rows.remove(row)
        rows.insert(max(0, min(int(position), len(rows))), row)
    index = rows.index(row)
    return dict(created=created, bookmark=_put_bookmark(app, data, index))


def tool_delete_bookmark_country(app, tag):
    data = app.bookmark_builder.snapshot()
    tag = str(tag).strip().upper()
    row = next((r for r in data['countries'] if (r['kind'] == 'other' if tag == '---' else r['tag'] == tag and r['kind'] != 'other')), None)
    if row is None:
        raise ToolError(f'国家選択画面に {tag} はありません。')
    data['countries'].remove(row)
    return dict(deleted=tag, bookmark=_put_bookmark(app, copy.deepcopy(data)))


MORE_TOOLS = {
    'list_decisions': tool_list_decisions, 'get_decision': tool_get_decision, 'upsert_decision': tool_upsert_decision, 'delete_decision': tool_delete_decision,
    'get_balance_of_power': tool_get_balance_of_power, 'set_balance_of_power': tool_set_balance_of_power,
    'list_divisions': tool_list_divisions, 'upsert_division_template': tool_upsert_division_template, 'delete_division_template': tool_delete_division_template,
    'upsert_deployment': tool_upsert_deployment, 'delete_deployment': tool_delete_deployment,
    'get_bookmark': tool_get_bookmark, 'set_bookmark': tool_set_bookmark,
    'upsert_bookmark_country': tool_upsert_bookmark_country, 'delete_bookmark_country': tool_delete_bookmark_country,
}


# --- Scripted effects / triggers ---------------------------------------------------------------------

SCRIPTED_KINDS = {'effect': 'effect', 'scripted_effect': 'effect', '効果': 'effect', 'trigger': 'trigger', 'scripted_trigger': 'trigger', '条件': 'trigger'}


def _scripted_summary(app, data):
    from scripted_library import ID_RE as SCRIPTED_ID, count_uses
    project = app._project_data()
    return dict(file=data['file'], items=[dict(row, uses=count_uses(project, row['id']) if SCRIPTED_ID.fullmatch(row['id']) else 0) for row in data['items']])


def _scripted_row(data, id, kind):
    rows = [row for row in data['items'] if row['id'] == id and (kind is None or row['kind'] == kind)]
    if len(rows) > 1:
        raise ToolError(f'{id} は効果と条件の両方にあります。kind（effect / trigger）を指定してください。')
    return rows[0] if rows else None


def tool_list_scripted(app):
    return _scripted_summary(app, app.scripted_builder.snapshot())


def tool_upsert_scripted(app, id, kind=None, name=None, body=None, file=None):
    from scripted_library import library_problems, new_item
    builder = app.scripted_builder
    data = builder.snapshot()
    if kind is not None and kind not in SCRIPTED_KINDS:
        raise ToolError('kind は effect（効果）か trigger（条件）です。')
    kind = SCRIPTED_KINDS.get(kind)
    before = set(library_problems(data))
    row = _scripted_row(data, id, kind)
    created = row is None
    if created:
        row = new_item(kind or 'effect', id)
        data['items'].append(row)
    for key, value in (('name', name), ('body', body)):
        if value is not None:
            row[key] = str(value)
    if file is not None:
        data['file'] = str(file).strip()
    problems = [message for message in library_problems(data) if message not in before]
    if problems:
        raise ToolError(' / '.join(problems[:5]))
    index = data['items'].index(row)
    builder.restore(data)
    builder.selected = index
    builder.load_item(); builder.refresh_list()
    return dict(created=created, item=row, call=f'{id} = yes')


def tool_delete_scripted(app, id, kind=None):
    builder = app.scripted_builder
    data = builder.snapshot()
    if kind is not None and kind not in SCRIPTED_KINDS:
        raise ToolError('kind は effect（効果）か trigger（条件）です。')
    row = _scripted_row(data, id, SCRIPTED_KINDS.get(kind))
    if row is None:
        raise ToolError(f'Scripted {id} はありません。')
    data['items'].remove(row)
    builder.restore(data)
    from scripted_library import count_uses
    return dict(deleted=id, remaining=len(data['items']), still_called=count_uses(app._project_data(), id))


# --- AI strategy plans and the balance analysis ------------------------------------------------------

def _plan_text(key, value):
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, dict):
        return '\n'.join(f'{name} = {amount}' for name, amount in value.items())
    if isinstance(value, (list, tuple)):
        return '\n'.join(str(item) for item in value)
    return str(value)


def tool_list_ai_plans(app):
    return app.ai_builder.snapshot()


def tool_upsert_ai_plan(app, id, file=None, **fields):
    from ai_editor import PLAN_DEFAULTS, plan_problems
    builder = app.ai_builder
    data = builder.snapshot()
    unknown = set(fields) - set(PLAN_DEFAULTS)
    if unknown:
        raise ToolError('未対応の項目です: ' + ', '.join(sorted(unknown)) + '（使える項目: ' + ', '.join(PLAN_DEFAULTS) + '）')
    before = {message for _, message in plan_problems(data)}
    row = next((r for r in data['plans'] if r['id'] == id), None)
    created = row is None
    if created:
        row = dict(PLAN_DEFAULTS, id=id, tag=(app.ent_tag.get().strip().upper() or 'MYC'))
        data['plans'].append(row)
    row.update({key: _plan_text(key, value) for key, value in fields.items() if value is not None})
    row['id'], row['tag'] = id, row['tag'].strip().upper()
    if row['historical'] not in ('yes', 'no'):
        raise ToolError('historical は true / false で指定してください。')
    if file is not None:
        data['file'] = str(file).strip()
    known = {nf['id'] for nf in app.focuses}
    found = plan_problems(data, known)
    errors = [message for level, message in found if level == 'エラー' and message not in before]
    if errors:
        raise ToolError(' / '.join(errors[:5]))
    index = data['plans'].index(row)
    builder.restore(data)
    builder.selected = index
    builder.load_plan(); builder.refresh_plans()
    return dict(created=created, plan=row, warnings=[message for level, message in found if level == '警告' and (row['id'] in message)])


def tool_delete_ai_plan(app, id):
    builder = app.ai_builder
    data = builder.snapshot()
    row = next((r for r in data['plans'] if r['id'] == id), None)
    if row is None:
        raise ToolError(f'AI戦略プラン {id} はありません。')
    data['plans'].remove(row)
    builder.restore(data)
    return dict(deleted=id, remaining=len(data['plans']))


def tool_analyze_focus_tree(app):
    import math
    from nf_balance import analyse_app, describe
    result = analyse_app(app)
    def days(value):
        return None if value is None or value == math.inf else value
    return dict(
        summary=dict(result['summary'], rewards=describe(result['summary']['totals'])),
        branches=[[dict(id=o['id'], name=o['name'], focus_count=o['count'], days=o['days'], reward_score=o['score'], ai_share=o['ai_share'],
                        rewards=describe(o['totals']), focuses=o['focuses']) for o in options] for options in result['branches']],
        warnings=result['warnings'],
        focuses=[dict(id=r['id'], name=r['name'], days=r['days'], earliest_finish_day=days(r['reach_days']), reward_score=r['score'],
                      rewards=describe(r['totals'])) for r in result['focuses']])


MORE_TOOLS.update({
    'list_scripted': tool_list_scripted, 'upsert_scripted': tool_upsert_scripted, 'delete_scripted': tool_delete_scripted,
    'list_ai_plans': tool_list_ai_plans, 'upsert_ai_plan': tool_upsert_ai_plan, 'delete_ai_plan': tool_delete_ai_plan,
    'analyze_focus_tree': tool_analyze_focus_tree,
})


# --- Dynamic modifiers ---------------------------------------------------------------------------------

def _dynamic_summary(item):
    import dynamic_modifiers as dm
    return dict(item, calls=dm.call_codes(item), tooltips={change['key']: dm.tooltip_text(item, change) for change in item['changes']})


def tool_list_dynamic_modifiers(app):
    data = app.dynamic_builder.snapshot()
    return dict(file=data['file'], items=[_dynamic_summary(item) for item in data['items']])


def tool_upsert_dynamic_modifier(app, id, name=None, icon=None, enable=None, modifiers=None, changes=None, file=None):
    import dynamic_modifiers as dm
    builder = app.dynamic_builder
    data = builder.snapshot()
    before = set(dm.problems(data))
    item = next((row for row in data['items'] if row['id'] == id), None)
    created = item is None
    if created:
        item = dm.new_item(id)
        data['items'].append(item)
    for key, value in (('name', name), ('icon', icon), ('enable', enable)):
        if value is not None:
            item[key] = str(value)
    if modifiers is not None:
        rows = []
        for entry in modifiers:
            if not isinstance(entry, dict) or not entry.get('key'):
                raise ToolError('modifiers は {key, initial, label, percent, higher_is_good} の配列です（key は必須）。')
            row = dm.new_row(str(entry['key']), str(entry.get('initial', 0)))
            if entry.get('label') is not None:
                row['label'] = str(entry['label'])
            if entry.get('percent') is not None:
                row['percent'] = 'yes' if entry['percent'] else 'no'
            if entry.get('higher_is_good') is not None:
                row['good'] = 'up' if entry['higher_is_good'] else 'down'
            rows.append(row)
        item['rows'] = rows
    if changes is not None:
        rows = []
        for entry in changes:
            if not isinstance(entry, dict) or not entry.get('key') or not isinstance(entry.get('deltas'), dict):
                raise ToolError('changes は {key, name, deltas: {補正ID: 変化量}} の配列です。')
            unknown = set(entry['deltas']) - {row['key'] for row in item['rows']}
            if unknown:
                raise ToolError('deltas にこの補正にないIDがあります: ' + ', '.join(sorted(unknown)))
            rows.append(dict(key=str(entry['key']), name=str(entry.get('name', '')), deltas={str(k): str(v) for k, v in entry['deltas'].items()}))
        item['changes'] = rows
    if file is not None:
        data['file'] = str(file).strip()
    found = [message for message in dm.problems(data) if message not in before]
    if found:
        raise ToolError(' / '.join(found[:5]))
    index = data['items'].index(item)
    builder.restore(data)
    builder.selected = index
    builder.load(); builder.refresh()
    return dict(created=created, modifier=_dynamic_summary(item))


def tool_delete_dynamic_modifier(app, id):
    builder = app.dynamic_builder
    data = builder.snapshot()
    item = next((row for row in data['items'] if row['id'] == id), None)
    if item is None:
        raise ToolError(f'ダイナミックモディファイア {id} はありません。')
    data['items'].remove(item)
    builder.restore(data)
    return dict(deleted=id, remaining=len(data['items']))


MORE_TOOLS.update({
    'list_dynamic_modifiers': tool_list_dynamic_modifiers, 'upsert_dynamic_modifier': tool_upsert_dynamic_modifier,
    'delete_dynamic_modifier': tool_delete_dynamic_modifier,
})
