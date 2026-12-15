"""Loss-preserving event documents for the remake's event editor.

All public values are JSON-compatible dictionaries. Imported script is retained
with a baseline so changing one field does not flatten unfamiliar HOI4 blocks.
"""
from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation
import re

from hoi4modstudio import parse_script, node_value, localisation_text


EVENT_TYPES = ("country_event", "news_event")
EVENT_ID_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.[0-9]+\Z")
KEY_RE = re.compile(r"[A-Za-z0-9_@.:-]+\Z")
EVENT_STRINGS = ("id", "type", "title", "title_key", "desc", "desc_key", "picture", "trigger", "mtth", "immediate", "extra")
EVENT_BOOLS = ("is_triggered_only", "fire_only_once", "hidden")
OPTION_STRINGS = ("name", "name_key", "effects", "trigger", "ai_chance", "extra")
EVENT_KNOWN = {"id", "title", "desc", "picture", "is_triggered_only", "fire_only_once", "hidden", "trigger", "mean_time_to_happen", "immediate", "option"}
OPTION_KNOWN = {"name", "trigger", "ai_chance"}


def option_suffix(index):
    """a..z, aa..az etc., with no fixed option limit."""
    result = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        result = chr(97 + remainder) + result
    return result


def new_option(event_id, index=0):
    return dict(name="", name_key=f"{event_id}.{option_suffix(index)}", effects="", trigger="", ai_chance="factor = 100", extra="")


def new_event(events=(), namespace="my_namespace"):
    used = {event.get("id", "") for event in events}
    number = 1
    while f"{namespace}.{number}" in used:
        number += 1
    event_id = f"{namespace}.{number}"
    return dict(id=event_id, type="country_event", title="", title_key=f"{event_id}.t", desc="", desc_key=f"{event_id}.d", picture="GFX_report_event_generic_handshake", is_triggered_only=True, fire_only_once=False, hidden=False, trigger="", mtth="", immediate="", extra="", options=[new_option(event_id)])


def _raw(source, node):
    return source[node.start:node.end]


def _body(source, node):
    return source[node.value_start + 1:node.value_end - 1].strip() if node and node.value is None else ""


def _first(nodes, key):
    return next((node for node in nodes if node.key == key), None)


def _key(nodes, key, default=""):
    node = _first(nodes, key)
    if node and node.value is None:
        # Conditional titles/descriptions keep their complete original blocks;
        # expose their first text key so the corresponding translation can edit.
        return node_value(_first(node.children, "text"), default)
    return node_value(node, default)


def _without(source, start, end, nodes):
    cursor, parts = start, []
    for node in sorted(nodes, key=lambda item: item.start):
        parts.append(source[cursor:node.start])
        cursor = node.end
    parts.append(source[cursor:end])
    return "".join(parts).strip()


def _baseline(item, names):
    return {key: copy.deepcopy(item.get(key)) for key in names}


def _import_option(source, node, localisation):
    raw = _raw(source, node)
    root = parse_script(raw)[0]
    children = root.children
    key = _key(children, "name")
    item = dict(name=localisation.get(key, ""), name_key=key,
                effects=_without(raw, root.value_start + 1, root.end - 1, [child for child in children if child.key in OPTION_KNOWN]),
                trigger=_body(raw, _first(children, "trigger")),
                ai_chance=_body(raw, _first(children, "ai_chance")), extra="")
    item["_source"] = raw
    item["_baseline"] = _baseline(item, OPTION_STRINGS)
    return item


def import_events(source, localisation=None):
    """Import every country/news event and preserve other file-level statements."""
    localisation = localisation or {}
    source = source.lstrip("\ufeff")
    roots = parse_script(source)
    event_nodes = [node for node in roots if node.key in EVENT_TYPES and node.value is None]
    if not event_nodes:
        raise ValueError("country_event または news_event が見つかりません。")
    events = []
    for node in event_nodes:
        raw = _raw(source, node)
        root = parse_script(raw)[0]
        children = root.children
        event_id = _key(children, "id")
        title_key = _key(children, "title")
        desc_key = _key(children, "desc")
        item = dict(id=event_id, type=root.key,
                    title=localisation.get(title_key, ""), title_key=title_key,
                    desc=localisation.get(desc_key, ""), desc_key=desc_key,
                    picture=_key(children, "picture"),
                    is_triggered_only=_key(children, "is_triggered_only", "no").lower() == "yes",
                    fire_only_once=_key(children, "fire_only_once", "no").lower() == "yes",
                    hidden=_key(children, "hidden", "no").lower() == "yes",
                    trigger=_body(raw, _first(children, "trigger")),
                    mtth=_body(raw, _first(children, "mean_time_to_happen")),
                    immediate=_body(raw, _first(children, "immediate")),
                    extra="\n".join(_raw(raw, child) for child in children if child.key not in EVENT_KNOWN),
                    options=[_import_option(raw, child, localisation) for child in children if child.key == "option" and child.value is None])
        item["_source"] = raw
        item["_baseline"] = _baseline(item, EVENT_STRINGS + EVENT_BOOLS)
        item["_baseline"]["options"] = [option["_source"] for option in item["options"]]
        # Keep translations referenced only by conditional variants, without
        # manufacturing replacement text when no localisation was imported.
        keys = set()
        def collect_keys(nodes):
            for child in nodes:
                if child.key in ("text", "title", "desc", "name") and child.value is not None:
                    keys.add(node_value(child))
                collect_keys(child.children)
        collect_keys(children)
        item["_localisation"] = {key: localisation[key] for key in keys if key in localisation}
        events.append(item)
    return dict(events=events, preamble=_without(source, 0, len(source), event_nodes))


def _indent(text, prefix="\t"):
    return "\n".join(prefix + line if line else "" for line in str(text).splitlines())


def _block(key, body):
    return f"{key} = {{\n{_indent(body.strip())}\n}}" if body.strip() else ""


def _replace(source, edits):
    for start, end, replacement in sorted(edits, key=lambda edit: edit[0], reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def _patch(source, changes, extra_change=None, known=(), options=None, type_name=None):
    root = parse_script(source)[0]
    edits, additions = [], []
    for key, replacement in changes.items():
        matches = [node for node in root.children if node.key == key]
        if matches:
            edits.append((matches[0].start, matches[0].end, replacement))
            edits.extend((node.start, node.end, "") for node in matches[1:])
        elif replacement:
            additions.append(replacement)
    if extra_change is not None:
        edits.extend((node.start, node.end, "") for node in root.children if node.key not in known)
        if extra_change.strip():
            additions.append(extra_change.strip())
    if options is not None:
        previous = [node for node in root.children if node.key == "option" and node.value is None]
        for index, node in enumerate(previous):
            edits.append((node.start, node.end, options[index] if index < len(options) else ""))
        additions.extend(options[len(previous):])
    if additions:
        edits.append((root.end - 1, root.end - 1, "\n" + _indent("\n\n".join(additions)) + "\n"))
    if type_name and root.key != type_name:
        edits.append((root.start, root.value_start, f"{type_name} = "))
    return _replace(source, edits)


def export_option(option):
    source, baseline = option.get("_source"), option.get("_baseline", {})
    if source and baseline:
        changes = {}
        for field, key in (("name_key", "name"), ("trigger", "trigger"), ("ai_chance", "ai_chance")):
            value = option.get(field, "")
            if value != baseline.get(field, ""):
                changes[key] = f"name = {value}" if field == "name_key" and value else (_block(key, value) if field != "name_key" else "")
        changed_effects = any(option.get(field, "") != baseline.get(field, "") for field in ("effects", "extra"))
        extra = "\n".join(filter(None, (option.get("effects", ""), option.get("extra", "")))) if changed_effects else None
        return _patch(source, changes, extra_change=extra, known=OPTION_KNOWN)
    parts = [f"name = {option.get('name_key', '')}"]
    parts.extend(_block(key, option.get(field, "")) for field, key in (("trigger", "trigger"), ("ai_chance", "ai_chance")))
    parts.extend(option.get(field, "") for field in ("effects", "extra"))
    return "option = {\n" + _indent("\n\n".join(part for part in parts if part)) + "\n}"


def export_event(event):
    source, baseline = event.get("_source"), event.get("_baseline", {})
    options = [export_option(option) for option in event.get("options", [])]
    if source and baseline:
        changes = {}
        for field, key in (("id", "id"), ("title_key", "title"), ("desc_key", "desc"), ("picture", "picture")):
            value = event.get(field, "")
            if value != baseline.get(field, ""):
                original_nodes = parse_script(source)[0].children
                complex_nodes = [n for n in original_nodes if n.key == key and n.value is None]
                if complex_nodes and field in ('title_key', 'desc_key'):
                    replacements = []
                    for original in [n for n in original_nodes if n.key == key]:
                        raw = _raw(source, original)
                        old_key = baseline.get(field, '')
                        raw = re.sub(r'(?<![\w.])' + re.escape(old_key) + r'(?![\w.])', lambda _: value, raw) if old_key else raw
                        replacements.append(raw)
                    changes[key] = '\n'.join(replacements)
                    continue
                changes[key] = f"{key} = {value}" if value else ""
        for field in EVENT_BOOLS:
            if event.get(field, False) != baseline.get(field, False):
                changes[field] = f"{field} = {'yes' if event.get(field) else 'no'}"
        for field, key in (("trigger", "trigger"), ("mtth", "mean_time_to_happen"), ("immediate", "immediate")):
            if event.get(field, "") != baseline.get(field, ""):
                changes[key] = _block(key, event.get(field, ""))
        extra = event.get("extra", "") if event.get("extra", "") != baseline.get("extra", "") else None
        return _patch(source, changes, extra_change=extra, known=EVENT_KNOWN,
                      options=options if options != baseline.get("options", []) else None,
                      type_name=event.get("type", "country_event"))
    parts = [f"id = {event.get('id', '')}"]
    for field, key in (("title_key", "title"), ("desc_key", "desc"), ("picture", "picture")):
        if event.get(field):
            parts.append(f"{key} = {event[field]}")
    parts.append(f"is_triggered_only = {'yes' if event.get('is_triggered_only', True) else 'no'}")
    parts.extend(f"{key} = yes" for key in ("fire_only_once", "hidden") if event.get(key))
    parts.extend(_block(key, event.get(field, "")) for field, key in (("trigger", "trigger"), ("mtth", "mean_time_to_happen"), ("immediate", "immediate")))
    parts.append(event.get("extra", ""))
    parts.extend(options)
    return f"{event.get('type', 'country_event')} = {{\n" + _indent("\n\n".join(part for part in parts if part)) + "\n}"


def export_events(events, preamble=""):
    present = {node_value(node) for node in parse_script(preamble) if node.key == "add_namespace"}
    namespaces = []
    for event in events:
        event_id = event.get("id", "")
        if EVENT_ID_RE.fullmatch(event_id):
            namespace = event_id.rsplit(".", 1)[0]
            if namespace not in present:
                namespaces.append(f"add_namespace = {namespace}")
                present.add(namespace)
    parts = [preamble.strip(), "\n".join(namespaces)] + [export_event(event) for event in events]
    return "\n\n".join(part for part in parts if part) + "\n"


def _localisation_items(events):
    values = {}
    for event in events:
        values.update(event.get("_localisation", {}))
        for field, key_field in (("title", "title_key"), ("desc", "desc_key")):
            key, value = event.get(key_field, ""), event.get(field, "")
            # An unknown imported key must continue resolving through the game's
            # existing translation; writing a blank line would override it.
            imported_blank = event.get("_source") and not value and key not in event.get("_localisation", {}) and value == event.get("_baseline", {}).get(field, "")
            if key and not imported_blank:
                values[key] = value
        for option in event.get("options", []):
            key, value = option.get("name_key", ""), option.get("name", "")
            imported_blank = option.get("_source") and not value and key not in event.get("_localisation", {}) and value == option.get("_baseline", {}).get("name", "")
            if key and not imported_blank:
                values[key] = value
    return values


def export_localisation(events):
    lines = ["\ufeffl_japanese:"]
    for key, value in _localisation_items(events).items():
        lines.append(f' {key}:0 "{localisation_text(value)}"')
    return "\n".join(lines) + "\n"


def validate_event_project(snapshot):
    """Reject malformed JSON structures while allowing incomplete editor drafts."""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("events"), list):
        raise ValueError("イベントデータの形式が不正です。")
    if not isinstance(snapshot.get("preamble", ""), str):
        raise ValueError("イベントの共通スクリプトが文字列ではありません。")
    for key in ("selected", "selected_option"):
        if key in snapshot and (isinstance(snapshot[key], bool) or not isinstance(snapshot[key], int)):
            raise ValueError("イベントの選択位置が不正です。")
    for event in snapshot["events"]:
        if not isinstance(event, dict):
            raise ValueError("イベントがオブジェクトではありません。")
        for key in EVENT_STRINGS:
            if key in event and not isinstance(event[key], str):
                raise ValueError(f"イベントの {key} が文字列ではありません。")
        for key in EVENT_BOOLS:
            if key in event and not isinstance(event[key], bool):
                raise ValueError(f"イベントの {key} が真偽値ではありません。")
        if not isinstance(event.get("options", []), list):
            raise ValueError("イベントの選択肢がリストではありません。")
        for option in event.get("options", []):
            if not isinstance(option, dict) or any(key in option and not isinstance(option[key], str) for key in OPTION_STRINGS):
                raise ValueError("イベントの選択肢の形式が不正です。")
            _validate_internal(option, OPTION_STRINGS, ())
        _validate_internal(event, EVENT_STRINGS, EVENT_BOOLS)
        loc = event.get("_localisation", {})
        if not isinstance(loc, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in loc.items()):
            raise ValueError("イベントの翻訳データが不正です。")


def _validate_internal(item, strings, bools):
    if "_source" in item and not isinstance(item["_source"], str):
        raise ValueError("イベントの元スクリプトが不正です。")
    baseline = item.get("_baseline", {})
    if not isinstance(baseline, dict):
        raise ValueError("イベントの読込時データが不正です。")
    for key in strings:
        if key in baseline and not isinstance(baseline[key], str):
            raise ValueError("イベントの読込時フィールドが不正です。")
    for key in bools:
        if key in baseline and not isinstance(baseline[key], bool):
            raise ValueError("イベントの読込時設定が不正です。")
    if "options" in baseline and (not isinstance(baseline["options"], list) or any(not isinstance(value, str) for value in baseline["options"])):
        raise ValueError("イベントの読込時選択肢が不正です。")


def validate_events(events):
    issues, seen, translations = [], set(), {}
    def add(event_id, field, message, severity="error"):
        issues.append(dict(severity=severity, event_id=event_id, field=field, message=message))
    try:
        validate_event_project(dict(events=events))
    except ValueError as exc:
        add("", "events", str(exc))
        return issues
    for event in events:
        event_id = event.get("id", "")
        if not EVENT_ID_RE.fullmatch(event_id):
            add(event_id, "id", "IDは名前空間.番号（例: MY_events.1）の形式にしてください。")
        if event_id in seen:
            add(event_id, "id", "イベントIDが重複しています。")
        seen.add(event_id)
        if event.get("type", "country_event") not in EVENT_TYPES:
            add(event_id, "type", "イベント種別が不正です。")
        for key in ("title_key", "desc_key", "picture"):
            value = event.get(key, "")
            if value and not KEY_RE.fullmatch(value):
                add(event_id, key, "キーには空白、引用符、波括弧を含められません。")
        scripts = [(field, event.get(field, "")) for field in ("trigger", "mtth", "immediate", "extra")]
        if not event.get("hidden") and not event.get("options"):
            add(event_id, "options", "表示するイベントに選択肢がありません。", "warning")
        if not event.get("is_triggered_only", True) and not event.get("trigger"):
            add(event_id, "trigger", "自動発生イベントに発生条件が設定されていません。", "warning")
        option_keys = set()
        for index, option in enumerate(event.get("options", [])):
            prefix = f"options[{index}]"
            key = option.get("name_key", "")
            if not key or not KEY_RE.fullmatch(key):
                add(event_id, prefix + ".name_key", "選択肢の翻訳キーを設定してください。")
            elif key in option_keys:
                add(event_id, prefix + ".name_key", "選択肢の翻訳キーが重複しています。", "warning")
            option_keys.add(key)
            scripts.extend((prefix + "." + field, option.get(field, "")) for field in ("effects", "trigger", "ai_chance", "extra"))
        for field, script in scripts:
            try:
                nodes = parse_script(script)
            except ValueError as exc:
                add(event_id, field, str(exc))
                continue
            numeric_keys = {"days", "months", "years"} if field == "mtth" else {"factor", "base"} if field.endswith("ai_chance") else set()
            for node in nodes:
                if node.key in numeric_keys and node.value is not None:
                    value = node_value(node)
                    if value.startswith("@"):
                        continue
                    try:
                        number = Decimal(value)
                        if not number.is_finite() or number < 0:
                            raise InvalidOperation
                    except InvalidOperation:
                        add(event_id, field, f"{node.key} には0以上の数値を指定してください。")
        for field, key_field in (("title", "title_key"), ("desc", "desc_key")):
            key, value = event.get(key_field, ""), event.get(field, "")
            if key and key in translations and translations[key] != value:
                add(event_id, key_field, "同じ翻訳キーに異なる文章が設定されています。")
            if key:
                translations[key] = value
        for option in event.get("options", []):
            key, value = option.get("name_key", ""), option.get("name", "")
            if key and key in translations and translations[key] != value:
                add(event_id, "options", "同じ翻訳キーに異なる文章が設定されています。")
            if key:
                translations[key] = value
        try:
            parse_script(export_event(event))
        except (ValueError, IndexError, TypeError) as exc:
            add(event_id, "script", f"出力スクリプトを解析できません: {exc}")
    return issues


def _legacy_value(slot, letter, field):
    value = slot.get(f"ev_ent_opt_{letter}_{field}", "")
    if not value and letter == "a":
        old = "ev_ent_opt_name" if field == "name" else f"ev_ent_{field}"
        value = slot.get(old, "")
    return str(value or "").strip()


def _legacy_has_content(slot):
    ignored = {"ev_ent_ns", "ev_ent_pic", "ev_ent_opt_a_ai_factor", "ev_ent_opt_b_ai_factor", "ev_ent_ai_factor", "ev_var_triggered", "ev_var_enable_opt_b"}
    return (any(value for key, value in slot.items() if key not in ignored)
            or slot.get("ev_var_enable_opt_b", False)
            or slot.get("ev_var_triggered", True) is False
            or slot.get("ev_ent_ns", "my_namespace") not in ("", "my_namespace")
            or slot.get("ev_ent_pic", "GFX_report_event_generic_handshake") not in ("", "GFX_report_event_generic_handshake"))


def from_legacy_slots(slots, idea_slots=()):
    """Migrate populated five-slot projects without truncating custom effects."""
    restricted = {slot.get("id", "").strip() or f"my_idea_{index + 1}" for index, slot in enumerate(idea_slots) if slot.get("unavailable_if_puppet")}
    events = []
    for index, slot in enumerate(slots):
        if not _legacy_has_content(slot):
            continue
        namespace = slot.get("ev_ent_ns", "").strip() or "my_namespace"
        event_id = f"{namespace}.{slot.get('ev_id_suffix') or index + 1}"
        event = new_event(namespace=namespace)
        event.update(id=event_id, title_key=f"{event_id}.t", desc_key=f"{event_id}.d", title=slot.get("ev_ent_title", ""), desc=slot.get("ev_ent_desc", ""), picture=slot.get("ev_ent_pic") or "GFX_report_event_generic_handshake", is_triggered_only=slot.get("ev_var_triggered", True), extra=slot.get("ev_raw_extra", ""), options=[])
        for oi, letter in enumerate(("a", "b")):
            fields = {field: _legacy_value(slot, letter, field) for field in ("name", "ai_factor", "send_event_tag", "send_event_id", "target_tag", "core_state", "transfer_state", "puppet_tag", "pp", "idea", "stability", "war_support")}
            custom = slot.get(f"ev_txt_opt_{letter}_custom", "") or (slot.get("ev_txt_custom", "") if letter == "a" else "")
            if letter == "b" and not slot.get("ev_var_enable_opt_b") and not custom and not any(value for field, value in fields.items() if field != "ai_factor"):
                continue
            option = new_option(event_id, oi)
            option.update(name=fields["name"], ai_chance=f"factor = {fields['ai_factor']}" if fields["ai_factor"] else "")
            effects, target = [], []
            for field, effect in (("core_state", "add_state_core"), ("transfer_state", "transfer_state")):
                target.extend(f"{effect} = {value}" for value in re.split(r"[,\s]+", fields[field]) if value)
            if fields["puppet_tag"]:
                target.append(f"puppet = {fields['puppet_tag']}")
            if target:
                effects.append(_block(fields["target_tag"], "\n".join(target)) if fields["target_tag"] else "\n".join(target))
            if fields["send_event_id"]:
                call = f"country_event = {{ id = {fields['send_event_id']} }}"
                effects.append(_block(fields["send_event_tag"], call) if fields["send_event_tag"] else call)
            for field, effect in (("pp", "add_political_power"), ("idea", "add_ideas"), ("stability", "add_stability"), ("war_support", "add_war_support")):
                if fields[field]:
                    code = f"{effect} = {fields[field]}"
                    if field == "idea" and fields[field] in restricted:
                        code = _block("if", "limit = { is_subject = no }\n" + code)
                    effects.append(code)
            effects.append(custom)
            option["effects"] = "\n".join(effect for effect in effects if effect)
            event["options"].append(option)
        # Recognized blocks imported by the legacy editor lived in raw_extra.
        # Parse that result through the new model to expose those controls while
        # retaining original localisation and unknown statements.
        try:
            loc = {event["title_key"]: event["title"], event["desc_key"]: event["desc"]}
            loc.update({option["name_key"]: option["name"] for option in event["options"]})
            event = import_events(export_event(event), loc)["events"][0]
        except ValueError:
            # Draft custom script can be incomplete; migration must still save it.
            pass
        events.append(event)
    return events
