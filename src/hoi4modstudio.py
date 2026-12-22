from __future__ import annotations

import copy
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
import json
import math
import tempfile
import os
import shutil
from datetime import datetime
from pathlib import Path
import re
import bisect
import queue
import threading
import time
import subprocess
import struct
import zipfile
import hashlib
import fnmatch
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, simpledialog, colorchooser

REWARD_MAP = {
    "国名を変更": "country_name",
    "イデオロギー変更": "ideology_change",
    "国家イベント発生": "country_event",
    "戦争目標の獲得": "create_wargoal",
    "即時宣戦布告": "declare_war_on",
    "国民精神 (Idea) の追加": "add_ideas",
    "国民精神 (Idea) の削除": "remove_ideas",
    "国民精神 (Idea) の置き換え": "swap_ideas",
    "研究枠の追加": "add_research_slot",
    "政治力の獲得": "political_power",
    "指揮力の追加": "command_power",
    "人的資源の追加": "manpower",
    "陸軍経験値の追加": "army_experience",
    "海軍経験値の追加": "navy_experience",
    "空軍経験値の追加": "air_experience",
    "安定度の追加": "add_stability",
    "戦争協力度の追加": "add_war_support",
    "陣営の作成": "create_faction",
    "ドクトリンコスト軽減": "doctrine_bonus",
    "民需工場の追加": "industrial_complex",
    "軍需工場の追加": "arms_factory",
    "造船所の追加": "dockyard",
    "マップ外民需工場の追加": "industrial_complex ",
    "マップ外軍需工場の追加": "arms_factory ",
    "ダイナミックモディファイアの変更": "dynamic_modifier",
    "スーパーイベントを表示": "super_event",
    "カスタム (手動記述)": "custom",
}
REWARD_REV_MAP = {v: k for k, v in REWARD_MAP.items()}


EVENT_FIELDS = [
    "ev_ent_ns",
    "ev_ent_title",
    "ev_ent_desc",
    "ev_ent_pic",
    # Option A
    "ev_ent_opt_a_name",
    "ev_ent_opt_a_ai_factor",
    "ev_ent_opt_a_target_tag",
    "ev_ent_opt_a_send_event_tag",
    "ev_ent_opt_a_send_event_id",
    "ev_ent_opt_a_core_state",
    "ev_ent_opt_a_transfer_state",
    "ev_ent_opt_a_puppet_tag",
    "ev_ent_opt_a_pp",
    "ev_ent_opt_a_idea",
    "ev_ent_opt_a_stability",
    "ev_ent_opt_a_war_support",
    # Option B
    "ev_ent_opt_b_name",
    "ev_ent_opt_b_ai_factor",
    "ev_ent_opt_b_target_tag",
    "ev_ent_opt_b_send_event_tag",
    "ev_ent_opt_b_send_event_id",
    "ev_ent_opt_b_core_state",
    "ev_ent_opt_b_transfer_state",
    "ev_ent_opt_b_puppet_tag",
    "ev_ent_opt_b_pp",
    "ev_ent_opt_b_idea",
    "ev_ent_opt_b_stability",
    "ev_ent_opt_b_war_support",
]



COUNTRY_DEFAULTS = {
    "country_name": "カスタム国家", "country_adjective": "カスタム国家",
    "name_fascism": "", "name_neutrality": "", "name_democratic": "", "name_communism": "",
    "tag": "MYC", "filename": "CustomNation", "capital": "5",
    "research_slots": "4", "stability": "0.60", "war_support": "0.60",
    "ruling_party": "fascism", "last_election": "1936.1.1",
    "election_frequency": "48", "elections_allowed": "no",
    "fascism": "50", "neutrality": "20", "democratic": "20", "communism": "10",
    "leader_name": "Alexander Kaiser", "leader_desc": "POLITICS_MYC_ALEXANDER_KAISER_DESC",
    "leader_picture": "GFX_portrait_GER_adolf_hitler", "leader_expire": "1965.1.1",
    "leader_ideology": "nazism", "leader_traits": "dictator popular_figure",
    "graphical_culture": "western_european_gfx",
    "graphical_culture_2d": "western_european_gfx", "color": "60 110 180",
    "subject_mode": "none", "overlord_tag": "", "subject_tags": "", "autonomy_state": "autonomy_puppet", "freedom_level": "",
    "faction_mode": "none", "faction_leader_tag": "", "faction_name": "", "faction_id": "",
    "faction_members": "", "faction_format": "modern",
    "economic_law": "", "conscription_law": "", "initial_ideas": "", "flag_source": "", "start_dates": "",
    "technologies": """# 歩兵・支援中隊
infantry_weapons = 1  # 歩兵武器
infantry_weapons1 = 1  # 歩兵装備 I
tech_support = 1  # 支援装備
tech_engineers = 1  # 工兵中隊 I
tech_recon = 1  # 偵察中隊 I
motorised_infantry = 1  # 自動車化歩兵
# 砲兵
gw_artillery = 1  # 牽引式野戦砲
interwar_artillery = 1  # 戦間期型大砲
interwar_antiair = 1  # 対空砲
# 装甲
gw_tanks = 1  # 前大戦型戦車
basic_light_tank = 1  # 軽戦車 I
improved_light_tank = 1  # 軽戦車 II
# 空軍
early_fighter = 1  # 戦間期型戦闘機
fighter1 = 1  # 戦闘機 I
tactical_bomber1 = 1  # 戦術爆撃機 I
strategic_bomber1 = 1  # 戦略爆撃機 I
naval_bomber1 = 1  # 対艦攻撃機 I
# 海軍
early_submarine = 1  # 潜水艦 I
basic_submarine = 1  # 潜水艦 II
early_destroyer = 1  # 駆逐艦 I
basic_destroyer = 1  # 駆逐艦 II
early_light_cruiser = 1  # 軽巡洋艦 I
basic_light_cruiser = 1  # 軽巡洋艦 II
early_heavy_cruiser = 1  # 重巡洋艦 I
early_battleship = 1  # 戦艦 I
# 産業・電子工学
basic_machine_tools = 1  # 基本型工作機械
improved_machine_tools = 1  # 改良型工作機械
construction1 = 1  # 建築 I
construction2 = 1  # 建築 II
dispersed_industry = 1  # 分散工業 I
dispersed_industry2 = 1  # 分散工業 II
electronic_mechanical_engineering = 1  # 電子機械工学
radio = 1  # 無線""",
}

COUNTRY_CHOICE_LABELS = {
    "economic_law": {"": "指定しない", "civilian_economy": "民間経済", "low_economic_mobilisation": "早期動員", "partial_economic_mobilisation": "部分動員", "war_economy": "戦時経済", "tot_economic_mobilisation": "総動員"},
    "conscription_law": {"": "指定しない", "disarmed_nation": "武装解除国家", "volunteer_only": "志願兵のみ", "limited_conscription": "限定的徴兵", "extensive_conscription": "広範な徴兵", "service_by_requirement": "無制限徴兵", "all_adults_serve": "成人全員徴兵", "scraping_the_barrel": "根こそぎ動員"},
    "ruling_party": {"fascism": "ファシズム", "neutrality": "中道", "democratic": "民主主義", "communism": "共産主義"},
    "elections_allowed": {"no": "許可しない", "yes": "許可する"},
    "subject_mode": {"none": "設定しない（独立国）", "puppet": "他国の傀儡国にする", "overlord": "自国を宗主国にする"},
    "autonomy_state": {"autonomy_integrated_puppet": "統合傀儡国", "autonomy_puppet": "傀儡国",
                       "autonomy_colony": "植民地", "autonomy_dominion": "自治領",
                       "autonomy_satellite": "衛星国", "autonomy_reichsprotectorate": "国家保護領",
                       "autonomy_reichskommissariat": "国家弁務官区"},
    "faction_mode": {"none": "設定しない", "join": "既存陣営に参加", "create": "新しい陣営を作成"},
    "faction_format": {"modern": "現行方式（陣営テンプレート）", "legacy": "旧方式（create_faction）"},
}



class CountryInputError(ValueError):
    def __init__(self, message, fields=()):
        super().__init__(message)
        self.fields = (fields,) if isinstance(fields, str) else tuple(fields)


def country_configuration_warnings(values):
    """Warn about known vanilla ideology families without rejecting Mod IDs."""
    families = {
        "democratic": "conservatism liberalism socialism populism",
        "communism": "marxism leninism stalinism anti_revisionism anarchist_communism buddhist_socialism",
        "fascism": "nazism gen_nazism fascism_ideology falangism rexism emperor_fascism",
        "neutrality": "despotism oligarchism anarchism moderatism centrism japan_militarism_ideology",
    }
    ideology = str(values.get("leader_ideology", "")).strip()
    family = next((key for key, ids in families.items() if ideology in ids.split()), None)
    ruling = str(values.get("ruling_party", "")).strip()
    if family and ruling in families and family != ruling:
        labels = COUNTRY_CHOICE_LABELS["ruling_party"]
        return [f"指導者の {ideology} は{labels[family]}系です。与党は{labels[ruling]}のため、意図した設定か確認してください。"]
    return []


def country_export_conflicts(root, tag, files):
    """Reject ambiguous country histories and definitions shared by other tags."""
    root = Path(root)
    tag = str(tag).strip().upper()
    destinations = {(root / path).resolve() for path in files}
    definitions = {str(Path(path).as_posix())[len("common/"):].casefold()
                   for path in files if str(path).replace("\\", "/").startswith("common/countries/")}
    conflicts = []
    history = root / "history" / "countries"
    if history.is_dir():
        for path in sorted(history.glob("*.txt")):
            if re.match(rf"^{re.escape(tag)}(?:\s|-|$)", path.stem, re.IGNORECASE) and path.resolve() not in destinations:
                conflicts.append(f"同じ国家タグの履歴が存在します: {path.relative_to(root)}")
    registrations = root / "common" / "country_tags"
    if registrations.is_dir():
        own_registration = (root / f"common/country_tags/zz_{tag}_tags.txt").resolve()
        for path in sorted(registrations.glob("*.txt")):
            try:
                nodes = parse_script(path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, ValueError, RecursionError):
                continue
            for node in nodes:
                if not node.key or node.value is None:
                    continue
                registered_tag = node.key.upper()
                if registered_tag == tag and path.resolve() != own_registration:
                    conflicts.append(f"国家タグ {tag} は別のファイルに登録済みです: {path.relative_to(root)}")
                definition = node_value(node).replace("\\", "/").casefold()
                if registered_tag != tag and definition in definitions:
                    conflicts.append(f"国家定義 {node_value(node)} は {registered_tag} も使用しています: {path.relative_to(root)}")
    return list(dict.fromkeys(conflicts))


def country_output_files(values, characters=(), installations=None, division=None):
    """Every file one country exports: build_country_files plus recruit_character lines for its characters, the
    installed country leader and its initial divisions (set_oob). Raises ValueError like build_country_files."""
    files = build_country_files(values)
    tag = str(values.get("tag", "")).strip().upper()
    history = next((path for path in files if path.startswith("history/countries/")), None)
    rows = [row for row in characters if str(row.get("tag", "")).upper() == tag]
    if history and rows:
        files[history], _ = append_character_recruits(files[history], [row["id"] for row in rows])
        installed = (installations or {}).get(tag)
        if installed:
            from character_editor import patch_character_history
            files[history], _ = patch_character_history(files[history], rows, installed, change_ruling=True)
    if history and division:
        from division_builder import build_oob
        generated = build_oob(tag, division)
        if generated:
            path, source, oob_id = generated
            files[history] = files[history].rstrip() + f'\n\n# 初期師団\nset_oob = "{oob_id}"\n'
            files[path] = source
        from naval_builder import build_navy
        navy = build_navy(tag, division)
        if navy:
            variants, path, source, oob_id = navy
            if variants:
                files[history] = files[history].rstrip() + '\n\n' + variants + '\n'
            if path:
                files[history] = files[history].rstrip() + f'\n\n# 初期海軍\nif = {{\n\tlimit = {{ has_dlc = "Man the Guns" }}\n\tset_naval_oob = "{oob_id}"\n}}\n'
                files[path] = source
    return files


def build_country_files(values):
    """Validate country settings and return scripts plus Japanese localisation."""
    d = {k: str(values.get(k, v)).strip() for k, v in COUNTRY_DEFAULTS.items()}
    d["tag"] = d["tag"].upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9]{2}", d["tag"]):
        raise CountryInputError("国家タグは先頭が英字の英数字3文字にしてください（例: MYC）。", "tag")
    for law in ('economic_law','conscription_law'):
        if d[law] not in COUNTRY_CHOICE_LABELS[law]:raise CountryInputError('法律は表示された候補から選択してください。',law)
    idea_ids=[part for part in re.split(r'[,\s]+',d['initial_ideas']) if part]
    if any(not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',ident) for ident in idea_ids):raise CountryInputError('初期国民精神はIDを空白・カンマ区切りで指定してください。','initial_ideas')
    known_laws=set(COUNTRY_CHOICE_LABELS['economic_law']) | set(COUNTRY_CHOICE_LABELS['conscription_law'])
    if any(ident in known_laws for ident in idea_ids):raise CountryInputError('法律は経済法・徴兵法の欄で設定してください。','initial_ideas')
    initial_ideas=list(dict.fromkeys(filter(None,[d['economic_law'],d['conscription_law'],*idea_ids])))
    ideas_code=('# 初期経済法・徴兵法・国民精神\nadd_ideas = { '+ ' '.join(initial_ideas)+' }\n\n') if initial_ideas else ''
    if d["subject_mode"] not in {"none", "puppet", "overlord"}:
        raise CountryInputError("傀儡国の設定を選択してください。", "subject_mode")
    if d["faction_mode"] not in {"none", "join", "create"}:
        raise CountryInputError("陣営の設定を選択してください。", "faction_mode")
    def other_tag(value, field, label):
        value = value.upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9]{2}", value) or value == d["tag"]:
            raise CountryInputError(f"{label}には自国以外の英数字3文字の国家タグを指定してください。", field)
        return value
    subject_code = ""
    faction_code = ""
    faction_template = None
    if d["subject_mode"] in {"puppet", "overlord"}:
        if d["subject_mode"] == "puppet":
            d["overlord_tag"] = other_tag(d["overlord_tag"], "overlord_tag", "宗主国")
            subjects = [d["tag"]]
        else:
            subjects = list(dict.fromkeys(other_tag(tag, "subject_tags", "傀儡国") for tag in re.split(r"[,\s]+", d["subject_tags"]) if tag))
            if not subjects:
                raise CountryInputError("自国の傀儡国にする国家タグを入力してください。", "subject_tags")
        if d["autonomy_state"] not in COUNTRY_CHOICE_LABELS["autonomy_state"]:
            raise CountryInputError("自治段階を選択してください。", "autonomy_state")
        freedom = ""
        if d["freedom_level"]:
            try:
                value = float(d["freedom_level"])
                if not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError()
            except ValueError:
                raise CountryInputError("自治度は0～1で指定してください。空欄ならゲームの既定値を使います。", "freedom_level") from None
            freedom = f"\t\tfreedom_level = {format(value, '.12g')}\n"
        effects = "".join(f"\tset_autonomy = {{\n\t\ttarget = {tag}\n\t\tautonomous_state = {d['autonomy_state']}\n{freedom}\t\tend_wars = no\n\t}}\n" for tag in subjects)
        if d["subject_mode"] == "puppet":
            subject_code = f"# 宗主国・自治段階（政治設定より前に適用）\n{d['overlord_tag']} = {{\n{effects}}}\n\n"
        else:
            subject_code = "# 自国の傀儡国・自治段階\n" + "\n".join(line[1:] if line.startswith("\t") else line for line in effects.splitlines()) + "\n\n"
    if d["faction_mode"] == "join":
        d["faction_leader_tag"] = other_tag(d["faction_leader_tag"], "faction_leader_tag", "陣営盟主")
        faction_code = f"\n# 既存陣営への参加\n{d['faction_leader_tag']} = {{\n\tadd_to_faction = {d['tag']}\n}}\n"
    elif d["faction_mode"] == "create":
        if d["subject_mode"] == "puppet":
            raise CountryInputError("傀儡国は新しい陣営の盟主にできません。既存陣営への参加を選んでください。", ("subject_mode", "faction_mode"))
        if not d["faction_name"]:
            raise CountryInputError("新しい陣営の表示名を入力してください。", "faction_name")
        if d["faction_format"] not in {"modern", "legacy"}:
            raise CountryInputError("陣営の出力形式を選択してください。", "faction_format")
        d["faction_id"] = d["faction_id"] or f"{d['tag']}_custom_faction"
        if not re.fullmatch(r"[A-Za-z0-9_]+", d["faction_id"]):
            raise CountryInputError("陣営IDは英数字とアンダースコアで指定してください。", "faction_id")
        country_keys = {d["tag"] + suffix for suffix in ("", "_DEF", "_ADJ", "_fascism", "_fascism_DEF", "_fascism_ADJ", "_neutrality", "_neutrality_DEF", "_neutrality_ADJ", "_democratic", "_democratic_DEF", "_democratic_ADJ", "_communism", "_communism_DEF", "_communism_ADJ")}
        if d["faction_id"] in country_keys:
            raise CountryInputError("陣営IDが国家名の翻訳キーと重複しています。別のIDを指定してください。", "faction_id")
        members = list(dict.fromkeys(other_tag(tag, "faction_members", "加盟国") for tag in re.split(r"[,\s]+", d["faction_members"]) if tag))
        if d["faction_format"] == "modern":
            template_id = "faction_template_" + d["faction_id"]
            faction_code = f"\n# 新しい陣営の作成\ncreate_faction_from_template = {template_id}\n"
            faction_template = (f"{template_id} = {{\n\tname = {d['faction_id']}\n"
                                "\ticon = GFX_faction_logo_generic\n\tvisible = { always = no }\n"
                                "\tavailable = { always = yes }\n}\n")
        else:
            faction_code = f"\n# 新しい陣営の作成（旧方式）\ncreate_faction = {d['faction_id']}\n"
        faction_code += "".join(f"add_to_faction = {tag}\n" for tag in members)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", d["filename"]):
        raise CountryInputError("国家ファイル名は英数字・ハイフン・アンダースコアで指定してください（拡張子不要）。", "filename")
    if d["filename"].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        raise CountryInputError("Windowsの予約名は国家ファイル名に使えません。", "filename")
    for key, label in (("capital", "首都の州ID"), ("research_slots", "研究スロット数"), ("election_frequency", "選挙間隔")):
        if not re.fullmatch(r"[0-9]+", d[key]) or int(d[key]) < 1:
            raise CountryInputError(f"{label}には1以上の整数を入力してください。", key)
    for key, label in (("stability", "安定度"), ("war_support", "戦争協力度")):
        raw = d[key]
        try:
            if not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)\s*%?", raw):
                raise ValueError()
            percentage = raw.endswith("%")
            value = float(raw[:-1].strip() if percentage else raw) / (100 if percentage else 1)
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError()
            d[key] = format(value, ".12g")
        except ValueError:
            raise CountryInputError(f"{label}は0～1、または0～100%で指定してください（例: 0.60 / 60%）。", key) from None
    parties = ("fascism", "neutrality", "democratic", "communism")
    if d["ruling_party"] not in parties or d["elections_allowed"] not in ("yes", "no"):
        raise CountryInputError("与党または選挙の設定が不正です。", ("ruling_party", "elections_allowed"))
    if any(not re.fullmatch(r"[0-9]+", d[k]) or not 0 <= int(d[k]) <= 100 for k in parties):
        raise CountryInputError("各党の支持率は0～100の整数で指定してください。", parties)
    if sum(int(d[k]) for k in parties) != 100:
        raise CountryInputError("支持率の合計を100にしてください。", parties)
    for key in ("last_election", "leader_expire"):
        try:
            year, month, day = map(int, d[key].split("."))
            date(year, month, day)
        except ValueError:
            raise CountryInputError("日付は有効な年月日を1936.1.1の形式で指定してください。", key) from None
    for key in ("graphical_culture", "graphical_culture_2d", "leader_ideology"):
        if not re.fullmatch(r"[A-Za-z0-9_]+", d[key]):
            raise CountryInputError(f"{key}には英数字とアンダースコアのIDを指定してください。", key)
    if d["flag_source"] and not re.fullmatch(r"[A-Z][A-Z0-9]{2}", d["flag_source"].upper()):
        raise CountryInputError("国旗に使う国は大文字3文字のタグで指定してください（例: GER）。空欄なら国旗を自分で用意します。", "flag_source")
    for trait in d["leader_traits"].split():
        if not re.fullmatch(r"[A-Za-z0-9_]+", trait):
            raise CountryInputError("指導者の特性はIDを空白区切りで指定してください。", "leader_traits")
    rgb = d["color"].split()
    if len(rgb) != 3 or any(not v.isascii() or not v.isdigit() or not 0 <= int(v) <= 255 for v in rgb):
        raise CountryInputError("国家色は0～255のRGB値を3つ指定してください（例: 60 110 180）。", "color")
    seen_technologies = set()
    for number, line in enumerate(d["technologies"].splitlines(), 1):
        content = line.split("#", 1)[0].strip()
        if content and not re.fullmatch(r"[A-Za-z0-9_]+\s*=\s*[01]", content):
            raise CountryInputError(f"初期技術の{number}行目を「技術ID = 1」の形式にしてください。", "technologies")
        if content:
            technology = content.split("=", 1)[0].strip()
            if technology in seen_technologies:
                raise CountryInputError(f"初期技術の{number}行目で {technology} が重複しています。", "technologies")
            seen_technologies.add(technology)

    def quoted(key):
        value = d[key]
        if not value or any(c in value for c in ('"', '\\', '\n', '\r')):
            raise CountryInputError(f"{key}は空欄・引用符・改行・バックスラッシュを含めず入力してください。", key)
        return '"' + value + '"'

    techs = "\n".join("\t" + line for line in d["technologies"].splitlines())
    popularity = "\n".join(f"\t{k} = {d[k]}" for k in parties)
    history = f"""capital = {d['capital']}

# 初期研究スロット・安定度・戦争協力度
set_research_slots = {d['research_slots']}
set_stability = {d['stability']}
set_war_support = {d['war_support']}

{subject_code}{ideas_code}# 初期政治体制・支持率
set_politics = {{
\truling_party = {d['ruling_party']}
\tlast_election = {quoted('last_election')}
\telection_frequency = {d['election_frequency']}
\telections_allowed = {d['elections_allowed']}
}}

set_popularities = {{
{popularity}
}}

# 初期研究技術
set_technology = {{
{techs}
}}

# 国家指導者
create_country_leader = {{
\tname = {quoted('leader_name')}
\tdesc = {quoted('leader_desc')}
\tpicture = {quoted('leader_picture')}
\texpire = {quoted('leader_expire')}
\tideology = {d['leader_ideology']}
\ttraits = {{ {d['leader_traits']} }}
}}
"""
    history += faction_code
    if d["start_dates"]:
        from start_dates import build_blocks
        try:
            history += build_blocks(d["start_dates"])
        except ValueError as exc:
            raise CountryInputError(str(exc), "start_dates") from None
    files = {
        f"history/countries/{d['tag']} - {d['filename']}.txt": history,
        f"common/country_tags/zz_{d['tag']}_tags.txt": f'{d["tag"]} = "countries/{d["filename"]}.txt"\n',
        f"common/countries/{d['filename']}.txt": (
            f"graphical_culture = {d['graphical_culture']}\n"
            f"graphical_culture_2d = {d['graphical_culture_2d']}\n\n"
            f"color = {{ {' '.join(rgb)} }}\n"
        ),
    }
    if not d["country_name"]:
        raise CountryInputError("国家の表示名を入力してください。", "country_name")
    def loc_text(value):
        return value.replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    lines = ["l_japanese:"]
    adjective = d["country_adjective"] or d["country_name"]
    for ideology in ("", *parties):
        key = d["tag"] + ("_" + ideology if ideology else "")
        name = d.get("name_" + ideology) or d["country_name"]
        for suffix, value in (("", name), ("_DEF", name), ("_ADJ", adjective)):
            lines.append(f' {key}{suffix}:0 "{loc_text(value)}"')
    if d["faction_mode"] == "create":
        lines.append(f' {d["faction_id"]}:0 "{loc_text(d["faction_name"])}"')
    files[f"localisation/japanese/{d['tag']}_countries_l_japanese.yml"] = "\n".join(lines) + "\n"
    if faction_template is not None:
        files[f"common/factions/templates/zz_{d['tag']}_faction.txt"] = faction_template
    return files


class CheckboxListFrame(ttk.Frame):

    def __init__(self, parent, height=120, **kwargs):
        super().__init__(parent, **kwargs)
        self.canvas = tk.Canvas(
            self, height=height, highlightthickness=0, bd=1, relief=tk.SOLID
        )
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview
        )
        self.scroll_frame = ttk.Frame(self.canvas)

        self.scroll_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            ),
        )
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.scroll_frame, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self.vars = {}
        self.checkbuttons = {}
        self._order = []      # every item, in list order (packed unless hidden)
        self._hidden = None   # the item being edited: not offered as its own prerequisite / exclusive

    def _on_canvas_configure(self, event):
        self.canvas.itemconfig(self.canvas_window, width=event.width)

    def _pack(self, item_id, before=None):
        options = dict(anchor="w", padx=5, pady=2, fill=tk.X)
        if before is not None:
            options["before"] = before
        self.checkbuttons[item_id].pack(**options)

    def set_items(self, items, current_id=None):
        # Called after every change of the NF tree, so only what changed is touched (with hundreds of NFs, rebuilding
        # every check box each time made selecting or adding an NF slow). Items that still exist keep their checks;
        # otherwise the next save of the NF form would quietly drop its prerequisites/exclusives.
        items = list(dict.fromkeys(items))
        wanted = set(items)
        for item_id in [i for i in self._order if i not in wanted]:
            self.checkbuttons.pop(item_id).destroy()
            del self.vars[item_id]
        old = [i for i in self._order if i in wanted]
        # repack only from the first place where the order differs (adding an NF at the end packs just the new one)
        first = next((k for k, (a, b) in enumerate(zip(old, items)) if a != b), min(len(old), len(items)))
        for item_id in old[first:]:
            if item_id != self._hidden:
                self.checkbuttons[item_id].pack_forget()
        for item_id in items[first:]:
            if item_id not in self.checkbuttons:
                self.vars[item_id] = tk.BooleanVar(value=False)
                self.checkbuttons[item_id] = ttk.Checkbutton(self.scroll_frame, text=item_id, variable=self.vars[item_id])
            if item_id != self._hidden:
                self._pack(item_id)
        self._order = items
        hidden = current_id if current_id in wanted else None
        if hidden != self._hidden:
            if self._hidden in self.checkbuttons:  # the item edited before is offered again, unchecked, in its place
                self.vars[self._hidden].set(False)
                position = self._order.index(self._hidden)
                after = next((i for i in self._order[position + 1:] if i != hidden), None)
                self._pack(self._hidden, self.checkbuttons[after] if after else None)
            if hidden is not None:
                self.checkbuttons[hidden].pack_forget()
            self._hidden = hidden

    def get_selected(self):
        return [item_id for item_id in self._order if item_id != self._hidden and self.vars[item_id].get()]

    def set_selected(self, selected_items):
        for item_id, var in self.vars.items():
            var.set(item_id in selected_items)

    def select_all(self):
        for var in self.vars.values():
            var.set(True)

    def clear_selection(self):
        for var in self.vars.values():
            var.set(False)

    def apply_bg(self, bg_color):
        self.canvas.config(bg=bg_color)


# National-spirit modifier names from older versions that HOI4 does not know → the names the game uses.
IDEA_MODIFIER_RENAMES = {
    "max_naval_invasion_capacity": "naval_invasion_capacity",
    "naval_invasion_preparation": "invasion_preparation",
}

TOKEN_RE = re.compile(r'#[^\r\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}=#]+')


@dataclass
class Node:
    key: str | None
    start: int
    end: int
    value_start: int
    value_end: int
    value: str | None = None
    children: list["Node"] = field(default_factory=list)


COLOR_SPACES = {"rgb", "hsv", "hsv360"}


def parse_script(text: str) -> list[Node]:
    """Parse enough Paradox script structure to safely edit named blocks."""
    # An incomplete quoted string must never be treated as editable bare tokens.
    in_string = escaped = comment = False
    for char in text:
        if comment:
            comment = char not in "\r\n"
        elif in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == "#":
            comment = True
        elif char == '"':
            in_string = True
    if in_string:
        raise ValueError("文字列を閉じる引用符がありません。")
    tokens = [m for m in TOKEN_RE.finditer(text) if not m.group().startswith("#")]

    def error(message, offset):
        """A ValueError that says on which line the problem is."""
        return ValueError(f"{text.count(chr(10), 0, offset) + 1}行目：{message}")

    def parse_block(index: int, opening: bool):
        children = []
        if opening:
            if index >= len(tokens) or tokens[index].group() != "{":
                raise error("開始波括弧がありません。", tokens[index].start() if index < len(tokens) else len(text))
            index += 1
        while index < len(tokens):
            if tokens[index].group() == "}":
                if not opening:
                    raise error("対応しない閉じ波括弧があります。", tokens[index].start())
                return children, index + 1, tokens[index].end()
            first = tokens[index]
            if first.group() == "{" and opening:
                # a list of blocks: milestones = { { ... } { ... } } (medals, doctrines, script constants)
                nested, index, end = parse_block(index, True)
                children.append(Node(None, first.start(), end, first.start(), end, None, nested))
                continue
            if first.group() in ("{", "="):
                raise error("キーのない構文を解析できません（名前のない { や = があります）。", first.start())
            key = first.group().strip('"')
            index += 1
            if index >= len(tokens) or tokens[index].group() != "=":
                # Bare province IDs and state list values are legal in HOI4.
                children.append(Node(None, first.start(), first.end(), first.start(), first.end(), first.group()))
                continue
            index += 1
            if index >= len(tokens):
                raise error(f"{key} の値がありません。", first.start())
            value_token = tokens[index]
            if value_token.group().casefold() in COLOR_SPACES and index + 1 < len(tokens) and tokens[index + 1].group() == "{":
                # color = rgb { 1 2 3 } / hsv { ... } / hsv360 { ... }: a colour block, legal in HOI4
                nested, index, end = parse_block(index + 1, True)
                children.append(Node(key, first.start(), end, value_token.start(), end, None, nested))
            elif value_token.group() == "{":
                nested, index, end = parse_block(index, True)
                children.append(Node(key, first.start(), end, value_token.start(), end, None, nested))
            else:
                if value_token.group() in ("}", "="):
                    raise error(f"{key} の値が不正です。", value_token.start())
                children.append(Node(key, first.start(), value_token.end(), value_token.start(), value_token.end(), value_token.group()))
                index += 1
        if opening:
            raise error("閉じ波括弧がありません（{ と } の数が合っていません）。", len(text))
        return children, index, len(text)

    result, _, _ = parse_block(0, False)
    return result








def node_value(node: Node | None, default="") -> str:
    if node is None or node.value is None:
        return default
    value = node.value
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = re.sub(r"\\(.)", r"\1", value[1:-1])
    return value


def node_map(nodes: list[Node]) -> dict[str, Node]:
    return {node.key: node for node in nodes if node.key is not None}








def find_node(nodes: list[Node], key: str) -> Node | None:
    return next((node for node in nodes if node.key == key), None)


def scalar(nodes: list[Node], key: str, default: str = "") -> str:
    return node_value(find_node(nodes, key), default)


def block_nodes(nodes: list[Node], key: str) -> list[Node]:
    node = find_node(nodes, key)
    return node.children if node else []


def quoted(value: str) -> str:
    if any(char in value for char in ('"', "\\", "\r", "\n")):
        raise ValueError("引用符、バックスラッシュ、改行は値に使えません。")
    return f'"{value}"' if value and re.search(r"\s", value) else value


def patch_state_block(source, parent, changes):
    """Patch named properties individually, retaining unknown fields and dated history."""
    edits = []

    def statement(key, value):
        if value is None:
            return ""
        if isinstance(value, dict):
            content = "\n".join(statement(k, v) for k, v in value.items() if v is not None)
            return f"{key} = {{\n{content}\n}}"
        if isinstance(value, list):
            return "\n".join(f"{key} = {v}" for v in value)
        return f"{key} = {value}"

    def visit(node, updates):
        additions = []
        for key, value in updates.items():
            matches = [child for child in node.children if child.key == key]
            if isinstance(value, dict) and matches and matches[0].value is None:
                visit(matches[0], value)
                continue
            replacement = statement(key, value)
            if matches:
                edits.append((matches[0].start, matches[0].end, replacement))
                for duplicate in matches[1:]:
                    edits.append((duplicate.start, duplicate.end, ""))
            elif replacement:
                additions.append(replacement)
        if additions:
            edits.append((node.end - 1, node.end - 1, "\n" + "\n".join(additions) + "\n"))

    visit(parent, changes)
    for start, end, replacement in sorted(edits, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def patch_state_ownership(source: str, owner: str = "", core: str = "") -> str:
    """Edit only direct history ownership entries in one HOI4 state file."""
    state = find_node(parse_script(source), "state")
    if state is None or state.value is not None:
        raise ValueError("state = { ... } が見つかりません。")
    history = find_node(state.children, "history")
    if history is not None and history.value is not None:
        raise ValueError("history ブロックを読み取れません。")
    newline = "\r\n" if "\r\n" in source else "\n"
    edits = []

    def indent_of(node):
        start = source.rfind("\n", 0, node.start) + 1
        return re.match(r"[ \t]*", source[start:node.start]).group()

    def insert_lines(node, lines):
        close = node.end - 1
        start = source.rfind("\n", 0, close) + 1
        if not source[start:close].strip():
            edits.append((start, start, "".join(line + newline for line in lines)))
        else:
            edits.append((close, close, newline + newline.join(lines) + newline + indent_of(node)))

    if history is None:
        entries = []
        if owner:
            entries.append(f"owner = {owner}")
        if core:
            entries.append(f"add_core_of = {core}")
        if entries:
            level = indent_of(state) + "    "
            insert_lines(state, [level + "history = {", *[level + "    " + entry for entry in entries], level + "}"])
    else:
        additions = []
        if owner:
            current_owners = [node for node in history.children if node.key == "owner"]
            if current_owners:
                for current_owner in current_owners:
                    if current_owner.value is None:
                        raise ValueError("owner の値を読み取れません。")
                    if node_value(current_owner) != owner:
                        edits.append((current_owner.value_start, current_owner.value_end, owner))
            else:
                additions.append(f"owner = {owner}")
        if core and not any(node.key == "add_core_of" and node_value(node).upper() == core for node in history.children):
            additions.append(f"add_core_of = {core}")
        if additions:
            level = indent_of(history) + "    "
            insert_lines(history, [level + entry for entry in additions])
    for start, end, replacement in sorted(edits, key=lambda edit: edit[0], reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def render_replacements(original: str, state_node: Node, values: dict, previous: dict | None = None) -> str:
    """Patch the state with form values. With `previous` (the values shown before editing),
    only fields that differ are written, so untouched parts keep their original text."""
    changes = state_change_dict(values)
    if previous is not None:
        def differing(new, old):
            result = {}
            for key, value in new.items():
                if isinstance(value, dict) and isinstance(old.get(key), dict):
                    nested = differing(value, old[key])
                    if nested:
                        result[key] = nested
                elif value != old.get(key):
                    result[key] = value
            return result
        changes = differing(changes, state_change_dict(previous))
        if not changes:
            return original
    return patch_state_block(original, state_node, changes)


def state_change_dict(values: dict) -> dict:
    return {
        "name": quoted(values["name"]), "state_category": values["state_category"],
        "manpower": values["manpower"], "impassable": values["impassable"],
        "provinces": "{ " + values["provinces"] + " }",
        "resources": {k: v if v not in ("", "0") else None for k, v in values["resources"].items()},
        "history": {
            "owner": values["owner"] or None, "controller": values["controller"] or None,
            "add_core_of": sorted(set(values["cores"].upper().split())),
            "buildings": {k: v if v not in ("", "0") else None for k, v in values["buildings"].items()},
        },
    }


def atomic_write_text(path, text, encoding="utf-8", backup=False):
    path = Path(path)
    # HOI4 script TXT must not inherit a UTF-8 BOM from imported files.
    if path.suffix.lower() == '.txt' and encoding.lower().replace('_', '-') in ('utf-8', 'utf-8-sig'):
        encoding = 'utf-8'
        text = text.lstrip('\ufeff')
    if backup and path.exists():
        folder = path.parent / ".studio_backups"
        folder.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        shutil.copy2(path, folder / f"{path.name}.{stamp}.bak")
    fd, temporary = tempfile.mkstemp(prefix=".studio_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def localisation_text(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


FOCUS_TREE_KEYS = ("tree_id", "tag", "manual_focus_code", "imported_tree_prefix", "imported_tree_suffix")


def validate_project_data(data):
    """Validate the complete container before changing any live editor state."""
    if not isinstance(data, dict) or data.get("format") != "hoi4-mod-studio-project-v1":
        raise ValueError("このファイルは対応するプロジェクト形式ではありません。")
    focuses = data.get("focuses")
    if not isinstance(focuses, list):
        raise ValueError("国家方針のデータが不正です。")
    changes = data.get("state_changes", {})
    if changes is not None and (not isinstance(changes, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in changes.items())):
        raise ValueError("ステートの変更データが不正です。")
    for nf in focuses:
        if not isinstance(nf, dict) or not isinstance(nf.get("id"), str) or not nf["id"]:
            raise ValueError("国家方針に有効なIDがありません。")
        for key in ("prereqs", "mutualExclusives"):
            if key in nf and (not isinstance(nf[key], list) or any(not isinstance(v, str) for v in nf[key])):
                raise ValueError(f"{nf['id']}: {key} が不正です。")
        if nf.get("prereqMode", "") not in ("", "any", "all"):
            raise ValueError(f"{nf['id']}: prereqMode は any / all のどちらかで指定してください。")
        for key in ("name", "desc", "icon", "relativeId", "rawBlock", "rawAfter", "rewardType", "customReward"):
            if key in nf and not isinstance(nf[key], str):
                raise ValueError(f"{nf['id']}: {key} は文字列で指定してください。")
        if nf.get("rawBlock"):
            raw_focus = find_node(parse_script(nf["rawBlock"]), "focus")
            if raw_focus is None or raw_focus.value is not None:
                raise ValueError(f"{nf['id']}: 元のFocusブロックが不正です。")
        for key in ("x", "y", "cost"):
            try:
                if not math.isfinite(float(nf.get(key, "10" if key == "cost" else "0"))):
                    raise ValueError()
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{nf['id']}: {key} は有限の数値で指定してください。") from None
        for key, value in nf.items():
            if key not in {"rewards", "rewardParams", "prereqs", "mutualExclusives", "independent_only"} and not isinstance(value, (str, int, float, bool, type(None))):
                raise ValueError(f"{nf['id']}: {key} の形式が不正です。")
        rewards = nf.get("rewards", [])
        if not isinstance(rewards, list) or any(not isinstance(r, dict) or not isinstance(r.get("type"), str) or not isinstance(r.get("params", {}), dict) or not isinstance(r.get("custom", ""), str) for r in rewards):
            raise ValueError(f"{nf['id']}: 報酬データが不正です。")
        if "available" in nf:
            if not isinstance(nf["available"], str):
                raise ValueError("NFの開始条件は文字列で指定してください。")
            parse_script(nf["available"])
        for index, reward in enumerate(rewards):
            if reward["type"] == "country_name":
                if any(not isinstance(value, str) for value in reward.get("params", {}).values()):
                    raise ValueError("国名変更の入力は文字列で指定してください。")
                nf_country_rename(nf["id"], index, reward.get("params", {}))
        if not isinstance(nf.get("rewardParams", {}), dict):
            raise ValueError(f"{nf['id']}: 旧形式の報酬データが不正です。")
    for key in ("event_slots", "idea_slots"):
        slots = data.get(key)
        if slots is None:
            continue
        if not isinstance(slots, list) or not (len(slots) == 5 if key == "event_slots" else 1 <= len(slots) <= 100) or any(not isinstance(s, dict) for s in slots):
            raise ValueError(f"{key} は{'5件' if key == 'event_slots' else '1～100件'}のスロットが必要です。")
        for slot in slots:
            for name, value in slot.items():
                if name in {"modifiers", "equipment"} or name.startswith("import_"):
                    if name in {"modifiers", "equipment"} and (not isinstance(value, dict) or any(not isinstance(v, str) for v in value.values())):
                        raise ValueError(f"{key}: {name} が不正です。")
                    if name == "import_modifier_extra" and not isinstance(value, dict):
                        raise ValueError(f"{key}: {name} が不正です。")
                    if name == "import_equipment_extra" and (not isinstance(value, dict) or any(not isinstance(group, dict) for group in value.values())):
                        raise ValueError(f"{key}: {name} が不正です。")
                    if name in {"import_extra_nodes", "import_available_extra"} and not isinstance(value, str):
                        raise ValueError(f"{key}: {name} が不正です。")
                elif name.startswith("ev_var_") or name == "unavailable_if_puppet":
                    if not isinstance(value, bool):
                        raise ValueError(f"{key}: {name} は真偽値で指定してください。")
                elif not isinstance(value, str):
                    raise ValueError(f"{key}: {name} は文字列で指定してください。")
    for key in ("tree_id", "tag", "manual_focus_code", "imported_tree_prefix", "imported_tree_suffix"):
        if data.get(key) is not None and not isinstance(data[key], str):
            raise ValueError(f"{key} は文字列で指定してください。")
    if not isinstance(data.get("country", {}), dict):
        raise ValueError("国家設定の形式が不正です。")
    if any(not isinstance(value, (str, int, float, bool)) for value in data.get("country", {}).values()):
        raise ValueError("国家設定の値が不正です。")
    validate_decision_state(data.get("decision_builder", {}))
    validate_character_state(data.get("character_builder", {}))
    if 'balance_of_power' in data:
        from balance_of_power import validate_state
        validate_state(data['balance_of_power'])
    if 'scripted_library' in data:
        from scripted_library import validate_state
        validate_state(data['scripted_library'])
    if 'ai_plans' in data:
        from ai_editor import validate_state
        validate_state(data['ai_plans'])
    if 'dynamic_modifiers' in data:
        from dynamic_modifiers import validate_state
        validate_state(data['dynamic_modifiers'])
    if 'super_events' in data:
        from super_events import validate_state
        validate_state(data['super_events'])
    if 'advisor_traits' in data:
        from advisor_traits import validate_state
        validate_state(data['advisor_traits'])
    if 'shared_focus' in data:
        from shared_focus import validate_state as validate_shared
        validate_shared(data['shared_focus'])
    if 'division_builder' in data:
        from division_builder import validate_state
        validate_state(data['division_builder'])
    if "event_builder" in data:
        # The remake's event model imports this parser, so defer the reverse import.
        from event_model import validate_event_project
        validate_event_project(data["event_builder"])
    validate_nf_draft(data.get("nf_draft"), focuses)
    trees = data.get("focus_trees")
    if trees is not None:
        # several NF trees: the top-level keys hold the current one, focus_trees holds all of them
        if not isinstance(trees, list) or not 1 <= len(trees) <= 50 or any(not isinstance(tree, dict) for tree in trees):
            raise ValueError("NFツリーの一覧の形式が不正です。")
        current = data.get("current_tree", 0)
        if not isinstance(current, int) or isinstance(current, bool) or not 0 <= current < len(trees):
            raise ValueError("編集中のNFツリーの番号が不正です。")
        base = {key: value for key, value in data.items() if key not in ("focus_trees", "current_tree")}
        for tree in trees:
            validate_project_data(dict(base, focuses=tree.get("focuses", []), nf_draft=tree.get("nf_draft"),
                                       **{key: tree.get(key) for key in FOCUS_TREE_KEYS}))
    unlocked = data.get("unlocked_slots", 5)
    if not isinstance(unlocked, int) or isinstance(unlocked, bool) or not 1 <= unlocked <= 5:
        raise ValueError("スロット数は1～5で指定してください。")
    return data


EVENT_CALL_RE = re.compile(r"\b(?:country|news|state|unit_leader|operative_leader)_event\s*=\s*(?:\{[^{}]*?\bid\s*=\s*)?([A-Za-z0-9_]+\.[0-9]+)\b")


def project_problems(data):
    """Model checks. References outside the project are reported as warnings."""
    rows = []
    def issue(level, label, message):
        rows.append((level, label, message))
    if 'balance_of_power' in data:
        try:
            from balance_of_power import validate_balance
            validate_balance(data['balance_of_power'])
        except ValueError as exc:issue('エラー','勢力均衡',str(exc))
    if data.get('scripted_library',{}).get('items'):
        from scripted_library import library_problems
        for message in library_problems(data['scripted_library']):issue('エラー','Scripted effects / triggers',message)
    if data.get('dynamic_modifiers',{}).get('items'):
        from dynamic_modifiers import problems as dynamic_problems
        for message in dynamic_problems(data['dynamic_modifiers']):issue('エラー','ダイナミックモディファイア',message)
    if data.get('super_events',{}).get('items'):
        from super_events import problems as super_problems
        for message in super_problems(data['super_events']):issue('エラー','スーパーイベント',message)
    if data.get('shared_focus',{}).get('branches'):
        from shared_focus import problems as shared_problems
        for message in shared_problems(data['shared_focus'],[nf.get('id') for nf in data.get('focuses',[]) if isinstance(nf,dict)]):issue('エラー','共有NF',message)
    if data.get('advisor_traits',{}).get('items'):
        from advisor_traits import problems as trait_problems
        for message in trait_problems(data['advisor_traits']):issue('エラー','政治顧問の特性',message)
    if data.get('ai_plans',{}).get('plans'):
        from ai_editor import plan_problems
        known={nf.get('id') for nf in data.get('focuses',[]) if isinstance(nf,dict)}
        for level,message in plan_problems(data['ai_plans'],known):issue(level,'AI戦略プラン',message)
    if any(data.get('ai_plans',{}).get(key) for key in ('strategies','templates','designs')):
        from ai_military import military_problems
        for level,message in military_problems(data['ai_plans']):issue(level,'AIの戦略・編成・設計',message)
    try:
        build_decision_files(data.get("decision_builder", {}).get("items", []))
    except ValueError as exc:
        issue("エラー", "国家形成・ディシジョン", str(exc))
    try:
        build_character_files(data.get("character_builder", {}).get("items", []))
    except ValueError as exc:
        issue("エラー", "キャラクター", str(exc))
    # installed country leaders whose ideology does not match the ruling party of their country
    characters = data.get("character_builder", {}) if isinstance(data.get("character_builder"), dict) else {}
    # the game never lets two advisors of one country that share a trait be appointed together
    sharing = {}
    for row in characters.get("items", []):
        if isinstance(row, dict) and row.get("role") == "顧問":
            for trait in str(row.get("traits", "")).split():
                sharing.setdefault((str(row.get("tag", "")).upper(), trait), []).append(row)
    for (tag, trait), holders in sharing.items():
        if len(holders) > 1:
            names = "、".join(f'{r.get("name") or r.get("id")}（{r.get("id")}）' for r in holders)
            issue("警告", "キャラクター（顧問）", f"{tag} の顧問 {names} が同じ特性 {trait} を持っています。ゲームでは同時に登用できません"
                  f"（「この特徴を持った顧問がすでに任命されている」と表示されます）。特性を分けるか、不要な顧問を削除してください。")
    countries = [slot.get("country", {}) for slot in data.get("country_slots") or [] if isinstance(slot, dict)] or [data.get("country", {})]
    by_tag = {str(c.get("tag", "")).strip().upper(): c for c in countries if isinstance(c, dict)}
    from character_editor import leader_party_warnings
    for tag, cid in (characters.get("leader_installations") or {}).items():
        row = next((r for r in characters.get("items", []) if isinstance(r, dict) and r.get("id") == cid), None)
        if row is not None and tag in by_tag:
            for message in leader_party_warnings(row, by_tag[tag]):
                issue("警告", "キャラクター（国家指導者）", message)
    event_builder = data.get("event_builder")
    if isinstance(event_builder, dict):
        from event_model import validate_events
        event_items = event_builder.get("events", [])
        events = {event.get("id", "").strip() for event in event_items}
        for problem in validate_events(event_items):
            label = problem.get("event_id") or "イベント"
            if problem.get("field"):
                label += " / " + problem["field"]
            issue("エラー" if problem.get("severity") == "error" else "警告", label, problem["message"])
    else:
        events = {(slot.get("ev_ent_ns", "").strip() or "my_namespace") + "." + str(slot.get("ev_id_suffix") or i + 1)
                  for i, slot in enumerate(data.get("event_slots", []))}
    focuses = data.get("focuses", [])
    ids = [nf["id"] for nf in focuses]
    known = set(ids)
    seen = set()
    for nf in focuses:
        nid = nf["id"]
        if nid in seen:
            issue("エラー", nid, "Focus ID が重複しています")
        seen.add(nid)
        if not re.fullmatch(r"[A-Za-z0-9_]+", nid):
            issue("エラー", nid, "Focus ID の文字が不正です")
        for key in ("x", "y", "cost"):
            try:
                value = float(nf.get(key, "10" if key == "cost" else "0"))
                if not math.isfinite(value) or (key == "cost" and value <= 0):
                    raise ValueError()
            except (TypeError, ValueError, OverflowError):
                issue("エラー", nid, f"{key} の数値が不正です")
        for key in ("prereqs", "mutualExclusives", "relativeId"):
            refs = [nf.get(key)] if key == "relativeId" else nf.get(key, [])
            for ref in filter(None, refs):
                if ref == nid:
                    issue("エラー", nid, f"{key} が自分自身を参照しています")
                elif ref not in known:
                    issue("警告", nid, f"{key}: {ref} がプロジェクト内にありません")
        ideas = {slot.get("id", "").strip() for slot in data.get("idea_slots", [])}
        for reward in nf.get("rewards", []):
            params = reward.get("params", {})
            for key in ("idea_id", "add_idea", "remove_id", "remove_idea", "event_id"):
                target = params.get(key)
                if target and target not in (events if key == "event_id" else ideas):
                    issue("警告", nid, f"報酬の {target} はプロジェクト内にありません（ゲーム本体・別ModのIDは使用可能）")
            if "value" in params and reward.get("type") != "custom":
                try:
                    if not math.isfinite(float(params["value"])):
                        raise ValueError()
                except (TypeError, ValueError, OverflowError):
                    issue("エラー", nid, "報酬の数値が不正です")
    for label, field in (("相対位置", "relativeId"), ("前提条件", "prereqs")):
        graph = {}
        for nf in focuses:
            graph.setdefault(nf["id"], []).extend([nf.get(field)] if field == "relativeId" else nf.get(field, []))
        active, done = set(), set()
        # Iterative traversal avoids a recursion limit on large imported trees.
        for start in graph:
            stack = [(start, False)]
            while stack:
                node, leaving = stack.pop()
                if leaving:
                    active.discard(node)
                    done.add(node)
                elif node in active:
                    issue("エラー" if field == "relativeId" else "警告", node, f"{label}の参照が循環しています" + ("（OR条件で回避可能な場合は確認してください）" if field == "prereqs" else ""))
                elif node in graph and node not in done:
                    active.add(node)
                    stack.append((node, True))
                    stack.extend((ref, False) for ref in graph[node] if ref)
    for kind, slots in (("イベント", data.get("event_slots", [])), ("国民精神", data.get("idea_slots", []))):
        if kind == "イベント" and isinstance(event_builder, dict):
            continue
        seen = set()
        for index, slot in enumerate(slots):
            identity = (slot.get("ev_ent_ns", "").strip() or "my_namespace") + "." + str(slot.get("ev_id_suffix") or index + 1) if kind == "イベント" else slot.get("id", "").strip()
            if not identity:
                continue
            if identity in seen:
                issue("エラー", kind, f"ID {identity} が重複しています")
            seen.add(identity)
            pattern = r"[A-Za-z0-9_]+\.[0-9]+" if kind == "イベント" else r"[A-Za-z0-9_]+"
            if not re.fullmatch(pattern, identity):
                issue("エラー", kind, f"ID {identity} の形式が不正です")
            for key, value in slot.items():
                if key.startswith("ev_txt_") or key == "ev_raw_extra":
                    for line, column, message in inspect_hoi4_script(value)["problems"]:
                        issue("エラー", f"{identity} / {key}", f"{line}:{column} {message}")
                elif key in {"modifiers", "equipment"}:
                    for name, number in value.items():
                        if number:
                            try:
                                if not math.isfinite(float(number)):
                                    raise ValueError()
                            except (TypeError, ValueError):
                                issue("エラー", identity, f"{name} の数値が不正です")
                elif key.endswith(("_ai_factor", "_pp", "_stability", "_war_support")) and value.strip():
                    try:
                        number = float(value)
                        if not math.isfinite(number) or (key.endswith("_ai_factor") and number < 0):
                            raise ValueError()
                    except (TypeError, ValueError, OverflowError):
                        issue("エラー", identity, f"{key} の数値が不正です")
                elif key.endswith(("_core_state", "_transfer_state")) and value.strip():
                    if any(not re.fullmatch(r"[0-9]+", part) or int(part) < 1 for part in re.split(r"[,\s]+", value.strip()) if part):
                        issue("エラー", identity, f"{key} は正の州IDを指定してください")
    try:
        build_country_files(data.get("country", {}))
    except ValueError as exc:
        issue("エラー", "国家設定", str(exc))
    # calls to events of this project's namespaces that do not exist (e.g. after deleting an event)
    namespaces = {event.split(".", 1)[0] for event in events if "." in event}
    called = set()
    pending = [data]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str) and "_event" in value:
            called.update(EVENT_CALL_RE.findall(value))
    for event in sorted(called):
        if event.split(".", 1)[0] in namespaces and event not in events:
            issue("警告", "イベント", f"存在しないイベント {event} を呼び出しています（削除したか、IDを変えた可能性があります）。")
    return rows


RESOURCE_KEYS = ("aluminium", "chromium", "oil", "rubber", "steel", "tungsten")
BUILDING_KEYS = (
    "infrastructure", "arms_factory", "industrial_complex", "dockyard", "air_base",
    "naval_base", "bunker", "coastal_bunker", "anti_air_building", "rocket_site",
    "nuclear_reactor", "fuel_silo",
)
STATE_CATEGORIES = ("wasteland", "enclave", "small_island", "tiny_island", "pastoral", "rural", "town", "large_town", "city", "large_city", "metropolis", "megalopolis")

RESOURCE_LABELS = {"aluminium": "アルミニウム", "chromium": "クロム", "oil": "石油",
                   "rubber": "ゴム", "steel": "鉄鋼", "tungsten": "タングステン"}


def build_resource_rights_script(state_id, receiver, resources=(), remove=False):
    """Apply resource rights once, after starting-state resources have been initialised."""
    sid = str(state_id).strip()
    if not re.fullmatch(r"[0-9]+", sid) or int(sid) < 1:
        raise ValueError("州IDは1以上の整数で指定してください。")
    sid = str(int(sid))
    receiver = str(receiver).strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9]{2}", receiver):
        raise ValueError("資源権を持つ国は英数字3文字の国家タグで入力してください（例: GER）。")
    if any(resource not in RESOURCE_KEYS for resource in resources):
        raise ValueError("対象資源の指定が不正です。")
    resources = [key for key in RESOURCE_KEYS if key in resources] if not remove else []
    configuration = dict(state_id=sid, receiver=receiver, resources=resources, remove=bool(remove))
    selected = "\n\t\t\t\t\t\t\tresources = { " + " ".join(resources) + " }" if resources else ""
    effect = (f"{receiver} = {{ remove_resource_rights = {sid} }}" if remove else
              f"owner = {{\n\t\t\t\t\t\tgive_resource_rights = {{\n\t\t\t\t\t\t\treceiver = {receiver}\n"
              f"\t\t\t\t\t\t\tstate = {sid}{selected}\n\t\t\t\t\t\t}}\n\t\t\t\t\t}}")
    flag = f"hoi4modstudio_resource_rights_{sid}_initialized"
    source = f"""# hoi4modstudio_resource_rights: {json.dumps(configuration, ensure_ascii=True)}
# 資源権の初期設定。既存セーブへの再適用を防ぐため州フラグで一度だけ実行します。
on_actions = {{
\ton_startup = {{
\t\teffect = {{
\t\t\t{sid} = {{
\t\t\t\tif = {{
\t\t\t\t\tlimit = {{
\t\t\t\t\t\tNOT = {{ has_state_flag = {flag} }}
\t\t\t\t\t\t{receiver} = {{ exists = yes }}
\t\t\t\t\t\towner = {{ exists = yes }}
\t\t\t\t\t}}
\t\t\t\t\t{effect}
\t\t\t\t\tset_state_flag = {flag}
\t\t\t\t}}
\t\t\t}}
\t\t}}
\t}}
}}
"""
    return f"common/on_actions/zz_studio_resource_rights_{sid}.txt", source


class BaseStateEditor(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.folder: Path | None = None
        self.files: list[Path] = []
        self.states: dict[Path, dict] = {}
        self.current_path: Path | None = None
        self.dirty = False
        self._build_ui()

    def _build_ui(self):
        toolbar = ttk.Frame(self, padding=8)
        toolbar.pack(fill=tk.X)
        ttk.Button(toolbar, text="ステートフォルダーを開く", command=self.open_folder).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="選択中を再読込", command=self.reload_selected).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="変更を保存", command=self.save_current).pack(side=tk.LEFT, padx=5)
        self.folder_label = ttk.Label(toolbar, text="MODの history/states フォルダーを選択してください")
        self.folder_label.pack(side=tk.LEFT, padx=12)

        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        left = ttk.Frame(split, padding=4)
        split.add(left, weight=1)
        ttk.Label(left, text="ステートファイル").pack(anchor="w")
        self.file_list = tk.Listbox(left, exportselection=False, font=("Consolas", 10))
        self.file_list.pack(fill=tk.BOTH, expand=True, pady=4)
        self.file_list.bind("<<ListboxSelect>>", self.on_select)

        right = ttk.Frame(split, padding=6)
        split.add(right, weight=3)
        self.title_label = ttk.Label(right, text="フォルダーを開き、編集するステートを選択してください", font=("Segoe UI", 11, "bold"))
        self.title_label.pack(anchor="w", pady=(0, 6))
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill=tk.BOTH, expand=True)

        basic = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(basic, text="基本")
        self.name = self._entry(basic, "州名（name / ローカライズキー）", 0)
        self.owner = self._entry(basic, "所有国タグ（owner）", 1)
        self.controller = self._entry(basic, "支配国タグ（任意）", 2)
        self.category = self._combo(basic, "州カテゴリ", STATE_CATEGORIES, 3)
        from jp_labels import localise_combobox, STATE_CATEGORIES as category_names
        localise_combobox(self.category, category_names)
        self.manpower = self._entry(basic, "人的資源（manpower）", 4)
        self.impassable = tk.BooleanVar(value=False)
        ttk.Checkbutton(basic, text="通行不可（impassable）", variable=self.impassable).grid(row=5, column=0, columnspan=2, sticky="w", pady=8)
        self.provinces = self._text_area(basic, "プロヴィンスID（空白または改行区切り）", height=8, row=6)
        basic.columnconfigure(1, weight=1)

        politics = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(politics, text="中核州")
        self.cores = self._text_area(politics, "中核州にする国タグ（空白または改行区切り）", height=16, row=0)
        politics.columnconfigure(1, weight=1)
        politics.rowconfigure(0, weight=1)

        economy = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(economy, text="資源")
        self.resources = self._number_grid(economy, RESOURCE_KEYS)

        rights = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(rights, text="資源の没収")
        ttk.Label(rights, text="選択中の州の資源権を他国へ渡します。州の所有国・資源量は変更しません。", wraplength=520).pack(anchor="w", pady=(0, 10))
        rights_form = ttk.Frame(rights)
        rights_form.pack(fill=tk.X)
        self.resource_rights_receiver = self._entry(rights_form, "資源権を持つ国タグ（例: GER）", 0)
        self.resource_rights_action = self._combo(rights_form, "操作", ("資源権を渡す（没収）", "指定国の資源権を解除"), 1)
        self.resource_rights_action.set("資源権を渡す（没収）")
        rights_form.columnconfigure(1, weight=1)
        ttk.Label(rights, text="対象資源（選択なし＝全資源・解除時は選択不要）").pack(anchor="w", pady=(12, 5))
        choices = ttk.Frame(rights)
        choices.pack(fill=tk.X)
        self.resource_rights_resources = {}
        for index, key in enumerate(RESOURCE_KEYS):
            variable = tk.BooleanVar(value=False)
            self.resource_rights_resources[key] = variable
            ttk.Checkbutton(choices, text=RESOURCE_LABELS[key], variable=variable).grid(row=index // 3, column=index % 3, sticky="w", padx=6, pady=4)
        controls = ttk.Frame(rights)
        controls.pack(fill=tk.X, pady=12)
        ttk.Button(controls, text="コードを確認", command=self.preview_resource_rights).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(controls, text="Modへ設定を書き出す", command=self.save_resource_rights).pack(side=tk.LEFT)
        self.resource_rights_status = tk.StringVar(value="州を選択して国タグを入力してください。")
        ttk.Label(rights, textvariable=self.resource_rights_status, wraplength=520).pack(anchor="w", pady=6)
        ttk.Label(rights, text="設定はcommon/on_actionsに別ファイルとして保存します。\n新しいゲームで適用されます。既存セーブの資源権を変更する機能ではありません。", wraplength=520).pack(anchor="w", pady=6)

        buildings = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(buildings, text="建物")
        self.buildings = self._number_grid(buildings, BUILDING_KEYS, columns=2)

        self.status = tk.StringVar(value="ファイルを開いてください")
        ttk.Label(self, textvariable=self.status, anchor="w", padding=(10, 5)).pack(fill=tk.X)
        for widget in (self.name, self.owner, self.controller, self.category, self.manpower, self.cores, self.provinces, *self.resources.values(), *self.buildings.values()):
            widget.bind("<KeyRelease>", self.mark_dirty)
        self.category.bind("<<ComboboxSelected>>", self.mark_dirty)
        self.impassable.trace_add("write", lambda *_: self.mark_dirty())

    @staticmethod
    def _entry(parent, label, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=4, pady=5)
        widget = ttk.Entry(parent)
        widget.grid(row=row, column=1, sticky="ew", padx=4, pady=5)
        return widget

    @staticmethod
    def _combo(parent, label, options, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=4, pady=5)
        widget = ttk.Combobox(parent, values=options, state="readonly")
        widget.grid(row=row, column=1, sticky="ew", padx=4, pady=5)
        return widget

    @staticmethod
    def _text_area(parent, label, height, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="nw", padx=4, pady=5)
        area = tk.Text(parent, height=height, wrap=tk.WORD, font=("Consolas", 10))
        area.grid(row=row, column=1, sticky="nsew", padx=4, pady=5)
        return area

    @staticmethod
    def _number_grid(parent, keys, columns=1):
        entries = {}
        for i, key in enumerate(keys):
            row, col = divmod(i, columns)
            base = col * 2
            from jp_labels import BUILDINGS, RESOURCES
            name = {**BUILDINGS, **RESOURCES}.get(key)
            ttk.Label(parent, text=f"{name}（{key}）" if name else key).grid(row=row, column=base, sticky="w", padx=6, pady=6)
            widget = ttk.Entry(parent, width=12)
            widget.grid(row=row, column=base + 1, sticky="w", padx=6, pady=6)
            entries[key] = widget
        for col in range(columns):
            parent.columnconfigure(col * 2 + 1, weight=1)
        return entries

    def mark_dirty(self, _event=None):
        if self.current_path is not None:
            self.dirty = True
            self.status.set("未保存の変更があります")

    def open_folder(self):
        if self.dirty:
            answer = messagebox.askyesnocancel("未保存の変更", "現在の変更を保存しますか？")
            if answer is None or (answer and not self.save_current()):
                return
        selected = filedialog.askdirectory(title="MODの history/states フォルダーを選択")
        if not selected:
            return
        folder = Path(selected)
        files = sorted(folder.glob("*.txt"), key=lambda p: p.name.casefold())
        if not files:
            messagebox.showinfo("ステートファイルなし", "選択したフォルダーに .txt ファイルがありません。")
            return
        loaded = {}
        errors = []
        for path in files:
            try:
                source = path.read_text(encoding="utf-8-sig")
                root = parse_script(source)
                state_node = find_node(root, "state")
                if state_node is None:
                    raise ValueError("state = { ... } ブロックがありません。")
                loaded[path] = {"source": source, "state_node": state_node, "state": state_node.children, "dirty": False}
            except (OSError, UnicodeError, ValueError) as exc:
                errors.append(f"{path.name}: {exc}")
        self.folder, self.files, self.states = folder, list(loaded), loaded
        self.file_list.delete(0, tk.END)
        for path in self.files:
            self.file_list.insert(tk.END, path.name)
        self.folder_label.configure(text=str(folder))
        self.current_path = None
        self.dirty = False
        self.status.set(f"{len(loaded)} 件のステートを読み込みました")
        if errors:
            messagebox.showwarning("一部ファイルを読み込めません", "\n".join(errors[:20]))
        if self.files:
            self.file_list.selection_set(0)
            self.show_state(self.files[0])

    def on_select(self, _event=None):
        selection = self.file_list.curselection()
        if not selection:
            return
        target = self.files[selection[0]]
        if target == self.current_path:
            return
        if self.dirty:
            answer = messagebox.askyesnocancel("未保存の変更", "現在の変更を保存しますか？")
            if answer is None:
                if self.current_path in self.files:
                    self.file_list.selection_clear(0, tk.END)
                    self.file_list.selection_set(self.files.index(self.current_path))
                return
            if answer and not self.save_current():
                return
        self.show_state(target)

    def _set(self, widget, value):
        widget.delete(0, tk.END)
        widget.insert(0, value)

    def _set_text(self, widget, value):
        widget.delete("1.0", tk.END)
        widget.insert("1.0", value)

    def show_state(self, path):
        item = self.states[path]
        state = item["state"]
        history = block_nodes(state, "history")
        buildings = block_nodes(history, "buildings")
        resources = block_nodes(state, "resources")
        self.current_path = path
        self.title_label.configure(text=f"{scalar(state, 'name', path.stem)}  |  ID {scalar(state, 'id', '?')}")
        self._set(self.name, scalar(state, "name"))
        self._set(self.owner, scalar(history, "owner"))
        self._set(self.controller, scalar(history, "controller"))
        category = scalar(state, "state_category", "rural")
        self.category.set(category)
        self._set(self.manpower, scalar(state, "manpower", "0"))
        self.impassable.set(scalar(state, "impassable", "no").lower() == "yes")
        province_ids = [node.value for node in block_nodes(state, "provinces") if node.key is None and node.value]
        self._set_text(self.provinces, " ".join(province_ids))
        self._set_text(self.cores, "\n".join(node.value for node in history if node.key == "add_core_of" and node.value))
        for key, widget in self.resources.items():
            self._set(widget, scalar(resources, key, "0"))
        for key, widget in self.buildings.items():
            self._set(widget, scalar(buildings, key, "0"))
        self.dirty = False
        self._load_resource_rights(path)
        self.status.set(f"編集中: {path.name}")

    def _resource_rights_output(self):
        if self.current_path is None:
            raise ValueError("先に編集する州を選択してください。")
        state_id = scalar(self.states[self.current_path]["state"], "id")
        resources = [key for key, variable in self.resource_rights_resources.items() if variable.get()]
        return build_resource_rights_script(state_id, self.resource_rights_receiver.get(), resources,
                                           self.resource_rights_action.get() == "指定国の資源権を解除")

    def _load_resource_rights(self, path):
        self._set(self.resource_rights_receiver, "")
        self.resource_rights_action.set("資源権を渡す（没収）")
        for variable in self.resource_rights_resources.values():
            variable.set(False)
        state_id = scalar(self.states[path]["state"], "id")
        self.resource_rights_status.set("州を選択して国タグを入力してください。")
        if path.parent.name != "states" or path.parent.parent.name != "history" or not re.fullmatch(r"[0-9]+", state_id):
            return
        target = path.parent.parent.parent / f"common/on_actions/zz_studio_resource_rights_{int(state_id)}.txt"
        if not target.is_file():
            return
        try:
            first = target.read_text(encoding="utf-8-sig").splitlines()[0]
            if not first.startswith("# hoi4modstudio_resource_rights: "):
                return
            data = json.loads(first.partition(": ")[2])
            if not isinstance(data, dict) or str(data.get("state_id")) != str(int(state_id)) or not isinstance(data.get("resources", []), list) or not isinstance(data.get("remove", False), bool):
                raise ValueError("設定の形式が不正です。")
            build_resource_rights_script(state_id, data.get("receiver", ""), data.get("resources", []), data.get("remove", False))
            self._set(self.resource_rights_receiver, data["receiver"])
            self.resource_rights_action.set("指定国の資源権を解除" if data.get("remove") else "資源権を渡す（没収）")
            for key, variable in self.resource_rights_resources.items():
                variable.set(key in data.get("resources", []))
            self.resource_rights_status.set(f"保存済み: {target.name}")
        except (OSError, UnicodeError, ValueError, IndexError, TypeError):
            self.resource_rights_status.set("既存の資源権設定を読み取れません。ファイルを確認してください。")

    def preview_resource_rights(self):
        try:
            relative, source = self._resource_rights_output()
        except ValueError as exc:
            messagebox.showerror("資源の没収", str(exc), parent=self)
            return
        window = tk.Toplevel(self)
        window.title("資源権の設定コード")
        window.geometry("760x520")
        ttk.Label(window, text=relative, padding=8).pack(fill=tk.X)
        text = tk.Text(window, wrap=tk.NONE, font=("Consolas", 10))
        scroll = ttk.Scrollbar(window, orient=tk.VERTICAL, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert("1.0", source)
        text.configure(state=tk.DISABLED)

    def save_resource_rights(self):
        try:
            relative, source = self._resource_rights_output()
            path = self.current_path
            suggested = path.parent.parent.parent if path.parent.name == "states" and path.parent.parent.name == "history" else path.parent
            if self.states.get(path, {}).get("builtin"):
                suggested = getattr(self, "export_root", None) or ""
            directory = filedialog.askdirectory(title="資源権の設定を保存するModのルートフォルダー", initialdir=suggested, parent=self)
            if not directory:
                return
            target = Path(directory) / relative
            if target.exists() and not messagebox.askyesno("資源権設定の上書き", f"次の設定を上書きしますか？\n{target}\n変更前のファイルはバックアップします。", parent=self):
                return
            target.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(target, source, backup=True)
            self.resource_rights_status.set(f"保存しました: {target}")
            self.status.set("資源権の設定を書き出しました。新しいゲームで確認してください。")
        except (ValueError, OSError, UnicodeError) as exc:
            messagebox.showerror("資源権設定の保存", str(exc), parent=self)

    def collect_values(self):
        def positive_int(value, label, allow_zero=True):
            value = value.strip() or "0"
            if not value.isascii() or not value.isdigit() or (not allow_zero and int(value) < 1):
                raise ValueError(f"{label}は{'0以上' if allow_zero else '1以上'}の整数にしてください。")
            return str(int(value))

        name = self.name.get().strip()
        owner = self.owner.get().strip().upper()
        controller = self.controller.get().strip().upper()
        if not name:
            raise ValueError("州名またはローカライズキーを入力してください。")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", owner):
            raise ValueError("所有国は英数字のタグで入力してください。")
        if controller and not re.fullmatch(r"[A-Za-z0-9_-]+", controller):
            raise ValueError("支配国は英数字のタグで入力してください。")
        provinces = self.provinces.get("1.0", "end-1c").split()
        if any(not v.isascii() or not v.isdigit() or int(v) < 1 for v in provinces):
            raise ValueError("プロヴィンスIDは1以上の整数を空白区切りで入力してください。")
        resources = {key: positive_int(widget.get(), key) for key, widget in self.resources.items()}
        buildings = {key: positive_int(widget.get(), key) for key, widget in self.buildings.items()}
        cores = self.cores.get("1.0", "end-1c").upper().split()
        if any(not re.fullmatch(r"[A-Z0-9_-]+", tag) for tag in cores):
            raise ValueError("中核州タグは英数字で入力してください。")
        return {
            "name": name, "owner": owner, "controller": controller,
            "state_category": self.category.get() or "rural",
            "manpower": positive_int(self.manpower.get(), "人的資源"),
            "impassable": "yes" if self.impassable.get() else "no",
            "provinces": " ".join(dict.fromkeys(provinces)), "cores": " ".join(cores),
            "resources": resources, "buildings": buildings,
        }

    def save_current(self):
        if self.current_path is None:
            return False
        try:
            values = self.collect_values()
            item = self.states[self.current_path]
            result = render_replacements(item["source"], item["state_node"], values)
            target = self.current_path
            atomic_write_text(target, result, encoding="utf-8", backup=True)
            item["source"] = result
            item["state_node"] = find_node(parse_script(result), "state")
            item["state"] = item["state_node"].children
            item["dirty"] = False
            self.dirty = False
            self.status.set(f"保存しました: {target.name}")
            return True
        except (ValueError, OSError) as exc:
            messagebox.showerror("保存エラー", str(exc))
            return False

    def reload_selected(self):
        if self.current_path is None:
            return
        if self.dirty and not messagebox.askyesno("変更を破棄", "保存していない変更を破棄してファイルから読み直しますか？"):
            return
        try:
            source = self.current_path.read_text(encoding="utf-8-sig")
            state_node = find_node(parse_script(source), "state")
            if state_node is None:
                raise ValueError("state = { ... } ブロックがありません。")
            self.states[self.current_path] = {"source": source, "state_node": state_node, "state": state_node.children, "dirty": False}
            self.show_state(self.current_path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("読込エラー", str(exc))


def text_digest(text):
    return hashlib.sha256(text.lstrip("﻿").replace("\r\n", "\n").encode("utf-8")).hexdigest()


class StateEditor(BaseStateEditor):
    def _build_ui(self):
        self.ownership_paths = set()
        # Bundled vanilla states: edited in memory, stored in the project, exported only when changed.
        self.builtin: dict[Path, dict] | None = None
        self.builtin_error = ""
        self._pending_builtin_changes = {}
        self.export_root: Path | None = None
        self.exported_digests: dict[str, str] = {}
        self.on_states_changed = None
        self._stage_job = None
        self._shown_values = None
        super()._build_ui()
        toolbar = self.folder_label.master
        self.folder_label.pack_forget()
        ttk.Button(toolbar, text="標準ステート（ゲーム）", command=self.show_builtin).pack(side=tk.LEFT, padx=(5, 0))
        self.export_button = ttk.Button(toolbar, text="Modへ反映", command=self.export_changed, style="Accent.TButton")
        self.export_button.pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="反映先を変更…", command=self.choose_export_root).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="ZIPで保存…", command=self.export_changed_zip).pack(side=tk.LEFT, padx=5)
        self.folder_label.pack(side=tk.LEFT, padx=12)
        self.bind("<Map>", self._open_builtin_once, add="+")
        self.visible_paths = []
        self.file_list.configure(selectmode=tk.EXTENDED)
        self.file_list.unbind("<<ListboxSelect>>")
        self.file_list.bind("<Double-1>", self.open_selected)
        self.file_list.bind("<Return>", self.open_selected)
        panel = ttk.Frame(self.file_list.master)
        panel.pack(fill=tk.X, before=self.file_list)
        ttk.Label(panel, text="検索（ID・州名・ファイル名・所有国）").pack(anchor="w")
        self.search = tk.StringVar()
        ttk.Entry(panel, textvariable=self.search).pack(fill=tk.X)
        self.search.trace_add("write", lambda *_: self.refresh_files())
        self.owner_filter = ttk.Combobox(panel, state="readonly", values=["すべての所有国"])
        self.owner_filter.set("すべての所有国")
        self.owner_filter.pack(fill=tk.X, pady=3)
        self.owner_filter.bind("<<ComboboxSelected>>", lambda _e: self.refresh_files())
        self.sort_order = ttk.Combobox(panel, state="readonly", values=["ID順", "州名順", "人的資源の多い順", "変更済み優先"])
        self.sort_order.set("ID順")
        self.sort_order.pack(fill=tk.X)
        self.sort_order.bind("<<ComboboxSelected>>", lambda _e: self.refresh_files())
        ttk.Label(panel, text="Ctrl / Shiftで複数選択・ダブルクリックで編集", wraplength=260).pack(anchor="w", pady=4)
        for label, command in (("選択した州を開く", self.open_selected), ("所有国・中核州を変更…", self.open_ownership_editor), ("選択した州を一括編集", self.bulk_edit), ("変更した全ステートを保存", self.save_all), ("変更内容をプレビュー", self.preview_current), ("選択した州を標準に戻す", self.revert_selected)):
            ttk.Button(self.file_list.master, text=label, command=command).pack(fill=tk.X, pady=2)

    # --- Bundled standard states ----------------------------------------------------------------

    def in_builtin_mode(self):
        return self.builtin is not None and self.states is self.builtin

    def _open_builtin_once(self, _event=None):
        if not self.files and self.builtin is None and not self.builtin_error:
            self.show_builtin()

    def ensure_builtin(self):
        """Parse the bundled history/states once. Returns False (and keeps the reason) when unavailable."""
        if self.builtin is not None:
            return True
        try:
            folder = (game_worldmap_root() / "history/states").resolve()
            loaded = {}
            for path in sorted(folder.glob("*.txt"), key=lambda p: p.name.casefold()):
                source = path.read_text(encoding="utf-8-sig")
                node = find_node(parse_script(source), "state")
                if node is None or node.value is not None:
                    raise ValueError(f"{path.name}: state ブロックがありません")
                loaded[path] = dict(source=source, baseline=source, state_node=node, state=node.children, builtin=True)
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            self.builtin_error = str(exc)
            self.status.set(f"標準ステートを読み込めません: {exc}")
            return False
        self.builtin = loaded
        pending, self._pending_builtin_changes = self._pending_builtin_changes, {}
        if pending:
            self.restore_builtin_changes(pending)
        return True

    def show_builtin(self, select=None):
        if self.in_builtin_mode():
            if select is not None and select in self.states and self.stage_current():
                self.show_state(select)
            return True
        if not self.resolve_pending() or not self.ensure_builtin():
            return False
        self.folder, self.states, self.files = None, self.builtin, list(self.builtin)
        self.ownership_paths = set(self.builtin)
        self.current_path, self.dirty = None, False
        self.search.set("")
        self.owner_filter.set("すべての所有国")
        self.show_state(select if select in self.states else self.files[0])
        self.status.set("HOI4 本体の標準ステートです（ゲームのファイルは書き換えません）。編集はプロジェクトに保存され、「変更した州だけ書き出す」でModへ出力します。")
        return True

    def reveal(self, paths):
        """Select the given states in the list and scroll the first into view."""
        self.file_list.selection_clear(0, tk.END)
        for path in paths:
            if path in self.visible_paths:
                self.file_list.selection_set(self.visible_paths.index(path))
        if paths and paths[0] in self.visible_paths:
            self.file_list.see(self.visible_paths.index(paths[0]))
        if len(paths) > 1:
            self.status.set(f"地図で選んだ{len(paths)}州を選択中です。「選択した州を一括編集」「所有国・中核州を変更…」でまとめて変更できます。")

    def builtin_changed_paths(self):
        if self.builtin is None:
            return []
        return [path for path, item in self.builtin.items() if item["source"] != item["baseline"]]

    def builtin_changes(self):
        """Changed standard states as {file name: source}; saved in the project file."""
        if self.builtin is None:
            return dict(self._pending_builtin_changes)
        return {path.name: self.builtin[path]["source"] for path in self.builtin_changed_paths()}

    def restore_builtin_changes(self, changes):
        if not isinstance(changes, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in changes.items()):
            raise ValueError("ステートの変更データが不正です。")
        if self.builtin is None:
            if not changes:
                self._pending_builtin_changes = {}
                return []
            if not self.ensure_builtin():
                self._pending_builtin_changes = dict(changes)
                return [self.builtin_error]
        by_name = {path.name: path for path in self.builtin}
        errors = []
        for path in self.builtin_changed_paths():
            self._replace_source(self.builtin[path], self.builtin[path]["baseline"])
        for name, source in changes.items():
            path = by_name.get(name)
            try:
                if path is None:
                    raise ValueError("ゲームの標準ステートにないファイルです")
                node = find_node(parse_script(source), "state")
                if node is None or node.value is not None or scalar(node.children, "id") != scalar(self.builtin[path]["state"], "id"):
                    raise ValueError("ステートIDが一致しません")
                self._replace_source(self.builtin[path], source)
            except (ValueError, RecursionError) as exc:
                errors.append(f"{name}: {exc}")
        if self.in_builtin_mode():
            self.dirty = False
            if self.current_path in self.states:
                self.show_state(self.current_path)
            else:
                self.refresh_files()
        if errors:
            self.status.set("一部のステート変更を復元できません: " + " / ".join(errors[:3]))
        return errors

    @staticmethod
    def _replace_source(item, source):
        node = find_node(parse_script(source), "state")
        item.update(source=source, state_node=node, state=node.children)

    def revert_selected(self):
        paths = [self.visible_paths[i] for i in self.file_list.curselection()] or ([self.current_path] if self.current_path else [])
        paths = [p for p in paths if self.states[p]["source"] != self.states[p].get("baseline", self.states[p]["source"]) or (p == self.current_path and self.dirty)]
        if not paths:
            messagebox.showinfo("標準に戻す", "選択した州に変更はありません。", parent=self)
            return False
        label = "標準の内容" if self.in_builtin_mode() else "保存済みの内容"
        if not messagebox.askyesno("変更を戻す", f"{len(paths)}州の変更を破棄して{label}に戻しますか？", parent=self):
            return False
        for path in paths:
            item = self.states[path]
            self._replace_source(item, item["baseline"])
        if self.current_path in paths:
            self.dirty = False
            self.show_state(self.current_path)
        self.refresh_files()
        self.status.set(f"{len(paths)}州を{label}に戻しました。")
        return True

    def _changed_for_export(self):
        if not self.in_builtin_mode():
            messagebox.showinfo("変更した州の書き出し", "「標準ステート（ゲーム）」を表示してから使ってください。\n読み込んだフォルダーの州は「変更した全ステートを保存」で保存します。", parent=self)
            return None
        if not self.stage_current():
            return None
        paths = self.builtin_changed_paths()
        if not paths and not self.exported_digests:
            messagebox.showinfo("変更した州の書き出し", "標準から変更した州はまだありません。", parent=self)
            return None
        return paths  # may be empty: earlier exports of now-reverted states still need removing

    @staticmethod
    def states_folder_for(root):
        root = Path(root)
        if root.name.casefold() == "states" and root.parent.name.casefold() == "history":
            return root
        return root / "history" / "states"

    def choose_export_root(self):
        chosen = filedialog.askdirectory(title="反映先のModフォルダーを選択（history/statesに保存します）",
                                         initialdir=str(self.export_root or "") or None, parent=self)
        if not chosen:
            return None
        self.export_root = Path(chosen)
        self.update_builtin_summary()
        self.status.set(f"反映先: {self.states_folder_for(chosen)}（次回から「Modへ反映」だけで保存します）")
        return self.export_root

    def export_changed(self, destination=None):
        """Write only the changed standard states to <Mod>/history/states with their original file names.

        The Mod folder is asked once and remembered, so later exports are a single click (or Ctrl+S)."""
        paths = self._changed_for_export()
        if paths is None:
            return False
        destination = destination or (self.export_root if self.export_root and Path(self.export_root).is_dir() else None) or self.choose_export_root()
        if not destination:
            return False
        folder = self.states_folder_for(destination)
        written = self.exported_digests if self.export_root and Path(self.export_root) == Path(destination) else {}
        try:
            if folder.resolve().is_relative_to(next(iter(self.builtin)).parent):
                raise ValueError("HOI4 本体のフォルダーには書き出せません。Modのフォルダーを選択してください。")
            def current(name):
                target = folder / name
                return target.read_text(encoding="utf-8-sig") if target.is_file() else None
            # Files this tool wrote last time are updated silently; anything else needs confirmation.
            foreign = [p.name for p in paths if current(p.name) not in (None, self.builtin[p]["source"]) and text_digest(current(p.name)) != written.get(p.name)]
            if foreign and not messagebox.askyesno("上書きの確認", f"反映先に別の内容のファイルが{len(foreign)}個あります。上書きしますか？\n変更前のファイルは .studio_backups に保存します。\n\n" + "\n".join(foreign[:10]) + ("\n…" if len(foreign) > 10 else ""), parent=self):
                return False
            changed_names = {p.name for p in paths}
            # States reverted to standard: remove the copy this tool exported earlier so vanilla applies again.
            stale = [name for name, digest in written.items() if name not in changed_names and current(name) is not None and text_digest(current(name)) == digest]
            folder.mkdir(parents=True, exist_ok=True)
            digests = {}
            for path in paths:
                atomic_write_text(folder / path.name, self.builtin[path]["source"], backup=True)
                digests[path.name] = text_digest(self.builtin[path]["source"])
            if stale:
                backups = folder / ".studio_backups"
                backups.mkdir(exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                for name in stale:
                    shutil.move(str(folder / name), str(backups / f"{name}.{stamp}.removed"))
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("反映エラー", str(exc), parent=self)
            return False
        self.export_root = Path(destination)
        self.exported_digests = digests
        self.update_builtin_summary()
        removed = f"・標準に戻した{len(stale)}州のファイルを削除" if stale else ""
        self.status.set(f"変更した {len(paths)}州をModへ反映しました{removed}: {folder}")
        return True

    def update_builtin_summary(self):
        if not hasattr(self, "export_button") or self.builtin is None:
            return
        count = len(self.builtin_changed_paths())
        self.export_button.configure(text=f"Modへ反映（{count}州）")
        if self.in_builtin_mode():
            target = f"反映先: {self.states_folder_for(self.export_root)}" if self.export_root else "反映先: 未設定（初回の「Modへ反映」で選択）"
            self.folder_label.configure(text=f"ゲームの標準ステート {len(self.builtin)}州 ・ 変更 {count}州 ・ {target}")

    def export_settings(self):
        return {"root": str(self.export_root) if self.export_root else "", "written": dict(self.exported_digests)}

    def restore_export_settings(self, data):
        data = data if isinstance(data, dict) else {}
        root = data.get("root") if isinstance(data.get("root"), str) else ""
        self.export_root = Path(root) if root else None
        written = data.get("written")
        self.exported_digests = {k: v for k, v in written.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(written, dict) else {}
        self.update_builtin_summary()

    def export_changed_zip(self, target=None):
        paths = self._changed_for_export()
        if paths == []:
            messagebox.showinfo("ZIPで保存", "標準から変更した州はありません。", parent=self)
        if not paths:
            return False
        target = target or filedialog.asksaveasfilename(title="変更した州をZIPで保存", defaultextension=".zip", initialfile="changed_states.zip",
                                                        filetypes=[("ZIPファイル", "*.zip")], parent=self)
        if not target:
            return False
        try:
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
                for path in paths:
                    package.writestr(f"history/states/{path.name}", self.builtin[path]["source"].lstrip("﻿").encode("utf-8"))
        except OSError as exc:
            messagebox.showerror("ZIPの保存", str(exc), parent=self)
            return False
        self.status.set(f"変更した {len(paths)}州をZIPに保存しました（Modフォルダーへ展開して使います）: {target}")
        return True

    def open_state_files(self):
        chosen = filedialog.askopenfilenames(title="編集するステートファイルを選択", filetypes=[("ステートファイル", "*.txt")], parent=self)
        if not chosen or not self.resolve_pending():
            return
        loaded, errors = {}, []
        for filename in chosen:
            path = Path(filename).resolve()
            try:
                source = path.read_text(encoding="utf-8-sig")
                node = find_node(parse_script(source), "state")
                if node is None or node.value is not None:
                    raise ValueError("state ブロックがありません")
                loaded[path] = dict(source=source, baseline=source, state_node=node, state=node.children)
            except (OSError, UnicodeError, ValueError) as exc:
                errors.append(f"{path.name}: {exc}")
        if not loaded:
            messagebox.showerror("ステート読込", "\n".join(errors), parent=self)
            return
        self.folder, self.files, self.states = None, list(loaded), loaded
        self.ownership_paths.clear()
        self.current_path, self.dirty = None, False
        self.search.set("")
        self.owner_filter.set("すべての所有国")
        self.folder_label.configure(text=f"{len(loaded)}個のステートファイルを読み込みました")
        self.show_state(self.files[0])
        self.file_list.selection_set(0, tk.END)
        self.tabs.select(0)
        if errors:
            messagebox.showwarning("一部ファイルを読み込めません", "\n".join(errors[:20]), parent=self)

    def apply_ownership_changes(self, paths, owner="", core_mode="変更しない", cores="", controller=False):
        if not paths or any(path not in self.ownership_paths for path in paths):
            raise ValueError("地図・ステートIDからステートファイルを読み込んだ州だけ変更できます。")
        owner = owner.strip().upper()
        tags = list(dict.fromkeys(cores.upper().split()))
        if owner and not re.fullmatch(r"[A-Z][A-Z0-9]{2}", owner):
            raise ValueError("所有国タグは英数字3文字で入力してください（例: GER）。")
        if any(not re.fullmatch(r"[A-Z][A-Z0-9]{2}", tag) for tag in tags):
            raise ValueError("中核州の国タグは英数字3文字を空白・改行で区切ってください。")
        if core_mode not in {"変更しない", "追加", "削除", "置き換え"}:
            raise ValueError("中核州の操作を選択してください。")
        if not owner and core_mode == "変更しない":
            raise ValueError("所有国または中核州の変更を指定してください。")
        if core_mode in {"追加", "削除"} and not tags:
            raise ValueError("追加・削除する中核州の国タグを入力してください。")
        if not self.stage_current():
            return False
        prepared = []
        for path in paths:
            item = self.states[path]
            history = block_nodes(item["state"], "history")
            changes = {}
            if owner:
                changes["owner"] = owner
                if controller:
                    changes["controller"] = owner
            if core_mode != "変更しない":
                current = {node_value(n).upper() for n in history if n.key == "add_core_of"}
                desired = current | set(tags) if core_mode == "追加" else current - set(tags) if core_mode == "削除" else set(tags)
                changes["add_core_of"] = sorted(desired)
            source = patch_state_block(item["source"], item["state_node"], {"history": changes})
            node = find_node(parse_script(source), "state")
            prepared.append((item, source, node))
        for item, source, node in prepared:
            item.update(source=source, state_node=node, state=node.children)
        if self.current_path in paths:
            self.show_state(self.current_path)
        self.refresh_files()
        self.status.set(f"{len(paths)}州の所有国・中核州を変更しました。プレビュー後、保存してください。")
        return True

    def open_ownership_editor(self, paths=None):
        if paths is None:
            paths = [self.visible_paths[i] for i in self.file_list.curselection()]
            if not paths and self.current_path:
                paths = [self.current_path]
        if not paths:
            messagebox.showinfo("所有国・中核州", "先にステートファイルを読み込んで選択してください。", parent=self)
            return
        if any(path not in self.ownership_paths for path in paths):
            messagebox.showinfo("所有国・中核州", "地図・ステートIDでステートファイルを読み込んでから、変更ボタンを押してください。", parent=self)
            return
        if not self.stage_current():
            return
        window = tk.Toplevel(self)
        window.title(f"所有国・中核州の変更（{len(paths)}州）")
        window.transient(self.winfo_toplevel())
        window.grab_set()
        body = ttk.Frame(window, padding=16)
        body.pack(fill=tk.BOTH, expand=True)
        ids = [scalar(self.states[p]["state"], "id", "?") for p in paths]
        ttk.Label(body, text="対象ID: " + " ".join(ids[:30]) + (" …" if len(ids) > 30 else ""), wraplength=520).grid(row=0, column=0, columnspan=2, sticky="w")
        owner = self._entry(body, "新しい所有国（空欄は維持）", 1)
        sync = tk.BooleanVar(value=False)
        ttk.Checkbutton(body, text="支配国も所有国と同じ国にする", variable=sync).grid(row=2, column=0, columnspan=2, sticky="w")
        mode = self._combo(body, "中核州の操作", ("変更しない", "追加", "削除", "置き換え"), 3)
        mode.set("変更しない")
        cores = self._text_area(body, "中核州の国タグ（例 GER FRA）", 4, 4)
        if len(paths) == 1:
            history = block_nodes(self.states[paths[0]]["state"], "history")
            ttk.Label(body, text=f"現在の所有国: {scalar(history, 'owner', '未設定')} / 中核: " + " ".join(node_value(n) for n in history if n.key == "add_core_of"), wraplength=520).grid(row=5, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Label(body, text="「置き換え」で空欄にすると中核をすべて解除します。\n初期履歴を変更します。日付付き履歴は保持します。\n複数の州は「変更した全ステートを保存」でまとめて保存してください。", wraplength=520).grid(row=6, column=0, columnspan=2, sticky="w", pady=6)
        def apply():
            try:
                if self.apply_ownership_changes(paths, owner.get(), mode.get(), cores.get("1.0", "end-1c"), sync.get()):
                    window.destroy()
            except ValueError as exc:
                messagebox.showerror("所有国・中核州", str(exc), parent=window)
        ttk.Button(body, text="編集に反映（保存前に確認できます）", command=apply).grid(row=7, column=0, columnspan=2, pady=8)
        body.columnconfigure(1, weight=1)
        return window

    def refresh_files(self):
        if not hasattr(self, "search"):
            return
        selected = {self.visible_paths[i] for i in self.file_list.curselection() if i < len(self.visible_paths)}
        owners = sorted({scalar(block_nodes(item["state"], "history"), "owner") for item in self.states.values()})
        self.owner_filter.configure(values=["すべての所有国"] + owners)
        query = self.search.get().strip().casefold()
        rows = []
        for path in self.files:
            item = self.states[path]
            state = item["state"]
            owner = scalar(block_nodes(state, "history"), "owner")
            state_id = scalar(state, "id", "0")
            name = scalar(state, "name", path.stem)
            if query and query not in f"{state_id} {name} {path.name} {owner}".casefold():
                continue
            if self.owner_filter.get() != "すべての所有国" and owner != self.owner_filter.get():
                continue
            changed = item.get("new_file", False) or item.get("baseline", item["source"]) != item["source"] or (path == self.current_path and self.dirty)
            mode = self.sort_order.get()
            number = lambda value: int(value) if str(value).isdigit() else 0
            key = name.casefold() if mode == "州名順" else -number(scalar(state, "manpower", "0")) if mode == "人的資源の多い順" else not changed if mode == "変更済み優先" else number(state_id)
            rows.append((key, path.name, path, f"{'* ' if changed else ''}{state_id} | {owner} | {name}"))
        rows.sort(key=lambda row: row[:2])
        self.visible_paths = [row[2] for row in rows]
        top = self.file_list.yview()[0]
        self.file_list.delete(0, tk.END)
        for idx, row in enumerate(rows):
            self.file_list.insert(tk.END, row[3])
            if row[2] in selected:
                self.file_list.selection_set(idx)
        self.file_list.yview_moveto(top)
        self.update_builtin_summary()
        if callable(self.on_states_changed):
            self.on_states_changed()

    def mark_dirty(self, _event=None):
        super().mark_dirty(_event)
        # Apply typed values to the state automatically; no separate "反映" step is needed.
        if self.current_path is not None:
            if self._stage_job:
                self.after_cancel(self._stage_job)
            self._stage_job = self.after(700, self._auto_stage)

    def _auto_stage(self):
        self._stage_job = None
        if self.dirty and self.stage_current(quiet=True):
            self.status.set("入力内容を反映しました。" + ("「Modへ反映」でModに保存します。" if self.in_builtin_mode() else "「変更した全ステートを保存」で保存します。"))

    def stage_current(self, quiet=False):
        if self.current_path is None or not self.dirty:
            return True
        try:
            item = self.states[self.current_path]
            values = self.collect_values()
            if values == self._shown_values:
                self.dirty = False
                return True
            source = render_replacements(item["source"], item["state_node"], values, self._shown_values)
            node = find_node(parse_script(source), "state")
            item.setdefault("baseline", item["source"])
            item.update(source=source, state_node=node, state=node.children)
            self._shown_values = values
            self.dirty = False
            self.refresh_files()
            return True
        except ValueError as exc:
            if quiet:
                self.status.set(f"入力を確認してください（まだ反映していません）: {exc}")
            else:
                messagebox.showerror("入力を確認してください", str(exc))
            return False

    def show_state(self, path):
        self.states[path].setdefault("baseline", self.states[path]["source"])
        for widget in (self.owner, self.controller, self.cores):
            widget.configure(state=tk.NORMAL)
        super().show_state(path)
        try:
            self._shown_values = self.collect_values()
        except ValueError:
            self._shown_values = None
        for widget in (self.owner, self.controller, self.cores):
            widget.configure(state=tk.NORMAL if path in self.ownership_paths else tk.DISABLED)
        self.refresh_files()
        if self.states[path].get("new_file", False):
            self.status.set(f"新規作成予定（未保存）: {path}")
        elif self.states[path]["source"] != self.states[path]["baseline"]:
            self.status.set(f"未保存の変更: {path.name}")

    def open_selected(self, _event=None):
        selection = self.file_list.curselection()
        if selection:
            path = self.visible_paths[selection[0]]
            if self.stage_current():
                self.show_state(path)
        return "break"

    def resolve_pending(self):
        if self.in_builtin_mode():
            # Standard-state edits live in the project, so switching away only needs the form applied.
            return self.stage_current()
        pending = self.dirty or any(item.get("new_file", False) or item.get("baseline", item["source"]) != item["source"] for item in self.states.values())
        if not pending:
            return True
        answer = messagebox.askyesnocancel("未保存のステート", "ステートの変更をすべて保存しますか？\n「いいえ」で変更を破棄します。")
        if answer is None:
            return False
        return self.save_all() if answer else True

    def open_folder(self, selected=None, confirm_pending=True):
        # Choose first: cancelling the picker must retain the current edits.
        selected = selected or filedialog.askdirectory(title="MODの history/states フォルダーを選択")
        if not selected or (confirm_pending and not self.resolve_pending()):
            return
        loaded, errors = {}, []
        for path in sorted(Path(selected).glob("*.txt")):
            try:
                source = path.read_text(encoding="utf-8-sig")
                node = find_node(parse_script(source), "state")
                if node is None:
                    raise ValueError("state ブロックがありません")
                loaded[path] = dict(source=source, baseline=source, state_node=node, state=node.children)
            except (OSError, UnicodeError, ValueError) as exc:
                errors.append(f"{path.name}: {exc}")
        if not loaded:
            messagebox.showerror("読込不可", "有効なステートがありません。\n" + "\n".join(errors[:10]))
            return
        self.folder, self.files, self.states = Path(selected), list(loaded), loaded
        self.ownership_paths.clear()
        self.current_path, self.dirty = None, False
        self.search.set("")
        self.owner_filter.set("すべての所有国")
        self.folder_label.configure(text=str(self.folder))
        self.show_state(self.files[0])
        if errors:
            messagebox.showwarning("一部のファイルを読み込めません", "\n".join(errors[:20]))

    def save_paths(self, paths):
        if self.in_builtin_mode():
            return self.export_changed()
        if not self.stage_current():
            return False
        pending = [p for p in paths if self.states[p].get("new_file", False) or self.states[p]["source"] != self.states[p].get("baseline", self.states[p]["source"])]
        try:
            for path in pending:
                item = self.states[path]
                if (item.get("new_file", False) and path.exists()) or (not item.get("new_file", False) and path.read_text(encoding="utf-8-sig") != item["baseline"]):
                    raise ValueError(f"別のアプリで変更されています。再読込して確認してください: {path.name}")
                parse_script(item["source"])
            for path in pending:
                item = self.states[path]
                path.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_text(path, item["source"], encoding="utf-8", backup=True)
                item["baseline"] = item["source"]
                item.pop("new_file", None)
            self.refresh_files()
            self.status.set(f"{len(pending)} 件を保存しました（元ファイルは .studio_backups に保存）")
            return True
        except (OSError, UnicodeError, ValueError) as exc:
            self.refresh_files()
            messagebox.showerror("保存エラー", f"{exc}\n未保存の変更は画面に保持されています。")
            return False

    def save_current(self):
        return self.save_paths([self.current_path]) if self.current_path else False

    def save_all(self):
        return self.save_paths(list(self.files))

    def reload_selected(self):
        if self.current_path is None:
            return
        item = self.states[self.current_path]
        pending = self.dirty or item["source"] != item.get("baseline", item["source"])
        if pending and not messagebox.askyesno("再読込", "このステートの未保存の変更を破棄しますか？"):
            return
        self.dirty = False
        super().reload_selected()
        self.refresh_files()

    def preview_current(self):
        if not self.current_path or not self.stage_current():
            return
        import difflib
        item = self.states[self.current_path]
        diff = "".join(difflib.unified_diff(item["baseline"].splitlines(True), item["source"].splitlines(True), fromfile="保存済み", tofile="編集後"))
        if item.get("new_file", False):
            diff = f"新規ファイルの作成予定: {self.current_path}\n\n" + item["source"]
        window = tk.Toplevel(self)
        window.title("保存前の変更内容")
        window.geometry("900x650")
        text = tk.Text(window, wrap=tk.NONE, font=("Consolas", 10))
        scrollbar = ttk.Scrollbar(window, command=text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert("1.0", diff or "変更はありません。")
        text.configure(state=tk.DISABLED)

    def bulk_edit(self):
        paths = [self.visible_paths[i] for i in self.file_list.curselection()]
        if not paths:
            messagebox.showinfo("一括編集", "一覧で対象のステートを選択してください。")
            return
        if not self.stage_current():
            return
        window = tk.Toplevel(self)
        window.title(f"{len(paths)} 件のステートを一括編集")
        window.transient(self.winfo_toplevel())
        window.grab_set()
        body = ttk.Frame(window, padding=16)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text="空欄は変更しません。反映後にプレビュー・保存できます。").grid(row=0, column=0, columnspan=2)
        fields = {}
        for row, (key, label) in enumerate((("owner", "所有国"), ("controller", "支配国"), ("core", "中核州に追加する国"), ("manpower", "人的資源（置換）"), ("resource", "資源名（例 steel）"), ("resource_value", "資源量（置換）"), ("building", "建物名（例 infrastructure）"), ("building_value", "建物数（置換）")), 1):
            fields[key] = self._entry(body, label, row)

        def apply():
            values = {k: w.get().strip() for k, w in fields.items()}
            try:
                changes, history = {}, {}
                for key in ("owner", "controller", "core"):
                    value = values[key].upper()
                    if value and not re.fullmatch(r"[A-Z][A-Z0-9]{2}", value):
                        raise ValueError("国タグは英数字3文字で入力してください。")
                    values[key] = value
                if any(values[key] for key in ("owner", "controller", "core")) and any(path not in self.ownership_paths for path in paths):
                    raise ValueError("所有国・中核州は、地図・ステートIDから読み込んだファイルだけ変更できます。")
                for key in ("owner", "controller"):
                    if values[key]:
                        history[key] = values[key]
                for key in ("manpower", "resource_value", "building_value"):
                    if values[key] and not re.fullmatch(r"[0-9]+", values[key]):
                        raise ValueError("数量は0以上の整数で入力してください。")
                if values["manpower"]:
                    changes["manpower"] = values["manpower"]
                for field, container in (("resource", changes), ("building", history)):
                    key, amount = values[field], values[field + "_value"]
                    if bool(key) != bool(amount):
                        raise ValueError("資源・建物は名前と数量を両方入力してください。")
                    if key:
                        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                            raise ValueError("資源・建物の名前はIDで入力してください。")
                        container["resources" if field == "resource" else "buildings"] = {key: amount}
                if history:
                    changes["history"] = history
                if not changes and not values["core"]:
                    raise ValueError("変更する項目を入力してください。")
                prepared = []
                for path in paths:
                    item = self.states[path]
                    updates = copy.deepcopy(changes)
                    if values["core"]:
                        cores = [node.value for node in block_nodes(item["state"], "history") if node.key == "add_core_of"]
                        updates.setdefault("history", {})["add_core_of"] = sorted(set(cores + [values["core"]]))
                    source = patch_state_block(item["source"], item["state_node"], updates)
                    node = find_node(parse_script(source), "state")
                    prepared.append((item, source, node))
                for item, source, node in prepared:
                    item.setdefault("baseline", item["source"])
                    item.update(source=source, state_node=node, state=node.children)
                if self.current_path in paths:
                    self.show_state(self.current_path)
                self.refresh_files()
                self.status.set(f"{len(paths)} 件に反映しました。全ステート保存で確定します。")
                window.destroy()
            except ValueError as exc:
                messagebox.showerror("入力エラー", str(exc), parent=window)

        ttk.Button(body, text="選択したステートへ反映", command=apply).grid(row=9, column=0, columnspan=2, pady=12)


EDITOR_TEXT_SUFFIXES = {".txt", ".yml", ".yaml", ".gui", ".gfx", ".asset", ".lua", ".csv", ".mod", ".json", ".map", ".cwt", ".md"}
EDITOR_SKIP_FOLDERS = {".git", ".studio_backups", "__pycache__", "node_modules", "build", "dist"}
HOI4_COMPLETIONS = {
    "focus_tree": "国家方針ツリー", "focus": "国家方針", "id": "識別ID", "icon": "アイコンのGFX名",
    "prerequisite": "前提となる国家方針", "mutually_exclusive": "排他的な国家方針", "relative_position_id": "相対配置の基準NF",
    "completion_reward": "国家方針の完了報酬", "available": "利用条件", "bypass": "自動達成の条件",
    "cost": "コスト", "x": "横位置", "y": "縦位置", "country": "国家設定", "default": "既定の設定",
    "country_event": "国家イベント", "news_event": "ニュースイベント", "add_namespace": "イベントの名前空間",
    "title": "タイトルのローカライズキー", "desc": "説明のローカライズキー", "picture": "画像指定",
    "trigger": "発生条件", "is_triggered_only": "効果から呼び出すイベント", "option": "イベントの選択肢",
    "ai_chance": "AIの選択割合", "ai_will_do": "AIの優先度", "factor": "倍率", "modifier": "補正",
    "ideas": "国民精神の定義", "add_ideas": "国民精神を追加", "remove_ideas": "国民精神を削除",
    "allowed": "使用可能な国家の条件", "visible": "表示条件", "original_tag": "元の国家タグ",
    "state": "ステート定義", "history": "初期状態・履歴", "owner": "所有国", "controller": "支配国",
    "add_core_of": "中核州を追加", "manpower": "人的資源", "buildings": "建物", "resources": "資源",
    "provinces": "所属プロヴィンス", "victory_points": "勝利点", "state_category": "州カテゴリ",
    "if": "条件分岐", "else": "条件を満たさない場合", "limit": "条件", "always": "常に成立する条件",
    "NOT": "否定条件", "OR": "いずれかの条件", "AND": "すべての条件", "ROOT": "基準国家のスコープ",
    "yes": "有効", "no": "無効", "add_political_power": "政治力の増減", "add_stability": "安定度の増減",
    "add_war_support": "戦争協力度の増減", "set_country_flag": "国家フラグを設定", "has_country_flag": "国家フラグを確認",
}


def inspect_hoi4_script(source):
    """Structural checks only; does not claim to validate HOI4's effect database."""
    starts = [0] + [match.end() for match in re.finditer("\n", source)]
    def location(offset):
        line = bisect.bisect_right(starts, offset)
        return line, offset - starts[line - 1] + 1
    problems, pairs, stack = [], {}, []
    quoted_start, escaped, comment = None, False, False
    for offset, char in enumerate(source):
        if comment:
            comment = char != "\n"
            continue
        if quoted_start is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted_start = None
            continue
        if char == "#":
            comment = True
        elif char == '"':
            quoted_start = offset
        elif char == "{":
            stack.append(offset)
        elif char == "}":
            if stack:
                opening = stack.pop()
                pairs[opening], pairs[offset] = offset, opening
            else:
                problems.append((*location(offset), "対応する { がありません"))
    for offset in stack:
        problems.append((*location(offset), "ブロックを閉じる } がありません"))
    if quoted_start is not None:
        problems.append((*location(quoted_start), "文字列を閉じる引用符がありません"))
    outline = []
    if not problems:
        try:
            pending = [(node, 0) for node in reversed(parse_script(source))]
            seen_ids = {}
            while pending:
                node, depth = pending.pop()
                if node.key and node.value is None:
                    identity = find_node(node.children, "id")
                    label = node.key + ("  ·  " + node_value(identity) if identity else "")
                    outline.append(dict(label=label, key=node.key, line=location(node.start)[0],
                                        end_line=location(node.end - 1)[0], depth=depth,
                                        start=node.value_start, end=node.end - 1))
                    if identity and node.key in {"focus", "country_event", "news_event"}:
                        group = "focus" if node.key == "focus" else "event"
                        key = (group, node_value(identity))
                        if key in seen_ids:
                            problems.append((*location(identity.start), f"ID {key[1]} が {seen_ids[key]} 行と重複しています"))
                        else:
                            seen_ids[key] = location(identity.start)[0]
                    pending.extend((child, depth + 1) for child in reversed(node.children))
        except ValueError as exc:
            problems.append((1, 1, f"スクリプトの構文を確認してください: {exc}"))
        except RecursionError:
            problems.append((1, 1, "ネストが深いため構造の解析を中止しました"))
    return {"pairs": pairs, "problems": sorted(problems), "outline": outline}


def read_editor_text(path):
    if path.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("5 MBを超えるファイルです")
    raw = path.read_bytes()
    if b"\0" in raw:
        raise ValueError("バイナリファイルです")
    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        return raw.decode(encoding), encoding, raw
    except UnicodeDecodeError:
        return raw.decode("cp1252"), "cp1252", raw


def editor_literal_pattern(query, match_case=False, whole_word=False):
    pattern = re.escape(query)
    if whole_word:
        pattern = r"(?<!\w)" + pattern + r"(?!\w)"
    return re.compile(pattern, 0 if match_case else re.IGNORECASE)


def editor_search_spans(source, query, match_case=False, whole_word=False, limit=10000):
    if not query:
        return [], False
    spans = []
    for match in editor_literal_pattern(query, match_case, whole_word).finditer(source):
        if len(spans) == limit:
            return spans, True
        spans.append(match.span())
    return spans, False


def iter_workspace_files(root, cancel=None):
    """Skip generated folders and links, keep discovery off the Tk event loop."""
    for folder, directories, names in os.walk(root, followlinks=False):
        if cancel and cancel.is_set():
            return
        directories[:] = [name for name in directories if name not in EDITOR_SKIP_FOLDERS
                          and not name.startswith(".") and not (Path(folder) / name).is_symlink()
                          and not getattr(Path(folder) / name, "is_junction", lambda: False)()]
        for name in names:
            if cancel and cancel.is_set():
                return
            path = Path(folder) / name
            if not name.startswith(".") and not path.is_symlink():
                yield path


def search_workspace_text(root, snapshots, regex, glob, cancel):
    rows, scanned, skipped, seen = [], 0, 0, set()
    def add(target, label, content):
        for number, line in enumerate(content.splitlines(), 1):
            if cancel.is_set() or len(rows) >= 1000:
                break
            match = regex.search(line)
            if match:
                rows.append((target, number, match.start() + 1, label, line.strip()[:300]))
    for doc_id, path, name, content in snapshots:
        if cancel.is_set() or len(rows) >= 1000:
            break
        label = str(path.relative_to(root)) if path and root and path.is_relative_to(root) else str(path or name)
        if path:
            seen.add(os.path.normcase(str(path.resolve())))
        if fnmatch.fnmatch(label.replace("\\", "/").casefold(), glob.casefold()):
            scanned += 1
            add((doc_id, path), label, content)
    if root:
        for path in iter_workspace_files(root, cancel):
            if len(rows) >= 1000:
                break
            label = str(path.relative_to(root))
            if path.suffix.lower() not in EDITOR_TEXT_SUFFIXES or os.path.normcase(str(path.resolve())) in seen or not fnmatch.fnmatch(label.replace("\\", "/").casefold(), glob.casefold()):
                continue
            try:
                content, _encoding, _raw = read_editor_text(path)
                scanned += 1
                add((None, path), label, content)
            except (OSError, UnicodeError, ValueError):
                skipped += 1
    return rows, scanned, skipped, len(rows) >= 1000, cancel.is_set()


def find_hoi4_install():
    steam = Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Steam"
    libraries = [steam]
    config = steam / "steamapps/libraryfolders.vdf"
    try:
        libraries.extend(Path(match.replace("\\\\", "\\")) for match in re.findall(r'"path"\s+"([^"]+)"', config.read_text(encoding="utf-8")))
    except (OSError, UnicodeError):
        pass
    for library in libraries:
        game = library / "steamapps/common/Hearts of Iron IV"
        if (game / "map/default.map").is_file():
            return str(game)
    return ""


WORLDMAP_PARTS = ("map/default.map", "map/provinces.bmp", "map/definition.csv", "history/states")


def game_worldmap_root():
    """The world map of the HOI4 installed on this PC. The tool ships no game files, so the map, the
    standard states and their Japanese names are always read from the game (and never written to)."""
    game = find_hoi4_install()
    if not game:
        raise ValueError("HOI4 本体が見つかりません。Steam で HOI4 をインストールしてから開き直してください。"
                         "\n（地図の画面では「独自の本体地図…」から HOI4 のフォルダーを選んで開くこともできます）")
    root = Path(game)
    missing = [part for part in WORLDMAP_PARTS if not (root / part).exists()]
    if missing:
        raise ValueError(f"HOI4 本体の地図データが見つかりません（{', '.join(missing)}）。ゲームのファイルの整合性を確認してください。")
    return root


class ProvinceBitmap:
    """Read uncompressed 24/32-bit BMP pixels without third-party packages."""
    def __init__(self, path):
        self.raw = Path(path).read_bytes()
        if len(self.raw) < 54 or self.raw[:2] != b"BM":
            raise ValueError("プロヴィンス地図が有効なBMPではありません。")
        self.offset = struct.unpack_from("<I", self.raw, 10)[0]
        header = struct.unpack_from("<I", self.raw, 14)[0]
        self.width, height, planes, depth, compression = struct.unpack_from("<iiHHI", self.raw, 18)
        if header < 40 or planes != 1 or self.width < 1 or height == 0 or depth not in (24, 32) or compression != 0:
            raise ValueError("地図は非圧縮24bit/32bit BMPに対応しています。")
        self.height, self.top_down = abs(height), height < 0
        self.pixel_bytes = depth // 8
        self.stride = ((self.width * depth + 31) // 32) * 4
        if self.offset < 14 + header or len(self.raw) < self.offset + self.stride * self.height:
            raise ValueError("BMPの画素データが不足しています。")

    def color(self, x, y):
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        row = y if self.top_down else self.height - 1 - y
        index = self.offset + row * self.stride + x * self.pixel_bytes
        return self.raw[index + 2] << 16 | self.raw[index + 1] << 8 | self.raw[index]


class StateMapData:
    def __init__(self, game, mod=None, progress=None):
        self.game = Path(game).resolve()
        self.mod = Path(mod).resolve() if mod else None
        self.states, self.province_states, self.colors, self.province_types = {}, {}, {}, {}
        self.province_colors = {}
        self.bounds, self.anchors = {}, {}
        self.report = progress or (lambda message: None)
        if not (self.game / "map/default.map").is_file():
            raise ValueError("HOI4本体のフォルダーを指定してください（map/default.mapが必要です）。")
        if self.mod is not None and not self.mod.is_dir():
            raise ValueError("Modフォルダーが見つかりません。")
        settings = {}
        for root in (self.game, self.mod):
            if root and (root / "map/default.map").is_file():
                settings.update({node.key: node_value(node) for node in parse_script((root / "map/default.map").read_text(encoding="utf-8-sig")) if node.key and node.value is not None})
        def map_file(key, default):
            relative = Path("map") / settings.get(key, default)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("default.map内のファイル指定が不正です。")
            for root in (self.mod, self.game):
                if root and (root / relative).is_file():
                    return root / relative
            raise ValueError(f"地図ファイルが見つかりません: {relative}")
        self.report("プロヴィンス地図を読み込み中…")
        self.bitmap = ProvinceBitmap(map_file("provinces", "provinces.bmp"))
        definition = map_file("definitions", "definition.csv")
        for line in definition.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            columns = line.split(";")
            if len(columns) < 5 or not columns[0].isdigit():
                continue
            try:
                pid = int(columns[0])
                rgb = tuple(int(value) for value in columns[1:4])
                if any(not 0 <= value <= 255 for value in rgb):
                    raise ValueError()
            except ValueError:
                raise ValueError(f"definition.csvの値が不正です: {line[:100]}") from None
            color = rgb[0] << 16 | rgb[1] << 8 | rgb[2]
            if color in self.colors and self.colors[color] != pid:
                raise ValueError("definition.csvに同じ色のプロヴィンスが複数あります。")
            self.colors[color] = pid
            self.province_colors[pid] = color
            self.province_types[pid] = columns[4]
        paths = {}
        replace_states = False
        if self.mod and (self.mod / "descriptor.mod").is_file():
            nodes = parse_script((self.mod / "descriptor.mod").read_text(encoding="utf-8-sig"))
            replace_states = any(node.key == "replace_path" and node_value(node).replace("\\", "/").strip("/") in {"history", "history/states"} for node in nodes)
        for root in (None if replace_states else self.game, self.mod):
            if root:
                for path in sorted((root / "history/states").glob("*.txt")):
                    paths[path.name.casefold()] = path
        self.report("ステートIDとプロヴィンスの対応を読み込み中…")
        for path in paths.values():
            try:
                nodes = parse_script(path.read_text(encoding="utf-8-sig"))
                state = find_node(nodes, "state")
                if state is None or state.value is not None:
                    raise ValueError("stateブロックがありません")
                sid = int(scalar(state.children, "id"))
                if sid < 1 or sid in self.states:
                    raise ValueError(f"ステートID {sid} が不正・重複しています。同じ州は元と同じファイル名で上書きしてください")
                provinces = [int(node_value(node)) for node in block_nodes(state.children, "provinces") if node.key is None and node.value is not None]
                for pid in provinces:
                    if pid in self.province_states:
                        raise ValueError(f"プロヴィンス {pid} が複数の州に所属しています")
                    self.province_states[pid] = sid
                self.states[sid] = dict(id=sid, key=scalar(state.children, "name", f"STATE_{sid}"),
                                        name=scalar(state.children, "name", f"STATE_{sid}"),
                                        owner=scalar(block_nodes(state.children, "history"), "owner"),
                                        provinces=provinces, path=path)
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise ValueError(f"{path.name}: {exc}") from exc
        if not self.states:
            raise ValueError("ステート定義が見つかりません。")
        names = {}
        expression = re.compile(r'^\s*(STATE_[0-9]+):(?:[0-9]+)?\s*"((?:\\.|[^"\\])*)"', re.MULTILINE)
        for root in (self.game, self.mod):
            if root:
                locale = root / "localisation/japanese"
                candidates = sorted(locale.glob("*state*.yml")) if root == self.game else sorted(locale.rglob("*.yml"))
                for path in candidates:
                    try:
                        names.update(expression.findall(path.read_text(encoding="utf-8-sig")))
                    except (OSError, UnicodeError):
                        continue
        for state in self.states.values():
            state["name"] = names.get(state["key"], state["key"])
        self.editable_paths = {sid: state["path"].resolve() for sid, state in self.states.items()
                               if self.mod and self.mod != self.game and state["path"].resolve().is_relative_to(self.mod / "history/states")}
        self.report("検索・地図ラベルの位置を準備中…")
        step = max(1, self.bitmap.width // 1400)
        for y in range(0, self.bitmap.height, step):
            for x in range(0, self.bitmap.width, step):
                sid = self.pick(x, y)[1]
                if sid is not None:
                    if sid not in self.bounds:
                        self.bounds[sid] = [x, y, x, y]
                        self.anchors[sid] = (x, y)
                    else:
                        bounds = self.bounds[sid]
                        bounds[0], bounds[1] = min(bounds[0], x), min(bounds[1], y)
                        bounds[2], bounds[3] = max(bounds[2], x), max(bounds[3], y)
        for sid, bounds in self.bounds.items():
            center = ((bounds[0] + bounds[2]) // 2, (bounds[1] + bounds[3]) // 2)
            if self.pick(*center)[1] == sid:
                self.anchors[sid] = center
        # Tiny islands can fall between the coarse samples. Find a correctly aligned BMP pixel.
        for sid, state in self.states.items():
            if sid in self.anchors:
                continue
            for pid in state["provinces"]:
                color = self.province_colors.get(pid)
                if color is None:
                    continue
                needle = bytes((color & 255, color >> 8 & 255, color >> 16))
                position = self.bitmap.raw.find(needle, self.bitmap.offset)
                while position >= 0:
                    row, column = divmod(position - self.bitmap.offset, self.bitmap.stride)
                    if column % self.bitmap.pixel_bytes == 0 and column // self.bitmap.pixel_bytes < self.bitmap.width and row < self.bitmap.height:
                        x = column // self.bitmap.pixel_bytes
                        y = row if self.bitmap.top_down else self.bitmap.height - 1 - row
                        self.anchors[sid] = (x, y)
                        self.bounds[sid] = [x, y, x, y]
                        break
                    position = self.bitmap.raw.find(needle, position + 1)
                if sid in self.anchors:
                    break

    def pick(self, x, y):
        color = self.bitmap.color(math.floor(x), math.floor(y))
        pid = self.colors.get(color)
        return pid, self.province_states.get(pid)

    @staticmethod
    def palette(identity):
        value = sum((i + 1) * ord(char) for i, char in enumerate(str(identity)))
        value = (value * 2654435761) & 0xffffff
        return (65 + (value >> 16) % 150, 65 + (value >> 8) % 150, 65 + value % 150)

    def render(self, width, height, scale, offset_x, offset_y, mode="ステート別", selected=None, cancelled=None):
        """Paint constant-colour spans in bulk, rather than visiting every display pixel."""
        width, height = max(1, int(width)), max(1, int(height))
        selected_ids = set(selected) if isinstance(selected, (set, frozenset, list, tuple)) else ({selected} if selected is not None else set())
        background, ocean, border, highlight = bytes((22, 29, 38)), bytes((37, 68, 95)), bytes((35, 42, 45)), bytes((255, 220, 70))
        pixels = bytearray(background * (width * height))
        state_colors = {sid: bytes(self.palette(sid if mode != "所有国別" else state["owner"] or sid)) for sid, state in self.states.items()}
        bitmap = self.bitmap
        if not hasattr(self, "_row_runs"):
            self._row_runs = OrderedDict()
        pattern = re.compile(rb"(.{" + str(bitmap.pixel_bytes).encode("ascii") + rb"})\1*", re.DOTALL)
        first_x = math.floor(-offset_x / scale)
        last_x = math.floor((width - 1 - offset_x) / scale)
        previous, painted = [], {}
        for sy in range(height):
            if cancelled and cancelled():
                return None
            y = math.floor((sy - offset_y) / scale)
            if not 0 <= y < bitmap.height:
                previous = []
                continue
            if y not in painted:
                runs = self._row_runs.get(y)
                if runs is None:
                    row = y if bitmap.top_down else bitmap.height - 1 - y
                    at = bitmap.offset + row * bitmap.stride
                    raw = bitmap.raw[at:at + bitmap.width * bitmap.pixel_bytes]
                    runs = []
                    for match in pattern.finditer(raw):
                        bgr = match.group(1)
                        color = bgr[2] << 16 | bgr[1] << 8 | bgr[0]
                        sid = self.province_states.get(self.colors.get(color))
                        runs.append((match.start() // bitmap.pixel_bytes, match.end() // bitmap.pixel_bytes,
                                     sid, bytes((bgr[2], bgr[1], bgr[0]))))
                    self._row_runs[y] = runs
                    if len(self._row_runs) > 1024:
                        self._row_runs.popitem(last=False)
                else:
                    self._row_runs.move_to_end(y)
                line, spans, left = bytearray(background * width), [], None
                first = bisect.bisect_right(runs, first_x, key=lambda item: item[1])
                last = bisect.bisect_right(runs, last_x, key=lambda item: item[0])
                for start, end, sid, original in runs[first:last]:
                    a = max(0, math.ceil(offset_x + start * scale))
                    b = min(width, math.ceil(offset_x + end * scale))
                    if b <= a:
                        continue
                    rgb = highlight if sid in selected_ids else (original if mode == "プロヴィンス別" else state_colors.get(sid, ocean))
                    line[a * 3:b * 3] = rgb * (b - a)
                    if mode != "プロヴィンス別" and sid is not None and sid not in selected_ids and left is not None and sid != left:
                        line[a * 3:a * 3 + 3] = border
                    spans.append((a, b, sid))
                    left = sid
                painted[y] = (line, spans)
            line, spans = painted[y]
            output = bytearray(line)
            if mode != "プロヴィンス別" and previous and previous is not spans:
                i = j = 0
                while i < len(spans) and j < len(previous):
                    a, b, sid = spans[i]
                    pa, pb, psid = previous[j]
                    lo, hi = max(a, pa), min(b, pb)
                    if hi > lo and sid is not None and psid is not None and sid != psid and sid not in selected_ids:
                        output[lo * 3:hi * 3] = border * (hi - lo)
                    if b <= pb:
                        i += 1
                    if pb <= b:
                        j += 1
            pixels[sy * width * 3:(sy + 1) * width * 3] = output
            previous = spans
        return f"P6\n{width} {height}\n255\n".encode("ascii") + pixels


def stretch_map_frame(rgb, width, height, out_width, out_height, ratio, x, y):
    """Scale a cached frame using Windows' native raster operations (no extra packages)."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    class BitmapInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                    ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                    ("image_size", wintypes.DWORD), ("xppm", wintypes.LONG), ("yppm", wintypes.LONG),
                    ("used", wintypes.DWORD), ("important", wintypes.DWORD)]
    gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi.CreateCompatibleDC.restype = wintypes.HDC
    gdi.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(BitmapInfo), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    gdi.CreateDIBSection.restype = wintypes.HBITMAP
    gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HANDLE]
    gdi.SelectObject.restype = wintypes.HANDLE
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi.DeleteDC.argtypes = [wintypes.HDC]
    gdi.StretchBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi.GdiFlush.argtypes = []
    resources = []
    try:
        for w, h in ((width, height), (out_width, out_height)):
            dc = gdi.CreateCompatibleDC(None)
            if not dc:
                raise OSError("地図描画用DCを作成できません")
            resources.append([dc, None, None])
            info = BitmapInfo(ctypes.sizeof(BitmapInfo), w, -h, 1, 32, 0, w * h * 4, 0, 0, 0, 0)
            pointer = ctypes.c_void_p()
            bitmap = gdi.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(pointer), None, 0)
            resources[-1][1] = bitmap
            if not bitmap or not pointer.value:
                raise OSError("地図描画用ビットマップを作成できません")
            resources[-1][2] = gdi.SelectObject(dc, bitmap)
            resources[-1].append(pointer)
        source = bytearray(width * height * 4)
        source[0::4], source[1::4], source[2::4] = rgb[2::3], rgb[1::3], rgb[0::3]
        ctypes.memmove(resources[0][3], bytes(source), len(source))
        background = bytes((38, 29, 22, 0)) * (out_width * out_height)
        ctypes.memmove(resources[1][3], background, len(background))
        if not gdi.StretchBlt(resources[1][0], round(x), round(y), max(1, round(width * ratio)),
                              max(1, round(height * ratio)), resources[0][0], 0, 0, width, height, 0x00CC0020):
            raise OSError("地図の拡大縮小に失敗しました")
        gdi.GdiFlush()
        raw = ctypes.string_at(resources[1][3], out_width * out_height * 4)
        result = bytearray(out_width * out_height * 3)
        result[0::3], result[1::3], result[2::3] = raw[2::4], raw[1::4], raw[0::4]
        return f"P6\n{out_width} {out_height}\n255\n".encode("ascii") + result
    finally:
        for dc, bitmap, old, *_ in reversed(resources):
            if old:
                gdi.SelectObject(dc, old)
            if bitmap:
                gdi.DeleteObject(bitmap)
            gdi.DeleteDC(dc)


class StateMapViewer(ttk.Frame):
    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio, self.model = studio, None
        self.messages = queue.Queue()
        self.scale, self.offset_x, self.offset_y = 1.0, 0.0, 0.0
        self.selected = None
        self.selected_ids = set()
        self.label_items = {}
        self.generation = 0
        self.render_running = False
        self.render_generation = 0
        self.render_job = None
        self.image = None
        self.last_frame = None
        self.world_frame = None
        self.world_key = None
        self.world_target = None
        self.frame_is_original = False
        self.motion_job = None
        self._pan = None
        self.auto_started = False
        self.pan_job = None
        self.pan_epoch = 0
        self.pan_refresh_running = False
        self.pan_display_offset = None
        self.pan_refresh_time = 0.0
        sources = ttk.Frame(self, padding=6)
        sources.pack(fill=tk.X)
        self.game_path = tk.StringVar(value="")
        self.mod_path = tk.StringVar(value=str(studio.workspace_root or ""))
        ttk.Label(sources, text="標準地図は、この PC の HOI4 本体から読み込みます（Steam の場所を自動で探します）").grid(row=0, column=0, columnspan=3, sticky="w", padx=3)
        for row, (label, variable) in enumerate((("Mod（任意）", self.mod_path),), start=1):
            ttk.Label(sources, text=label).grid(row=row, column=0, sticky="w", padx=3, pady=3)
            ttk.Entry(sources, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=3, pady=3)
            ttk.Button(sources, text="選択…", command=lambda var=variable: self.choose_folder(var)).grid(row=row, column=2, padx=3)
        sources.columnconfigure(1, weight=1)
        self.load_button = ttk.Button(sources, text="標準地図を開く／再読込", command=self.load)
        self.load_button.grid(row=0, column=3, rowspan=2, padx=6)
        ttk.Button(sources, text="独自の本体地図…", command=self.load_custom).grid(row=0, column=4, rowspan=2, padx=3)
        ttk.Button(sources, text="ステートフォルダーを読み込む…", command=self.load_state_folder).grid(row=2, column=1, sticky="w", padx=3, pady=3)
        self.ownership_button = ttk.Button(sources, text="選択した州の所有国・中核州を変更…", command=self.edit_ownership, state=tk.DISABLED)
        self.ownership_button.grid(row=2, column=2, columnspan=3, sticky="w", padx=3, pady=3)
        tools = ttk.Frame(self, padding=(6, 0))
        tools.pack(fill=tk.X)
        self.mode = tk.StringVar(value="ステート別")
        view = ttk.Combobox(tools, textvariable=self.mode, values=("ステート別", "所有国別", "プロヴィンス別"), state="readonly", width=15)
        view.pack(side=tk.LEFT, padx=3)
        view.bind("<<ComboboxSelected>>", self.request_render)
        self.show_ids = tk.BooleanVar(value=True)
        ttk.Checkbutton(tools, text="州IDを表示", variable=self.show_ids, command=self.request_render).pack(side=tk.LEFT, padx=5)
        for label, command in (("全体表示", self.fit), ("＋", lambda: self.zoom(1.2)), ("−", lambda: self.zoom(1 / 1.2)),
                               ("選択IDをコピー", self.copy_state_id), ("選択解除", self.clear_selection), ("ステート編集へ", self.edit_selected)):
            ttk.Button(tools, text=label, command=command).pack(side=tk.LEFT, padx=2)
        self.zoom_text = tk.StringVar(value="100%")
        ttk.Label(tools, textvariable=self.zoom_text, width=8).pack(side=tk.LEFT, padx=5)
        ttk.Label(self, text="左クリック: 選択  /  Shift＋左クリック: 複数選択・解除  /  右・中ドラッグ: 移動  /  ホイール: 拡大縮小  /  Ctrl+C: 選択IDをコピー", padding=6).pack(fill=tk.X)
        province_tools=ttk.Frame(self,padding=(6,0,6,4));province_tools.pack(fill=tk.X)
        ttk.Label(province_tools,text='プロビンスID:').pack(side=tk.LEFT)
        self.province_query=tk.StringVar();self.selected_province=None
        ttk.Entry(province_tools,textvariable=self.province_query,width=12).pack(side=tk.LEFT,padx=5)
        ttk.Button(province_tools,text='IDから場所を表示',command=self.jump_province).pack(side=tk.LEFT,padx=3)
        ttk.Button(province_tools,text='プロビンスIDをコピー',command=self.copy_province_id).pack(side=tk.LEFT,padx=3)
        ttk.Label(province_tools,text='地図をクリックすると入力欄にも表示します').pack(side=tk.LEFT,padx=8)
        country_tools=ttk.Frame(self,padding=(6,0,6,4));country_tools.pack(fill=tk.X)
        ttk.Label(country_tools,text='国タグで選択:').pack(side=tk.LEFT)
        self.country_query=ttk.Combobox(country_tools,width=10)
        self.country_query.pack(side=tk.LEFT,padx=5)
        self.country_query.bind('<Return>',lambda _e:self.select_country(self.country_query.get()) or 'break')
        self.country_query.bind('<<ComboboxSelected>>',lambda _e:self.select_country(self.country_query.get()))
        ttk.Button(country_tools,text='この国の州を全選択',command=lambda:self.select_country(self.country_query.get())).pack(side=tk.LEFT,padx=3)
        ttk.Button(country_tools,text='選択に追加',command=lambda:self.select_country(self.country_query.get(),add=True)).pack(side=tk.LEFT,padx=3)
        ttk.Label(country_tools,text='Ctrl+クリック: その州の所有国をまとめて選択（Ctrl+Shiftで追加）').pack(side=tk.LEFT,padx=8)
        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True, padx=6)
        left = ttk.Frame(split, width=250)
        split.add(left, weight=1)
        self.search = tk.StringVar()
        ttk.Label(left, text="州ID・州名・所有国で検索").pack(anchor="w")
        search_entry = ttk.Entry(left, textvariable=self.search)
        search_entry.pack(fill=tk.X, pady=4)
        search_entry.bind("<Return>", self.jump_search)
        self.listing = ttk.Treeview(left, columns=("id", "name", "owner"), show="headings", selectmode="browse")
        for key, label, width in (("id", "ID", 50), ("name", "州名", 160), ("owner", "所有国", 60)):
            self.listing.heading(key, text=label)
            self.listing.column(key, width=width, minwidth=40)
        bar = ttk.Scrollbar(left, command=self.listing.yview)
        self.listing.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listing.pack(fill=tk.BOTH, expand=True)
        self.listing.bind("<Double-1>", self.select_from_list)
        self.listing.bind("<Return>", self.select_from_list)
        self.search.trace_add("write", self.filter_states)
        right = ttk.Frame(split)
        split.add(right, weight=4)
        self.canvas = tk.Canvas(right, background="#161d26", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.info = tk.StringVar(value="地図を読み込んでクリックすると、ステートIDとプロヴィンスIDを表示します。")
        ttk.Label(self, textvariable=self.info, padding=6, wraplength=1000).pack(fill=tk.X)
        self.status = tk.StringVar(value="標準地図は HOI4 本体から読み込みます。州を選んで「ステート編集へ」。Modを指定すると変更を重ねます。")
        ttk.Label(self, textvariable=self.status, padding=(6, 2)).pack(fill=tk.X)
        self.canvas.bind("<Configure>", self.request_render)
        self.canvas.bind("<Map>", self.open_default_once)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Shift-Button-1>", self.click)
        self.canvas.bind("<Shift-Double-1>", self.click)
        self.canvas.bind("<Control-Button-1>", self.click_country)
        self.canvas.bind("<Control-Shift-Button-1>", self.click_country)
        self.canvas.bind("<Control-c>", lambda _: self.copy_state_id() or "break")
        self.canvas.bind("<Escape>", lambda _: self.clear_selection())
        self.canvas.bind("<ButtonPress-3>", self.pan_start)
        self.canvas.bind("<B3-Motion>", self.pan_move)
        self.canvas.bind("<ButtonRelease-3>", self.pan_end)
        self.canvas.bind("<ButtonPress-2>", self.pan_start)
        self.canvas.bind("<B2-Motion>", self.pan_move)
        self.canvas.bind("<ButtonRelease-2>", self.pan_end)
        self.canvas.bind("<MouseWheel>", self.mousewheel)
        self.canvas.bind("<Button-4>", lambda event: self.zoom(1.25, event.x, event.y) or "break")
        self.canvas.bind("<Button-5>", lambda event: self.zoom(0.8, event.x, event.y) or "break")
        self.canvas.bind("<Key-plus>", lambda _: self.zoom(1.2))
        self.canvas.bind("<Key-equal>", lambda _: self.zoom(1.2))
        self.canvas.bind("<Key-minus>", lambda _: self.zoom(1 / 1.2))
        self.canvas.bind("<Key-0>", lambda _: self.fit())
        self.canvas.bind("<Double-1>", lambda event: self.zoom(1.5, event.x, event.y))
        self.after(100, self.poll)

    def open_default_once(self, _event=None):
        if not self.auto_started:
            self.auto_started = True
            if self.model is None and not self.generation:
                self.load()

    def load_custom(self):
        selected = filedialog.askdirectory(title="独自のHOI4本体地図を選択", parent=self)
        if selected:
            self.game_path.set(selected)
            self.load(custom=True)

    def editable_selection(self):
        if self.model is None:
            return []
        ids = sorted(self.selected_ids or ({self.selected} if self.selected is not None else set()))
        paths = getattr(self.model, "editable_paths", {})
        if not ids:
            return []
        if all(sid in paths and paths[sid].is_file() for sid in ids):
            return ids
        return ids if self.builtin_paths(ids) else []

    def _builtin_index(self):
        """State ID -> bundled state path, for map states that come from the standard data."""
        editor = getattr(self.studio, "embedded_state_editor", None)
        if self.model is None or editor is None or not editor.ensure_builtin():
            return {}
        if getattr(self, "_builtin_cache", (None,))[0] is not self.model:
            index = {}
            for sid, state in self.model.states.items():
                path = state["path"].resolve()
                if path in editor.builtin:
                    index[sid] = path
            self._builtin_cache = (self.model, index)
        return self._builtin_cache[1]

    def push_selection_to_editor(self):
        """Carry the map selection over when the state editor is opened. Only a changed selection
        is applied, so a selection made inside the editor survives switching tabs back and forth."""
        editor = getattr(self.studio, "embedded_state_editor", None)
        ids = sorted(self.selected_ids or ({self.selected} if self.selected is not None else set()))
        key = (self.model, tuple(ids))
        if self.model is None or editor is None or not ids or key == getattr(self, "_pushed_selection", None):
            return False
        self._pushed_selection = key
        loaded = [self.model.editable_paths[sid] for sid in ids if sid in self.model.editable_paths]
        if loaded and not editor.in_builtin_mode() and all(path in editor.states for path in loaded):
            if not editor.stage_current():
                return False
            editor.show_state(loaded[0])
            editor.reveal(loaded)
            return True
        index = self._builtin_index()
        paths = [index[sid] for sid in ids if sid in index]
        if paths and editor.show_builtin(paths[0]):
            editor.reveal(paths)
            return True
        return False

    def builtin_paths(self, ids):
        index = self._builtin_index()
        return [index[sid] for sid in ids] if ids and all(sid in index for sid in ids) else []

    def sync_builtin_owners(self):
        """Show owners edited in the state editor on the map without saving anything."""
        editor = getattr(self.studio, "embedded_state_editor", None)
        if self.model is None or editor is None or editor.builtin is None:
            return
        changed = False
        for sid, path in self._builtin_index().items():
            owner = scalar(block_nodes(editor.builtin[path]["state"], "history"), "owner")
            if self.model.states[sid]["owner"] != owner:
                self.model.states[sid]["owner"] = owner
                changed = True
        if changed:
            self.world_key = None
            self.filter_states()
            self.request_render()

    def update_edit_availability(self):
        self.ownership_button.configure(state=tk.NORMAL if self.editable_selection() else tk.DISABLED)

    def load_state_folder(self):
        if self.model is None:
            self.status.set("先に標準地図を開いてください。")
            return
        chosen = filedialog.askdirectory(title="ステートフォルダー（history/states）を選択", parent=self)
        if not chosen:
            return
        try:
            folder = Path(chosen).resolve()
            if (folder / "history/states").is_dir():
                folder = folder / "history/states"
            elif (folder / "states").is_dir():
                folder = folder / "states"
            files = sorted(folder.glob("*.txt"), key=lambda path: path.name.casefold())
            if not files:
                raise ValueError("選択したフォルダーにステートファイルがありません。history/statesフォルダーを選択してください。")
            prepared = {}
            for filename in files:
                path = filename.resolve()
                if path.is_relative_to(self.model.game):
                    raise ValueError("標準地図・本体データではなく、編集するステートフォルダーを選択してください。")
                node = find_node(parse_script(path.read_text(encoding="utf-8-sig")), "state")
                if node is None or node.value is not None:
                    raise ValueError(f"{path.name}: state ブロックがありません。")
                sid = int(scalar(node.children, "id"))
                if sid not in self.model.states or sid in prepared:
                    raise ValueError(f"{path.name}: ステートIDが地図に未登録、または重複しています。")
                provinces = {int(node_value(n)) for n in block_nodes(node.children, "provinces") if n.key is None and n.value is not None}
                if provinces != set(self.model.states[sid]["provinces"]):
                    raise ValueError(f"{path.name}: 地図と州構成が異なります。Modフォルダーを指定して地図を再読込してください。")
                prepared[sid] = (path, scalar(block_nodes(node.children, "history"), "owner"))
            for sid, (path, owner) in prepared.items():
                self.model.states[sid]["path"] = path
                self.model.states[sid]["owner"] = owner
            self.model.editable_paths = {sid: path for sid, (path, owner) in prepared.items()}
            self._builtin_cache = (None,)
            self.world_key = None
            self.selected_ids.intersection_update(prepared)
            self.selected = min(self.selected_ids) if self.selected_ids else None
            self.filter_states()
            self.update_edit_availability()
            self.request_render()
            self.info.set(f"ステートフォルダー: {folder}\n{len(prepared)}州を読み込みました。このフォルダーの州だけ所有国・中核州を変更できます。")
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("ステートフォルダー読込", str(exc), parent=self)

    def choose_folder(self, variable):
        selected = filedialog.askdirectory(title="HOI4本体／Modフォルダーを選択", initialdir=variable.get() or None, parent=self)
        if selected:
            variable.set(selected)

    def load(self, custom=False):
        self.generation += 1
        generation = self.generation
        game, mod = self.game_path.get() if custom else "", self.mod_path.get().strip()
        self.load_button.configure(state=tk.DISABLED)
        self.status.set("地図データを読み込んでいます…")
        def worker():
            try:
                if not game:
                    self.messages.put(("progress", generation, "HOI4 本体の世界地図を読み込み中…"))
                root = game or game_worldmap_root()
                model = StateMapData(root, mod or None, lambda text: self.messages.put(("progress", generation, text)))
                self.messages.put(("loaded", generation, model))
            except Exception as exc:
                self.messages.put(("load_error", generation, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, generation, data = self.messages.get_nowait()
                if kind == "pan_frame":
                    self.pan_refresh_running = False
                    if generation == self.pan_epoch and self._pan is not None and data is not None:
                        self.flush_pan(refresh=False)
                        ppm, ox, oy, margin = data
                        self.show_frame(ppm, self.offset_x - ox - margin, self.offset_y - oy - margin)
                        self.frame_is_original = False
                        self.draw_labels()
                elif kind == "world":
                    if generation == self.world_target:
                        self.world_key, self.world_frame = generation, data
                        if self.motion_job is None and self._pan is None:
                            self.motion_job = self.after(16, self.motion_preview)
                elif kind in {"preview", "rendered", "render_error"}:
                    if kind != "preview":
                        self.render_running = False
                    if generation == self.render_generation and kind in {"preview", "rendered"} and data is not None and self._pan is None:
                        ppm, transform = data
                        header, dimensions, maximum, rgb = ppm.split(b"\n", 3)
                        w, h = map(int, dimensions.split())
                        scale, ox, oy = transform
                        self.last_frame = (rgb, w, h, scale, ox, oy)
                        self.frame_is_original = True
                        self.show_frame(ppm, self.offset_x - ox, self.offset_y - oy)
                        self.draw_labels()
                    elif generation == self.render_generation and kind == "render_error":
                        self.status.set(f"地図の描画に失敗しました: {data}")
                    if generation != self.render_generation and kind != "preview" and self.render_job is None and self._pan is None:
                        self.start_render()
                elif generation == self.generation:
                    if kind == "progress":
                        self.status.set(data)
                    elif kind == "load_error":
                        self.load_button.configure(state=tk.NORMAL)
                        self.status.set("読み込みに失敗しました。以前の地図は保持しています。")
                        messagebox.showerror("地図の読み込み", data, parent=self)
                    elif kind == "loaded":
                        self.model, self.selected = data, None
                        self.selected_ids.clear()
                        self.last_frame = None
                        self.world_frame, self.world_key = None, None
                        self.load_button.configure(state=tk.NORMAL)
                        self.sync_builtin_owners()
                        self.filter_states()
                        self.update_edit_availability()
                        self.fit()
                        self.info.set("左クリックでステートID・プロヴィンスIDを確認できます。所有国は州の初期履歴です。")
                        self.status.set(f"{len(data.states)}州 / {len(data.colors)}プロヴィンス色 / {data.bitmap.width}×{data.bitmap.height}")
        except queue.Empty:
            pass
        self.after(20, self.poll)

    def fit_scale(self):
        if self.model is None:
            return 1.0
        return min(max(1, self.canvas.winfo_width()) / self.model.bitmap.width,
                   max(1, self.canvas.winfo_height()) / self.model.bitmap.height)

    def mousewheel(self, event):
        if event.delta:
            self.zoom(1.12 ** max(-6, min(6, event.delta / 120)), event.x, event.y)
        return "break"

    def fit(self):
        if self.model is None:
            return
        width, height = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        self.scale = min(width / self.model.bitmap.width, height / self.model.bitmap.height)
        self.offset_x = (width - self.model.bitmap.width * self.scale) / 2
        self.offset_y = (height - self.model.bitmap.height * self.scale) / 2
        self.request_render()

    def zoom(self, factor, x=None, y=None):
        if self.model is None:
            return
        x = self.canvas.winfo_width() / 2 if x is None else x
        y = self.canvas.winfo_height() / 2 if y is None else y
        base = self.fit_scale()
        new_scale = max(base * 0.25, min(max(8.0, base * 32), self.scale * factor))
        self.offset_x = x - (x - self.offset_x) * new_scale / self.scale
        self.offset_y = y - (y - self.offset_y) * new_scale / self.scale
        self.scale = new_scale
        self.request_render()

    def pan_start(self, event):
        self.canvas.focus_set()
        if self.model is None:
            return
        # Cancel expensive raster work before accepting drag events.
        self.render_generation += 1
        if self.render_job:
            self.after_cancel(self.render_job)
            self.render_job = None
        if self.motion_job:
            self.after_cancel(self.motion_job)
            self.motion_job = None
        self.motion_preview()
        self.pan_epoch += 1
        self.pan_display_offset = (self.offset_x, self.offset_y)
        self._pan = (event.x, event.y, self.offset_x, self.offset_y)
        self.canvas.configure(cursor="fleur")

    def pan_end(self, _event=None):
        if self._pan is None:
            return
        if _event is not None:
            x, y, ox, oy = self._pan
            self.offset_x, self.offset_y = ox + _event.x - x, oy + _event.y - y
        self.flush_pan(refresh=False)
        if self.pan_job:
            self.after_cancel(self.pan_job)
            self.pan_job = None
        self.pan_epoch += 1
        self._pan = None
        self.pan_display_offset = None
        self.canvas.configure(cursor="")
        self.request_render()

    def pan_move(self, event):
        if self._pan:
            x, y, ox, oy = self._pan
            self.offset_x, self.offset_y = ox + event.x - x, oy + event.y - y
            if self.pan_job is None:
                self.pan_job = self.after(16, self.flush_pan)

    def flush_pan(self, refresh=True):
        if self.pan_job:
            self.after_cancel(self.pan_job)
            self.pan_job = None
        if self._pan is None or self.pan_display_offset is None:
            return
        ox, oy = self.pan_display_offset
        dx, dy = self.offset_x - ox, self.offset_y - oy
        if dx or dy:
            # Two native canvas operations move the entire image and all labels.
            self.canvas.move("map_frame", dx, dy)
            self.canvas.move("state_label", dx, dy)
            self.pan_display_offset = (self.offset_x, self.offset_y)
        if not refresh or self.world_frame is None or self.pan_refresh_running:
            return
        coords = self.canvas.coords("map_frame")
        if not coords or self.image is None:
            return
        x, y = coords
        w, h = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        if x <= -32 and y <= -32 and x + self.image.width() >= w + 32 and y + self.image.height() >= h + 32:
            return
        if time.monotonic() - self.pan_refresh_time < 0.08:
            return
        self.pan_refresh_time = time.monotonic()
        self.pan_refresh_running = True
        epoch, frame = self.pan_epoch, self.world_frame
        scale, ox, oy = self.scale, self.offset_x, self.offset_y
        def worker():
            result = None
            try:
                rgb, width, height, base, bx, by = frame
                margin = 192
                ratio = scale / base
                ppm = stretch_map_frame(rgb, width, height, w + margin * 2, h + margin * 2,
                                        ratio, ox - bx * ratio + margin, oy - by * ratio + margin)
                if ppm is not None:
                    result = (ppm, ox, oy, margin)
            except Exception:
                pass  # Keep the already displayed frame; precise rendering resumes after release.
            self.messages.put(("pan_frame", epoch, result))
        threading.Thread(target=worker, daemon=True).start()

    def motion_preview(self):
        self.motion_job = None
        if self.last_frame is None and self.world_frame is None:
            return
        frame = self.last_frame or self.world_frame
        rgb, width, height, scale, ox, oy = frame
        ratio = self.scale / scale
        x, y = self.offset_x - ox * ratio, self.offset_y - oy * ratio
        w, h = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        if self.world_frame is not None and (x > 0 or y > 0 or x + width * ratio < w or y + height * ratio < h):
            frame = self.world_frame
            rgb, width, height, scale, ox, oy = frame
            ratio = self.scale / scale
            x, y = self.offset_x - ox * ratio, self.offset_y - oy * ratio
        # A drag can move the existing canvas image and labels without touching pixels.
        if frame is self.last_frame and abs(ratio - 1) < 1e-9:
            if not self.frame_is_original:
                ppm = f"P6\n{width} {height}\n255\n".encode("ascii") + rgb
                self.show_frame(ppm, x, y)
                self.frame_is_original = True
            self.canvas.coords("map_frame", x, y)
            self.draw_labels()
            return
        try:
            ppm = stretch_map_frame(rgb, width, height, max(1, self.canvas.winfo_width()),
                                    max(1, self.canvas.winfo_height()), ratio, x, y)
            if ppm is not None:
                self.show_frame(ppm)
                self.frame_is_original = False
                self.draw_labels()
        except OSError:
            pass  # The normal background renderer remains available.

    def show_frame(self, ppm, x=0, y=0):
        width, height = map(int, ppm.split(b"\n", 2)[1].split())
        if self.image is not None:
            self.image.configure(data=ppm, format="PPM", width=width, height=height)
        else:
            self.image = tk.PhotoImage(data=ppm, format="PPM", master=self.canvas)
        if self.canvas.find_withtag("map_frame"):
            self.canvas.itemconfigure("map_frame", image=self.image)
            self.canvas.coords("map_frame", x, y)
        else:
            self.canvas.create_image(x, y, image=self.image, anchor="nw", tags="map_frame")
        self.canvas.tag_lower("map_frame")

    def selection_summary(self):
        ids = sorted(self.selected_ids)
        summary = " ".join(map(str, ids[:20]))
        return f"選択中: {len(ids)}州 / ID: {summary}{' …' if len(ids) > 20 else ''}"

    def clear_selection(self):
        self.selected_ids.clear()
        self.selected = None
        self.selected_province=None
        self.province_query.set('')
        self.listing.selection_remove(*self.listing.selection())
        self.info.set("選択を解除しました。Shift＋左クリックでステートを複数選択できます。")
        self.update_edit_availability()
        self.request_render()

    def click(self, event):
        self.canvas.focus_set()
        if self.model is None:
            return
        x, y = math.floor((event.x - self.offset_x) / self.scale), math.floor((event.y - self.offset_y) / self.scale)
        pid, sid = self.model.pick(x, y)
        self.selected_province=pid
        self.province_query.set(str(pid) if pid is not None else '')
        multiple = bool(getattr(event, "state", 0) & 0x0001)
        if multiple:
            if sid is not None:
                if sid in self.selected_ids:
                    self.selected_ids.remove(sid)
                else:
                    self.selected_ids.add(sid)
        else:
            self.selected_ids = {sid} if sid is not None else set()
        self.selected = sid if sid in self.selected_ids else (min(self.selected_ids) if self.selected_ids else None)
        self.listing.selection_set(*(str(value) for value in self.selected_ids if self.listing.exists(str(value))))
        if sid is not None:
            state = self.model.states[sid]
            self.info.set(f"ステートID: {sid} / {state['name']} / 所有国: {state['owner'] or '未設定'} / プロヴィンスID: {pid}\nファイル: {state['path']}")
            if self.listing.exists(str(sid)):
                self.listing.see(str(sid))
        elif pid is not None:
            self.info.set(f"プロヴィンスID: {pid} / {self.model.province_types.get(pid, '')} / ステート未所属")
        else:
            self.info.set("地図範囲外、またはdefinition.csvに未登録の色です。")
        if multiple or len(self.selected_ids) > 1:
            self.info.set(self.selection_summary())
        self.update_edit_availability()
        self.request_render()
        return "break"

    def filter_states(self, *_):
        self.listing.delete(*self.listing.get_children())
        if self.model is not None:
            query = self.search.get().casefold().strip()
            for sid, state in sorted(self.model.states.items()):
                matches = sid == int(query) if re.fullmatch(r"[0-9]+", query) else query in f"{sid} {state['name']} {state['key']} {state['owner']}".casefold()
                if matches:
                    self.listing.insert("", tk.END, iid=str(sid), values=(sid, state["name"], state["owner"]))
            self.listing.selection_set(*(str(sid) for sid in self.selected_ids if self.listing.exists(str(sid))))
            self.country_query.configure(values=sorted({state['owner'] for state in self.model.states.values() if state['owner']}))

    def select_country(self, tag, add=False, focus=True):
        """Select every state owned by a country tag (e.g. SOV); optionally add to the current selection."""
        tag = (tag or '').strip().upper()
        if self.model is None:
            self.status.set('先に地図を読み込んでください。')
            return []
        ids = sorted(sid for sid, state in self.model.states.items() if state['owner'].upper() == tag) if tag else []
        if not ids:
            self.status.set(f'所有国「{tag}」の州は地図にありません。国タグ（例 SOV）を確認してください。' if tag else '国タグを入力してください（例 SOV）。')
            return []
        self.country_query.set(tag)
        self.selected_ids = (self.selected_ids | set(ids)) if add else set(ids)
        self.selected = ids[0]
        self.listing.selection_set(*(str(sid) for sid in self.selected_ids if self.listing.exists(str(sid))))
        if focus:
            self.focus_selection()
        self.info.set(self.selection_summary())
        self.status.set(f'{tag} の州を{len(ids)}件選択しました（選択中 合計{len(self.selected_ids)}件）。「ステート編集へ」でまとめて編集できます。')
        self.update_edit_availability()
        self.request_render()
        return ids

    def click_country(self, event):
        self.canvas.focus_set()
        if self.model is None:
            return 'break'
        x, y = math.floor((event.x - self.offset_x) / self.scale), math.floor((event.y - self.offset_y) / self.scale)
        sid = self.model.pick(x, y)[1]
        owner = self.model.states[sid]['owner'] if sid is not None else ''
        if not owner:
            self.status.set('所有国のある州を Ctrl+クリックしてください。')
            return 'break'
        self.select_country(owner, add=bool(getattr(event, 'state', 0) & 0x0001), focus=False)
        return 'break'

    def focus_selection(self):
        """Pan and zoom so every selected state is visible."""
        boxes = [self.model.bounds[sid] for sid in self.selected_ids if sid in self.model.bounds]
        if not boxes:
            return
        left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
        right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
        width, height = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        base = self.fit_scale()
        scale = min(width / max(1, right - left) , height / max(1, bottom - top)) * 0.85
        self.scale = max(base, min(max(8.0, base * 32), scale))
        self.offset_x = width / 2 - (left + right) / 2 * self.scale
        self.offset_y = height / 2 - (top + bottom) / 2 * self.scale

    def jump_search(self, _event=None):
        rows = self.listing.get_children()
        if len(rows) == 1:
            self.listing.selection_set(rows[0])
            self.select_from_list()
        return "break"

    def select_from_list(self, _event=None):
        selected = self.listing.selection()
        if not selected or self.model is None:
            return
        sid = int(selected[0])
        self.selected = sid
        self.selected_ids = {sid}
        self.update_edit_availability()
        state = self.model.states[sid]
        self.info.set(f"ステートID: {sid} / {state['name']} / 所有国: {state['owner'] or '未設定'}\nファイル: {state['path']}")
        if sid in self.model.anchors:
            self.scale = max(self.scale, 0.8)
            x, y = self.model.anchors[sid]
            self.offset_x, self.offset_y = self.canvas.winfo_width() / 2 - x * self.scale, self.canvas.winfo_height() / 2 - y * self.scale
        self.request_render()

    def request_render(self, _event=None):
        if self._pan is not None:
            return  # Dragging only translates cached canvas items.
        if self.model is not None:
            self.zoom_text.set(f"{self.scale / self.fit_scale() * 100:.0f}%")
            self.world_target = (self.model, self.mode.get(), frozenset(self.selected_ids or ({self.selected} if self.selected is not None else set())))
        self.render_generation += 1
        if self.render_job:
            self.after_cancel(self.render_job)
        if (self.last_frame is not None or self.world_frame is not None) and self.motion_job is None:
            self.motion_job = self.after(16, self.motion_preview)
        self.render_job = self.after(120, self.start_render)

    def start_render(self):
        self.render_job = None
        if self.model is None or self.render_running or self._pan is not None:
            return
        self.render_running = True
        generation, model = self.render_generation, self.model
        world_key = self.world_target
        needs_world = self.world_key != world_key
        margin = 96
        arguments = (max(1, self.canvas.winfo_width()) + 2 * margin, max(1, self.canvas.winfo_height()) + 2 * margin,
                     self.scale, self.offset_x + margin, self.offset_y + margin, self.mode.get(), world_key[2])
        def worker():
            try:
                cancelled = lambda: generation != self.render_generation
                width, height, scale, ox, oy, mode, selected = arguments
                if needs_world:
                    overview_scale = min(1.0, 1400 / model.bitmap.width)
                    ww = max(1, round(model.bitmap.width * overview_scale))
                    wh = max(1, round(model.bitmap.height * overview_scale))
                    overview = model.render(ww, wh, overview_scale, 0, 0, mode, selected,
                                            cancelled=lambda: self.world_target != world_key or self._pan is not None)
                    if overview is not None:
                        self.messages.put(("world", world_key, (overview.split(b"\n", 3)[3], ww, wh, overview_scale, 0, 0)))
                ppm = model.render(*arguments, cancelled=cancelled)
                self.messages.put(("rendered", generation, (ppm, (scale, ox, oy)) if ppm is not None else None))
            except Exception as exc:
                self.messages.put(("render_error", generation, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def draw_labels(self):
        if self.model is None or not self.show_ids.get():
            self.canvas.delete("state_label")
            self.label_items.clear()
            return
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        count = 0
        visible = set()
        ordered = sorted(self.model.bounds, key=lambda sid: sid not in self.selected_ids)
        for sid in ordered:
            bounds = self.model.bounds[sid]
            if sid not in self.selected_ids and (bounds[2] - bounds[0]) * self.scale < 24:
                continue
            x, y = self.model.anchors[sid]
            x, y = x * self.scale + self.offset_x, y * self.scale + self.offset_y
            if 0 <= x < width and 0 <= y < height and count < max(120, len(self.selected_ids)):
                visible.add(sid)
                color = "#ffdc46" if sid in self.selected_ids else "white"
                items = self.label_items.get(sid)
                if items and self.canvas.type(items[0]):
                    self.canvas.coords(items[0], x + 1, y + 1)
                    self.canvas.coords(items[1], x, y)
                    self.canvas.itemconfigure(items[1], fill=color)
                else:
                    shadow = self.canvas.create_text(x + 1, y + 1, text=str(sid), fill="black", font=("Consolas", 9, "bold"), tags="state_label")
                    label = self.canvas.create_text(x, y, text=str(sid), fill=color, font=("Consolas", 9, "bold"), tags="state_label")
                    self.label_items[sid] = (shadow, label)
                count += 1
        for sid in set(self.label_items) - visible:
            for item in self.label_items.pop(sid):
                self.canvas.delete(item)

    def copy_state_id(self):
        ids = sorted(self.selected_ids or ({self.selected} if self.selected is not None else set()))
        if not ids:
            self.status.set("先に地図または一覧で州を選択してください。")
            return
        self.clipboard_clear()
        self.clipboard_append(" ".join(map(str, ids)))
        self.status.set(f"{len(ids)}州のステートIDをコピーしました（空白区切り）")

    def copy_province_id(self):
        value=self.province_query.get().strip()
        if not re.fullmatch(r'[0-9]+',value):self.status.set('先に地図をクリックするか、プロビンスIDを入力してください。');return
        if self.model is None or int(value) not in self.model.province_colors:self.status.set('地図に存在するプロビンスIDを指定してください。');return
        self.clipboard_clear();self.clipboard_append(value);self.status.set(f'プロビンスID {value} をコピーしました')

    def jump_province(self):
        value=self.province_query.get().strip()
        if self.model is None or not re.fullmatch(r'[0-9]+',value):self.status.set('地図を読み込み、プロビンスIDを入力してください。');return
        pid=int(value);color=self.model.province_colors.get(pid)
        if color is None:self.status.set(f'プロビンスID {pid} は地図にありません。');return
        bitmap=self.model.bitmap;needle=bytes((color & 255,color >> 8 & 255,color >> 16))
        position=bitmap.raw.find(needle,bitmap.offset)
        while position>=0:
            row,column=divmod(position-bitmap.offset,bitmap.stride)
            if row<bitmap.height and column%bitmap.pixel_bytes==0 and column//bitmap.pixel_bytes<bitmap.width:
                x=column//bitmap.pixel_bytes;y=row if bitmap.top_down else bitmap.height-1-row
                if self.model.pick(x,y)[0]==pid:break
            position=bitmap.raw.find(needle,position+1)
        if position<0:self.status.set(f'プロビンスID {pid} の地図上の画素を見つけられませんでした。');return
        sid=self.model.province_states.get(pid);self.selected_province=pid
        self.selected=sid;self.selected_ids={sid} if sid is not None else set()
        self.scale=max(self.scale,0.8)
        self.offset_x=self.canvas.winfo_width()/2-x*self.scale;self.offset_y=self.canvas.winfo_height()/2-y*self.scale
        self.listing.selection_remove(*self.listing.selection())
        if sid is not None and self.listing.exists(str(sid)):
            self.listing.selection_set(str(sid));self.listing.see(str(sid))
        state=self.model.states.get(sid,{})
        self.info.set(f'プロビンスID: {pid} / 種別: {self.model.province_types.get(pid, "")} / ステートID: {sid if sid is not None else "未所属"} / 所有国: {state.get("owner") or "未設定"}')
        self.update_edit_availability();self.request_render()

    def edit_ownership(self):
        ids = self.editable_selection()
        if not ids:
            self.status.set("地図・ステートIDでファイルを読み込んだ州だけ変更できます。未読込の州を選択から外してください。")
            return
        editor = self.studio.embedded_state_editor
        if not all(sid in self.model.editable_paths for sid in ids):
            paths = self.builtin_paths(ids)
            if not editor.show_builtin(paths[0]):
                return
            self.studio.notebook.select(self.studio.tab_states)
            editor.reveal(paths)
            self.status.set("変更は地図にすぐ表示されます。ステート編集の「Modへ反映」でModに保存します。")
            return editor.open_ownership_editor(paths)
        if not editor.resolve_pending():
            return
        try:
            loaded = {}
            for sid in ids:
                target = self.model.editable_paths[sid]
                source = target.read_text(encoding="utf-8-sig")
                node = find_node(parse_script(source), "state")
                if node is None or node.value is not None or scalar(node.children, "id") != str(sid):
                    raise ValueError(f"{target.name}: ステートIDが一致しません。")
                loaded[target] = dict(source=source, baseline=source, state_node=node, state=node.children)
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("所有国・中核州", str(exc), parent=self)
            return
        editor.folder, editor.states, editor.files = None, loaded, list(loaded)
        editor.ownership_paths = set(loaded)
        editor.current_path, editor.dirty = None, False
        editor.search.set("")
        editor.owner_filter.set("すべての所有国")
        editor.folder_label.configure(text=f"地図から読み込んだ {len(loaded)}州のファイル")
        editor.show_state(editor.files[0])
        editor.file_list.selection_set(0, tk.END)
        self.studio.notebook.select(self.studio.tab_states)
        self.status.set("ステート編集で変更・保存してください。保存後、地図を再読込すると表示を更新できます。")
        return editor.open_ownership_editor(editor.files)

    def edit_selected(self):
        if self.model is None or self.selected is None:
            self.status.set("先に州を選択してください。")
            return
        target = self.model.editable_paths.get(self.selected)
        editor = self.studio.embedded_state_editor
        if target is None or not target.is_file():
            ids = sorted(self.selected_ids or {self.selected})
            paths = self.builtin_paths(ids)
            if not paths:
                self.status.set("この州は標準ステートにありません。Modのステートフォルダーを読み込んでください。")
                return
            if editor.show_builtin(paths[0]):
                self.studio.notebook.select(self.studio.tab_states)
                editor.reveal(paths)
                self.studio.set_status(f"州{self.selected}をステート編集で開きました。入力は自動で反映され、「Modへ反映」で保存します。")
            return
        if not editor.resolve_pending():
            return
        try:
            editor.open_folder(selected=target.parent, confirm_pending=False)
            editor.ownership_paths = set(self.model.editable_paths.values())
            if target in editor.states:
                editor.show_state(target)
                self.studio.notebook.select(self.studio.tab_states)
                ids = sorted(self.selected_ids or {self.selected})
                editor.reveal([self.model.editable_paths[sid] for sid in ids if self.model.editable_paths.get(sid) in editor.states])
                self.studio.set_status(f"州{self.selected}をステート編集で開きました。保存後、地図を再読込してください。")
        except (OSError, ValueError) as exc:
            messagebox.showerror("ステート編集", str(exc), parent=self)



SCRIPT_PRESET_CHOICES = {
    "bool": ("yes", "no"), "op": (">", "<", "="),
    "ideology": ("fascism", "neutrality", "democratic", "communism"),
    "autonomy": tuple(COUNTRY_CHOICE_LABELS["autonomy_state"]),
    "category": STATE_CATEGORIES,
}
# Japanese names shown in the preset dialog as 「日本語名（ID）」; the template still receives the ID.
SCRIPT_PRESET_CHOICE_LABELS = {
    "bool": {"yes": "はい", "no": "いいえ"},
    "ideology": COUNTRY_CHOICE_LABELS["ruling_party"],
    "autonomy": COUNTRY_CHOICE_LABELS["autonomy_state"],
    "category": {"wasteland": "荒地", "enclave": "飛び地", "small_island": "小島", "tiny_island": "極小の島", "pastoral": "牧草地", "rural": "農村",
                 "town": "町", "large_town": "大きな町", "city": "都市", "large_city": "大都市", "metropolis": "巨大都市", "megalopolis": "メガロポリス"},
}


def make_script_presets():
    presets = {"effects": [], "available": []}
    def add(kind, category, label, template, *fields):
        presets[kind].append(dict(category=category, label=label, template=template, fields=fields))
    value = ("value", "増減量", "number", "50")
    state = ("state", "州ID", "positive", "5")
    tag = ("tag", "国タグ", "tag", "GER")
    ident = ("id", "ID", "id", "my_id")
    for label, command, default, kind in (
        ("政治力を増減", "add_political_power", "100", "number"),
        ("安定度を増減", "add_stability", "0.05", "delta_ratio"),
        ("戦争協力度を増減", "add_war_support", "0.05", "delta_ratio"),
        ("人的資源を増減", "add_manpower", "10000", "int"),
        ("指揮力を増減", "add_command_power", "20", "number"),
        ("陸軍経験値を増減", "army_experience", "50", "number"),
        ("海軍経験値を増減", "navy_experience", "50", "number"),
        ("空軍経験値を増減", "air_experience", "50", "number"),
        ("燃料を増減", "add_fuel", "5000", "number"),
        ("研究枠を追加", "add_research_slot", "1", "positive"),
    ):
        add("effects", "政治・国内", label, command + " = $value", ("value", "数量（増減は負数可）", kind, default))
    add("effects", "政治・国内", "安定度を指定値に設定", "set_stability = $value", ("value", "安定度（0～1）", "ratio", "0.6"))
    add("effects", "政治・国内", "戦争協力度を指定値に設定", "set_war_support = $value", ("value", "戦争協力度（0～1）", "ratio", "0.6"))
    add("effects", "政治・国内", "与党を変更", "set_politics = { ruling_party = $ideology elections_allowed = $allowed }", ("ideology", "与党", "ideology", "democratic"), ("allowed", "選挙の許可", "bool", "yes"))
    add("effects", "政治・国内", "主義の支持率を増減", "add_popularity = { ideology = $ideology popularity = $value }", ("ideology", "主義", "ideology", "democratic"), ("value", "増減（0.1＝10%）", "delta_ratio", "0.1"))
    add("effects", "国民精神・研究", "国民精神を追加", "add_ideas = $id", ident)
    add("effects", "国民精神・研究", "国民精神を削除", "remove_ideas = $id", ident)
    add("effects", "国民精神・研究", "期間限定の国民精神", "add_timed_idea = { idea = $id days = $days }", ident, ("days", "日数", "positive", "30"))
    add("effects", "国民精神・研究", "国民精神を置き換え", "swap_ideas = { remove_idea = $old add_idea = $new }", ("old", "削除するID", "id", "old_idea"), ("new", "追加するID", "id", "new_idea"))
    add("effects", "国民精神・研究", "技術を研究済みにする", "set_technology = { $id = 1 }", ("id", "技術ID", "id", "dispersed_industry"))
    add("effects", "国民精神・研究", "研究ボーナス", "add_tech_bonus = { name = $id bonus = $value uses = $uses category = $category }", ident, ("value", "ボーナス（0.5＝50%）", "number", "0.5"), ("uses", "使用回数", "positive", "1"), ("category", "技術カテゴリーID", "id", "industry"))
    add("effects", "外交・戦争", "即時宣戦布告", "declare_war_on = { target = $tag type = annex_everything }", tag)
    add("effects", "外交・戦争", "併合の戦争目標を獲得", "create_wargoal = { target = $tag type = annex_everything }", tag)
    add("effects", "外交・戦争", "他国を傀儡国にする", "puppet = $tag", tag)
    add("effects", "外交・戦争", "他国を併合", "annex_country = { target = $tag transfer_troops = yes }", tag)
    add("effects", "外交・戦争", "自治段階を設定（自国が宗主国）", "set_autonomy = { target = $tag autonomous_state = $level end_wars = no }", tag, ("level", "自治段階", "autonomy", "autonomy_puppet"))
    add("effects", "外交・戦争", "陣営へ他国を追加（自国が盟主）", "add_to_faction = $tag", tag)
    add("effects", "外交・戦争", "陣営から他国を除外（自国が盟主）", "remove_from_faction = $tag", tag)
    add("effects", "外交・戦争", "既存の盟主の陣営へ参加", "$tag = { add_to_faction = ROOT }", tag)
    add("effects", "外交・戦争", "陣営から脱退", "leave_faction = yes")
    add("effects", "外交・戦争", "陣営を解散（自国が盟主）", "dismantle_faction = yes")
    add("effects", "外交・戦争", "テンプレートから陣営作成", "create_faction_from_template = $id", ("id", "陣営テンプレートID", "id", "faction_template_generic"))
    add("effects", "外交・戦争", "他国の独立を保障", "give_guarantee = $tag", tag)
    add("effects", "外交・戦争", "他国に軍事通行権を与える", "give_military_access = $tag", tag)
    add("effects", "州・国家形成", "州の所有権を自国へ移す", "transfer_state = $state", state)
    add("effects", "州・国家形成", "州を自国の中核にする", "$state = { add_core_of = ROOT }", state)
    add("effects", "州・国家形成", "州から自国の中核を除く", "$state = { remove_core_of = ROOT }", state)
    add("effects", "州・国家形成", "首都を移す", "set_capital = $state", state)
    add("effects", "州・国家形成", "外観タグを変更", "set_cosmetic_tag = $id", ident)
    add("effects", "州・国家形成", "州の順応度を増減", "$state = { add_compliance = $value }", state, value)
    add("effects", "州・国家形成", "州のレジスタンスを増減", "$state = { add_resistance = $value }", state, value)
    add("effects", "州・国家形成", "州の資源権を他国へ渡す", "$state = { owner = { give_resource_rights = { receiver = $tag state = $state } } }", tag, state)
    add("effects", "州・国家形成", "自国が持つ州の資源権を解除", "remove_resource_rights = $state", state)
    for label, building in (("民需工場", "industrial_complex"), ("軍需工場", "arms_factory"), ("造船所", "dockyard")):
        add("effects", "工場・資源・装備", label + "を即時建設", "$state = { add_extra_state_shared_building_slots = $level add_building_construction = { type = " + building + " level = $level instant_build = yes } }", state, ("level", "追加数", "positive", "1"))
        add("effects", "工場・資源・装備", "マップ外" + label + "を追加", "add_offsite_building = { type = " + building + " level = $value }", ("value", "追加数", "positive", "1"))
    for resource in RESOURCE_KEYS:
        add("effects", "工場・資源・装備", RESOURCE_LABELS[resource] + "の産出量を増減", "$state = { add_resource = { type = " + resource + " amount = $value } }", state, ("value", "増減量", "int", "10"))
    add("effects", "工場・資源・装備", "装備を備蓄に追加・削除", "add_equipment_to_stockpile = { type = $id amount = $amount producer = $tag }", ("id", "装備ID", "id", "infantry_equipment_1"), ("amount", "数量（負数で削除）", "int", "1000"), ("tag", "生産国タグ", "tag", "GER"))
    for label, command in (("国フラグを立てる", "set_country_flag"), ("国フラグを消す", "clr_country_flag"), ("世界フラグを立てる", "set_global_flag"), ("世界フラグを消す", "clr_global_flag")):
        add("effects", "イベント・フラグ", label, command + " = $id", ident)
    add("effects", "イベント・フラグ", "国家イベントを発生", "country_event = { id = $id days = $days }", ("id", "イベントID", "id", "my_namespace.1"), ("days", "遅延日数", "nonnegative", "1"))
    add("effects", "イベント・フラグ", "ニュースイベントを発生", "news_event = { id = $id days = $days }", ("id", "イベントID", "id", "my_namespace.1"), ("days", "遅延日数", "nonnegative", "1"))
    for label, command, default, kind in (
        ("政治力", "political_power", "100", "number"), ("安定度", "stability", "0.5", "ratio"),
        ("戦争協力度", "has_war_support", "0.5", "ratio"), ("人的資源", "manpower", "10000", "nonnegative"),
        ("陸軍経験値", "army_experience", "50", "number"), ("海軍経験値", "navy_experience", "50", "number"),
        ("空軍経験値", "air_experience", "50", "number"), ("工場総数", "num_of_factories", "10", "nonnegative"),
        ("民需工場数", "num_of_civilian_factories", "5", "nonnegative"), ("軍需工場数", "num_of_military_factories", "5", "nonnegative"),
    ):
        add("available", "数値・国内", label + "を比較", command + " $op $value", ("op", "比較（>より大・<より小・=一致）", "op", ">"), ("value", "比較値", kind, default))
    for label, template in (("戦争中", "has_war = yes"), ("平時", "has_war = no"), ("独立国", "is_subject = no"),
                            ("従属国", "is_subject = yes"), ("主要国", "is_major = yes"), ("主要国以外", "is_major = no"),
                            ("陣営に所属", "is_in_faction = yes"), ("陣営に未所属", "is_in_faction = no"),
                            ("陣営盟主", "is_faction_leader = yes"), ("降伏していない", "has_capitulated = no")):
        add("available", "外交・戦争", label, template)
    for label, command in (("指定国と戦争中", "has_war_with"), ("指定国と同じ陣営", "is_in_faction_with"),
                            ("指定国の従属国", "is_subject_of"), ("指定国が存在する", "exists"), ("自国タグ", "tag"), ("元の国家タグ", "original_tag")):
        add("available", "外交・戦争", label, command + " = $tag", tag)
    add("available", "外交・戦争", "指定国と戦争していない", "NOT = { has_war_with = $tag }", tag)
    for label, command in (("州を所有している", "owns_state"), ("州を支配している", "controls_state")):
        add("available", "州・領土", label, command + " = $state", state)
    add("available", "州・領土", "州が自国の中核", "$state = { is_core_of = ROOT }", state)
    add("available", "州・領土", "州が指定国の所有", "$state = { is_owned_by = $tag }", state, tag)
    add("available", "州・領土", "州が指定国の支配", "$state = { is_controlled_by = $tag }", state, tag)
    add("available", "州・領土", "州カテゴリー", "$state = { has_state_category = $category }", state, ("category", "州カテゴリー", "category", "city"))
    add("available", "主義・研究・国民精神", "与党の主義", "has_government = $ideology", ("ideology", "主義", "ideology", "democratic"))
    add("available", "主義・研究・国民精神", "主義の支持率", "$ideology $op $value", ("ideology", "主義", "ideology", "fascism"), ("op", "比較", "op", ">"), ("value", "支持率（0～1）", "ratio", "0.3"))
    for label, command in (("国家方針を完了済み", "has_completed_focus"), ("国民精神を保有", "has_idea"), ("技術を研究済み", "has_tech"), ("国フラグがある", "has_country_flag"), ("世界フラグがある", "has_global_flag")):
        add("available", "主義・研究・国民精神", label, command + " = $id", ident)
        add("available", "主義・研究・国民精神", label + "条件の否定", "NOT = { " + command + " = $id }", ident)
    add("available", "その他", "指定DLCを所有", "has_dlc = $text", ("text", "DLC名", "text", "Waking the Tiger"))
    add("available", "その他", "日付を比較", "date $op $date", ("op", "比較", "op", ">"), ("date", "日付", "date", "1937.1.1"))
    add("available", "その他", "常に成立", "always = yes")
    add("available", "その他", "常に不成立", "always = no")
    # Country-scope triggers from the game's bundled triggers documentation.
    for category, trigger, yes_label, no_label in (
        ("NF・戦争", "has_war", "戦争中のみ取得可", "戦争中は取得不可（平時のみ）"),
        ("NF・戦争", "has_civil_war", "内戦中のみ取得可", "内戦中は取得不可"),
        ("NF・戦争", "has_offensive_war", "攻撃戦争中のみ", "攻撃戦争中は取得不可"),
        ("NF・戦争", "has_defensive_war", "防衛戦争中のみ", "防衛戦争中は取得不可"),
        ("NF・戦争", "has_war_with_major", "主要国と戦争中のみ", "主要国と戦争中は取得不可"),
        ("NF・戦争", "has_capitulated", "降伏後のみ取得可", "降伏中は取得不可"),
        ("NF・外交", "is_in_faction", "陣営に所属している場合のみ", "陣営に未所属の場合のみ"),
        ("NF・外交", "is_faction_leader", "陣営盟主のみ取得可", "陣営盟主は取得不可"),
        ("NF・外交", "is_subject", "従属国のみ取得可", "従属国は取得不可（独立国のみ）"),
        ("NF・外交", "is_puppet", "傀儡国のみ取得可", "傀儡国は取得不可"),
        ("NF・外交", "is_major", "主要国のみ取得可", "非主要国のみ取得可"),
        ("NF・政治", "has_elections", "選挙を許可している場合のみ", "選挙を許可していない場合のみ"),
        ("NF・政治", "is_government_in_exile", "亡命政府のみ取得可", "亡命政府は取得不可"),
        ("NF・諜報", "has_intelligence_agency", "諜報機関が必要", "諜報機関を未設立の場合のみ"),
        ("NF・諜報", "is_spymaster", "情報機関の盟主のみ", "情報機関の盟主以外"),
        ("NF・その他", "is_ai", "AI国家のみ取得可", "プレイヤー国家のみ取得可"),
    ):
        add("available", category, yes_label, trigger + " = yes")
        add("available", category, no_label, trigger + " = no")
    for category, label, trigger, kind, default in (
        ("NF・政治", "政治力", "has_political_power", "nonnegative", "150"),
        ("NF・政治", "安定度", "has_stability", "ratio", "0.5"),
        ("NF・政治", "戦争協力度", "has_war_support", "ratio", "0.5"),
        ("NF・軍備", "人的資源", "has_manpower", "nonnegative", "100000"),
        ("NF・軍備", "陸軍経験値", "has_army_experience", "nonnegative", "50"),
        ("NF・軍備", "海軍経験値", "has_navy_experience", "nonnegative", "50"),
        ("NF・軍備", "空軍経験値", "has_air_experience", "nonnegative", "50"),
        ("NF・軍備", "師団数", "num_divisions", "nonnegative", "20"),
        ("NF・軍備", "燃料", "has_fuel", "nonnegative", "10000"),
        ("NF・軍備", "燃料充足率", "fuel_ratio", "ratio", "0.5"),
        ("NF・経済", "工場合計", "num_of_factories", "nonnegative", "20"),
        ("NF・経済", "民需工場", "num_of_civilian_factories", "nonnegative", "10"),
        ("NF・経済", "軍需工場", "num_of_military_factories", "nonnegative", "10"),
        ("NF・経済", "造船所", "num_of_naval_factories", "nonnegative", "5"),
        ("NF・研究", "研究枠", "amount_research_slots", "nonnegative", "3"),
        ("NF・研究", "研究済み技術数", "num_researched_technologies", "nonnegative", "20"),
        ("NF・領土", "支配ステート数", "num_of_controlled_states", "nonnegative", "5"),
        ("NF・領土", "占領ステート数", "num_occupied_states", "nonnegative", "1"),
        ("NF・外交", "従属国数", "num_subjects", "nonnegative", "1"),
        ("NF・外交", "陣営加盟国数", "num_faction_members", "nonnegative", "3"),
        ("NF・軍備", "核兵器数", "num_of_nukes", "nonnegative", "1"),
        ("NF・諜報", "諜報員数", "num_of_operatives", "nonnegative", "2"),
        ("NF・戦争", "降伏進捗", "surrender_progress", "ratio", "0.2"),
        ("NF・外交", "国際緊張度", "threat", "ratio", "0.25"),
    ):
        field = ("value", label + "の基準値", kind, default)
        add("available", category, label + "が指定値以上", "NOT = { " + trigger + " < $value }", field)
        add("available", category, label + "が指定値以下", "NOT = { " + trigger + " > $value }", field)
    for label, trigger in (
        ("指定国と戦争", "has_war_with"), ("指定国と同じ陣営", "is_in_faction_with"),
        ("指定国の従属国", "is_subject_of"), ("指定国の傀儡国", "is_puppet_of"),
        ("指定国が存在", "exists"), ("指定国と同盟", "is_ally_with"),
        ("指定国と隣接", "is_neighbor_of"), ("指定国を独立保障", "has_guaranteed"),
        ("指定国から独立保障", "is_guaranteed_by"), ("指定国と不可侵条約", "has_non_aggression_pact_with"),
        ("指定国への通行権", "has_military_access_to"), ("指定国への戦争目標", "has_wargoal_against"),
        ("指定国と休戦", "has_truce_with"), ("指定国と防衛戦争", "has_defensive_war_with"),
    ):
        add("available", "NF・対外関係", label + "の場合のみ", trigger + " = $tag", tag)
        add("available", "NF・対外関係", label + "でない場合のみ", "NOT = { " + trigger + " = $tag }", tag)
    for label, ideology in (("民主主義", "democratic"), ("ファシズム", "fascism"), ("共産主義", "communism"), ("中道主義", "neutrality")):
        add("available", "NF・政治", label + "政権のみ取得可", "has_government = " + ideology)
        add("available", "NF・政治", label + "政権は取得不可", "NOT = { has_government = " + ideology + " }")
        add("available", "NF・政治", label + "支持率が指定値以上", "NOT = { " + ideology + " < $value }", ("value", "支持率（0～1）", "ratio", "0.3"))
    for label, trigger in (("ステートを所有", "owns_state"), ("ステートを支配", "controls_state"), ("ステートを完全支配", "has_full_control_of_state")):
        add("available", "NF・領土", "指定" + label + "している場合のみ", trigger + " = $state", state)
        add("available", "NF・領土", "指定" + label + "していない場合のみ", "NOT = { " + trigger + " = $state }", state)
    for label, trigger, default in (
        ("NFを達成", "has_completed_focus", "example_focus"), ("国民精神を保有", "has_idea", "example_idea"),
        ("技術を研究済み", "has_tech", "infantry_weapons"), ("国フラグが存在", "has_country_flag", "example_flag"),
        ("世界フラグが存在", "has_global_flag", "example_global_flag"), ("外観タグが一致", "has_cosmetic_tag", "example_cosmetic"),
        ("ディシジョンが存在", "has_decision", "example_decision"), ("NFツリーが一致", "has_focus_tree", "example_tree"),
    ):
        field = ("id", "対象ID", "id", default)
        add("available", "NF・ID条件", label + "している場合のみ", trigger + " = $id", field)
        add("available", "NF・ID条件", label + "していない場合のみ", "NOT = { " + trigger + " = $id }", field)
    for label, body in (
        ("平時かつ独立国のみ", "has_war = no\nis_subject = no"),
        ("戦時かつ独立国のみ", "has_war = yes\nis_subject = no"),
        ("平時かつ陣営未所属のみ", "has_war = no\nis_in_faction = no"),
        ("防衛戦争かつ主要国のみ", "has_defensive_war = yes\nis_major = yes"),
        ("平時かつ安定度50%以上", "has_war = no\nNOT = { has_stability < 0.5 }"),
        ("戦時かつ戦争協力度50%以上", "has_war = yes\nNOT = { has_war_support < 0.5 }"),
        ("平時または戦争協力度80%以上", "OR = { has_war = no NOT = { has_war_support < 0.8 } }"),
        ("内戦中でなく降伏もしていない", "has_civil_war = no\nhas_capitulated = no"),
    ):
        add("available", "NF・組み合わせ", label, body)
    return presets


SCRIPT_PRESETS = make_script_presets()


def nf_country_rename(nf_id, reward_index, params):
    name = params.get("new_name", "").strip()
    definite = params.get("definite_name", "").strip() or name
    adjective = params.get("adjective", "").strip() or name
    if not name or any(c in value for value in (name, definite, adjective) for c in "\0\r\n"):
        raise ValueError("新しい国名を入力してください。国名・形容詞に改行は使えません。")
    identity = hashlib.sha256(f"{nf_id}:{reward_index}".encode("utf-8")).hexdigest()[:16].upper()
    cosmetic = "STUDIO_NAME_" + identity
    names = {}
    for ideology in ("", "_democratic", "_fascism", "_communism", "_neutrality"):
        for suffix, value in (("", name), ("_DEF", definite), ("_ADJ", adjective)):
            names[cosmetic + ideology + suffix] = value
    return f"set_cosmetic_tag = {cosmetic}", names


def render_script_preset(preset, values):
    rendered = {}
    for key, label, kind, default in preset["fields"]:
        value = str(values.get(key, default)).strip()
        if kind in SCRIPT_PRESET_CHOICES:
            valid = value in SCRIPT_PRESET_CHOICES[kind]
        elif kind == "tag":
            value = value.upper()
            valid = bool(re.fullmatch(r"[A-Z][A-Z0-9]{2}", value))
        elif kind == "id":
            valid = bool(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", value))
        elif kind == "date":
            try:
                if not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,2}\.[0-9]{1,2}", value):
                    raise ValueError()
                year, month, day = map(int, value.split("."))
                date(year, month, day)
                valid = True
            except ValueError:
                valid = False
        elif kind == "text":
            valid = bool(value) and not any(char in value for char in "\r\n\0")
            value = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
        elif kind in {"int", "positive", "nonnegative"}:
            valid = bool(re.fullmatch(r"-?[0-9]+", value))
            if valid:
                valid = kind == "int" or int(value) >= (1 if kind == "positive" else 0)
                value = str(int(value))
        else:
            valid = bool(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", value))
            if valid:
                number = float(value)
                valid = math.isfinite(number) and (kind not in {"ratio", "delta_ratio"} or (-1 if kind == "delta_ratio" else 0) <= number <= 1)
        if not valid:
            raise ValueError(f"{label}の入力が不正です。")
        rendered[key] = value
    return re.sub(r"\$([A-Za-z_]+)", lambda match: rendered[match[1]], preset["template"])


def combine_script_presets(snippets, mode="AND"):
    if not snippets:
        raise ValueError("追加予定の一覧にプリセットを追加してください。")
    source = "\n".join(snippets)
    if mode not in {"AND", "OR", "NOT", "そのまま"}:
        raise ValueError("結合方法が不正です。")
    if mode == "NOT":
        return "NOT = {\n\tAND = {\n" + "\n".join("\t\t" + line for line in source.splitlines()) + "\n\t}\n}"
    return source if mode in {"AND", "そのまま"} else mode + " = {\n" + "\n".join("\t" + line for line in source.splitlines()) + "\n}"


class ScriptPresetDialog(tk.Toplevel):
    def __init__(self, parent, target, kind, on_insert=None):
        super().__init__(parent)
        self.target, self.kind, self.on_insert = target, kind, on_insert
        self.title("完了時の効果プリセット" if kind == "effects" else "前提条件プリセット")
        self.geometry("940x700")
        self.transient(parent.winfo_toplevel())
        self.pending, self.filtered, self.parameters = [], [], {}
        # The project's own scripted effects / triggers are offered as one more category.
        from scripted_library import preset_rows
        from dynamic_modifiers import preset_rows as dynamic_rows
        self.rows = SCRIPT_PRESETS[kind] + preset_rows(parent, kind) + dynamic_rows(parent, kind)
        self.category = tk.StringVar(value="すべて")
        self.search = tk.StringVar()
        self.mode = tk.StringVar(value="そのまま" if kind == "effects" else "AND")
        header = ttk.Frame(self, padding=8)
        header.pack(fill=tk.X)
        ttk.Label(header, text=f"{len(self.rows)}種類  カテゴリー:").pack(side=tk.LEFT)
        categories = ["すべて", *dict.fromkeys(row["category"] for row in self.rows)]
        ttk.Combobox(header, values=categories, textvariable=self.category, state="readonly", width=21).pack(side=tk.LEFT, padx=6)
        ttk.Label(header, text="検索:").pack(side=tk.LEFT)
        ttk.Entry(header, textvariable=self.search).pack(side=tk.LEFT, fill=tk.X, expand=True)
        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True, padx=8)
        left = ttk.Frame(split)
        split.add(left, weight=2)
        self.catalog = tk.Listbox(left, exportselection=False, width=32)
        scrollbar = ttk.Scrollbar(left, command=self.catalog.yview)
        self.catalog.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.catalog.pack(fill=tk.BOTH, expand=True)
        self.catalog.bind("<<ListboxSelect>>", self.select)
        right = ttk.Frame(split, padding=8)
        split.add(right, weight=3)
        self.title_var = tk.StringVar(value="種類を選択してください")
        ttk.Label(right, textvariable=self.title_var, wraplength=470).pack(anchor="w")
        self.fields = ttk.Frame(right)
        self.fields.pack(fill=tk.X, pady=8)
        ttk.Button(right, text="↓ 追加予定に入れる", command=self.add).pack(anchor="w", pady=6)
        self.queue = tk.Listbox(right, height=6, exportselection=False)
        self.queue.pack(fill=tk.BOTH, expand=True)
        ttk.Button(right, text="選択した追加予定を取り除く", command=self.remove).pack(anchor="w", pady=5)
        if kind == "available":
            ttk.Label(right, text="結合: AND＝すべて／OR＝いずれか／NOT＝AND全体の否定").pack(anchor="w")
            ttk.Combobox(right, values=("AND", "OR", "NOT"), textvariable=self.mode, state="readonly", width=12).pack(anchor="w", pady=4)
        self.preview = tk.Text(right, height=8, width=36, wrap=tk.WORD, font=("Consolas", 10), state=tk.DISABLED)
        self.preview.pack(fill=tk.BOTH, expand=True, pady=5)
        ttk.Button(self, text="追加予定のコードを入力欄へ挿入", command=self.insert).pack(pady=10)
        self.category.trace_add("write", self.filter)
        self.search.trace_add("write", self.filter)
        self.mode.trace_add("write", lambda *_: self.refresh_preview())
        self.filter()

    def filter(self, *_):
        query = self.search.get().casefold()
        self.filtered = [row for row in self.rows if (self.category.get() == "すべて" or row["category"] == self.category.get()) and query in (row["label"] + row["template"]).casefold()]
        self.catalog.delete(0, tk.END)
        for row in self.filtered:
            self.catalog.insert(tk.END, row["label"])
        if self.filtered:
            self.catalog.selection_set(0)
        self.select()

    def select(self, _event=None):
        for widget in self.fields.winfo_children():
            widget.destroy()
        self.parameters = {}
        selected = self.catalog.curselection()
        if not selected:
            self.title_var.set("一致するプリセットはありません")
            return
        preset = self.filtered[selected[0]]
        self.title_var.set(preset["category"] + " / " + preset["label"])
        for row, (key, label, kind, default) in enumerate(preset["fields"]):
            ttk.Label(self.fields, text=label).grid(row=row, column=0, sticky="w", pady=3)
            variable = self.parameters[key] = tk.StringVar(value=default)
            widget = ttk.Combobox(self.fields, values=SCRIPT_PRESET_CHOICES[kind], textvariable=variable, state="readonly") if kind in SCRIPT_PRESET_CHOICES else ttk.Entry(self.fields, textvariable=variable)
            if kind in SCRIPT_PRESET_CHOICE_LABELS:
                from jp_labels import localise_combobox
                localise_combobox(widget, SCRIPT_PRESET_CHOICE_LABELS[kind])
            widget.grid(row=row, column=1, sticky="ew", padx=5, pady=3)
        self.fields.columnconfigure(1, weight=1)

    def add(self):
        selected = self.catalog.curselection()
        if not selected:
            return
        preset = self.filtered[selected[0]]
        try:
            code = render_script_preset(preset, {key: var.get() for key, var in self.parameters.items()})
        except ValueError as exc:
            messagebox.showerror("プリセットの入力", str(exc), parent=self)
            return
        self.pending.append((preset["label"], code))
        detail = " / ".join(variable.get() for variable in self.parameters.values())
        self.queue.insert(tk.END, preset["label"] + (": " + detail if detail else ""))
        self.refresh_preview()

    def remove(self):
        selected = self.queue.curselection()
        if selected:
            self.pending.pop(selected[0])
            self.queue.delete(selected[0])
            self.refresh_preview()

    def refresh_preview(self):
        source = combine_script_presets([code for _, code in self.pending], self.mode.get()) if self.pending else ""
        self.preview.configure(state=tk.NORMAL)
        self.preview.delete("1.0", tk.END)
        self.preview.insert("1.0", source)
        self.preview.configure(state=tk.DISABLED)

    def insert(self):
        try:
            source = combine_script_presets([code for _, code in self.pending], self.mode.get())
        except ValueError as exc:
            messagebox.showerror("プリセット", str(exc), parent=self)
            return
        self.target.edit_separator()
        self.target.insert("end-1c", ("\n" if self.target.get("1.0", "end-1c") else "") + source + "\n")
        self.target.edit_separator()
        if self.on_insert:
            self.on_insert()
        self.destroy()



DECISION_DEFAULTS = dict(kind="formable", id="", name="", desc="", tag="MYC", category_name="国家形成・政策",
                         cost="100", once="yes", cooldown="30", required_states="", core_states="",
                         cosmetic_tag="", formed_name="", adjective="", available="", effects="",
                         mission_days="180", activation="", timeout_effects="", next_success="", next_fail="")
DECISION_KIND_LABELS = {"formable": "国家形成", "decision": "ディシジョン", "mission": "ミッション（期限つき）"}


def _mission_block(d, category, conditions):
    """A timed mission: it starts when `activation` is true (or through activate_mission), succeeds
    when `available` becomes true and fails when the days run out."""
    identity = d["id"]
    if not re.fullmatch(r"[0-9]+", d["mission_days"]) or int(d["mission_days"]) < 1:
        raise ValueError(f"{identity}: ミッションの期限は1日以上の整数で指定してください。")
    for field, label in (("activation", "開始条件"), ("timeout_effects", "失敗時の効果")):
        problems = inspect_hoi4_script(d[field])["problems"]
        if problems:
            raise ValueError(f"{identity}: {label}の構文を確認してください: {problems[0][2]}")
    for field, label in (("next_success", "達成時の次のミッション"), ("next_fail", "失敗時の次のミッション")):
        if d[field] and (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", d[field]) or d[field] == identity):
            raise ValueError(f"{identity}: {label}は、このミッション以外のIDで指定してください。")
    goal = "\n".join(part for part in (conditions, d["available"]) if part)
    if not goal:
        raise ValueError(f"{identity}: ミッションには達成条件（必要な州、または追加の条件）を入力してください。")
    success = "\n".join(part for part in (d["effects"], f"activate_mission = {d['next_success']}" if d["next_success"] else "") if part)
    failure = "\n".join(part for part in (d["timeout_effects"], f"activate_mission = {d['next_fail']}" if d["next_fail"] else "") if part)
    if not success and not failure:
        raise ValueError(f"{identity}: 達成時または失敗時の効果を入力してください。")
    # Without a start condition the mission waits for `activate_mission` from another mission, focus or event.
    return f"""{category} = {{
\t{identity} = {{
\t\ticon = generic_political_discourse
\t\tallowed = {{ tag = {d['tag']} }}
\t\tactivation = {{
{d['activation'] or 'always = no'}
\t\t}}
\t\tavailable = {{
{goal}
\t\t}}
\t\tdays_mission_timeout = {int(d['mission_days'])}
\t\tis_good = no
\t\tfire_only_once = {d['once']}
\t\tcomplete_effect = {{
{success}
\t\t}}
\t\ttimeout_effect = {{
{failure}
\t\t}}
\t}}
}}"""


def validate_decision_state(data):
    if not isinstance(data, dict) or not isinstance(data.get("items", []), list):
        raise ValueError("国家形成・ディシジョンの保存形式が不正です。")
    for row in [*data.get("items", []), data.get("draft", {})]:
        if not isinstance(row, dict) or any(not isinstance(value, str) for value in row.values()):
            raise ValueError("ディシジョンの項目は文字列で保存してください。")
    if data.get("editing_id") is not None and not isinstance(data["editing_id"], str):
        raise ValueError("ディシジョンの編集対象が不正です。")
    build_decision_files(data.get("items", []))


def build_decision_files(items):
    categories, decisions, localisation = [], [], {}
    seen = set()
    def loc(key, value):
        if key in localisation and localisation[key] != value:
            raise ValueError(f"翻訳キー {key} が重複しています。")
        localisation[key] = value
    for original in items:
        d = {key: str(original.get(key, value)).strip() for key, value in DECISION_DEFAULTS.items()}
        identity = d["id"]
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identity) or identity in seen:
            raise ValueError("ディシジョンIDは重複しない英数字・アンダースコアで指定してください（先頭は英字）。")
        seen.add(identity)
        d["tag"] = d["tag"].upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9]{2}", d["tag"]):
            raise ValueError(f"{identity}: 対象国は3文字の国家タグで指定してください。")
        if d["kind"] not in DECISION_KIND_LABELS or d["once"] not in {"yes", "no"}:
            raise ValueError(f"{identity}: 種類・実行回数の設定が不正です。")
        if not d["name"] or not re.fullmatch(r"[0-9]+", d["cost"]):
            raise ValueError(f"{identity}: 表示名と0以上の政治力コストを入力してください。")
        def states(key):
            values = [value for value in re.split(r"[,\s]+", d[key]) if value]
            if any(not re.fullmatch(r"[0-9]+", value) or int(value) < 1 for value in values):
                raise ValueError(f"{identity}: 州IDは1以上の整数を空白・カンマ区切りで入力してください。")
            return list(dict.fromkeys(str(int(value)) for value in values))
        required = states("required_states")
        cores = states("core_states")
        for field in ("available", "effects"):
            problems = inspect_hoi4_script(d[field])["problems"]
            if problems:
                raise ValueError(f"{identity}: {field} の構文を確認してください: {problems[0][2]}")
        effects = d["effects"]
        conditions = "\n".join(f"owns_state = {sid}\ncontrols_state = {sid}" for sid in required)
        if d["kind"] == "formable":
            if not required or not d["formed_name"]:
                raise ValueError(f"{identity}: 国家形成には必要な州IDと形成後の国家名が必要です。")
            cosmetic = d["cosmetic_tag"] or f"{d['tag']}_FORMED_{identity}"
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", cosmetic) or cosmetic == d["tag"]:
                raise ValueError(f"{identity}: 外観タグは元の国家タグと異なる英数字・アンダースコアで指定してください。")
            effects = f"set_cosmetic_tag = {cosmetic}\n" + "\n".join(f"{sid} = {{ add_core_of = ROOT }}" for sid in (cores or required)) + "\n" + effects
            conditions = "is_subject = no\n" + conditions
            for ideology in ("", "_fascism", "_neutrality", "_democratic", "_communism"):
                for suffix, value in (("", d["formed_name"]), ("_DEF", d["formed_name"]), ("_ADJ", d["adjective"] or d["formed_name"])):
                    loc(cosmetic + ideology + suffix, value)
        elif d["kind"] == "decision" and not effects:
            raise ValueError(f"{identity}: 実行時の効果を入力してください。")
        repeat = ""
        once = "yes" if d["kind"] == "formable" else d["once"]
        if once == "no":
            if not re.fullmatch(r"[0-9]+", d["cooldown"]) or int(d["cooldown"]) < 1:
                raise ValueError(f"{identity}: 再実行間隔は1日以上で指定してください。")
            repeat = f"\n\t\tdays_re_enable = {int(d['cooldown'])}"
        category = "studio_category_" + identity
        categories.append(f"{category} = {{\n\ticon = generic_formable_nations\n\tallowed = {{ tag = {d['tag']} }}\n\tvisible = {{ tag = {d['tag']} }}\n}}")
        if d["kind"] == "mission":
            decisions.append(_mission_block(d, category, conditions))
            loc(category, d["category_name"] or "国家形成・政策")
            loc(identity, d["name"])
            loc(identity + "_desc", d["desc"])
            continue
        decisions.append(f"""{category} = {{
\t{identity} = {{
\t\ticon = {'generic_form_nation' if d['kind'] == 'formable' else 'generic_political_discourse'}
\t\tallowed = {{ tag = {d['tag']} }}
\t\tvisible = {{ tag = {d['tag']} }}
\t\tavailable = {{
{conditions}
{d['available']}
\t\t}}
\t\tcost = {int(d['cost'])}
\t\tfire_only_once = {once}{repeat}
\t\tcomplete_effect = {{
{effects}
\t\t}}
\t}}
}}""")
        loc(category, d["category_name"] or "国家形成・政策")
        loc(identity, d["name"])
        loc(identity + "_desc", d["desc"])
    text = "l_japanese:\n" + "\n".join(f' {key}:0 "{localisation_text(value)}"' for key, value in localisation.items()) + "\n"
    return {"common/decisions/categories/zz_studio_categories.txt": "\n\n".join(categories) + "\n",
            "common/decisions/zz_studio_decisions.txt": "\n\n".join(decisions) + "\n",
            "localisation/japanese/studio_decisions_l_japanese.yml": text}


class DecisionBuilder(ttk.Frame):
    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio = studio
        self.items = []
        self.editing_id = None
        self.variables, self.texts, self.field_widgets = {}, {}, {}
        toolbar = ttk.Frame(self, padding=6)
        toolbar.pack(fill=tk.X)
        for label, command in (("新規", self.new), ("一覧へ追加／更新", self.add), ("選択を削除", self.remove),
                               ("コードを確認", self.preview), ("Modへまとめて出力", self.export)):
            ttk.Button(toolbar, text=label, command=command).pack(side=tk.LEFT, padx=3)
        ttk.Label(self, text="国家形成は元の国家タグを維持し、国名の変更・中核化を行います。入力後は「一覧へ追加／更新」を押してください。", padding=6, wraplength=800).pack(fill=tk.X)
        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(split, padding=6)
        split.add(left, weight=1)
        self.listing = tk.Listbox(left, exportselection=False, width=23)
        self.listing.pack(fill=tk.BOTH, expand=True)
        self.listing.bind("<<ListboxSelect>>", self.select)
        right = ttk.Frame(split)
        split.add(right, weight=4)
        canvas = self.canvas = tk.Canvas(right, highlightthickness=0)
        scroll = ttk.Scrollbar(right, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(fill=tk.BOTH, expand=True)
        form = ttk.Frame(canvas, padding=10)
        window = canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        fields = (("kind", "種類"), ("id", "ディシジョンID"), ("name", "表示名"), ("desc", "説明"),
                  ("tag", "対象国タグ"), ("category_name", "カテゴリー名"), ("cost", "政治力コスト"),
                  ("once", "一度だけ実行（国家形成は常にyes）"), ("cooldown", "再実行までの日数"),
                  ("required_states", "必要な州ID（所有・支配／空白・カンマ区切り）"),
                  ("core_states", "中核化する州ID（空欄は必要州と同じ）"), ("cosmetic_tag", "形成後の外観タグ（空欄は自動）"),
                  ("formed_name", "形成後の国家名"), ("adjective", "形成後の形容詞（空欄は国家名）"),
                  ("mission_days", "ミッションの期限（日数）"), ("next_success", "達成時に始める次のミッションID（任意）"),
                  ("next_fail", "失敗時に始める次のミッションID（任意）"))
        for row, (key, label) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=3, pady=4)
            var = self.variables[key] = tk.StringVar(value=DECISION_DEFAULTS[key])
            if key in {"kind", "once"}:
                values = tuple(DECISION_KIND_LABELS.values()) if key == "kind" else ("yes", "no")
                widget = ttk.Combobox(form, textvariable=var, values=values, state="readonly")
                if key == "once":
                    from jp_labels import localise_combobox, YES_NO
                    localise_combobox(widget, YES_NO)
            else:
                widget = ttk.Entry(form, textvariable=var)
            widget.grid(row=row, column=1, sticky="ew", padx=3, pady=4)
            self.field_widgets[key] = widget
        form.columnconfigure(1, weight=1)
        self.text_labels = {}
        script_fields = (("available", "追加の実行条件（trigger・任意）", "available"), ("effects", "実行時の効果（effect・国家形成では任意）", "effects"),
                         ("activation", "ミッションの開始条件（ミッションのみ。空欄＝他から開始）", "available"), ("timeout_effects", "期限切れ（失敗）時の効果（ミッションのみ）", "effects"))
        for index, (key, label, preset) in enumerate(script_fields, len(fields)):
            tools = ttk.Frame(form)
            tools.grid(row=index, column=0, sticky="nw", padx=3, pady=4)
            self.text_labels[key] = ttk.Label(tools, text=label, wraplength=250, justify="left")
            self.text_labels[key].pack(anchor="w")
            ttk.Button(tools, text=f"プリセットを選択（{len(SCRIPT_PRESETS[preset])}種類）", command=lambda field=key, kind=preset: ScriptPresetDialog(self, self.texts[field], kind)).pack(anchor="w", pady=6)
            text = self.texts[key] = tk.Text(form, width=34, height=7, wrap=tk.WORD, undo=True, font=("Consolas", 10))
            text.grid(row=index, column=1, sticky="ew", padx=3, pady=4)
        self.variables["kind"].trace_add("write", lambda *_: self._sync_fields())
        self.variables["once"].trace_add("write", lambda *_: self._sync_fields())
        self.new()

    def _sync_fields(self):
        formable = self.variables["kind"].get() == "国家形成"
        mission = self.variables["kind"].get() == DECISION_KIND_LABELS["mission"]
        if formable and self.variables["once"].get() != "yes":
            self.variables["once"].set("yes")
        for key in ("core_states", "cosmetic_tag", "formed_name", "adjective"):
            self.field_widgets[key].configure(state="normal" if formable else "disabled")
        for key in ("mission_days", "next_success", "next_fail"):
            self.field_widgets[key].configure(state="normal" if mission else "disabled")
        self.field_widgets["cost"].configure(state="disabled" if mission else "normal")
        if hasattr(self, "text_labels"):
            self.text_labels["available"].configure(text="達成条件（trigger。満たすと達成）" if mission else "追加の実行条件（trigger・任意）")
            self.text_labels["effects"].configure(text="達成時の効果（effect）" if mission else "実行時の効果（effect・国家形成では任意）")
        self.field_widgets["once"].configure(state="disabled" if formable else "readonly")
        self.field_widgets["cooldown"].configure(state="normal" if not formable and self.variables["once"].get() == "no" else "disabled")

    def draft(self):
        result = {key: var.get() for key, var in self.variables.items()}
        result["kind"] = next((key for key, label in DECISION_KIND_LABELS.items() if label == result["kind"]), "decision")
        result.update({key: text.get("1.0", "end-1c") for key, text in self.texts.items()})
        return result

    def load_draft(self, data):
        for key, var in self.variables.items():
            value = data.get(key, DECISION_DEFAULTS[key])
            var.set(DECISION_KIND_LABELS.get(value, "ディシジョン") if key == "kind" else value)
        for key, text in self.texts.items():
            text.delete("1.0", tk.END)
            text.insert("1.0", data.get(key, ""))

    def new(self):
        self.editing_id = None
        self.load_draft(DECISION_DEFAULTS)

    def snapshot(self):
        return dict(items=copy.deepcopy(self.items), draft=self.draft(), editing_id=self.editing_id)

    def restore(self, data):
        validate_decision_state(data)
        self.items = copy.deepcopy(data.get("items", []))
        self.editing_id = data.get("editing_id")
        self.load_draft(data.get("draft", DECISION_DEFAULTS))
        self.refresh()

    def refresh(self):
        self.listing.delete(0, tk.END)
        for row in self.items:
            self.listing.insert(tk.END, f"{row.get('name', '')} [{row.get('id', '')}]")

    def select(self, _event=None):
        selected = self.listing.curselection()
        if selected:
            row = self.items[selected[0]]
            self.load_draft(row)
            self.editing_id = row["id"]

    def add(self):
        row = self.draft()
        trial = [copy.deepcopy(item) for item in self.items if item.get("id") != self.editing_id] + [row]
        try:
            build_decision_files(trial)
        except ValueError as exc:
            messagebox.showerror("国家形成・ディシジョン", str(exc), parent=self)
            return False
        if self.editing_id is None:
            self.items.append(row)
        else:
            index = next((i for i, item in enumerate(self.items) if item.get("id") == self.editing_id), None)
            if index is None:
                self.items.append(row)
            else:
                self.items[index] = row
        self.editing_id = row["id"]
        self.refresh()
        self.studio.set_status(f"ディシジョン {row['id']} を登録しました")
        return True

    def remove(self):
        selected = self.listing.curselection()
        if selected and messagebox.askyesno("削除", "選択したディシジョンを削除しますか？", parent=self):
            self.items.pop(selected[0])
            self.new()
            self.refresh()

    def output(self):
        if not self.items:
            raise ValueError("先に「一覧へ追加／更新」で設定を登録してください。")
        if self.editing_id and any(row.get("id") == self.editing_id and row != self.draft() for row in self.items):
            raise ValueError("編集中の変更を「一覧へ追加／更新」で登録してから出力してください。")
        if self.editing_id is None and self.draft() != DECISION_DEFAULTS:
            raise ValueError("入力中の設定を「一覧へ追加／更新」で登録してから出力してください。")
        return build_decision_files(self.items)

    def preview(self):
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showerror("ディシジョン", str(exc), parent=self)
            return
        window = tk.Toplevel(self)
        window.title("国家形成・ディシジョンの出力")
        window.geometry("850x600")
        tabs = ttk.Notebook(window)
        tabs.pack(fill=tk.BOTH, expand=True)
        for path, source in files.items():
            page = ttk.Frame(tabs)
            tabs.add(page, text=Path(path).name)
            text = tk.Text(page, wrap=tk.WORD, font=("Consolas", 10))
            bar = ttk.Scrollbar(page, command=text.yview)
            text.configure(yscrollcommand=bar.set)
            bar.pack(side=tk.RIGHT, fill=tk.Y)
            text.pack(fill=tk.BOTH, expand=True)
            text.insert("1.0", source)
            text.configure(state=tk.DISABLED)

    def export(self):
        try:
            files = self.output()
            directory = filedialog.askdirectory(title="ディシジョンを書き出すModルートフォルダー", parent=self)
            if not directory:
                return
            root = Path(directory)
            existing = [path for path in files if (root / path).exists()]
            if existing and not messagebox.askyesno("上書き確認", "次のファイルを上書きします。変更前をバックアップします。\n" + "\n".join(existing), parent=self):
                return
            for path, source in files.items():
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_text(target, source, encoding="utf-8-sig" if target.suffix == ".yml" else "utf-8", backup=True)
            self.studio.set_status(f"国家形成・ディシジョンの3ファイルを出力しました: {root}")
        except (ValueError, OSError, UnicodeError) as exc:
            messagebox.showerror("出力エラー", str(exc), parent=self)


CHARACTER_ROLES = {"国家指導者": "country_leader", "将軍": "corps_commander", "元帥": "field_marshal", "提督": "navy_leader", "顧問": "advisor"}
# Military advisors belong to one service (`ledger`); the game's own chiefs always name it.
ADVISOR_LEDGERS = {'army_chief': 'army', 'navy_chief': 'navy', 'air_chief': 'air'}


def advisor_ledger(row):
    """`ledger` of an advisor: fixed by the chief slots, chosen (army by default) for high command, none otherwise."""
    slot, chosen = row.get('slot', ''), str(row.get('ledger', '')).strip()
    if slot in ADVISOR_LEDGERS:
        return ADVISOR_LEDGERS[slot]
    if slot == 'high_command':
        return chosen if chosen in ('army', 'navy', 'air') else 'army'
    if slot == 'theorist' and chosen in ('army', 'navy', 'air'):
        return chosen
    return ''


CHARACTER_DEFAULTS = dict(id="", name="", tag="JAP", role="国家指導者", gender="male", ideology="conservatism",
    traits="", portrait_large="", portrait_small="", expire="1965.1.1", slot="political_advisor", cost="150", ledger="",
    skill="1", attack_skill="1", defense_skill="1", planning_skill="1", logistics_skill="1", maneuvering_skill="1", coordination_skill="1")


def build_character_files(items):
    groups, loc, recruits, seen = {}, [], {}, set()
    for row in items:
        if not isinstance(row, dict) or any(not isinstance(v, str) for v in row.values()):
            raise ValueError("キャラクターの項目は文字列で指定してください。")
        d = normalise_character(row)
        cid, tag, role = d['id'].strip(), d['tag'].strip().upper(), d['role']
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', cid) or cid in seen:
            raise ValueError("キャラクターIDは重複しない英数字と_で指定してください（数字始まり不可）。")
        if not re.fullmatch(r'[A-Z][A-Z0-9]{2}', tag):
            raise ValueError("国家タグはJAPなどの3文字で指定してください。")
        if role not in CHARACTER_ROLES or d['gender'] not in ('male', 'female') or not d['name'].strip():
            raise ValueError("表示名・役職・性別を確認してください。")
        seen.add(cid)
        traits = re.split(r'[\s,]+', d['traits'].strip()) if d['traits'].strip() else []
        tokens = traits + ([d['ideology']] if role == '国家指導者' else [d['slot']] if role == '顧問' else [])
        for token in tokens:
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', token):
                raise ValueError("特性・イデオロギー・顧問枠にはスクリプトIDを指定してください。")
        def number(key, low, high):
            try:
                value = int(d[key])
            except ValueError:
                raise ValueError(f"{key} は整数で指定してください。") from None
            if not low <= value <= high:
                raise ValueError(f"{key} は{low}～{high}で指定してください。")
            return str(value)
        lines = [f'    {cid} = {{', f'        name = {cid}', f'        gender = {d["gender"]}']
        portraits = []
        for key, size in (("portrait_large", "large"), ("portrait_small", "small")):
            value = d[key].strip()
            if value:
                if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value) and not re.fullmatch(r'gfx/[A-Za-z0-9_./ -]+\.(?:dds|tga|png)', value, re.I):
                    raise ValueError("肖像はGFX_…のID、またはgfx/…の画像パスを入力してください。")
                if '..' in value.split('/'):
                    raise ValueError("肖像のパスに..は使用できません。")
                portraits.append(f'                {size} = "{value}"')
        if portraits:
            portrait_role = 'civilian' if role in ('国家指導者', '顧問') else 'navy' if role == '提督' else 'army'
            lines += ['        portraits = {', f'            {portrait_role} = {{', *portraits, '            }', '        }']
        lines += [f'        {CHARACTER_ROLES[role]} = {{', f'            traits = {{ {" ".join(traits)} }}']
        if role == '国家指導者':
            match = re.fullmatch(r'(\d{1,4})\.(\d{1,2})\.(\d{1,2})(?:\.(\d{1,2}))?', d['expire'])
            if not match:
                raise ValueError("失効日は1965.1.1などの形式で指定してください。")
            try:
                date(*map(int, match.groups()[:3]))
                if match[4] is not None and not 0 <= int(match[4]) <= 23:
                    raise ValueError()
            except ValueError:
                raise ValueError("失効日に有効な日付を指定してください。") from None
            lines += [f'            ideology = {d["ideology"]}', f'            expire = "{d["expire"]}"']
        elif role == '顧問':
            if d['slot'] not in ('political_advisor', 'theorist', 'army_chief', 'navy_chief', 'air_chief', 'high_command'):
                raise ValueError("顧問枠を候補から選んでください。")
            if d.get('ledger', '') not in ('', 'army', 'navy', 'air'):
                raise ValueError("軍種（ledger）は 陸軍・海軍・空軍 から選んでください。")
            ledger = advisor_ledger(d)
            lines += [f'            slot = {d["slot"]}', f'            idea_token = {cid}'] + ([f'            ledger = {ledger}'] if ledger else []) + [
                      f'            cost = {number("cost", 0, 9999)}', f'            allowed = {{ original_tag = {tag} }}']
        else:
            keys = ('skill', 'attack_skill', 'defense_skill', 'maneuvering_skill', 'coordination_skill') if role == '提督' else ('skill', 'attack_skill', 'defense_skill', 'planning_skill', 'logistics_skill')
            lines += [f'            {key} = {number(key, 1, 10)}' for key in keys]
        lines += ['        }', '    }']
        groups.setdefault(tag, []).append('\n'.join(lines))
        loc.append(f' {cid}:0 "{localisation_text(d["name"].strip())}"')
        recruits.setdefault(tag, []).append(f'recruit_character = {cid}')
    result = {f'common/characters/zz_studio_{tag}_characters.txt': 'characters = {\n' + '\n\n'.join(rows) + '\n}\n' for tag, rows in groups.items()}
    if items:
        result['localisation/japanese/studio_characters_l_japanese.yml'] = 'l_japanese:\n' + '\n'.join(loc) + '\n'
        for tag, lines in recruits.items():
            result[f'studio_notes/{tag}_character_recruitment.txt'] = '# 以下を該当国の既存history/countriesファイル内に追記してください。\n# このメモは自動実行されません。既存の国家履歴は上書きしません。\n' + '\n'.join(lines) + '\n'
    return result


def validate_character_state(data):
    if not isinstance(data, dict) or not isinstance(data.get('items', []), list):
        raise ValueError('キャラクターの保存形式が不正です。')
    draft = data.get('draft', {})
    if not isinstance(draft, dict) or any(not isinstance(v, str) for v in draft.values()):
        raise ValueError('キャラクターの入力内容が不正です。')
    if data.get('editing_id') is not None and not isinstance(data['editing_id'], str):
        raise ValueError('キャラクターの編集対象が不正です。')
    build_character_files(data.get('items', []))
    installations=data.get('leader_installations',{})
    if not isinstance(installations,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in installations.items()):
        raise ValueError('国家指導者の就任設定が不正です。')
    for tag,cid in installations.items():
        if not any(r.get('id')==cid and r.get('tag')==tag and r.get('role')=='国家指導者' for r in data.get('items',[])):
            raise ValueError('就任設定の国家指導者が一覧に存在しません。')
    if data.get('editing_id') is not None and not any(r.get('id') == data['editing_id'] for r in data.get('items', [])):
        raise ValueError('キャラクターの編集対象が一覧に存在しません。')


# Helpers used by the character editor. All game files are read only.
CHARACTER_FALLBACK_TRAITS = {
    '国家指導者': ['dictator', 'popular_figurehead', 'silent_workhorse'],
    '顧問': ['silent_workhorse', 'compassionate_gentleman', 'communist_revolutionary', 'democratic_reformer'],
    '将軍': ['politically_connected', 'old_guard', 'brilliant_strategist', 'infantry_leader', 'panzer_leader'],
    '元帥': ['politically_connected', 'old_guard', 'brilliant_strategist', 'offensive_doctrine', 'defensive_doctrine'],
    '提督': ['bold', 'superior_tactician', 'spotter', 'seawolf'],
}


def normalise_character(row):
    result = {**CHARACTER_DEFAULTS, **row}
    for key in result:
        result[key] = result[key].strip()
    result['tag'] = result['tag'].upper()
    result['traits'] = ' '.join(dict.fromkeys(re.split(r'[\s,]+', result['traits']))) if result['traits'] else ''
    return result


def read_character_localisation(root, keys):
    """Read only requested names from a game/Mod root, preferring Japanese."""
    values = {}
    missing = set(keys)
    pattern = re.compile(r'^\s*([A-Za-z0-9_.-]+):(?:\d+)?\s+"((?:\\.|[^"\\])*)"', re.MULTILINE)
    directory = Path(root) / 'localisation'
    # Scanning every installed language made the selector freeze for tens of seconds.
    # Read Japanese then English; IDs remain usable when neither has a translation.
    files = []
    for language in ('japanese', 'english'):
        folder = directory / language
        files.extend(sorted(folder.rglob('*.yml'), key=lambda p: ('traits' not in p.name, 'parties' not in p.name, str(p))))
    files.extend(sorted(directory.glob('*.yml')))
    def decode(raw):
        return re.sub(r'\\([n"\\])', lambda m: {'n': '\n', '"': '"', '\\': '\\'}[m[1]], raw)
    for path in files:
        if not missing: break
        try: source = path.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError): continue
        for key, raw in pattern.findall(source):
            if key in missing:
                values[key] = decode(raw)
                missing.remove(key)
    return values


def character_catalog_details(game):
    root = Path(game) / 'common'
    if not (root / 'characters').is_dir():
        raise ValueError('HOI4本体のフォルダー（common/charactersを含む場所）を選択してください。')
    ideologies, traits, skipped = set(), {}, []
    for folder in ('ideologies', 'country_leader', 'unit_leader'):
        for path in sorted((root / folder).glob('*.txt')):
            try: nodes = parse_script(path.read_text(encoding='utf-8-sig'))
            except (OSError, UnicodeError, ValueError):
                skipped.append(path.name)
                continue
            if folder == 'ideologies':
                for outer in nodes:
                    for group in outer.children:
                        types = find_node(group.children, 'types')
                        if types: ideologies.update(n.key for n in types.children if n.key)
            else:
                for outer in nodes:
                    if outer.key not in ('leader_traits', 'traits'): continue
                    for node in outer.children:
                        if not node.key or node.value is not None: continue
                        if folder == 'country_leader':
                            roles = {'国家指導者', '顧問'}
                        else:
                            type_node = find_node(node.children, 'type')
                            types = {node_value(type_node)} if type_node is None or type_node.value is not None else {node_value(n) for n in type_node.children}
                            roles = set()
                            if types & {'', 'all', 'land'}: roles.update(('将軍', '元帥'))
                            if types & {'', 'all', 'navy', 'navy_leader'}: roles.add('提督')
                            if 'corps_commander' in types: roles.add('将軍')
                            if 'field_marshal' in types: roles.add('元帥')
                        traits.setdefault(node.key, set()).update(roles)
    names = read_character_localisation(game, set(traits) | ideologies)
    return {'ideologies': sorted(ideologies), 'traits': traits, 'names': names, 'skipped': skipped}


def character_catalog(game):
    catalog = character_catalog_details(game)
    return catalog['ideologies'], sorted(catalog['traits'])


def character_template_rows(source, names=None, default_tag='JAP'):
    """Extract one supported role per template; never modify imported source."""
    names = names or {}
    roots = parse_script(source)
    rows = []
    characters = [n for root in roots if root.key == 'characters' and root.value is None for n in root.children]
    for character in characters:
        if not character.key or character.value is not None: continue
        basic = node_map(character.children)
        name = node_value(basic.get('name'), character.key)
        prefix = character.key.split('_', 1)[0].upper()
        tag = prefix if re.fullmatch(r'[A-Z][A-Z0-9]{2}', prefix) else default_tag
        for label, role_key in CHARACTER_ROLES.items():
            # A character can have several advisors or leaders. Keep each as a separate template.
            for role_node in character.children:
                if role_node.key != role_key or role_node.value is not None: continue
                data = {**CHARACTER_DEFAULTS, 'id': character.key, 'name': names.get(name, name), 'role': label, 'tag': tag,
                        'gender': node_value(basic.get('gender'), 'male')}
                fields = node_map(role_node.children)
                for key in ('ideology', 'expire', 'slot', 'ledger', 'cost', 'skill', 'attack_skill', 'defense_skill', 'planning_skill', 'logistics_skill', 'maneuvering_skill', 'coordination_skill'):
                    if key in fields: data[key] = node_value(fields[key])
                trait_node = fields.get('traits')
                if trait_node: data['traits'] = ' '.join(node_value(n) for n in trait_node.children if n.key is None and n.value is not None)
                portraits = basic.get('portraits')
                if portraits:
                    kind = 'civilian' if label in ('国家指導者', '顧問') else 'navy' if label == '提督' else 'army'
                    portrait = find_node(portraits.children, kind)
                    if portrait:
                        for key, size in (('portrait_large', 'large'), ('portrait_small', 'small')):
                            data[key] = node_value(find_node(portrait.children, size))
                rows.append(data)
    if not rows: raise ValueError('対応する役職を持つキャラクターが見つかりません。')
    return rows


def character_export_conflicts(root, files):
    expected = set()
    for name, source in files.items():
        if name.startswith('common/characters/'):
            for outer in parse_script(source):
                if outer.key == 'characters':expected.update(n.key for n in outer.children if n.key)
    replacing = {(Path(root) / name).resolve() for name in files if name.startswith('common/characters/')}
    conflicts = []
    for path in sorted((Path(root) / 'common/characters').rglob('*.txt')):
        if path.resolve() in replacing:continue
        try: nodes = parse_script(path.read_text(encoding='utf-8-sig'))
        except (ValueError, OSError, UnicodeError) as exc:
            raise ValueError(f'既存ファイルのID確認に失敗しました：{path.name}\n{exc}') from exc
        for outer in nodes:
            if outer.key != 'characters':continue
            for character in outer.children:
                if character.key in expected:conflicts.append(f'{character.key}（{path.name}）')
    return conflicts


class CharacterTemplateDialog(tk.Toplevel):
    def __init__(self, parent, rows):
        super().__init__(parent)
        self.title('既存キャラクターを元に新規作成')
        self.geometry('830x540')
        self.minsize(650, 420)
        self.result, self.rows, self.visible = None, rows, []
        self.transient(parent.winfo_toplevel())
        self.query = tk.StringVar()
        ttk.Label(self, text='名前・ID・役職で検索', padding=8).pack(anchor='w')
        ttk.Entry(self, textvariable=self.query).pack(fill=tk.X, padx=10)
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)
        self.table = ttk.Treeview(frame, columns=('name','id','role'), show='headings', selectmode='browse')
        for key, title, width in (('name','名前',210),('id','ID',330),('role','役職',110)):
            self.table.heading(key,text=title); self.table.column(key,width=width)
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y); self.table.pack(fill=tk.BOTH, expand=True)
        ttk.Label(self, text='選んだ1役職の名前・肖像・特性・能力値をコピーします。\n追加条件・未対応項目・他の役職は取り込みません。元のファイルは変更しません。', padding=10).pack(anchor='w')
        buttons = ttk.Frame(self,padding=10); buttons.pack(fill=tk.X)
        ttk.Button(buttons,text='キャンセル',command=self.destroy).pack(side=tk.RIGHT,padx=4)
        ttk.Button(buttons,text='テンプレートとして使用',command=self.accept).pack(side=tk.RIGHT,padx=4)
        self.query.trace_add('write',lambda *_:self.refresh())
        self.table.bind('<Double-1>',lambda _:self.accept())
        self.bind('<Escape>',lambda _:self.destroy())
        self.refresh()
        self.grab_set()

    def refresh(self):
        query = self.query.get().casefold().strip()
        self.table.delete(*self.table.get_children())
        self.visible = [row for row in self.rows if query in ' '.join((row['id'],row['name'],row['role'])).casefold()]
        for i,row in enumerate(self.visible): self.table.insert('',tk.END,iid=str(i),values=(row['name'],row['id'],row['role']))
        if self.visible: self.table.selection_set('0')

    def accept(self):
        selected = self.table.selection()
        if selected:
            self.result = copy.deepcopy(self.visible[int(selected[0])])
            self.destroy()


class CharacterTraitDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title('特性を選択')
        self.geometry('730x490')
        self.transient(parent.winfo_toplevel())
        self.editor = parent
        self.query = tk.StringVar()
        role = parent.variables['role'].get()
        ttk.Label(self,text=f'{role}の特性を日本語名・IDで検索（複数選択可）',padding=10).pack(anchor='w')
        ttk.Entry(self,textvariable=self.query).pack(fill=tk.X,padx=10)
        frame=ttk.Frame(self,padding=10); frame.pack(fill=tk.BOTH,expand=True)
        self.table=ttk.Treeview(frame,columns=('name','id'),show='headings',selectmode='extended')
        self.table.heading('name',text='表示名');self.table.heading('id',text='特性ID')
        self.table.column('name',width=240);self.table.column('id',width=390)
        scroll=ttk.Scrollbar(frame,command=self.table.yview);self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT,fill=tk.Y);self.table.pack(fill=tk.BOTH,expand=True)
        ttk.Label(self,text='特性の効果・利用条件は使用する本体・DLC・Modに依存します。',padding=8).pack(anchor='w')
        buttons=ttk.Frame(self,padding=8);buttons.pack(fill=tk.X)
        ttk.Button(buttons,text='選択した特性を追加',command=self.accept).pack(side=tk.RIGHT)
        self.query.trace_add('write',lambda *_:self.refresh())
        self.table.bind('<Double-1>',lambda _:self.accept())
        self.bind('<Escape>',lambda _:self.destroy())
        self.refresh();self.grab_set()

    def refresh(self):
        self.table.delete(*self.table.get_children())
        for trait in self.editor.trait_candidates(self.query.get()):
            self.table.insert('',tk.END,iid=trait,values=(self.editor.catalog['names'].get(trait,''),trait))

    def accept(self):
        values=list(self.table.selection())
        if values:
            self.editor.append_traits(values)
            self.destroy()


class CharacterBuilder(ttk.Frame):
    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio = studio
        self.items, self.editing_id, self.variables, self.field_widgets = [], None, {}, {}
        self.visible_indices = []
        self._loading = False
        self._refreshing = False
        self._preview_job = None
        self.catalog = {'ideologies': [], 'traits': {}, 'names': {}, 'skipped': []}
        toolbar = ttk.Frame(self, padding=(6,6,6,0)); toolbar.pack(fill=tk.X)
        for label, command in (("新規", self.new), ("一覧へ追加／更新", self.add), ("複製", self.duplicate), ("選択を削除", self.remove),
                               ("コードを確認", self.preview), ("Modへまとめて出力", self.export)):
            ttk.Button(toolbar, text=label, command=command).pack(side=tk.LEFT, padx=3)
        tools = ttk.Frame(self,padding=(6,4));tools.pack(fill=tk.X)
        ttk.Button(tools,text='既存キャラクターを元に作成',command=self.import_template).pack(side=tk.LEFT,padx=3)
        self.catalog_button=ttk.Button(tools,text='本体の候補を読み込む',command=self.load_catalog)
        self.catalog_button.pack(side=tk.LEFT,padx=3)
        ttk.Button(tools,text='国家ファイルへ追加…',command=self.add_to_country_history).pack(side=tk.LEFT,padx=3)
        self.edit_status = tk.StringVar(value='新規キャラクター')
        ttk.Label(tools,textvariable=self.edit_status).pack(side=tk.LEFT,padx=12)
        ttk.Label(self,text='入力 → 一覧へ追加／更新 → 国家ファイルへ追加。所属国が一致するキャラクターの定義・翻訳・登場設定を出力します。',padding=(10,4),wraplength=920).pack(fill=tk.X)
        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL); split.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(split, padding=6); split.add(left, weight=1)
        self.search = tk.StringVar()
        ttk.Label(left,text='一覧検索（名前・ID・役職）').pack(anchor='w')
        ttk.Entry(left,textvariable=self.search).pack(fill=tk.X,pady=(3,6))
        list_frame=ttk.Frame(left);list_frame.pack(fill=tk.BOTH,expand=True)
        self.listing = tk.Listbox(list_frame, width=27, exportselection=False)
        list_scroll=ttk.Scrollbar(list_frame,command=self.listing.yview);self.listing.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side=tk.RIGHT,fill=tk.Y);self.listing.pack(fill=tk.BOTH, expand=True)
        self.listing.bind('<<ListboxSelect>>', self.select)
        self.list_count=tk.StringVar(value='0人');ttk.Label(left,textvariable=self.list_count).pack(anchor='w',pady=4)
        right = ttk.Frame(split); split.add(right, weight=4)
        self.canvas = tk.Canvas(right, highlightthickness=0)
        scroll = ttk.Scrollbar(right, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y); self.canvas.pack(fill=tk.BOTH, expand=True)
        form = ttk.Frame(self.canvas, padding=10)
        window = self.canvas.create_window((0, 0), window=form, anchor='nw')
        form.bind('<Configure>', lambda _: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(window, width=e.width))
        labels = [('id','キャラクターID'), ('name','表示名（日本語可）'), ('tag','所属国タグ（例：JAP）'), ('role','役職'), ('gender','性別（male＝男性／female＝女性）'),
                  ('ideology','指導者のイデオロギー（細分類）'), ('expire','指導者の失効日（例：1965.1.1）'), ('slot','顧問の枠'), ('cost','顧問の政治力コスト'),
                  ('traits','特性ID（空白・カンマ区切り）'), ('portrait_large','肖像・大（GFX_ID／gfx/…の画像パス）'), ('portrait_small','肖像・小（任意）'),
                  ('skill','総合スキル（1～10）'), ('attack_skill','攻撃'), ('defense_skill','防御'), ('planning_skill','計画'), ('logistics_skill','補給'), ('maneuvering_skill','機動'), ('coordination_skill','連携')]
        options = {'role': list(CHARACTER_ROLES), 'gender': ['male', 'female'], 'ideology': ['conservatism','liberalism','socialism','marxism','leninism','stalinism','fascism_ideology','nazism','despotism','oligarchism'],
                   'slot': ['political_advisor','theorist','army_chief','navy_chief','air_chief','high_command']}
        for row,(key,label) in enumerate(labels):
            ttk.Label(form,text=label).grid(row=row,column=0,sticky='w',padx=4,pady=5)
            var=self.variables[key]=tk.StringVar(value=CHARACTER_DEFAULTS[key])
            cell=ttk.Frame(form);cell.grid(row=row,column=1,sticky='ew',padx=4,pady=5)
            if key in options:
                widget=ttk.Combobox(cell,textvariable=var,values=options[key],state='normal' if key=='ideology' else 'readonly')
            elif key.endswith('_skill') or key=='skill': widget=ttk.Spinbox(cell,textvariable=var,from_=1,to=10,width=10)
            else: widget=ttk.Entry(cell,textvariable=var)
            widget.pack(side=tk.LEFT,fill=tk.X,expand=True)
            self.field_widgets[key]=widget
            if key=='id':ttk.Button(cell,text='IDを自動作成',command=self.generate_id).pack(side=tk.LEFT,padx=(6,0))
            if key=='traits':ttk.Button(cell,text='特性を検索',command=lambda:CharacterTraitDialog(self)).pack(side=tk.LEFT,padx=(6,0))
        form.columnconfigure(1,weight=1)
        trait_tools=ttk.Frame(form);trait_tools.grid(row=len(labels),column=0,columnspan=2,sticky='ew',pady=6)
        ttk.Label(trait_tools,text='特性IDを直接追加').pack(side=tk.LEFT,padx=4)
        self.trait_choice=ttk.Combobox(trait_tools,values=CHARACTER_FALLBACK_TRAITS['国家指導者'],width=30)
        self.trait_choice.pack(side=tk.LEFT,fill=tk.X,expand=True,padx=4)
        ttk.Button(trait_tools,text='追加',command=self.add_trait).pack(side=tk.LEFT,padx=4)
        self.catalog_status=tk.StringVar(value='本体の候補を読み込むと、日本語の特性検索と役職による絞り込みが使えます。肖像画像自体はコピーされません。')
        ttk.Label(form,textvariable=self.catalog_status,wraplength=680).grid(row=len(labels)+1,column=0,columnspan=2,sticky='w',pady=8)
        self.validation_status=tk.StringVar(value='')
        ttk.Label(form,textvariable=self.validation_status,wraplength=680).grid(row=len(labels)+2,column=0,columnspan=2,sticky='w',pady=8)
        self.search.trace_add('write',lambda *_:self.refresh())
        for var in self.variables.values():var.trace_add('write',lambda *_:self.on_change())
        self.sync_role();self.refresh()

    def sync_role(self):
        role=self.variables['role'].get();military=role in ('将軍','元帥','提督')
        for key,widget in self.field_widgets.items():
            enabled=True
            if key in ('ideology','expire'):enabled=role=='国家指導者'
            elif key in ('slot','cost'):enabled=role=='顧問'
            elif key in ('skill','attack_skill','defense_skill'):enabled=military
            elif key in ('planning_skill','logistics_skill'):enabled=role in ('将軍','元帥')
            elif key in ('maneuvering_skill','coordination_skill'):enabled=role=='提督'
            widget.configure(state=('readonly' if key in ('role','gender','slot') else 'normal') if enabled else 'disabled')
        self.trait_choice.configure(values=self.trait_candidates())

    def trait_candidates(self,query=''):
        role=self.variables['role'].get();query=query.strip().casefold()
        values=sorted(k for k,roles in self.catalog['traits'].items() if role in roles) if self.catalog['traits'] else CHARACTER_FALLBACK_TRAITS.get(role,[])
        return [key for key in values if query in (key+' '+self.catalog['names'].get(key,'')).casefold()]

    def append_traits(self,values):
        current=re.split(r'[\s,]+',self.variables['traits'].get().strip())
        self.variables['traits'].set(' '.join(dict.fromkeys(t for t in current+values if t)))

    def add_trait(self):
        value=self.trait_choice.get().strip()
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',value):
            messagebox.showerror('特性','特性IDを選択・入力してください。',parent=self);return
        self.append_traits([value])

    def on_change(self):
        if self._loading:return
        self.sync_role()
        self.edit_status.set(('編集中：'+self.editing_id if self.editing_id else '新規キャラクター')+('（未登録の変更あり）' if self.is_dirty() else ''))
        if self._preview_job:self.after_cancel(self._preview_job)
        self._preview_job=self.after(250,self.validate_draft)

    def validate_draft(self):
        self._preview_job=None
        if self.draft()==CHARACTER_DEFAULTS:self.validation_status.set('');return
        try:
            build_character_files(self.preview_rows())
            self.validation_status.set('入力形式は正常です。特性・画像・IDのゲーム内での有効性は使用するModでも確認してください。')
        except ValueError as exc:self.validation_status.set('入力を確認：'+str(exc))

    def load_catalog(self):
        if getattr(self, '_catalog_loading', False):return
        directory=filedialog.askdirectory(title='HOI4本体フォルダー',initialdir=find_hoi4_install() or None,parent=self)
        if not directory:return
        self._catalog_loading=True
        self.catalog_button.configure(state='disabled')
        self.catalog_status.set('本体の特性と日本語名を読み込んでいます…（他の入力は続けられます）')
        result=queue.Queue()
        def load():
            try:result.put((character_catalog_details(directory),None))
            except Exception as exc:result.put((None,str(exc)))
        threading.Thread(target=load,daemon=True).start()
        def poll():
            try:catalog,error=result.get_nowait()
            except queue.Empty:
                self.after(70,poll);return
            self._catalog_loading=False
            self.catalog_button.configure(state='normal')
            if error:
                self.catalog_status.set('候補を読み込めませんでした。フォルダーを確認してください。')
                messagebox.showerror('候補読込',error,parent=self);return
            self.catalog=catalog
            self.field_widgets['ideology'].configure(values=catalog['ideologies'])
            self.sync_role()
            self.catalog_status.set(f'本体から読込：イデオロギー{len(catalog["ideologies"])}件・特性{len(catalog["traits"])}件。役職に対応する候補を表示します。'+(f' 読込できないファイル：{len(catalog["skipped"])}件。' if catalog['skipped'] else ''))
        self.after(70,poll)

    def draft(self):return {key:var.get() for key,var in self.variables.items()}

    def load_draft(self,row):
        self._loading=True
        try:
            for key,var in self.variables.items():var.set(row.get(key,CHARACTER_DEFAULTS[key]))
        finally:self._loading=False
        self.on_change()

    def snapshot(self):return dict(items=copy.deepcopy(self.items),draft=self.draft(),editing_id=self.editing_id)

    def restore(self,data):
        validate_character_state(data)
        self.items=copy.deepcopy(data.get('items',[]));self.editing_id=data.get('editing_id')
        self.load_draft(data.get('draft',{}));self.refresh()

    def is_dirty(self):
        saved=next((r for r in self.items if r['id']==self.editing_id),CHARACTER_DEFAULTS)
        return self.draft()!=saved

    def confirm_draft(self):
        if not self.is_dirty():return True
        choice=messagebox.askyesnocancel('未登録の入力','入力中の内容を一覧へ登録してから移動しますか？\n「はい」＝登録、「いいえ」＝破棄、「キャンセル」＝編集を続ける',parent=self)
        if choice is None:return False
        return self.add() if choice else True

    def reset_draft(self):
        self.editing_id=None;self.load_draft(CHARACTER_DEFAULTS)
        self.listing.selection_clear(0,tk.END)

    def new(self):
        if self.confirm_draft():self.reset_draft()

    def unique_id(self,base,extra=()):
        used={r['id'].strip() for r in self.items}|set(extra)
        candidate=base;index=2
        while candidate in used:candidate=f'{base}_{index}';index+=1
        return candidate

    def generate_id(self):
        tag=self.variables['tag'].get().strip().upper()
        if not re.fullmatch(r'[A-Z][A-Z0-9]{2}',tag):
            messagebox.showerror('ID作成','先に所属国タグを3文字で入力してください。',parent=self);return
        slug=re.sub('[^a-z0-9]+','_',self.variables['name'].get().lower()).strip('_') or 'character'
        if slug[0].isdigit():slug='character_'+slug
        self.variables['id'].set(self.unique_id(tag+'_'+slug))

    def duplicate(self):
        # Copy the draft without changing the saved source. If invalid, keep the editor unchanged.
        try:
            source=normalise_character(self.draft());build_character_files([source])
        except ValueError as exc:messagebox.showerror('複製',str(exc),parent=self);return
        if not self.confirm_draft():return
        source['id']=self.unique_id(source['id']+'_copy');source['name']+='（コピー）'
        self.editing_id=None;self.load_draft(source);self.listing.selection_clear(0,tk.END)

    def refresh(self):
        if self._refreshing:return
        self._refreshing=True
        try:
            query=self.search.get().casefold().strip()
            self.visible_indices=[i for i,row in enumerate(self.items) if query in ' '.join((row['name'],row['id'],row['role'])).casefold()]
            self.listing.delete(0,tk.END)
            for position,index in enumerate(self.visible_indices):
                row=self.items[index];self.listing.insert(tk.END,f'{row["name"]}｜{row["role"]}｜{row["id"]}')
                if row['id']==self.editing_id:self.listing.selection_set(position);self.listing.see(position)
            self.list_count.set(f'表示 {len(self.visible_indices)}人 ／ 全{len(self.items)}人')
        finally:self._refreshing=False

    def select(self,_event=None):
        if self._refreshing:return
        selected=self.listing.curselection()
        if not selected or selected[0]>=len(self.visible_indices):return
        row=copy.deepcopy(self.items[self.visible_indices[selected[0]]])
        if row['id']==self.editing_id:return
        if not self.confirm_draft():self.refresh();return
        # Saving pending changes can rename the target row; resolve by stable copied ID.
        target=next((r for r in self.items if r['id']==row['id']),None)
        if target is None:self.refresh();return
        self.editing_id=target['id'];self.load_draft(target);self.refresh()

    def add(self):
        row=normalise_character(self.draft())
        editing=self.editing_id
        self.replaced_id=None
        # A different ID while another character is selected usually means "the next character":
        # ask instead of silently overwriting the selected one.
        if editing and row['id']!=editing and any(r['id']==editing for r in self.items):
            choice=messagebox.askyesnocancel('キャラクターの登録',f'編集中の「{editing}」とIDが違います（{row["id"]}）。\n\n'
                f'「はい」：新しいキャラクターとして追加します（{editing} は残します）。\n「いいえ」：{editing} のIDを変更して更新します。',parent=self)
            if choice is None:return False
            if choice:editing=None
        trial=[r for r in self.items if r['id']!=editing]+[row]
        try:build_character_files(trial)
        except ValueError as exc:messagebox.showerror('キャラクター',str(exc),parent=self);return False
        index=next((i for i,r in enumerate(self.items) if r['id']==editing),len(self.items))
        if index==len(self.items):self.items.append(row)
        else:self.items[index]=row;self.replaced_id=editing
        self.editing_id=row['id'];self.load_draft(row);self.refresh()
        self.studio.set_status(f'キャラクター {row["id"]} を登録しました')
        return True

    def remove(self):
        selected=self.listing.curselection()
        if not selected or selected[0]>=len(self.visible_indices):return
        index=self.visible_indices[selected[0]];row=self.items[index]
        if not self.confirm_draft():self.refresh();return
        # resolve again because registration may have changed the selected row's ID
        if index>=len(self.items):return
        row=self.items[index]
        if messagebox.askyesno('削除',f'{row["name"]}（{row["id"]}）を一覧から削除しますか？',parent=self):
            self.items.pop(index)
            if self.editing_id==row['id']:self.reset_draft()
            self.refresh();self.on_change()

    def preview_rows(self):
        rows=[copy.deepcopy(r) for r in self.items if r['id']!=self.editing_id]
        if self.editing_id is not None or self.draft()!=CHARACTER_DEFAULTS:rows.append(normalise_character(self.draft()))
        if not rows:raise ValueError('キャラクターを入力してください。')
        return rows

    def output(self):
        if not self.items:raise ValueError('先に一覧へ追加してください。')
        if self.is_dirty():raise ValueError('入力中の変更を一覧へ追加／更新してから出力してください。')
        return build_character_files(self.items)

    def preview(self):
        try:files=build_character_files(self.preview_rows())
        except ValueError as exc:messagebox.showerror('キャラクター',str(exc),parent=self);return
        window=tk.Toplevel(self);window.title('キャラクターの出力プレビュー（現在の入力を含む）');window.geometry('880x620')
        ttk.Label(window,text='プレビューには入力中の内容を含みます。出力前に「一覧へ追加／更新」で登録してください。',padding=8).pack(fill=tk.X)
        tabs=ttk.Notebook(window);tabs.pack(fill=tk.BOTH,expand=True)
        for path,source in files.items():
            page=ttk.Frame(tabs);tabs.add(page,text=Path(path).name)
            ttk.Label(page,text=path,padding=6).pack(anchor='w')
            text=tk.Text(page,wrap=tk.NONE,font=('Consolas',10))
            tools=ttk.Frame(page);tools.pack(fill=tk.X)
            def copy_source(value=source):
                self.clipboard_clear();self.clipboard_append(value);self.studio.set_status('コードをコピーしました')
            ttk.Button(tools,text='このコードをコピー',command=copy_source).pack(side=tk.LEFT,padx=6,pady=4)
            bar=ttk.Scrollbar(page,command=text.yview);text.configure(yscrollcommand=bar.set)
            bar.pack(side=tk.RIGHT,fill=tk.Y);text.pack(fill=tk.BOTH,expand=True)
            text.insert('1.0',source);text.configure(state=tk.DISABLED)

    def import_template(self):
        path=filedialog.askopenfilename(title='元にするcommon/charactersのTXTを選択',filetypes=[('HOI4キャラクター','*.txt'),('すべて','*.*')],parent=self)
        if not path:return
        try:
            source=Path(path).read_text(encoding='utf-8-sig')
            rows=character_template_rows(source,default_tag=self.variables['tag'].get())
            # Locate a real game/Mod root, not an arbitrary parent directory.
            root=next((p for p in Path(path).resolve().parents if (p/'common/characters').is_dir()),None)
            if root:
                names=read_character_localisation(root,{r['name'] for r in rows})
                for row in rows:row['name']=names.get(row['name'],row['name'])
            dialog=CharacterTemplateDialog(self,rows);self.wait_window(dialog)
            row=dialog.result
            if row is None or not self.confirm_draft():return
            original=row['id'];row['id']=self.unique_id(original+'_copy',extra=(r['id'] for r in rows))
            self.editing_id=None;self.load_draft(row);self.listing.selection_clear(0,tk.END)
            self.studio.set_status('テンプレートを読み込みました。新しいIDと内容を確認して一覧へ追加してください。')
        except (OSError,UnicodeError,ValueError) as exc:messagebox.showerror('テンプレート読込',str(exc),parent=self)

    def add_to_country_history(self):
        try:
            if self.is_dirty():
                if not messagebox.askyesno('入力中の変更','入力内容を一覧へ登録してから続けますか？',parent=self):return
                if not self.add():return
            if not self.items:raise ValueError('先にキャラクターを一覧へ追加してください。')
            path=filedialog.askopenfilename(title='Modのhistory/countriesにある国家TXTを選択',filetypes=[('国家履歴','*.txt')],parent=self)
            if not path:return
            target=Path(path).resolve()
            if target.parent.name.lower()!='countries' or target.parent.parent.name.lower()!='history':
                raise ValueError('history/countries フォルダー内の国家ファイルを選択してください。')
            root=target.parent.parent.parent
            if (root/'hoi4.exe').exists():raise ValueError('本体ではなくModの国家ファイルを選択してください。')
            match=re.match(r'^([A-Za-z0-9]{3})(?:\s|\.|-)',target.name)
            if not match:raise ValueError('国家ファイル名は「JAP - Japan.txt」のように国タグから始めてください。')
            tag=match.group(1).upper()
            rows=[row for row in self.items if row.get('tag','').upper()==tag]
            if not rows:raise ValueError(f'所属国が {tag} のキャラクターが一覧にありません。')
            raw=target.read_bytes();source=raw.decode('utf-8-sig')
            opened=next((doc for doc in self.studio.code_documents.values() if doc.get('path') and Path(doc['path']).resolve()==target),None)
            if opened and opened.get('dirty'):
                raise ValueError('この国家ファイルはModファイル画面で編集中です。先に保存してから追加してください。')
            updated,added=append_character_recruits(source,[row['id'] for row in rows])
            files=build_character_files(rows)
            conflicts=character_export_conflicts(root,files)
            if conflicts:raise ValueError('別ファイルに同じキャラクターIDがあります。\n'+'\n'.join(conflicts[:20]))
            summary=f'国家: {tag}\n{target}\n\n登場設定を追加: {len(added)}人\n定義・翻訳を出力: {len(rows)}人\n\n既存の出力ファイルはバックアップして更新します。\n'+'\n'.join(files)
            if not messagebox.askyesno('国家への追加を確認',summary,parent=self):return
            for relative,text in files.items():
                destination=root/relative;destination.parent.mkdir(parents=True,exist_ok=True)
                atomic_write_text(destination,text,encoding='utf-8-sig' if destination.suffix=='.yml' else 'utf-8',backup=True)
            if added:atomic_write_text(target,updated,encoding='utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8',backup=True)
            saved=target.read_text(encoding='utf-8-sig')
            recruited={node_value(n) for n in parse_script(saved) if n.key=='recruit_character' and n.value is not None}
            if not all(row['id'] in recruited for row in rows):raise ValueError('保存後の国家ファイルにキャラクター登録を確認できませんでした。')
            if opened:
                opened['text'].delete('1.0',tk.END);opened['text'].insert('1.0',saved)
                opened.update(disk_bytes=target.read_bytes(),saved_text=saved,dirty=False,encoding='utf-8')
                opened['text'].edit_modified(False)
            self.studio.generate_country_code(show_errors=False)
            window=tk.Toplevel(self);window.title('国家ファイルへの追加結果');window.geometry('850x560')
            ttk.Label(window,text=f'保存先: {target}\n追加: {len(added)}人 ／ 登録確認: {len(rows)}人',padding=10,wraplength=810).pack(fill=tk.X)
            listing=tk.Text(window,wrap=tk.NONE,font=('Consolas',10));listing.pack(fill=tk.BOTH,expand=True,padx=10,pady=8)
            listing.insert('1.0',saved);listing.configure(state=tk.DISABLED)
            index=saved.find('recruit_character')
            if index>=0:listing.see('1.0+'+str(index)+'c')
            ttk.Button(window,text='閉じる',command=window.destroy).pack(pady=8)
            self.studio.set_status(f'{tag} の国家ファイルへ{len(added)}人を追加しました（登録済みは重複追加しません）')
        except (ValueError,OSError,UnicodeError) as exc:messagebox.showerror('国家ファイルへの追加',str(exc),parent=self)

    def export(self):
        try:
            if self.is_dirty():
                if not messagebox.askyesno('入力中の変更','入力中の内容を一覧へ登録して出力しますか？',parent=self):return
                if not self.add():return
            files=self.output()
            directory=filedialog.askdirectory(title='キャラクターを書き出すModルートフォルダー',parent=self)
            if not directory:return
            root=Path(directory)
            # Never export directly into the game installation.
            if (root/'hoi4.exe').is_file() or ((root/'map/default.map').is_file() and (root/'dlc').is_dir()):
                raise ValueError('HOI4本体ではなく、作成するModのルートフォルダーを選択してください。')
            conflicts=character_export_conflicts(root,files)
            if conflicts:raise ValueError('出力先の別ファイルに同じキャラクターIDがあります。IDを変更してから出力してください。\n'+'\n'.join(conflicts[:20]))
            existing=[path for path in files if (root/path).exists()]
            if existing and not messagebox.askyesno('上書き確認','次のファイルを上書きします。変更前をバックアップします。\n'+'\n'.join(existing),parent=self):return
            for path,source in files.items():
                target=root/path;target.parent.mkdir(parents=True,exist_ok=True)
                atomic_write_text(target,source,encoding='utf-8-sig' if target.suffix=='.yml' else 'utf-8',backup=True)
            self.studio.set_status(f'{len(self.items)}人のキャラクターを{len(files)}ファイルに出力しました: {root}')
        except (ValueError,OSError,UnicodeError) as exc:messagebox.showerror('出力エラー',str(exc),parent=self)



def registered_country_mod_roots(tag, home=None):
    """Locate launcher-registered destinations containing this country's history."""
    home=Path(home) if home is not None else Path.home()
    folders=set()
    for base in (home,home/'OneDrive'):
        folders.update(base.glob('*/Paradox Interactive/Hearts of Iron IV/mod'))
    found=[]
    for folder in sorted(folders):
        for registration in sorted(folder.glob('*.mod')):
            if registration.name.startswith('ugc_'):continue
            try:
                nodes=parse_script(registration.read_text(encoding='utf-8-sig'))
                location=node_value(find_node(nodes,'path'))
                if not location:continue
                root=Path(location)
                if not root.is_absolute():root=folder.parent/root
                root=root.resolve()
                if any(re.match(r'^'+re.escape(tag)+r'(?:\s|\.|-)',p.name,re.I) for p in (root/'history/countries').glob('*.txt')) and root not in found:
                    found.append(root)
            except (ValueError,OSError,UnicodeError):continue
    return found


def append_character_recruits(source, ids):
    nodes=parse_script(source)
    existing={node_value(n) for n in nodes if n.key=='recruit_character' and n.value is not None}
    added=[]
    for cid in ids:
        if not re.fullmatch(r'[A-Za-z0-9_]+',cid):raise ValueError('不正なキャラクターIDです。')
        if cid not in existing:added.append(cid);existing.add(cid)
    if not added:return source,[]
    newline='\r\n' if '\r\n' in source else '\n'
    result=source+('' if source.endswith(('\n','\r')) else newline)+newline
    result+=newline.join('recruit_character = '+cid for cid in added)+newline
    parse_script(result)
    return result,added


PREREQ_MODES = (("any", "どれか1つ（OR）"), ("all", "すべて必要（AND）"), ("", "読み込んだ組み合わせのまま"))


def focus_prerequisite_groups(nf):
    """Keep imported AND groups and the alternatives within each OR group.
    prereqMode "all" makes every selected NF its own requirement (AND), "any" puts them all in one OR group;
    without it (older projects, imported NFs) the imported grouping is kept."""
    selected = list(dict.fromkeys(nf.get("prereqs", [])))
    mode = nf.get("prereqMode", "")
    if mode == "all":
        return [[value] for value in selected]
    if mode == "any":
        return [selected] if selected else []
    original = nf.get("rawBlock")
    if not original:
        return [selected] if selected else []
    root = find_node(parse_script(original), "focus")
    groups, known = [], set()
    for node in root.children:
        if node.key != "prerequisite" or node.value is not None:
            continue
        values = [node_value(child) for child in node.children if child.key == "focus"]
        known.update(values)
        remaining = [value for value in values if value in selected]
        if remaining:
            groups.append(remaining)
    # The checkbox list cannot express new OR groups. Additional selections are
    # independent requirements, retaining every pre-existing group's meaning.
    groups.extend([[value] for value in selected if value not in known])
    return groups


def focus_prerequisite_mode(nf):
    """The mode the NF form shows: the saved one, or what the prerequisites currently mean."""
    if nf.get("prereqMode") in ("any", "all"):
        return nf["prereqMode"]
    groups = focus_prerequisite_groups(nf)
    if len(groups) <= 1:
        return "any"
    return "all" if all(len(group) == 1 for group in groups) else ""


def validate_nf_draft(data, focuses):
    if data is None:
        return
    if not isinstance(data, dict):
        raise ValueError("NFの入力中データが不正です。")
    editing_id = data.get("editing_id")
    if editing_id is not None and (not isinstance(editing_id, str) or not any(nf["id"] == editing_id for nf in focuses)):
        raise ValueError("NFの入力中データの編集対象が不正です。")
    fields = data.get("fields", {})
    if not isinstance(fields, dict) or any(not isinstance(value, str) for value in fields.values()):
        raise ValueError("NFの入力項目は文字列で指定してください。")
    for key in ("prereqs", "mutualExclusives"):
        values = data.get(key, [])
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            raise ValueError("NFの入力中の前提・排他条件が不正です。")
    for key in ("available", "reward_type", "custom_reward", "prereqMode"):
        if not isinstance(data.get(key, ""), str):
            raise ValueError("NFの入力中の効果・条件が不正です。")
    if not isinstance(data.get("independent_only", False), bool):
        raise ValueError("NFの入力中の独立国条件が不正です。")
    if not isinstance(data.get("ai_never", False), bool):
        raise ValueError("NFの入力中のAI設定が不正です。")
    rewards = data.get("rewards", [])
    if not isinstance(rewards, list) or any(not isinstance(row, dict) or not isinstance(row.get("type"), str) or not isinstance(row.get("params", {}), dict) or not isinstance(row.get("custom", ""), str) for row in rewards):
        raise ValueError("NFの入力中の報酬が不正です。")
    reward_fields = data.get("reward_fields", {})
    if not isinstance(reward_fields, dict) or any(not isinstance(group, dict) or any(not isinstance(value, str) for value in group.values()) for group in reward_fields.values()):
        raise ValueError("NFの報酬入力欄が不正です。")


class HOI4NFGeneratorAdvanced(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("Mod Maker Studio")
        self.geometry("1360x900")
        self.minsize(980, 640)
        self.focuses = []
        self.current_theme = "dark"
        self.unlocked_slots = 5
        self.is_code_edited = False
        self.editing_nf_id = None
        self.project_path = None
        self._saved_project_snapshot = None
        self.imported_tree_prefix = None
        self.imported_tree_suffix = None
        self.current_nf_rewards = []
        self.country_data = copy.deepcopy(COUNTRY_DEFAULTS)
        self.country_entries = {}
        self.country_outputs = {}
        self.tab_country = None
        self.tab_states = None
        self.tab_workspace = None
        self.embedded_state_editor = None
        self.workspace_root: Path | None = None
        self.workspace_paths: dict[str, Path] = {}
        self.workspace_populated: set[str] = set()
        self.code_documents: dict[str, dict] = {}
        self.code_open_paths: dict[str, str] = {}
        self._highlight_jobs: dict[str, str] = {}
        self._analysis_jobs = {}
        self._untitled_number = 0
        self._workspace_index = []
        self._workspace_index_root = None
        self._workspace_generation = 0
        self._workspace_results = queue.Queue()
        self._workspace_filter_job = None
        self._completion_window = None

        self.current_event_slot = 0
        self.event_slots_data = [
            {
                "ev_ent_ns": "my_namespace",
                "ev_id_suffix": "",
                "ev_raw_extra": "",
                "ev_ent_title": "",
                "ev_ent_desc": "",
                "ev_ent_pic": "GFX_report_event_generic_handshake",
                "ev_var_triggered": True,
                # Option A
                "ev_ent_opt_a_name": "",
                "ev_ent_opt_a_ai_factor": "100",
                "ev_ent_opt_a_send_event_tag": "",
                "ev_ent_opt_a_send_event_id": "",
                "ev_ent_opt_a_target_tag": "",
                "ev_ent_opt_a_core_state": "",
                "ev_ent_opt_a_transfer_state": "",
                "ev_ent_opt_a_puppet_tag": "",
                "ev_ent_opt_a_pp": "",
                "ev_ent_opt_a_idea": "",
                "ev_ent_opt_a_stability": "",
                "ev_ent_opt_a_war_support": "",
                "ev_txt_opt_a_custom": "",
                # Option B
                "ev_var_enable_opt_b": False,
                "ev_ent_opt_b_name": "",
                "ev_ent_opt_b_ai_factor": "0",
                "ev_ent_opt_b_send_event_tag": "",
                "ev_ent_opt_b_send_event_id": "",
                "ev_ent_opt_b_target_tag": "",
                "ev_ent_opt_b_core_state": "",
                "ev_ent_opt_b_transfer_state": "",
                "ev_ent_opt_b_puppet_tag": "",
                "ev_ent_opt_b_pp": "",
                "ev_ent_opt_b_idea": "",
                "ev_ent_opt_b_stability": "",
                "ev_ent_opt_b_war_support": "",
                "ev_txt_opt_b_custom": "",
            }
            for _ in range(5)
        ]

        self.current_idea_slot = 0
        self.idea_slots_data = [
            {
                "id": f"my_idea_{i+1}" if i == 0 else "",
                "name": "サンプル国民精神" if i == 0 else "",
                "desc": "国民精神の解説文です。" if i == 0 else "",
                "picture": "GFX_idea_generic",
                "unavailable_if_puppet": False,
                "modifiers": {},
                "equipment": {},
            }
            for i in range(100)
        ]

        self.status_var = tk.StringVar(value="準備完了")
        self._default_event_slots = copy.deepcopy(self.event_slots_data)
        self._default_idea_slots = copy.deepcopy(self.idea_slots_data)

        self.drag_data = {
            "nf_id": None,
            "start_x": 0,
            "start_y": 0,
            "orig_x": 0,
            "orig_y": 0,
            "is_dragging": False,
        }
        self.map_offset_x = 150
        self.map_offset_y = 100
        self.map_zoom = 1.0
        self.pan_data = {"x": 0, "y": 0}

        self.setup_ui()
        self._setup_global_scroll()

        self.bind_all("<slash>", self.open_command_dialog)

        self.load_event_slot(0)
        self.load_idea_slot(0)

        self.apply_theme()
        self.generate_event_code()
        self.generate_idea_code()
        self.update_ui_state()
        self.open_country_tab(select=False)
        self.open_state_editor_tab(select=False)
        self.notebook.insert(0, self.tab_country)
        self.notebook.insert(1, self.tab_states)
        self.notebook.insert(2, self.tab_workspace)
        self.notebook.select(self.tab_country)
        self._update_workspace_layout()
        self.set_status("国家作成を開きました。ステート編集は隣のタブから使えます。")
        self._nf_form_baseline = self.nf_form_snapshot()
        self._saved_project_snapshot = self._project_snapshot()
        self.after(500, self._refresh_project_dirty_indicator)

    def open_command_dialog(self, event=None):
        focused_widget = self.focus_get()
        if event is not None and isinstance(focused_widget, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox, ttk.Spinbox)):
            return

        cmd = simpledialog.askstring("コマンド入力", "")
        if cmd:
            cmd_lower = cmd.strip().lower()
            if cmd_lower == "icon" and hasattr(self, "unlock_nf_icons"):
                self.unlock_nf_icons()
            elif cmd_lower == "id" and hasattr(self, "nf_id_feature"):
                self.nf_id_feature.unlock()
            elif cmd_lower == "fixs":
                self.current_theme = "cyber"
                self.apply_theme()
                self.set_status("OK")
            elif cmd_lower == "fixh":
                self.current_theme = "hacker"
                self.apply_theme()
                self.set_status("OK")
            elif cmd_lower == "debug":
                self.open_country_tab()
            elif cmd_lower == "st":
                self.open_state_editor_tab()
            elif cmd_lower == "uit":
                if self.current_theme == "uit":
                    self.current_theme = getattr(self, "_theme_before_uit", "dark")
                else:
                    self._theme_before_uit = self.current_theme
                    self.current_theme = "uit"
                self.apply_theme()
                self.set_status("OK")
            else:
                self.set_status("")

    def _setup_global_scroll(self):
        def _on_mousewheel(event):
            try:
                widget = self.winfo_containing(event.x_root, event.y_root)
                if not widget:
                    return
                while widget and str(widget) != ".":
                    if isinstance(widget, tk.Canvas) and widget.cget("yscrollcommand"):
                        if widget == getattr(self, "canvas", None):
                            break 
                        # A list whose content already fits, or that is at its end in the wheel's direction,
                        # passes the wheel on to the scrolling page around it.
                        first, last = widget.yview()
                        upward = event.num == 4 or (event.delta or 0) > 0
                        if (first <= 0.0 and last >= 1.0) or (upward and first <= 0.0) or (not upward and last >= 1.0):
                            widget = widget.master
                            continue
                        if event.num == 4:
                            widget.yview_scroll(-1, "units")
                        elif event.num == 5:
                            widget.yview_scroll(1, "units")
                        elif event.delta:
                            widget.yview_scroll(int(-1 * (event.delta / 120)), "units")
                        return
                    if isinstance(widget, (tk.Text, tk.Listbox, ttk.Treeview)):
                        return
                    widget = widget.master
            except Exception:
                pass

        self.bind_all("<MouseWheel>", _on_mousewheel)
        self.bind_all("<Button-4>", _on_mousewheel)
        self.bind_all("<Button-5>", _on_mousewheel)

    def open_country_tab(self, select=True):
        if self.tab_country is None:
            self.tab_country = ttk.Frame(self.notebook)
            self.notebook.add(self.tab_country, text=" 国家作成 ")
            self.setup_country_tab(self.tab_country)
            self.load_country_form()
            self.apply_theme()
        if select:
            self.notebook.select(self.tab_country)
            self.set_status("国家作成を開きました。設定を編集して「コード生成」を押してください。")

    def open_state_editor_tab(self, select=True):
        if self.tab_states is None:
            self.tab_states = ttk.Frame(self.notebook)
            self.notebook.add(self.tab_states, text=" ステート編集 ")
            heading = ttk.Frame(self.tab_states, padding=(10, 8))
            heading.pack(fill=tk.X)
            ttk.Label(heading, text="既存のステートを編集", font=("Segoe UI", 11, "bold")).pack(side=tk.LEFT)
            self.embedded_state_editor = StateEditor(self.tab_states)
            self.embedded_state_editor.pack(fill=tk.BOTH, expand=True)
            self.embedded_state_editor.on_states_changed = lambda: getattr(self, "map_viewer", None) and self.map_viewer.sync_builtin_owners()
            self.apply_theme()
        if select:
            self.notebook.select(self.tab_states)
            self.set_status("ステート編集を開きました")

    def _update_workspace_layout(self, _event=None):
        if not hasattr(self, "main_pane") or not self.notebook.tabs():
            return
        current = self.notebook.select()
        focus_tabs = {str(self.tab_canvas), str(self.tab_list), str(self.tab_code)}
        panes = self.main_pane.panes()
        if current in focus_tabs and str(self.focus_panel) not in panes:
            self.main_pane.insert(0, self.focus_panel, weight=1)
        elif current not in focus_tabs and str(self.focus_panel) in panes:
            self.main_pane.forget(self.focus_panel)
        labels = {
            str(self.tab_country): "国家作成",
            str(self.tab_states): "ステート編集",
            str(self.tab_workspace): "Modワークスペース",
            str(self.tab_canvas): "NFツリーマップ",
            str(self.tab_list): "NF一覧",
            str(self.tab_code): "NFコード",
            str(self.tab_event): "イベント作成",
            str(self.tab_idea): "国民精神作成",
            str(self.tab_loc): "多言語化",
        }
        if hasattr(self, "tab_characters"):
            labels[str(self.tab_characters)] = "キャラクター作成"
        if hasattr(self, "tab_decisions"):
            labels[str(self.tab_decisions)] = "国家形成・ディシジョン"
        if hasattr(self, "tab_map_view"):
            labels[str(self.tab_map_view)] = "地図・ステートID"
        self.section_var.set(labels.get(current, ""))

    def setup_country_tab(self, parent):
        self.country_variables = {}
        self._loading_country_form = False
        self._country_last_valid_files = None
        self.country_sections = {}
        style = ttk.Style(self)
        style.configure("CountryInvalid.TEntry", foreground="#cc5555")
        style.configure("CountryInvalid.TCombobox", foreground="#cc5555")
        tools = ttk.Frame(parent, padding=6)
        tools.pack(fill=tk.X)
        for index, (label, command) in enumerate((("国家設定を保存", self.save_country_preset), ("国家設定を開く", self.load_country_preset), ("州一覧から首都を選択", self.choose_country_capital), ("国家色を選択", self.choose_country_color), ("支持率を100に調整", self.normalize_country_popularity))):
            row, column = divmod(index, 3)
            ttk.Button(tools, text=label, command=command).grid(row=row, column=column, sticky="ew", padx=3, pady=3)
            tools.columnconfigure(column, weight=1)
        if hasattr(self,'division_builder'):
            ttk.Button(tools,text='初期師団・生産ラインを設定…',command=self.division_builder.show).grid(row=2,column=0,sticky='ew',padx=3,pady=3)
            ttk.Button(tools,text='地図から初期師団を配置',command=self.division_builder.pick_deployment_location).grid(row=2,column=1,sticky='ew',padx=3,pady=3)
        self.country_section_picker = ttk.Combobox(tools, state="readonly", width=20)
        self.country_section_picker.grid(row=1, column=2, sticky="ew", padx=3, pady=3)
        self.country_section_picker.set("入力項目へ移動…")
        self.country_section_picker.bind("<<ComboboxSelected>>", self._jump_country_section)
        self.country_validation = ttk.Label(parent, text="", padding=6, wraplength=800)
        self.country_validation.pack(fill=tk.X)
        self.country_summary = ttk.Label(parent, text="", padding=(8, 4), wraplength=850)
        self.country_summary.pack(fill=tk.X)
        self.country_popularity_label = ttk.Label(parent, text="", padding=(8, 2))
        self.country_popularity_label.pack(fill=tk.X)
        self.country_color_preview = tk.Label(parent, text="国家色", height=1)
        self.country_color_preview.pack(fill=tk.X, padx=8)
        pane = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        pane.pack(fill=tk.BOTH, expand=True)
        form = ttk.Frame(pane)
        pane.add(form, weight=3)
        self.country_canvas = tk.Canvas(form, highlightthickness=0, height=350)
        scrollbar = ttk.Scrollbar(form, orient="vertical", command=self.country_canvas.yview)
        self.country_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.country_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        content = self.country_form_content = ttk.Frame(self.country_canvas)
        window_id = self.country_canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind("<Configure>", lambda e: self.country_canvas.configure(scrollregion=self.country_canvas.bbox("all")))
        self.country_canvas.bind("<Configure>", lambda e: self.country_canvas.itemconfigure(window_id, width=e.width))

        groups = [
            ("国家の表示名（日本語・政治体制別の空欄は共通名を使用）", [
                ("country_name", "共通の国家名"), ("country_adjective", "形容詞・国民の呼称"),
                ("name_fascism", "ファシズム時の国家名"), ("name_neutrality", "中道時の国家名"),
                ("name_democratic", "民主主義時の国家名"), ("name_communism", "共産主義時の国家名"),
            ]),
            ("国家・初期状態", [
                ("tag", "国家タグ（例: MYC）"), ("filename", "国家ファイル名（拡張子不要）"),
                ("capital", "首都の州ID"), ("research_slots", "初期研究スロット"),
                ("stability", "安定度（0.60 / 60%）"), ("war_support", "戦争協力度（0.60 / 60%）"),
            ]),
            ("政治体制・支持率（合計100）", [
                ("ruling_party", "与党"), ("elections_allowed", "選挙を許可"),
                ("last_election", "前回選挙日"), ("election_frequency", "選挙間隔（月）"),
                ("fascism", "ファシズム支持率"), ("neutrality", "中道支持率"),
                ("democratic", "民主主義支持率"), ("communism", "共産主義支持率"),
            ]),
            ("初期法律・国民精神", [
                ("economic_law", "経済法"), ("conscription_law", "徴兵法"),
                ("initial_ideas", "初期国民精神ID（空白・カンマ区切り）"),
            ]),
            ("傀儡国・自治段階", [
                ("subject_mode", "傀儡国の設定"), ("overlord_tag", "宗主国タグ（例: ENG）"),
                ("subject_tags", "自国の傀儡国タグ（空白・カンマ区切り）"),
                ("autonomy_state", "自治段階"), ("freedom_level", "自治度（0～1・空欄は既定値）"),
            ]),
            ("陣営", [
                ("faction_mode", "陣営の設定"), ("faction_leader_tag", "参加先の盟主タグ（例: GER）"),
                ("faction_name", "新しい陣営の表示名"), ("faction_id", "陣営ID（空欄は自動生成）"),
                ("faction_members", "新陣営の加盟国タグ（空白・カンマ区切り）"), ("faction_format", "新陣営の出力形式"),
            ]),
            ("国家指導者", [
                ("leader_name", "名前"), ("leader_desc", "説明のローカライズキー"),
                ("leader_picture", "ポートレートID / パス"), ("leader_expire", "任期の期限"),
                ("leader_ideology", "イデオロギーID（例: nazism）"), ("leader_traits", "特性ID（空白区切り）"),
            ]),
            ("国家定義・外観", [
                ("graphical_culture", "3Dグラフィック文化"), ("graphical_culture_2d", "2Dグラフィック文化"),
                ("color", "国家色 RGB（0～255）"), ("flag_source", "国旗に使う既存国家のタグ（空欄＝自分で用意）"),
            ]),
        ]
        choices = {key: tuple(labels.values()) for key, labels in COUNTRY_CHOICE_LABELS.items()}
        for title, fields in groups:
            group = ttk.LabelFrame(content, text=title, padding=8)
            group.pack(fill=tk.X, padx=8, pady=4)
            self.country_sections[title] = group
            for i, (key, label) in enumerate(fields):
                row, col = divmod(i, 2)
                ttk.Label(group, text=label).grid(row=row * 2, column=col, sticky="w", padx=4)
                variable = tk.StringVar(self)
                self.country_variables[key] = variable
                if key in choices:
                    widget = ttk.Combobox(group, values=choices[key], state="readonly", textvariable=variable)
                else:
                    widget = ttk.Entry(group, textvariable=variable)
                widget.grid(row=row * 2 + 1, column=col, sticky="ew", padx=4, pady=(2, 6))
                group.columnconfigure(col, weight=1)
                self.country_entries[key] = widget
                variable.trace_add("write", lambda *_: self.schedule_country_preview())
            if title == '国家定義・外観' and hasattr(self, 'choose_country_flag'):
                ttk.Button(group, text='既存国家の国旗を選ぶ…', command=self.choose_country_flag).grid(row=4, column=1, sticky='ew', padx=4, pady=5)
            if title == '初期法律・国民精神':
                ttk.Button(group,text='作成済みの国民精神を選択…',command=self.choose_initial_ideas).grid(row=4,column=1,sticky='ew',padx=4,pady=5)
                ttk.Label(group,text='作成した国民精神は、国民精神画面から定義・日本語翻訳もModへ保存してください。',wraplength=500).grid(row=6,column=0,columnspan=2,sticky='w',padx=4,pady=5)
        tech_group = ttk.LabelFrame(content, text="初期研究技術（技術ID = 1 を1行ずつ記入）", padding=8)
        tech_group.pack(fill=tk.BOTH, padx=8, pady=4)
        self.country_sections["初期研究技術"] = tech_group
        self.country_section_picker.configure(values=list(self.country_sections))
        if hasattr(self, 'choose_country_technologies'):
            ttk.Button(tech_group, text='技術を一覧から選ぶ…（年代でまとめて選択・既存国家からコピー）', command=self.choose_country_technologies).pack(anchor='w', pady=(0, 6))
        self.country_technologies = tk.Text(tech_group, height=12, wrap=tk.NONE, font=("Consolas", 10))
        tech_scroll = ttk.Scrollbar(tech_group, orient=tk.VERTICAL, command=self.country_technologies.yview)
        tech_horizontal = ttk.Scrollbar(tech_group, orient=tk.HORIZONTAL, command=self.country_technologies.xview)
        self.country_technologies.configure(yscrollcommand=tech_scroll.set, xscrollcommand=tech_horizontal.set)
        tech_horizontal.pack(side=tk.BOTTOM, fill=tk.X)
        tech_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.country_technologies.pack(fill=tk.BOTH, expand=True)
        self.country_technologies.bind("<<Modified>>", self._country_technologies_modified)
        self.country_start_dates = ""
        if hasattr(self, 'edit_start_dates'):
            date_group = ttk.LabelFrame(content, text="追加の開始日（1939年開始など）", padding=8)
            date_group.pack(fill=tk.X, padx=8, pady=4)
            self.country_sections["追加の開始日"] = date_group
            self.country_section_picker.configure(values=list(self.country_sections))
            ttk.Button(date_group, text='開始日を追加・編集…', command=self.edit_start_dates).pack(side=tk.LEFT)
            self.country_start_dates_label = ttk.Label(date_group, text='設定なし', wraplength=420)
            self.country_start_dates_label.pack(side=tk.LEFT, padx=10)
        ttk.Label(content, text="技術・画像・特性IDは使用するゲーム版やDLCに合わせて編集してください。\n首都の選択だけでは州の所有国は変わりません。州の所有国・中核州はステートエディタで設定し。国旗は「既存国家の国旗を選ぶ…」で流用するか、gfx/flags に用意してください。\n自治段階はゲーム版・DLCによって利用できる種類が異なります。既存陣営への参加は、盟主が先に陣営を作成している必要があります。", wraplength=620).pack(anchor="w", padx=12, pady=8)

        result = ttk.Frame(pane)
        pane.add(result, weight=2)
        buttons = ttk.Frame(result)
        buttons.pack(fill=tk.X, padx=8, pady=6)
        ttk.Button(buttons, text="コード生成", command=self.generate_country_code).pack(side=tk.LEFT, padx=3)
        self.country_copy_button = ttk.Button(buttons, text="選択中のコードをコピー", command=self.copy_country_code)
        self.country_copy_button.pack(side=tk.LEFT, padx=3)
        self.country_save_button = ttk.Button(buttons, text="この国のファイルを保存", command=self.save_country_files)
        self.country_save_button.pack(side=tk.RIGHT, padx=3)
        self.country_result_notebook = ttk.Notebook(result)
        self.country_result_notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        for key, label in (("history", "国家履歴"), ("tags", "タグ登録"), ("definition", "国家定義"), ("localisation", "国家名・陣営名（日本語）"), ("faction", "陣営定義（現行方式）"), ("units", "初期師団")):
            tab = ttk.Frame(self.country_result_notebook)
            self.country_result_notebook.add(tab, text=label)
            path_label = ttk.Label(tab, text="", padding=4)
            path_label.pack(fill=tk.X)
            output = tk.Text(tab, wrap=tk.NONE, font=("Consolas", 10), height=12, state=tk.DISABLED)
            ybar = ttk.Scrollbar(tab, orient=tk.VERTICAL, command=output.yview)
            xbar = ttk.Scrollbar(tab, orient=tk.HORIZONTAL, command=output.xview)
            output.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
            xbar.pack(side=tk.BOTTOM, fill=tk.X)
            ybar.pack(side=tk.RIGHT, fill=tk.Y)
            output.pack(fill=tk.BOTH, expand=True)
            self.country_outputs[key] = (path_label, output)

    def schedule_country_preview(self, _event=None):
        if self._loading_country_form:
            return
        job = getattr(self, "_country_preview_job", None)
        if job:
            self.after_cancel(job)
        self._country_preview_job = self.after(400, self.refresh_country_preview)

    def _country_technologies_modified(self, _event=None):
        if self.country_technologies.edit_modified():
            self.country_technologies.edit_modified(False)
            self.schedule_country_preview()

    def _jump_country_section(self, _event=None):
        group = self.country_sections.get(self.country_section_picker.get())
        if group is not None:
            self.update_idletasks()
            self.country_canvas.yview_moveto(group.winfo_y() / max(1, self.country_form_content.winfo_height()))
            entries = [widget for widget in group.winfo_children() if isinstance(widget, (ttk.Entry, ttk.Combobox, tk.Text))]
            if entries:
                entries[0].focus_set()

    def _country_form_summary(self, data):
        parties = ("fascism", "neutrality", "democratic", "communism")
        labels = {"fascism": "ファシズム", "neutrality": "中道", "democratic": "民主主義", "communism": "共産主義"}
        ruling = data.get("ruling_party", "")
        name = data.get("name_" + ruling, "").strip() or data.get("country_name", "").strip() or "国家名未設定"
        subject = "傀儡国: " + (data.get("overlord_tag", "").upper() or "宗主国未設定") if data.get("subject_mode") == "puppet" else "宗主国 / 傀儡国: " + (data.get("subject_tags", "").upper() or "未設定") if data.get("subject_mode") == "overlord" else "独立国"
        faction = "陣営: " + (data.get("faction_leader_tag", "").upper() or "盟主未設定") if data.get("faction_mode") == "join" else "新陣営: " + (data.get("faction_name", "") or "名称未設定") if data.get("faction_mode") == "create" else "陣営設定なし"
        self.country_summary.configure(text=f"{name} [{data.get('tag', '').upper()}]  /  与党: {labels.get(ruling, ruling)}  /  首都: 州{data.get('capital', '')}  /  研究枠: {data.get('research_slots', '')}\n{subject}  /  {faction}")
        try:
            values = [int(data[key]) for key in parties]
            if any(value < 0 or value > 100 for value in values):
                raise ValueError()
            total = sum(values)
            remaining = 100 - total
            text = f"支持率合計: {total}%"
            text += "（OK）" if remaining == 0 else f"（あと{remaining}%）" if remaining > 0 else f"（{-remaining}%超過）"
            self.country_popularity_label.configure(text=text, foreground="#388b61" if total == 100 else "#cc5555")
        except (ValueError, KeyError):
            self.country_popularity_label.configure(text="支持率: 各党に0～100の整数を入力してください", foreground="#cc5555")


    def refresh_country_preview(self):
        self._country_preview_job = None
        self.generate_country_code(show_errors=False)

    def choose_initial_ideas(self):
        self.save_current_idea_slot()
        choices=[(row.get('id','').strip(),row.get('name','').strip()) for row in self.idea_slots_data if row.get('id','').strip()]
        if not choices:
            messagebox.showinfo('初期国民精神','先に国民精神画面でIDを設定してください。',parent=self);return
        dialog=tk.Toplevel(self);dialog.title('初期国民精神を選択');dialog.geometry('600x450');dialog.transient(self)
        ttk.Label(dialog,text='追加する国民精神を複数選択できます。',padding=10).pack(anchor='w')
        listing=tk.Listbox(dialog,selectmode=tk.EXTENDED,exportselection=False)
        listing.pack(fill=tk.BOTH,expand=True,padx=10,pady=6)
        for ident,name in choices:listing.insert(tk.END,f'{name or "（名前なし）"}  /  {ident}')
        current=set(re.split(r'[,\s]+',self.country_entries['initial_ideas'].get().strip()))
        for index,(ident,_) in enumerate(choices):
            if ident in current:listing.selection_set(index)
        def accept():
            known={ident for ident,_ in choices}
            existing=[v for v in re.split(r'[,\s]+',self.country_entries['initial_ideas'].get().strip()) if v and v not in known]
            selected=[choices[i][0] for i in listing.curselection()]
            self._set_entry_value(self.country_entries['initial_ideas'],' '.join(dict.fromkeys(existing+selected)))
            self.schedule_country_preview();dialog.destroy()
        ttk.Button(dialog,text='選択を反映',command=accept).pack(pady=10)
        if hasattr(self,'_style_plain_widgets') and hasattr(self,'colors'):self._style_plain_widgets(dialog)

    def choose_country_color(self):
        initial = "#3c6eb4"
        try:
            rgb = [int(v) for v in self.country_entries["color"].get().split()]
            if len(rgb) == 3 and all(0 <= v <= 255 for v in rgb):
                initial = "#%02x%02x%02x" % tuple(rgb)
        except ValueError:
            pass
        rgb, _hex = colorchooser.askcolor(color=initial, title="国家の地図色", parent=self)
        if rgb:
            self._set_entry_value(self.country_entries["color"], " ".join(str(round(v)) for v in rgb))
            self.generate_country_code(show_errors=False)

    def normalize_country_popularity(self):
        parties = ("fascism", "neutrality", "democratic", "communism")
        try:
            raw = [self.country_entries[key].get().strip() for key in parties]
            if any(not re.fullmatch(r"[0-9]+", value) for value in raw):
                raise ValueError("支持率には0以上の整数を入力してください。")
            weights = [int(value) for value in raw]
            total = sum(weights)
            if total == 0:
                raise ValueError("少なくとも1つの支持率を1以上にしてください。")
            result = [value * 100 // total for value in weights]
            remainder_order = sorted(range(4), key=lambda i: weights[i] * 100 % total, reverse=True)
            for i in remainder_order[:100 - sum(result)]:
                result[i] += 1
            for key, value in zip(parties, result):
                self._set_entry_value(self.country_entries[key], str(value))
            self.generate_country_code(show_errors=False)
        except ValueError as exc:
            messagebox.showerror("支持率", str(exc))

    def save_country_preset(self):
        data = self.collect_country_data()
        try:
            build_country_files(data)
            path = filedialog.asksaveasfilename(title="国家設定を保存", defaultextension=".json", filetypes=[("国家設定", "*.json")])
            if path:
                atomic_write_text(path, json.dumps({"format": "hoi4-country-settings-v1", "country": data}, ensure_ascii=False, indent=2), backup=True)
                self.set_status("国家設定を保存しました")
        except (ValueError, OSError) as exc:
            messagebox.showerror("国家設定の保存", str(exc))

    def load_country_preset(self):
        path = filedialog.askopenfilename(title="国家設定を開く", filetypes=[("国家設定", "*.json")])
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if not isinstance(payload, dict) or payload.get("format") != "hoi4-country-settings-v1" or not isinstance(payload.get("country"), dict):
                raise ValueError("国家設定ファイルではありません。")
            data = {key: str(payload["country"].get(key, default)) for key, default in COUNTRY_DEFAULTS.items()}
            build_country_files(data)
            if not messagebox.askyesno("国家設定を開く", "現在の国家設定をファイルの内容で置き換えますか？"):
                return
            self.country_data = data
            self.load_country_form()
        except (ValueError, OSError, UnicodeError) as exc:
            messagebox.showerror("国家設定の読込", str(exc))

    def choose_country_capital(self):
        editor = self.embedded_state_editor
        if editor is None or not editor.states:
            messagebox.showinfo("首都の選択", "先にステートエディタでステートフォルダーを読み込んでください。")
            return
        if not editor.stage_current():
            return
        window = tk.Toplevel(self)
        window.title("首都にする州を選択")
        window.geometry("560x450")
        window.transient(self)
        search = tk.StringVar()
        ttk.Label(window, text="ID・州名・所有国で検索（州の所有国は変更しません）").pack(padx=8, pady=6)
        ttk.Entry(window, textvariable=search).pack(fill=tk.X, padx=8)
        listing = tk.Listbox(window, exportselection=False)
        listing.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        visible = []
        def refresh(*_):
            listing.delete(0, tk.END)
            visible.clear()
            rows = []
            tag = self.country_entries["tag"].get().strip().upper()
            for item in editor.states.values():
                state = item["state"]
                sid = scalar(state, "id")
                owner = scalar(block_nodes(state, "history"), "owner")
                label = f"{sid} | {owner} | {scalar(state, 'name')}"
                if sid.isdigit() and search.get().casefold() in label.casefold():
                    rows.append((owner != tag, int(sid), label))
            for _foreign, sid, label in sorted(rows):
                visible.append(sid)
                listing.insert(tk.END, label)
        def choose(_event=None):
            selection = listing.curselection()
            if selection:
                self._set_entry_value(self.country_entries["capital"], str(visible[selection[0]]))
                self.generate_country_code(show_errors=False)
                window.destroy()
        search.trace_add("write", refresh)
        listing.bind("<Double-1>", choose)
        ttk.Button(window, text="この州を首都に設定", command=choose).pack(pady=6)
        refresh()

    def collect_country_data(self):
        if self.tab_country is not None:
            self.country_data = {key: widget.get() for key, widget in self.country_entries.items()}
            for key, labels in COUNTRY_CHOICE_LABELS.items():
                displayed = self.country_data[key]
                self.country_data[key] = next((value for value, label in labels.items() if label == displayed), displayed)
            self.country_data["technologies"] = self.country_technologies.get("1.0", "end-1c")
            self.country_data["start_dates"] = getattr(self, "country_start_dates", "")
        return copy.deepcopy(self.country_data)

    def load_country_form(self):
        if self.tab_country is None:
            return
        self._loading_country_form = True
        try:
            for key, variable in self.country_variables.items():
                value = self.country_data.get(key, COUNTRY_DEFAULTS[key])
                variable.set(COUNTRY_CHOICE_LABELS.get(key, {}).get(value, value))
            self.country_technologies.delete("1.0", tk.END)
            self.country_technologies.insert("1.0", self.country_data.get("technologies", ""))
            self.country_technologies.edit_modified(False)
            self.country_start_dates = str(self.country_data.get("start_dates", "") or "")
            if hasattr(self, "refresh_start_dates_label"):
                self.refresh_start_dates_label()
        finally:
            self._loading_country_form = False
        self.generate_country_code(show_errors=False)

    def _update_country_diplomacy_controls(self, data):
        puppet = data.get("subject_mode") == "puppet"
        overlord = data.get("subject_mode") == "overlord"
        creating = data.get("faction_mode") == "create"
        joining = data.get("faction_mode") == "join"
        for key, enabled in {"overlord_tag": puppet, "subject_tags": overlord, "autonomy_state": puppet or overlord, "freedom_level": puppet or overlord,
                             "faction_leader_tag": joining, "faction_name": creating, "faction_id": creating,
                             "faction_members": creating, "faction_format": creating}.items():
            widget = self.country_entries[key]
            widget.configure(state=("readonly" if isinstance(widget, ttk.Combobox) else "normal") if enabled else "disabled")

    def generate_country_code(self, show_errors=True):
        data = self.collect_country_data()
        self._update_country_diplomacy_controls(data)
        self._country_form_summary(data)
        for widget in self.country_entries.values():
            widget.configure(style="TCombobox" if isinstance(widget, ttk.Combobox) else "TEntry")
        try:
            rgb = [int(v) for v in data["color"].split()]
            if len(rgb) == 3 and all(0 <= v <= 255 for v in rgb):
                self.country_color_preview.configure(bg="#%02x%02x%02x" % tuple(rgb), fg="white" if sum(rgb) < 380 else "black")
        except (ValueError, KeyError):
            pass
        try:
            builder=getattr(self,'character_builder',None)
            division_builder=getattr(self,'division_builder',None)
            files = country_output_files(data, builder.items if builder else (), getattr(builder,'leader_installations',{}) if builder else {},
                                         division_builder.snapshot() if division_builder else None)
        except ValueError as exc:
            self.country_validation.configure(text=str(exc), foreground="#cc5555")
            self.country_copy_button.configure(state=tk.DISABLED)
            self.country_save_button.configure(state=tk.DISABLED)
            for key in getattr(exc, "fields", ()):
                widget = self.country_entries.get(key)
                if widget:
                    widget.configure(style="CountryInvalid.TCombobox" if isinstance(widget, ttk.Combobox) else "CountryInvalid.TEntry")
            for label, output in self.country_outputs.values():
                label.configure(text="入力エラー — 前回の有効なプレビューを保持しています" if self._country_last_valid_files else "入力を修正して再生成してください")
            if show_errors:
                messagebox.showerror("国家設定の入力エラー", str(exc))
                fields = getattr(exc, "fields", ())
                if fields:
                    widget = self.country_technologies if fields[0] == "technologies" else self.country_entries.get(fields[0])
                    if widget is not None:
                        self.update_idletasks()
                        group = widget.master
                        self.country_canvas.yview_moveto(group.winfo_y() / max(1, self.country_form_content.winfo_height()))
                        widget.focus_set()
            return None
        self._country_last_valid_files = files
        slots={}
        for path,code in files.items():
            kind=('history' if path.startswith('history/countries/') else 'units' if path.startswith('history/units/') else 'tags' if path.startswith('common/country_tags/') else 'definition' if path.startswith('common/countries/') else 'localisation' if path.startswith('localisation/') else 'faction' if path.startswith('common/factions/') else None)
            if kind:slots[kind]=(path,code)
        for index,key in enumerate(self.country_outputs):
            if index>=4:self.country_result_notebook.tab(index,state='normal' if key in slots else 'disabled')
        if self.country_result_notebook.tab(self.country_result_notebook.index('current'),'state')=='disabled':self.country_result_notebook.select(0)
        self.country_copy_button.configure(state=tk.NORMAL)
        self.country_save_button.configure(state=tk.NORMAL)
        for key,(label,output) in self.country_outputs.items():
            path, code = slots.get(key,('設定すると出力します',''))
            label.configure(text=path)
            output.configure(state=tk.NORMAL)
            output.delete("1.0", tk.END)
            output.insert("1.0", code)
            output.configure(state=tk.DISABLED)
        warnings = country_configuration_warnings(data)
        validation = f"入力OK・支持率合計100 — 国家作成の{len(files)}ファイルを出力します"
        if warnings:
            validation += "\n注意: " + "\n".join(warnings)
        self.country_validation.configure(text=validation, foreground="#c58b24" if warnings else "#388b61")
        if show_errors:
            self.set_status(f"国家作成の{len(files)}ファイルを生成しました")
        return files

    def copy_country_code(self):
        if self.generate_country_code() is None:
            return
        index = self.country_result_notebook.index("current")
        _, output = list(self.country_outputs.values())[index]
        self.copy_to_clipboard(output, "国家作成コード")

    def _keep_existing_history(self, root, files):
        """Retain independent setup effects of an existing history file that the country form does not edit
        (recruited characters, balance of power, divisions, promoted leader). False after showing an error."""
        for relative_path in list(files):
            target=root/relative_path
            if relative_path.startswith('history/countries/') and target.exists():
                try:
                    old_source=target.read_text(encoding='utf-8-sig');old_nodes=parse_script(old_source)
                    recruits=[node_value(n) for n in old_nodes if n.key=='recruit_character' and n.value is not None]
                    files[relative_path],_=append_character_recruits(files[relative_path],recruits)
                    new_nodes=parse_script(files[relative_path])
                    existing_keys={node.key for node in new_nodes}
                    keep=[old_source[node.start:node.end] for node in old_nodes if node.key in {'set_power_balance','set_oob','promote_character'} and node.key not in existing_keys]
                    if keep:files[relative_path]=files[relative_path].rstrip()+'\n\n# 既存の初期設定\n'+'\n'.join(keep)+'\n'
                    parse_script(files[relative_path])
                except (OSError,ValueError,UnicodeError) as exc:
                    messagebox.showerror('国家ファイルの読み込み',f'{relative_path}: {exc}',parent=self);return False
        return True

    def save_country_files(self):
        division_builder=getattr(self,'division_builder',None)
        if division_builder:
            division_builder.capture()
            if any(division_builder.pending(section) for section in ('template','deployment')):
                if not messagebox.askyesno('師団の未登録入力','師団画面に一覧へ登録していない入力があります。登録済みの師団だけを出力しますか？\n「いいえ」で戻り、入力を一覧へ追加できます。',parent=self):return
        files = self.generate_country_code()
        if files is None:
            return
        tag = self.country_entries["tag"].get().strip().upper()
        registered=registered_country_mod_roots(tag)
        hint=registered[0] if len(registered)==1 else getattr(self, "_last_country_export_dir", None) or self.workspace_root or Path.cwd()
        directory = filedialog.askdirectory(title="国家を保存するModフォルダー（common / history の親）",
                                             initialdir=hint, parent=self)
        if not directory:
            return
        root = Path(directory).resolve()
        if len(registered)==1 and root!=registered[0] and root.name.casefold()==registered[0].name.casefold():
            choice=messagebox.askyesnocancel('同名Modの保存先',f'選択先:\n{root}\n\nランチャーの登録先:\n{registered[0]}\n\n「はい」で登録先へ保存、「いいえ」で選択先へ保存します。',parent=self)
            if choice is None:return
            if choice:root=registered[0]
        if not self._keep_existing_history(root, files):
            return
        existing = [path for path in files if (root / path).exists()]
        tag = self.country_entries["tag"].get().strip().upper()
        conflicts = country_export_conflicts(root, tag, files)
        if conflicts:
            messagebox.showerror("国家ファイルの競合", "既存国家に影響するため書き出しを中止しました。国家タグ・国家ファイル名・保存先を確認してください。\n同じタグの旧履歴がある場合は、使用する履歴を1つに整理してから再実行してください。\n\n" + "\n".join(conflicts), parent=self)
            return
        if existing and not messagebox.askyesno("既存ファイルの上書き", f"保存先: {root}\n\n次のファイルを上書きしますか？\n" + "\n".join(existing) + "\n\n変更前のファイルは .studio_backups に保存します。", parent=self):
            return
        try:
            for relative_path, code in files.items():
                target = root / relative_path
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_text(target, code, encoding="utf-8-sig" if target.suffix == ".yml" else "utf-8", backup=True)
        except OSError as exc:
            messagebox.showerror("保存エラー", f"保存に失敗しました。一部のファイルは保存済みの可能性があります。\n{exc}")
            return
        self._last_country_export_dir = str(root)
        if hasattr(self, "copy_country_flags"):
            files = dict(files)
            files.update(dict.fromkeys(self.copy_country_flags(root, tag), ""))
        self.set_status(f"国家作成の{len(files)}ファイルを保存しました: {root}")
        messagebox.showinfo('国家ファイルの保存完了',f'保存先:\n{root}\n\n'+ '\n'.join(files),parent=self)

    def setup_ui(self):
        self.setup_menu()
        self.ui_trim = tk.Canvas(self, height=4, highlightthickness=0, bd=0)
        self.ui_trim.bind("<Configure>", self._draw_ui_trim)
        header = self.app_header = ttk.Frame(self, padding=(14, 10, 14, 4), style="Header.TFrame")
        header.pack(fill=tk.X)
        self.ui_emblem = tk.Canvas(header, width=48, height=48, highlightthickness=0, bd=0)
        self.brand_frame = ttk.Frame(header, style="Header.TFrame")
        self.brand_frame.pack(side=tk.LEFT)
        self.brand_label = ttk.Label(self.brand_frame, text="Mod Maker Studio", style="Brand.TLabel")
        self.brand_label.pack(anchor="w")
        self.brand_caption = ttk.Label(self.brand_frame, text="M O D D I N G   /   O P E R A T I O N S", style="Caption.TLabel")
        self.section_var = tk.StringVar(value="国家作成")
        ttk.Label(header, textvariable=self.section_var, style="Section.TLabel").pack(side=tk.LEFT, padx=(20, 0))
        self.btn_theme = ttk.Button(header, text="テーマ切替", command=self.toggle_theme)
        self.btn_theme.pack(side=tk.RIGHT)
        self.project_dirty_var = tk.StringVar(value="保存済み")
        self.project_dirty_label = ttk.Label(header, textvariable=self.project_dirty_var, style="ProjectState.TLabel")
        self.project_dirty_label.pack(side=tk.RIGHT, padx=(0, 14))

        toolbar = ttk.Frame(self)
        toolbar.pack(fill=tk.X, padx=10, pady=(4, 2))

        ttk.Button(toolbar, text="プロジェクトを開く", command=self.load_project).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="プロジェクトを保存", command=self.save_project, style="Accent.TButton").pack(side=tk.LEFT, padx=3)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=5)
        ttk.Button(toolbar, text="NFツリーを読込", command=self.import_focus_tree).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="全体チェック", command=self.check_project).pack(side=tk.LEFT, padx=3)
        ttk.Label(toolbar, text="生成したコードは各タブの保存ボタンから書き出せます").pack(side=tk.RIGHT, padx=8)

        main_pane = self.main_pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        left_frame = self.focus_panel = ttk.Frame(main_pane, width=420)
        main_pane.add(left_frame, weight=1)

        left_canvas = self.focus_scroll_canvas = tk.Canvas(left_frame, highlightthickness=0)
        left_scrollbar = ttk.Scrollbar(left_frame, orient="vertical", command=left_canvas.yview)
        left_scroll_content = ttk.Frame(left_canvas)

        left_scroll_content.bind("<Configure>", lambda e: left_canvas.configure(scrollregion=left_canvas.bbox("all")))
        left_canvas_window = left_canvas.create_window((0, 0), window=left_scroll_content, anchor="nw")
        left_canvas.configure(yscrollcommand=left_scrollbar.set)
        left_canvas.bind("<Configure>", lambda e: left_canvas.itemconfig(left_canvas_window, width=e.width))

        left_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        left_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        group_base = ttk.LabelFrame(left_scroll_content, text=" 1. 基本設定 ", padding=8)
        group_base.pack(fill=tk.X, pady=(0, 8), padx=(0, 5))

        ttk.Label(group_base, text="NFのID:").grid(row=0, column=0, sticky="w", pady=2)
        self.ent_id = ttk.Entry(group_base)
        self.ent_id.grid(row=0, column=1, sticky="ew", pady=2, padx=(5, 0))

        ttk.Label(group_base, text="表示名 (Name):").grid(row=1, column=0, sticky="w", pady=2)
        self.ent_name = ttk.Entry(group_base)
        self.ent_name.grid(row=1, column=1, sticky="ew", pady=2, padx=(5, 0))

        ttk.Label(group_base, text="説明文 (Desc):").grid(row=2, column=0, sticky="w", pady=2)
        self.ent_desc = ttk.Entry(group_base)
        self.ent_desc.grid(row=2, column=1, sticky="ew", pady=2, padx=(5, 0))

        ttk.Label(group_base, text="アイコン (GFX):").grid(row=3, column=0, sticky="w", pady=2)
        self.ent_icon = ttk.Entry(group_base)
        self.ent_icon.grid(row=3, column=1, sticky="ew", pady=2, padx=(5, 0))

        group_base.grid_columnconfigure(1, weight=1)
        self.nf_var_independent_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(group_base, text="傀儡国・従属国ではこのNFを取得不可", variable=self.nf_var_independent_only).grid(row=4, column=0, columnspan=2, sticky="w", pady=4)
        self.nf_var_ai_never = tk.BooleanVar(value=False)
        ttk.Checkbutton(group_base, text="AIはこのNFを選ばない（プレイヤー専用）", variable=self.nf_var_ai_never).grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 4))

        group_pos = ttk.LabelFrame(left_scroll_content, text=" 2. 配置・関係設定 ", padding=8)
        group_pos.pack(fill=tk.X, pady=(0, 8), padx=(0, 5))

        ttk.Label(group_pos, text="親NF (relative_position_id):").grid(row=0, column=0, columnspan=2, sticky="w", pady=2)
        self.cmb_relative = ttk.Combobox(group_pos, state="readonly")
        self.cmb_relative.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 5))

        coord_frame = ttk.Frame(group_pos)
        coord_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=2)

        ttk.Label(coord_frame, text="X座標:").pack(side=tk.LEFT)
        self.spn_x = ttk.Spinbox(coord_frame, from_=-50, to=50, width=4)
        self.spn_x.delete(0, tk.END)
        self.spn_x.insert(0, "0")
        self.spn_x.pack(side=tk.LEFT, padx=(2, 6))

        ttk.Label(coord_frame, text="Y座標:").pack(side=tk.LEFT)
        self.spn_y = ttk.Spinbox(coord_frame, from_=0, to=50, width=4)
        self.spn_y.delete(0, tk.END)
        self.spn_y.insert(0, "0")
        self.spn_y.pack(side=tk.LEFT, padx=(2, 6))

        ttk.Label(coord_frame, text="コスト:").pack(side=tk.LEFT)
        self.spn_cost = ttk.Spinbox(coord_frame, from_=0, to=100, width=4)
        self.spn_cost.delete(0, tk.END)
        self.spn_cost.insert(0, "5")
        self.spn_cost.pack(side=tk.LEFT, padx=(2, 0))

        prereq_title = ttk.Frame(group_pos)
        prereq_title.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        ttk.Label(prereq_title, text="前提NF:").pack(side=tk.LEFT)
        self.cmb_prereq_mode = ttk.Combobox(prereq_title, values=[label for key, label in PREREQ_MODES], state="readonly", width=17)
        self.cmb_prereq_mode.set(PREREQ_MODES[0][1])
        self.cmb_prereq_mode.pack(side=tk.LEFT, padx=(3, 0))
        ttk.Button(prereq_title, text="全選択", command=lambda: self.lst_prereq.select_all()).pack(side=tk.RIGHT)
        ttk.Button(prereq_title, text="解除", command=lambda: self.lst_prereq.clear_selection()).pack(side=tk.RIGHT, padx=3)

        self.lst_prereq = CheckboxListFrame(group_pos, height=100)
        self.lst_prereq.grid(row=4, column=0, columnspan=2, sticky="ew", pady=2)

        exclusive_title = ttk.Frame(group_pos)
        exclusive_title.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        ttk.Label(exclusive_title, text="排他NF（相互自動設定）:").pack(side=tk.LEFT)
        ttk.Button(exclusive_title, text="全選択", command=lambda: self.lst_exclusive.select_all()).pack(side=tk.RIGHT)
        ttk.Button(exclusive_title, text="解除", command=lambda: self.lst_exclusive.clear_selection()).pack(side=tk.RIGHT, padx=3)

        self.lst_exclusive = CheckboxListFrame(group_pos, height=80)
        self.lst_exclusive.grid(row=6, column=0, columnspan=2, sticky="ew", pady=2)

        group_pos.grid_columnconfigure(0, weight=1)

        group_conditions = ttk.LabelFrame(left_scroll_content, text=" NFの開始条件 ", padding=8)
        group_conditions.pack(fill=tk.X, pady=(0, 8), padx=(0, 5))
        ttk.Button(group_conditions, text=f"条件プリセットから選ぶ（{len(SCRIPT_PRESETS['available'])}種類）",
                   command=self.open_nf_condition_presets).pack(fill=tk.X)
        self.nf_available_text = tk.Text(group_conditions, height=4, wrap=tk.WORD, font=("Consolas", 9))
        self.nf_available_text.pack(fill=tk.X, pady=4)
        ttk.Label(group_conditions, text="複数条件を組み合わせ可能。NF追加／更新で反映します。", wraplength=320).pack(anchor="w")

        group_reward = ttk.LabelFrame(left_scroll_content, text=" 3. 完了時の報酬設定 ", padding=8)
        group_reward.pack(fill=tk.X, pady=(0, 8), padx=(0, 5))

        ttk.Label(group_reward, text="追加済みの報酬一覧:").pack(anchor="w")
        reward_list_frame = ttk.Frame(group_reward)
        reward_list_frame.pack(fill=tk.X, pady=(2, 5))

        self.lst_added_rewards = tk.Listbox(reward_list_frame, height=4, selectmode=tk.SINGLE)
        self.lst_added_rewards.pack(side=tk.LEFT, fill=tk.X, expand=True)
        btn_del_reward = ttk.Button(reward_list_frame, text="削除", width=6, command=self.remove_reward_from_list)
        btn_del_reward.pack(side=tk.RIGHT, padx=(5, 0))

        ttk.Label(group_reward, text="追加する報酬の種別:").pack(anchor="w", pady=(4, 0))
        self.cmb_reward = ttk.Combobox(group_reward, state="readonly", values=list(REWARD_MAP.keys()))
        self.cmb_reward.set("国家イベント発生")
        self.cmb_reward.pack(fill=tk.X, pady=(2, 6))
        self.cmb_reward.bind("<<ComboboxSelected>>", self.on_reward_type_change)
        ttk.Button(group_reward, text=f"効果プリセットから選ぶ（{len(SCRIPT_PRESETS['effects'])}種類）",
                   command=self.open_nf_effect_presets).pack(fill=tk.X, pady=(0, 6))

        self.param_frame = ttk.Frame(group_reward)
        self.param_frame.pack(fill=tk.X)

        self.setup_param_inputs()

        ttk.Button(group_reward, text="＋ 選択した報酬をリストに追加", command=self.add_reward_to_list).pack(fill=tk.X, pady=(6, 0))

        btn_nf_frame = ttk.Frame(left_scroll_content)
        btn_nf_frame.pack(fill=tk.X, pady=5, padx=(0, 5))

        self.btn_add_nf = ttk.Button(btn_nf_frame, text="＋ NFを追加 / 更新", command=self.add_nf)
        self.btn_add_nf.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        ttk.Button(btn_nf_frame, text="📋 複製", command=self.copy_nf).pack(side=tk.RIGHT, padx=(2, 0))

        right_frame = self.workspace_panel = ttk.Frame(main_pane)
        main_pane.add(right_frame, weight=3)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1: 視覚ツリーマップ
        self.tab_canvas = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_canvas, text=" 視覚ツリーマップ ")

        canvas_control = ttk.Frame(self.tab_canvas)
        canvas_control.pack(fill=tk.X, pady=4, padx=5)

        ttk.Label(canvas_control, text="左ドラッグ: NF移動・選択 ｜ 右ドラッグ: マップ移動 ｜ ホイール: 拡大縮小", font=("Helvetica", 9, "bold")).pack(side=tk.LEFT)
        
        ttk.Button(canvas_control, text="リセット", command=self.reset_map_view).pack(side=tk.RIGHT, padx=(2, 0))
        ttk.Button(canvas_control, text="−", width=3, command=lambda: self.zoom_map_factor(0.8)).pack(side=tk.RIGHT, padx=2)
        ttk.Button(canvas_control, text="＋", width=3, command=lambda: self.zoom_map_factor(1.25)).pack(side=tk.RIGHT, padx=2)
        ttk.Button(canvas_control, text="🔄 再描画", command=self.draw_tree_canvas).pack(side=tk.RIGHT, padx=2)

        self.canvas = tk.Canvas(self.tab_canvas, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.draw_tree_canvas())
        self.canvas.bind("<ButtonPress-3>", self.on_pan_start)
        self.canvas.bind("<B3-Motion>", self.on_pan_motion)
        self.canvas.bind("<ButtonRelease-3>", lambda _event: self.canvas.configure(cursor=""))
        self.canvas.bind("<MouseWheel>", self.on_mousewheel)
        self.canvas.bind("<Button-4>", lambda event: self.zoom_map(event, 1.1))
        self.canvas.bind("<Button-5>", lambda event: self.zoom_map(event, 1 / 1.1))

        self.canvas.bind("<ButtonPress-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)

        # Tab 2: 作成済みNF一覧
        self.tab_list = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_list, text=" 作成済みNF一覧 ")

        search_frame = ttk.Frame(self.tab_list)
        search_frame.pack(fill=tk.X, pady=5, padx=5)
        ttk.Label(search_frame, text="🔍 検索:").pack(side=tk.LEFT, padx=(0, 5))
        self.ent_search = ttk.Entry(search_frame)
        self.ent_search.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.ent_search.bind("<KeyRelease>", lambda e: self.filter_tree_list())

        self.tree_list = ttk.Treeview(
            self.tab_list,
            columns=("ID", "Name", "Rel", "RelPos", "AbsPos", "Reward"),
            show="headings",
        )
        self.tree_list.heading("ID", text="NFのID")
        self.tree_list.heading("Name", text="表示名")
        self.tree_list.heading("Rel", text="親NF (relative)")
        self.tree_list.heading("RelPos", text="相対座標 (X,Y)")
        self.tree_list.heading("AbsPos", text="絶対座標 (X,Y)")
        self.tree_list.heading("Reward", text="報酬件数")

        self.tree_list.column("ID", width=120)
        self.tree_list.column("Name", width=140)
        self.tree_list.column("Rel", width=120)
        self.tree_list.column("RelPos", width=90)
        self.tree_list.column("AbsPos", width=90)
        self.tree_list.column("Reward", width=130)

        list_table = ttk.Frame(self.tab_list)
        list_table.pack(fill=tk.BOTH, expand=True, pady=5)
        list_scroll = ttk.Scrollbar(list_table, orient="vertical", command=self.tree_list.yview)
        self.tree_list.configure(yscrollcommand=list_scroll.set)
        self.tree_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        list_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree_list.bind("<Double-1>", lambda _event: self.load_selected_to_form())

        list_btn_frame = ttk.Frame(self.tab_list)
        list_btn_frame.pack(pady=5)
        ttk.Button(list_btn_frame, text="フォームに読み込む", command=self.load_selected_to_form).pack(side=tk.LEFT, padx=5)
        ttk.Button(list_btn_frame, text="選択NFを複製", command=self.copy_nf).pack(side=tk.LEFT, padx=5)
        ttk.Button(list_btn_frame, text="選択NFを削除", command=self.delete_nf).pack(side=tk.LEFT, padx=5)

        # Tab 3: Focus Treeコード
        self.tab_code = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_code, text=" Focus Treeコード ")

        top_code_frame = ttk.Frame(self.tab_code)
        top_code_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(top_code_frame, text="ツリーID:").pack(side=tk.LEFT)
        self.ent_tree_id = ttk.Entry(top_code_frame, width=15)
        self.ent_tree_id.insert(0, "my_focus_tree")
        self.ent_tree_id.pack(side=tk.LEFT, padx=(5, 10))
        self.ent_tree_id.bind("<KeyRelease>", lambda e: self.update_outputs(force_rebuild=False))

        ttk.Label(top_code_frame, text="対象国 Tag:").pack(side=tk.LEFT)
        self.ent_tag = ttk.Entry(top_code_frame, width=8)
        self.ent_tag.insert(0, "GER")
        self.ent_tag.pack(side=tk.LEFT, padx=(5, 10))
        self.ent_tag.bind("<KeyRelease>", lambda e: self.update_outputs(force_rebuild=False))

        ttk.Button(top_code_frame, text="🔄 再生成", command=lambda: self.update_outputs(force_rebuild=True)).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_code_frame, text="📋 クリップボードへコピー", command=lambda: self.copy_to_clipboard(self.txt_code, "Focus Treeコード")).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_code_frame, text="💾 txt保存", command=self.save_code_to_file).pack(side=tk.RIGHT, padx=2)

        self.txt_code = tk.Text(self.tab_code, font=("Consolas", 10), wrap=tk.NONE, relief=tk.SOLID, bd=1)
        self.txt_code.pack(fill=tk.BOTH, expand=True, pady=5)
        self.txt_code.bind("<KeyRelease>", self.on_code_manual_edit)

        # Tab 4: イベント作成
        self.tab_event = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_event, text=" イベント作成 ")
        self.setup_event_tab(self.tab_event)

        # Tab 5: Idea作成
        self.tab_idea = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_idea, text=" 国民精神 (Idea) 作成 ")
        self.setup_idea_tab(self.tab_idea)

        # YAML多言語化
        self.tab_loc = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_loc, text=" 多言語化 (YAML) ")

        top_loc_frame = ttk.Frame(self.tab_loc)
        top_loc_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Button(top_loc_frame, text="🔄 一括更新", command=self.update_outputs).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_loc_frame, text="📋 クリップボードへコピー", command=lambda: self.copy_to_clipboard(self.txt_loc, "YAML多言語コード")).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_loc_frame, text="💾 YAML保存 (.yml)", command=self.save_yaml_to_file).pack(side=tk.RIGHT, padx=2)

        self.txt_loc = tk.Text(self.tab_loc, font=("Consolas", 10), wrap=tk.NONE, relief=tk.SOLID, bd=1)
        self.txt_loc.pack(fill=tk.BOTH, expand=True, pady=5)

        self.tab_workspace = self.setup_workspace_tab()
        self.tab_decisions = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_decisions, text=" 国家形成・ディシジョン ")
        self.decision_builder = DecisionBuilder(self.tab_decisions, self)
        self.decision_builder.pack(fill=tk.BOTH, expand=True)
        self.tab_characters = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_characters, text=" キャラクター作成 ")
        self.character_builder = CharacterBuilder(self.tab_characters, self)
        self.character_builder.pack(fill=tk.BOTH, expand=True)
        self.tab_map_view = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_map_view, text=" 地図・ステートID ")
        self.map_viewer = StateMapViewer(self.tab_map_view, self)
        self.map_viewer.pack(fill=tk.BOTH, expand=True)

        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X)
        ttk.Label(self, textvariable=self.status_var, anchor="w", padding=(12, 5), style="Status.TLabel").pack(fill=tk.X)
        self.notebook.bind("<<NotebookTabChanged>>", self._update_workspace_layout)

    def setup_workspace_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" Modワークスペース ")
        toolbar = ttk.Frame(tab, padding=(10, 7), style="WorkspaceHeader.TFrame")
        toolbar.pack(fill=tk.X)
        ttk.Label(toolbar, text="コードエディター", font=("Segoe UI", 10, "bold"), style="WorkspaceHeader.TLabel").pack(side=tk.LEFT, padx=(4, 10))
        file_button = ttk.Menubutton(toolbar, text="ファイル ▾")
        file_menu = tk.Menu(file_button, tearoff=False)
        for label, command in (("新しい仮TXT  Ctrl+N", self.new_untitled_code_document),
                               ("MODフォルダーを開く…", self.open_workspace_folder),
                               ("ファイルを開く…", self.open_workspace_file_dialog),
                               ("保存先を指定して新規作成…", self.create_workspace_file),
                               ("新規フォルダー…", self.create_workspace_folder),
                               ("すべて保存", self.save_all_code_documents),
                               ("別名で保存…", self.save_code_document_as)):
            file_menu.add_command(label=label, command=command)
        file_button.configure(menu=file_menu)
        file_button.pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="＋ 仮TXT", command=self.new_untitled_code_document, style="Accent.TButton").pack(side=tk.LEFT, padx=6)
        ttk.Button(toolbar, text="開く…", command=self.open_workspace_file_dialog).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="ファイルを探す   Ctrl+P", command=self.show_workspace_quick_open).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=18)
        ttk.Button(toolbar, text="すべて保存", command=self.save_all_code_documents).pack(side=tk.RIGHT, padx=3)
        self.code_save_button = ttk.Button(toolbar, text="保存  Ctrl+S", command=self.save_active_code_document, style="Accent.TButton", state=tk.DISABLED)
        self.code_save_button.pack(side=tk.RIGHT, padx=3)

        tools_row = ttk.Frame(tab, padding=(8, 0, 8, 6))
        tools_row.pack(fill=tk.X)
        self.code_undo_button = ttk.Button(tools_row, text="↶ 戻す", command=lambda: self.code_history(False), state=tk.DISABLED)
        self.code_undo_button.pack(side=tk.LEFT, padx=3)
        self.code_redo_button = ttk.Button(tools_row, text="↷ やり直す", command=lambda: self.code_history(True), state=tk.DISABLED)
        self.code_redo_button.pack(side=tk.LEFT, padx=3)
        ttk.Button(tools_row, text="検索・置換", command=self.show_code_find).pack(side=tk.LEFT, padx=3)
        snippets_button = ttk.Menubutton(tools_row, text="雛形を挿入 ▾")
        snippets_menu = tk.Menu(snippets_button, tearoff=False)
        for label, command in (("NFツリー", "/nf"), ("単一NF", "/nft"), ("イベント", "/event"),
                               ("国民精神", "/idea"), ("ディシジョン", "/decision"), ("ローカライズ", "/loc")):
            snippets_menu.add_command(label=label, command=lambda cmd=command: self.insert_code_template(cmd))
        snippets_button.configure(menu=snippets_menu)
        snippets_button.pack(side=tk.LEFT, padx=3)
        ttk.Button(tools_row, text="入力補完", command=self.show_code_completion).pack(side=tk.LEFT, padx=3)
        self.code_wrap_var = tk.BooleanVar(value=False)
        self.code_auto_pairs_var = tk.BooleanVar(value=True)
        display_button = ttk.Menubutton(tools_row, text="表示・入力 ▾")
        display_menu = tk.Menu(display_button, tearoff=False)
        display_menu.add_checkbutton(label="長い行を折り返す", variable=self.code_wrap_var, command=self.toggle_code_wrap)
        display_menu.add_checkbutton(label="波括弧・引用符を自動で閉じる", variable=self.code_auto_pairs_var)
        display_menu.add_command(label="ファイル一覧を表示／隠す  Ctrl+B", command=self.toggle_code_explorer)
        display_menu.add_command(label="アウトライン・問題を表示／隠す", command=self.toggle_code_inspector)
        display_menu.add_separator()
        display_menu.add_command(label="文字を大きく  Ctrl+ホイール", command=lambda: self.resize_code_font(1))
        display_menu.add_command(label="文字を小さく", command=lambda: self.resize_code_font(-1))
        display_button.configure(menu=display_menu)
        display_button.pack(side=tk.LEFT, padx=3)
        edit_button = ttk.Menubutton(tools_row, text="その他 ▾")
        edit_menu = tk.Menu(edit_button, tearoff=False)
        for label, action, shortcut in self._editor_commands():
            edit_menu.add_command(label=label, accelerator=shortcut, command=action)
        edit_button.configure(menu=edit_menu)
        edit_button.pack(side=tk.LEFT, padx=3)
        self.code_find_panel = ttk.Frame(tab, padding=(10, 4, 10, 8))
        self.code_find_var = tk.StringVar()
        self.code_replace_var = tk.StringVar()
        self.code_find_case = tk.BooleanVar(value=False)
        self.code_find_word = tk.BooleanVar(value=False)
        self.code_find_visible = False
        self._code_find_job = None
        self.code_find_count_var = tk.StringVar(value="検索語を入力")
        self.code_replace_visible_var = tk.BooleanVar(value=False)
        ttk.Label(self.code_find_panel, text="検索").grid(row=0, column=0, padx=3)
        self.code_find_entry = ttk.Entry(self.code_find_panel, textvariable=self.code_find_var, width=24)
        self.code_find_entry.grid(row=0, column=1, sticky="ew", padx=3)
        self.code_find_entry.bind("<Return>", lambda _event: self.find_code_next())
        self.code_find_entry.bind("<Shift-Return>", lambda _event: self.find_code_next(backwards=True))
        self.code_find_entry.bind("<Escape>", lambda _event: self.hide_code_find())
        nav = ttk.Frame(self.code_find_panel)
        nav.grid(row=0, column=2, padx=3)
        ttk.Button(nav, text="↑ 前", command=lambda: self.find_code_next(backwards=True)).pack(side=tk.LEFT)
        ttk.Button(nav, text="↓ 次", command=self.find_code_next).pack(side=tk.LEFT, padx=3)
        ttk.Label(self.code_find_panel, textvariable=self.code_find_count_var, width=18).grid(row=0, column=3, padx=5)
        ttk.Button(self.code_find_panel, text="×", width=3, command=self.hide_code_find).grid(row=0, column=4)
        options = ttk.Frame(self.code_find_panel)
        options.grid(row=1, column=0, columnspan=5, sticky="w", pady=4)
        ttk.Checkbutton(options, text="大文字・小文字を区別", variable=self.code_find_case).pack(side=tk.LEFT, padx=3)
        ttk.Checkbutton(options, text="単語単位", variable=self.code_find_word).pack(side=tk.LEFT, padx=10)
        ttk.Checkbutton(options, text="置換を表示", variable=self.code_replace_visible_var, command=self._toggle_code_replace_row).pack(side=tk.LEFT, padx=10)
        self.code_replace_row = ttk.Frame(self.code_find_panel)
        self.code_replace_row.grid(row=2, column=0, columnspan=5, sticky="ew", pady=4)
        ttk.Label(self.code_replace_row, text="置換").pack(side=tk.LEFT, padx=3)
        self.code_replace_entry = ttk.Entry(self.code_replace_row, textvariable=self.code_replace_var)
        self.code_replace_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        self.code_replace_entry.bind("<Return>", lambda _event: self._code_action(self.replace_code_match))
        self.code_replace_entry.bind("<Escape>", lambda _event: self.hide_code_find())
        ttk.Button(self.code_replace_row, text="1件置換", command=self.replace_code_match).pack(side=tk.LEFT, padx=3)
        ttk.Button(self.code_replace_row, text="すべて置換", command=self.replace_all_code).pack(side=tk.LEFT, padx=3)
        self.code_replace_row.grid_remove()
        for variable in (self.code_find_var, self.code_find_case, self.code_find_word):
            variable.trace_add("write", self._queue_code_find)
        self.code_find_panel.columnconfigure(1, weight=1)

        split = self.workspace_split = ttk.PanedWindow(tab, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        rail = ttk.Frame(split, width=48, style="WorkspaceRail.TFrame")
        split.add(rail, weight=0)
        ttk.Button(rail, text="≡", width=3, style="WorkspaceRail.TButton",
                   command=self.toggle_code_explorer).pack(pady=(12, 8))
        ttk.Button(rail, text="⌕", width=3, style="WorkspaceRail.TButton",
                   command=self.show_workspace_search).pack(pady=8)
        ttk.Button(rail, text="州", width=3, style="WorkspaceRail.TButton",
                   command=self.show_workspace_state_bulk_editor).pack(pady=8)
        explorer = self.workspace_explorer = ttk.Frame(split, width=260)
        split.add(explorer, weight=1)
        explorer_head = ttk.Frame(explorer, padding=(8, 6))
        explorer_head.pack(fill=tk.X)
        ttk.Label(explorer_head, text="ファイル一覧", font=("Yu Gothic UI", 9, "bold")).pack(side=tk.LEFT)
        ttk.Button(explorer_head, text="更新", width=5, command=self.refresh_workspace_tree).pack(side=tk.RIGHT)
        self.workspace_root_label = ttk.Label(explorer, text="MODフォルダー未選択", padding=(8, 0, 8, 6), wraplength=240)
        self.workspace_root_label.pack(fill=tk.X)
        self.workspace_filter_var = tk.StringVar()
        self.workspace_filter_var.trace_add("write", self._queue_workspace_filter)
        self.workspace_filter_entry = ttk.Entry(explorer, textvariable=self.workspace_filter_var)
        self.workspace_filter_entry.pack(fill=tk.X, padx=8, pady=(2, 4))
        self.workspace_filter_entry.bind("<Escape>", lambda _e: self.workspace_filter_var.set(""))
        ttk.Label(explorer, text="ファイル名・パスで絞り込み", font=("Yu Gothic UI", 8)).pack(anchor="w", padx=8)
        self.workspace_sort_var = tk.StringVar(value="名前順")
        sorter = ttk.Combobox(explorer, textvariable=self.workspace_sort_var, values=("名前順", "種類順", "更新順"), state="readonly", width=12)
        sorter.pack(fill=tk.X, padx=8, pady=5)
        sorter.bind("<<ComboboxSelected>>", lambda _e: self._render_workspace_tree())
        self.workspace_count_var = tk.StringVar(value="MODフォルダー未選択")
        ttk.Label(explorer, textvariable=self.workspace_count_var, padding=(8, 3), wraplength=240).pack(side=tk.BOTTOM, fill=tk.X)
        tree_frame = ttk.Frame(explorer)
        tree_frame.pack(fill=tk.BOTH, expand=True)
        self.workspace_tree = ttk.Treeview(tree_frame, columns=("size",), show="tree headings", selectmode="extended")
        self.workspace_tree.heading("#0", text="ファイル")
        self.workspace_tree.heading("size", text="サイズ")
        self.workspace_tree.column("#0", width=200, minwidth=120)
        self.workspace_tree.column("size", width=72, minwidth=55, stretch=False, anchor="e")
        tree_scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.workspace_tree.yview)
        self.workspace_tree.configure(yscrollcommand=tree_scroll.set)
        self.workspace_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.workspace_tree.bind("<<TreeviewOpen>>", self.populate_workspace_node)
        self.workspace_tree.bind("<Double-1>", self.on_workspace_double_click)
        self.workspace_tree.bind("<Button-3>", self.show_workspace_context_menu)
        self.workspace_tree.bind("<Return>", lambda _e: self._code_action(self.open_selected_workspace_file))
        self.workspace_tree.bind("<F2>", lambda _e: self._code_action(self.rename_workspace_item))
        self.workspace_menu = tk.Menu(self, tearoff=False)
        self.workspace_menu.add_command(label="ファイルを開く", command=self.open_selected_workspace_file)
        self.workspace_menu.add_command(label="選択した州の所有者・中核州を変更…", command=self.show_workspace_state_bulk_editor)
        self.workspace_menu.add_separator()
        self.workspace_menu.add_command(label="新規ファイル…", command=self.create_workspace_file)
        self.workspace_menu.add_command(label="新しい仮TXT", command=self.new_untitled_code_document)
        self.workspace_menu.add_command(label="新規フォルダー…", command=self.create_workspace_folder)
        self.workspace_menu.add_command(label="名前を変更…", command=self.rename_workspace_item)
        self.workspace_menu.add_command(label="選択ファイルを複製", command=self.duplicate_workspace_files)
        self.workspace_menu.add_command(label="相対パスをコピー", command=self.copy_workspace_paths)
        self.workspace_menu.add_command(label="エクスプローラーで表示", command=self.reveal_workspace_path)
        self.workspace_menu.add_command(label="削除…", command=self.delete_workspace_item)
        self.workspace_menu.add_separator()
        self.workspace_menu.add_command(label="再読み込み", command=self.refresh_workspace_tree)

        editor_area = ttk.Frame(split)
        split.add(editor_area, weight=4)
        breadcrumb = ttk.Frame(editor_area, padding=(12, 5), style="WorkspaceBreadcrumb.TFrame")
        breadcrumb.pack(fill=tk.X)
        self.workspace_breadcrumb_var = tk.StringVar(value="EXPLORER  >  ファイルを選択")
        self.code_close_button = ttk.Button(breadcrumb, text="閉じる ×", command=self.close_active_code_document, state=tk.DISABLED)
        self.code_close_button.pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(breadcrumb, text="アウトライン・問題", command=self.toggle_code_inspector).pack(side=tk.RIGHT, padx=4)
        ttk.Label(breadcrumb, textvariable=self.workspace_breadcrumb_var,
                  style="WorkspaceBreadcrumb.TLabel").pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.workspace_editor_split = ttk.PanedWindow(editor_area, orient=tk.VERTICAL)
        self.workspace_editor_split.pack(fill=tk.BOTH, expand=True)
        editor_stack = ttk.Frame(self.workspace_editor_split)
        self.workspace_editor_split.add(editor_stack, weight=4)
        self.workspace_editor_notebook = ttk.Notebook(editor_stack)
        self.workspace_editor_notebook.pack(fill=tk.BOTH, expand=True)
        self.workspace_welcome = ttk.Frame(self.workspace_editor_notebook, padding=24)
        ttk.Label(self.workspace_welcome, text="HOI4 Mod ファイル編集", font=("Segoe UI", 19, "bold")).pack(anchor="w", pady=(10, 8))
        ttk.Label(self.workspace_welcome,
                  text="左のエクスプローラーでファイルを開くか、MODフォルダーを選択してください。\n\n"
                       "Ctrl+N  仮TXTを作成    Ctrl+P  ファイルを検索\n"
                       "Ctrl+Space  HOI4補完    Ctrl+Shift+P  コマンドを検索\n\n"
                       "エディターで /nf、/nft、/event、/idea、/decision、/loc を入力してTabを押すと雛形を展開します。",
                  justify=tk.LEFT, font=("Yu Gothic UI", 11)).pack(anchor="w")
        self.workspace_editor_notebook.add(self.workspace_welcome, text="スタート")
        welcome_actions = ttk.Frame(self.workspace_welcome)
        welcome_actions.pack(anchor="w", pady=20)
        for label, action in (("＋ 仮TXTを書き始める", self.new_untitled_code_document),
                              ("ファイルを開く…", self.open_workspace_file_dialog), ("MODフォルダーを開く…", self.open_workspace_folder)):
            ttk.Button(welcome_actions, text=label, command=action).pack(anchor="w", fill=tk.X, pady=4)
        self.workspace_editor_notebook.bind("<Button-3>", self.show_code_tab_context_menu)
        self.workspace_editor_notebook.bind("<Button-2>", self.close_code_tab_at_pointer)
        self.workspace_editor_notebook.bind("<<NotebookTabChanged>>", self._on_workspace_editor_tab_changed)
        self.workspace_inspector = ttk.Notebook(self.workspace_editor_split, height=150)
        self.code_outline_page = ttk.Frame(self.workspace_inspector)
        self.code_problems_page = ttk.Frame(self.workspace_inspector)
        self.code_outline = ttk.Treeview(self.code_outline_page, show="tree", selectmode="browse")
        self.code_problems = ttk.Treeview(self.code_problems_page, columns=("line", "message"), show="headings", selectmode="browse")
        for page, tree in ((self.code_outline_page, self.code_outline), (self.code_problems_page, self.code_problems)):
            scroll = ttk.Scrollbar(page, command=tree.yview)
            tree.configure(yscrollcommand=scroll.set)
            scroll.pack(side=tk.RIGHT, fill=tk.Y)
            tree.pack(fill=tk.BOTH, expand=True)
        self.code_problems.heading("line", text="行")
        self.code_problems.heading("message", text="基本構文チェック（ゲーム内の効果・IDの存在は検証しません）")
        self.code_problems.column("line", width=65, stretch=False)
        self.code_problems.column("message", width=500)
        self.workspace_inspector.add(self.code_outline_page, text="アウトライン")
        self.workspace_inspector.add(self.code_problems_page, text="問題  0")
        self.code_outline.bind("<Double-1>", self.goto_code_outline)
        self.code_outline.bind("<Return>", self.goto_code_outline)
        self.code_problems.bind("<Double-1>", self.goto_code_problem)
        self.code_problems.bind("<Return>", self.goto_code_problem)
        self.workspace_editor_status_var = tk.StringVar(value="HOI4 Script   |   準備完了")
        ttk.Label(editor_area, textvariable=self.workspace_editor_status_var,
                  style="WorkspaceStatus.TLabel", padding=(12, 4), anchor="e").pack(fill=tk.X)
        self.workspace_context_menu = self.workspace_menu
        self.after(120, self._poll_workspace_results)
        return tab

    def open_workspace_folder(self):
        folder = filedialog.askdirectory(title="HOI4 MODフォルダーを選択", mustexist=True)
        if not folder:
            return
        if not self._confirm_workspace_documents():
            return
        self._close_all_code_documents()
        search_window = getattr(self, "_workspace_search_window", None)
        if search_window and search_window.winfo_exists():
            self._close_workspace_search()
        self.workspace_root = Path(folder).resolve()
        self.workspace_root_label.configure(text=str(self.workspace_root))
        self.refresh_workspace_tree()
        self.set_status(f"MODフォルダーを開きました: {self.workspace_root.name}")

    def refresh_workspace_tree(self):
        self._render_workspace_tree()
        self._workspace_generation += 1
        generation, root = self._workspace_generation, self.workspace_root
        previous = getattr(self, "_workspace_index_cancel", None)
        if previous:
            previous.set()
        self._workspace_index_cancel = cancel = threading.Event()
        if root is None:
            self._workspace_index = []
            return
        if self._workspace_index_root != root:
            self._workspace_index = []
        self._workspace_index_root = root
        self.workspace_count_var.set("ファイルを索引化しています…")
        def scan():
            entries, skipped, limited = [], 0, False
            for path in iter_workspace_files(root, cancel):
                try:
                    stat = path.stat()
                    entries.append((path, stat.st_size, stat.st_mtime))
                except OSError:
                    skipped += 1
                if len(entries) >= 50000:
                    limited = True
                    break
            if not cancel.is_set():
                self._workspace_results.put(("index", generation, (root, entries, skipped, limited)))
        threading.Thread(target=scan, daemon=True).start()

    def _queue_workspace_filter(self, *_args):
        if self._workspace_filter_job:
            self.after_cancel(self._workspace_filter_job)
        self._workspace_filter_job = self.after(180, self._render_workspace_tree)

    def _workspace_sort_key(self, path, size=0, modified=0):
        order = self.workspace_sort_var.get()
        return ((-modified if order == "更新順" else path.suffix.casefold() if order == "種類順" else ""), str(path).casefold())

    def _render_workspace_tree(self):
        self._workspace_filter_job = None
        opened = {path for iid, path in self.workspace_paths.items()
                  if self.workspace_tree.exists(iid) and self.workspace_tree.item(iid, "open")}
        if getattr(self, "_workspace_was_filtered", False):
            opened = getattr(self, "_workspace_expanded_paths", set())
        else:
            self._workspace_expanded_paths = opened
        selected = {self.workspace_paths.get(iid) for iid in self.workspace_tree.selection()}
        self.workspace_tree.delete(*self.workspace_tree.get_children())
        self.workspace_paths.clear()
        self.workspace_populated.clear()
        if self.workspace_root is None or not self.workspace_root.is_dir():
            return
        root = self.workspace_root
        query = self.workspace_filter_var.get().strip().replace("\\", "/").casefold()
        self._workspace_was_filtered = bool(query)
        if query:
            tokens = query.split()
            matches = [item for item in self._workspace_index if all(token in item[0].relative_to(root).as_posix().casefold() for token in tokens)] if self._workspace_index_root == root else []
            matches.sort(key=lambda item: self._workspace_sort_key(*item))
            for path, size, _modified in matches[:1000]:
                iid = self.workspace_tree.insert("", "end", text=str(path.relative_to(root)), values=(f"{size / 1024:,.1f} KB",))
                self.workspace_paths[iid] = path
                if path in selected:
                    self.workspace_tree.selection_add(iid)
            self.workspace_count_var.set(f"{len(matches)} 件一致" + ("（先頭1000件を表示）" if len(matches) > 1000 else ""))
            return
        iid = self.workspace_tree.insert("", "end", text=f"📁 {root.name or root}", open=True)
        self.workspace_paths[iid] = root
        self._populate_workspace_node(iid)
        def restore(parent):
            for child in self.workspace_tree.get_children(parent):
                path = self.workspace_paths.get(child)
                if path in selected:
                    self.workspace_tree.selection_add(child)
                if path in opened and path.is_dir():
                    self.workspace_tree.item(child, open=True)
                    self._populate_workspace_node(child)
                    restore(child)
        restore(iid)

    def _add_workspace_placeholder(self, parent_iid, path):
        try:
            has_children = any(not child.name.startswith(".") and not child.is_symlink() for child in path.iterdir())
        except OSError:
            has_children = False
        if has_children:
            self.workspace_tree.insert(parent_iid, "end", text="…")

    def populate_workspace_node(self, event):
        tree = event.widget
        iid = getattr(event, "item", "") or tree.focus()
        self._populate_workspace_node(iid)

    def _populate_workspace_node(self, iid):
        tree = self.workspace_tree
        if iid not in self.workspace_paths or iid in self.workspace_populated:
            return
        path = self.workspace_paths[iid]
        if path.is_symlink() or not path.is_dir():
            return
        tree.delete(*tree.get_children(iid))
        try:
            children = [p for p in path.iterdir() if not p.name.startswith(".") and not p.is_symlink() and p.name not in EDITOR_SKIP_FOLDERS]
            children.sort(key=lambda p: (not p.is_dir(), self._workspace_sort_key(p, modified=p.stat().st_mtime)))
            for child in children:
                child_iid = tree.insert(iid, "end", text=("📁 " if child.is_dir() else "　") + child.name,
                                        values=("" if child.is_dir() else f"{child.stat().st_size / 1024:,.1f} KB",))
                self.workspace_paths[child_iid] = child
                if child.is_dir():
                    self._add_workspace_placeholder(child_iid, child)
        except OSError as exc:
            self.set_status(f"フォルダーを読み込めません: {exc}")
        self.workspace_populated.add(iid)

    def _poll_workspace_results(self):
        try:
            while True:
                kind, generation, payload = self._workspace_results.get_nowait()
                if kind == "index" and generation == self._workspace_generation:
                    root, entries, skipped, limited = payload
                    self._workspace_index, self._workspace_index_root = entries, root
                    self.workspace_count_var.set(f"{len(entries):,} ファイル" + ("（索引上限）" if limited else "") + (f" / 読込不可 {skipped}" if skipped else ""))
                    if self.workspace_filter_var.get().strip():
                        self._render_workspace_tree()
                    callback = getattr(self, "_quick_open_refresh", None)
                    if callback:
                        callback()
                elif kind == "search":
                    callback = getattr(self, "_workspace_search_deliver", None)
                    if callback and generation == getattr(self, "_workspace_search_generation", 0):
                        callback(payload)
        except queue.Empty:
            pass
        self.after(120, self._poll_workspace_results)

    def show_workspace_quick_open(self, _event=None):
        existing = getattr(self, "_quick_open_window", None)
        if existing and existing.winfo_exists():
            existing.lift()
            return "break"
        window = self._quick_open_window = tk.Toplevel(self)
        window.title("クイックオープン — ファイル名・パスで検索")
        window.geometry("760x460")
        window.transient(self)
        query = tk.StringVar()
        entry = ttk.Entry(window, textvariable=query, font=("Yu Gothic UI", 12))
        entry.pack(fill=tk.X, padx=14, pady=12)
        count = tk.StringVar()
        ttk.Label(window, textvariable=count, padding=(14, 0, 14, 6)).pack(fill=tk.X)
        listing = tk.Listbox(window, font=("Consolas", 11), exportselection=False)
        self._theme_editor_list(listing)
        listing.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))
        choices = []
        refresh_job = [None]
        def refresh(*_args):
            refresh_job[0] = None
            if not window.winfo_exists():
                return
            choices.clear()
            listing.delete(0, tk.END)
            terms = query.get().strip().replace("\\", "/").casefold().split()
            opened = set()
            for doc_id, doc in self.code_documents.items():
                label = str(doc["path"]) if doc["path"] else doc["name"]
                if doc["key"]:
                    opened.add(doc["key"])
                if all(term in label.replace("\\", "/").casefold() for term in terms):
                    choices.append((doc_id, None))
                    listing.insert(tk.END, ("● " if doc["dirty"] else "開いています  ") + label)
            matched = len(choices)
            for path, _size, _modified in self._workspace_index:
                if os.path.normcase(str(path)) in opened:
                    continue
                label = str(path.relative_to(self._workspace_index_root))
                if all(term in label.replace("\\", "/").casefold() for term in terms):
                    matched += 1
                    if len(choices) < 300:
                        choices.append((None, path))
                        listing.insert(tk.END, label)
            count.set(f"{matched} 件一致（最大300件表示）" if self.workspace_root else "開いているタブを検索中。MODフォルダーを開くと全ファイルを検索できます。")
            if choices:
                listing.selection_set(0)
        def close():
            self._quick_open_refresh = None
            if refresh_job[0]:
                self.after_cancel(refresh_job[0])
            window.destroy()
        def choose(_event=None):
            if refresh_job[0]:
                self.after_cancel(refresh_job[0])
                refresh()
            selected = listing.curselection()
            if selected:
                doc_id, path = choices[selected[0]]
                close()
                if doc_id in self.code_documents:
                    doc = self.code_documents[doc_id]
                    self.workspace_editor_notebook.select(doc["page"])
                    doc["text"].focus_set()
                elif path:
                    self.open_workspace_document(path)
            return "break"
        self._quick_open_refresh = refresh
        def schedule_refresh(*_args):
            if refresh_job[0]:
                self.after_cancel(refresh_job[0])
            refresh_job[0] = self.after(120, refresh)
        query.trace_add("write", schedule_refresh)
        entry.bind("<Return>", choose)
        entry.bind("<Down>", lambda _e: self._code_action(listing.focus_set))
        listing.bind("<Return>", choose)
        listing.bind("<Double-1>", choose)
        window.bind("<Escape>", lambda _e: close())
        window.protocol("WM_DELETE_WINDOW", close)
        refresh()
        entry.focus_set()
        return "break"

    def show_workspace_search(self, _event=None):
        existing = getattr(self, "_workspace_search_window", None)
        if existing and existing.winfo_exists():
            existing.lift()
            return "break"
        window = self._workspace_search_window = tk.Toplevel(self)
        window.title("MOD内検索 — 開いているタブの未保存内容も検索")
        window.geometry("900x530")
        window.transient(self)
        form = ttk.Frame(window, padding=12)
        form.pack(fill=tk.X)
        query, file_filter = tk.StringVar(), tk.StringVar(value="*")
        match_case, whole_word = tk.BooleanVar(), tk.BooleanVar()
        ttk.Label(form, text="検索語").grid(row=0, column=0, padx=4)
        entry = ttk.Entry(form, textvariable=query, width=42)
        entry.grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Label(form, text="対象パス（例: *.txt）").grid(row=1, column=0, padx=4, pady=7)
        ttk.Entry(form, textvariable=file_filter).grid(row=1, column=1, sticky="ew", padx=4)
        ttk.Checkbutton(form, text="大文字・小文字を区別", variable=match_case).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(form, text="単語単位", variable=whole_word).grid(row=2, column=2, sticky="w")
        form.columnconfigure(1, weight=1)
        status = tk.StringVar(value="現在のMODと開いているテキストを検索します。最大1,000件表示。")
        ttk.Label(window, textvariable=status, padding=(12, 4)).pack(fill=tk.X)
        frame = ttk.Frame(window, padding=(12, 4))
        frame.pack(fill=tk.BOTH, expand=True)
        results = ttk.Treeview(frame, columns=("path", "line", "text"), show="headings")
        for key, label, width in (("path", "ファイル", 290), ("line", "行", 50), ("text", "一致した行", 440)):
            results.heading(key, text=label)
            results.column(key, width=width, stretch=key != "line")
        scrollbar = ttk.Scrollbar(frame, command=results.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        results.configure(yscrollcommand=scrollbar.set)
        results.pack(fill=tk.BOTH, expand=True)
        locations = {}
        cancel = threading.Event()
        def close():
            cancel.set()
            self._workspace_search_generation = getattr(self, "_workspace_search_generation", 0) + 1
            self._workspace_search_deliver = None
            window.destroy()
        self._close_workspace_search = close
        def receive(payload):
            rows, scanned, skipped, limited, cancelled = payload
            for target, line, col, label, excerpt in rows:
                iid = results.insert("", "end", values=(label, line, excerpt))
                locations[iid] = (target, line, col)
            status.set(f"{'中止' if cancelled else '完了'}  {len(rows)} 件 / {scanned} ファイル検索 / 読込対象外 {skipped}"
                       + ("  ·  先頭1,000件で停止" if limited else ""))
        self._workspace_search_deliver = receive
        def search(_event=None):
            nonlocal cancel
            if not query.get():
                return "break"
            cancel.set()
            cancel = threading.Event()
            token = cancel
            self._workspace_search_cancel = token
            self._workspace_search_generation = getattr(self, "_workspace_search_generation", 0) + 1
            generation = self._workspace_search_generation
            results.delete(*results.get_children())
            locations.clear()
            status.set("検索中…（編集を続けられます）")
            pattern = re.escape(query.get())
            if whole_word.get():
                pattern = r"(?<!\w)" + pattern + r"(?!\w)"
            regex = re.compile(pattern, 0 if match_case.get() else re.IGNORECASE)
            glob = (file_filter.get().strip() or "*").replace("\\", "/")
            root = self.workspace_root
            snapshots = [(doc_id, doc["path"], self._code_document_name(doc), doc["text"].get("1.0", "end-1c"))
                         for doc_id, doc in self.code_documents.items()]
            def worker():
                self._workspace_results.put(("search", generation, search_workspace_text(root, snapshots, regex, glob, token)))
            threading.Thread(target=worker, daemon=True).start()
            return "break"
        def jump(_event=None):
            selected = results.selection()
            if selected and selected[0] in locations:
                (doc_id, path), line, col = locations[selected[0]]
                doc = self.code_documents.get(doc_id)
                if not doc and path and path.exists():
                    doc = self.open_workspace_document(path)
                if doc:
                    self._goto_code_position(doc, line, col)
                    self.lift()
                else:
                    status.set("このタブまたはファイルは閉じられたか削除されました。再検索してください。")
            return "break"
        ttk.Button(form, text="検索", command=search, style="Accent.TButton").grid(row=0, column=2, padx=6)
        ttk.Button(form, text="中止", command=lambda: cancel.set()).grid(row=1, column=2, padx=6)
        entry.bind("<Return>", search)
        results.bind("<Double-1>", jump)
        results.bind("<Return>", jump)
        window.bind("<Escape>", lambda _e: close())
        window.protocol("WM_DELETE_WINDOW", close)
        entry.focus_set()
        return "break"

    def duplicate_workspace_files(self):
        paths = [self.workspace_paths.get(iid) for iid in self.workspace_tree.selection()]
        created, errors = [], []
        for path in paths:
            if not path or not path.is_file() or path.is_symlink() or not self._workspace_contains(path):
                continue
            number = 1
            while True:
                target = path.with_name(f"{path.stem}_copy{number if number > 1 else ''}{path.suffix}")
                if not target.exists():
                    break
                number += 1
            created_target = False
            try:
                with path.open("rb") as source, target.open("xb") as destination:
                    created_target = True
                    shutil.copyfileobj(source, destination)
                created.append(target)
            except OSError as exc:
                if created_target:
                    try:
                        target.unlink()
                    except OSError:
                        pass
                errors.append(f"{path.name}: {exc}")
        self.refresh_workspace_tree()
        self.set_status(f"保存済みのファイルを {len(created)} 件複製しました")
        if errors:
            messagebox.showerror("ファイル複製", "\n".join(errors[:10]), parent=self)

    def copy_workspace_paths(self):
        paths = [self.workspace_paths.get(iid) for iid in self.workspace_tree.selection()]
        labels = [str(path.relative_to(self.workspace_root)) if self._workspace_contains(path) else str(path) for path in paths if path]
        if labels:
            self.clipboard_clear()
            self.clipboard_append("\n".join(labels))
            self.set_status(f"{len(labels)} 件のパスをコピーしました")

    def reveal_workspace_path(self):
        path = self._workspace_selected_path()
        if path and path.exists():
            try:
                if path.is_dir():
                    os.startfile(str(path))
                else:
                    subprocess.Popen(["explorer.exe", "/select,", str(path)])
            except OSError as exc:
                messagebox.showerror("エクスプローラー", str(exc), parent=self)

    def _workspace_selected_path(self):
        selected = self.workspace_tree.selection()
        return self.workspace_paths.get(selected[0]) if selected else self.workspace_root

    def _workspace_target_directory(self):
        path = self._workspace_selected_path()
        if path is None:
            return None
        if path.is_file():
            path = path.parent
        return path

    def _workspace_contains(self, path):
        if self.workspace_root is None:
            return False
        try:
            return Path(path).resolve().is_relative_to(self.workspace_root.resolve())
        except (OSError, ValueError):
            return False

    def on_workspace_double_click(self, event):
        iid = self.workspace_tree.identify_row(event.y)
        path = self.workspace_paths.get(iid)
        if path is not None and path.is_file():
            self.open_workspace_document(path)

    def show_workspace_context_menu(self, event):
        iid = self.workspace_tree.identify_row(event.y)
        if iid and iid not in self.workspace_tree.selection():
            self.workspace_tree.selection_set(iid)
            self.workspace_tree.focus(iid)
        self.workspace_menu.tk_popup(event.x_root, event.y_root)

    def _on_workspace_editor_tab_changed(self, _event=None):
        self._refresh_code_editor_controls()
        if self.code_find_visible:
            self._refresh_code_find()
        doc = self._active_code_document()
        if doc is None:
            self.code_find_count_var.set("ファイルを開いてください")
            self.workspace_breadcrumb_var.set("EXPLORER  >  ファイルを選択")
            self.workspace_editor_status_var.set("HOI4 Script   |   準備完了")
            self._refresh_code_inspector(None)
            return
        if doc["path"] is None:
            self.workspace_breadcrumb_var.set("未保存  >  " + doc["name"])
            self._update_code_cursor_status(str(doc["page"]))
            self._refresh_code_inspector(doc)
            return
        path = Path(doc["path"])
        try:
            display = path.relative_to(self.workspace_root) if self.workspace_root else path
        except ValueError:
            display = path
        self.workspace_breadcrumb_var.set("EXPLORER  >  " + "  >  ".join(display.parts))
        self._update_code_cursor_status(str(doc["page"]))
        self._refresh_code_inspector(doc)

    def open_selected_workspace_file(self):
        paths = [self.workspace_paths.get(iid) for iid in self.workspace_tree.selection()]
        files = [path for path in paths if path and path.is_file()]
        if not files:
            self.open_workspace_file_dialog()
        for path in files:
            self.open_workspace_document(path)

    def open_workspace_file_dialog(self):
        paths = filedialog.askopenfilenames(
            title="HOI4 MODファイルを開く", initialdir=str(self.workspace_root or Path.cwd()),
            filetypes=[("MODスクリプト・テキスト", "*.txt *.yml *.yaml *.gui *.gfx *.asset *.lua *.csv *.mod *.json *.map *.cwt"), ("すべてのファイル", "*.*")],
        )
        for path in paths:
            candidate = Path(path)
            self.open_workspace_document(candidate)

    def show_workspace_state_bulk_editor(self):
        selected = [self.workspace_paths.get(iid) for iid in self.workspace_tree.selection()]
        paths = {path for path in selected if path and path.is_file() and path.suffix.lower() == ".txt"}
        if not paths:
            doc = self._active_code_document()
            if doc and doc["path"] and Path(doc["path"]).suffix.lower() == ".txt":
                paths.add(Path(doc["path"]))

        dialog = tk.Toplevel(self)
        dialog.title("ステート所有者・中核州の一括変更")
        dialog.geometry("650x490")
        dialog.minsize(520, 400)
        dialog.transient(self)
        dialog.grab_set()
        body = ttk.Frame(dialog, padding=16)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text="ステートファイルを選択", font=("Yu Gothic UI", 13, "bold")).pack(anchor="w")
        ttk.Label(body, text="左のエクスプローラーで Ctrl / Shift を使って複数選択できます。\nファイルを追加する場合は下のボタンを使ってください。",
                  justify=tk.LEFT).pack(anchor="w", pady=(5, 8))
        list_frame = ttk.Frame(body)
        list_frame.pack(fill=tk.BOTH, expand=True)
        file_list = tk.Listbox(list_frame, selectmode=tk.EXTENDED, height=9, font=("Consolas", 10))
        if self.current_theme == "light":
            file_list.configure(bg="#ffffff", fg="#202020", selectbackground="#0078d7", selectforeground="#ffffff")
        else:
            file_list.configure(bg="#1e1e1e", fg="#dce7f2", selectbackground="#20485b", selectforeground="#ffffff")
        scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=file_list.yview)
        file_list.configure(yscrollcommand=scroll.set)
        file_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        def refresh_list():
            file_list.delete(0, tk.END)
            for path in sorted(paths, key=lambda item: str(item).casefold()):
                try:
                    label = str(path.relative_to(self.workspace_root)) if self.workspace_root else str(path)
                except ValueError:
                    label = str(path)
                file_list.insert(tk.END, label)

        def add_files():
            chosen = filedialog.askopenfilenames(parent=dialog, title="ステートファイルを選択（複数可）",
                                                  initialdir=str(self.workspace_root / "history" / "states" if self.workspace_root else Path.cwd()),
                                                  filetypes=[("ステートファイル", "*.txt"), ("すべてのファイル", "*.*")])
            paths.update(Path(name) for name in chosen)
            refresh_list()

        def remove_files():
            ordered = sorted(paths, key=lambda item: str(item).casefold())
            for index in reversed(file_list.curselection()):
                paths.discard(ordered[index])
            refresh_list()

        row = ttk.Frame(body)
        row.pack(fill=tk.X, pady=(8, 12))
        ttk.Button(row, text="＋ ファイルを追加", command=add_files).pack(side=tk.LEFT)
        ttk.Button(row, text="選択を外す", command=remove_files).pack(side=tk.LEFT, padx=6)
        owner_enabled = tk.BooleanVar(value=True)
        core_enabled = tk.BooleanVar(value=False)
        owner_var = tk.StringVar(value="GER")
        core_var = tk.StringVar(value="GER")
        owner_row = ttk.Frame(body)
        owner_row.pack(fill=tk.X, pady=4)
        ttk.Checkbutton(owner_row, text="所有者を変更", variable=owner_enabled).pack(side=tk.LEFT)
        ttk.Label(owner_row, text="owner =", width=15, anchor="e").pack(side=tk.LEFT, padx=(15, 6))
        ttk.Entry(owner_row, textvariable=owner_var, width=12).pack(side=tk.LEFT)
        core_row = ttk.Frame(body)
        core_row.pack(fill=tk.X, pady=4)
        ttk.Checkbutton(core_row, text="中核州を追加", variable=core_enabled).pack(side=tk.LEFT)
        ttk.Label(core_row, text="add_core_of =", width=15, anchor="e").pack(side=tk.LEFT, padx=(15, 6))
        ttk.Entry(core_row, textvariable=core_var, width=12).pack(side=tk.LEFT)
        ttk.Label(body, text="既存の中核州は残し、同じタグは追加しません。開いているタブの未保存内容も一緒に保存し、変更前のファイルはバックアップします。",
                  wraplength=600).pack(anchor="w", pady=(9, 6))

        def apply_changes():
            if not paths:
                messagebox.showerror("ステート一括変更", "ステートファイルを選択してください。", parent=dialog)
                return
            owner = owner_var.get().strip().upper() if owner_enabled.get() else ""
            core = core_var.get().strip().upper() if core_enabled.get() else ""
            if not owner and not core:
                messagebox.showerror("ステート一括変更", "変更する項目を選択してください。", parent=dialog)
                return
            for tag in (owner, core):
                if tag and not re.fullmatch(r"[A-Z][A-Z0-9]{2}", tag):
                    messagebox.showerror("ステート一括変更", "国家タグは英数字3文字で入力してください（例: GER）。", parent=dialog)
                    return
            try:
                staged = self._prepare_workspace_state_bulk(paths, owner, core)
            except (OSError, UnicodeError, ValueError) as exc:
                messagebox.showerror("ステート一括変更", str(exc), parent=dialog)
                return
            if not staged:
                messagebox.showinfo("ステート一括変更", "対象ファイルは既に指定の状態です。", parent=dialog)
                return
            changes = "、".join(item for item in (f"所有者 → {owner}" if owner else "", f"中核州に {core} を追加" if core else "") if item)
            if not messagebox.askyesno("ステート一括変更", f"{len(staged)} ファイルに適用します。\n{changes}\n\n保存前の内容をバックアップします。続行しますか？", parent=dialog):
                return
            try:
                saved = self._write_workspace_state_bulk(staged)
            except (OSError, UnicodeError, ValueError) as exc:
                messagebox.showerror("ステート一括変更", f"途中で保存できませんでした。保存済みファイルはバックアップから戻せます。\n{exc}", parent=dialog)
                return
            dialog.destroy()
            self.set_status(f"ステート {saved} ファイルの所有者・中核州を更新しました")

        footer = ttk.Frame(body)
        footer.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(footer, text="キャンセル", command=dialog.destroy).pack(side=tk.RIGHT)
        ttk.Button(footer, text="変更を適用", command=apply_changes, style="Accent.TButton").pack(side=tk.RIGHT, padx=8)
        refresh_list()

    def _prepare_workspace_state_bulk(self, paths, owner, core):
        staged = []
        for path in sorted(paths, key=lambda item: str(item).casefold()):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".txt":
                raise ValueError(f"通常の .txt ステートファイルを選択してください: {path}")
            raw = path.read_bytes()
            if len(raw) > 5 * 1024 * 1024 or b"\0" in raw:
                raise ValueError(f"テキストとして読み取れません: {path.name}")
            key = os.path.normcase(str(path.resolve()))
            doc = self.code_documents.get(self.code_open_paths.get(key, ""))
            if doc and raw != doc["disk_bytes"]:
                raise ValueError(f"開いてから外部で変更されたファイルがあります。先に読み直してください: {path.name}")
            state_editor = self.embedded_state_editor
            if state_editor:
                loaded = next((item for loaded_path, item in state_editor.states.items()
                               if loaded_path.resolve() == path.resolve()), None)
                if loaded and (loaded["source"] != loaded.get("baseline", loaded["source"])
                               or (state_editor.current_path and state_editor.current_path.resolve() == path.resolve()
                                   and state_editor.dirty)):
                    raise ValueError(f"ステート編集タブに未保存の変更があります。先に保存してください: {path.name}")
            if raw.startswith(b"\xef\xbb\xbf"):
                encoding, disk_content = "utf-8-sig", raw.decode("utf-8-sig")
            else:
                try:
                    encoding, disk_content = "utf-8", raw.decode("utf-8")
                except UnicodeDecodeError:
                    encoding, disk_content = "cp1252", raw.decode("cp1252")
            content = doc["text"].get("1.0", "end-1c") if doc else disk_content
            if doc and "\r\n" in disk_content:
                content = content.replace("\n", "\r\n")
            try:
                changed = patch_state_ownership(content, owner, core)
            except ValueError as exc:
                raise ValueError(f"{path.name}: {exc}") from exc
            if changed != disk_content:
                changed.encode(encoding)
                staged.append((path, raw, encoding, changed, doc))
        return staged

    def _write_workspace_state_bulk(self, staged):
        saved = 0
        for path, original, encoding, content, doc in staged:
            if path.read_bytes() != original:
                raise ValueError(f"保存直前に外部変更を検出しました: {path.name}")
            atomic_write_text(path, content, encoding=encoding, backup=True)
            saved += 1
            if doc:
                text = doc["text"]
                text.delete("1.0", tk.END)
                text.insert("1.0", content.replace("\r\n", "\n").replace("\r", "\n"))
                text.edit_reset()
                text.edit_modified(False)
                doc["disk_bytes"] = content.encode(encoding)
                doc["saved_text"] = content.replace("\r\n", "\n").replace("\r", "\n")
                doc["revision"] += 1
                doc["dirty"] = False
                self._update_code_tab_title(doc)
                self._schedule_code_highlight(str(doc["page"]))
                self._update_line_gutter(doc)
                self._schedule_code_analysis(str(doc["page"]))
            state_editor = self.embedded_state_editor
            if state_editor:
                for loaded_path, item in state_editor.states.items():
                    if loaded_path.resolve() == path.resolve():
                        normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
                        item["source"] = item["baseline"] = normalized
                        item["state_node"] = find_node(parse_script(normalized), "state")
                        item["state"] = item["state_node"].children
                        if state_editor.current_path == loaded_path:
                            state_editor.show_state(loaded_path)
                        else:
                            state_editor.refresh_files()
                        break
        return saved

    def create_workspace_file(self):
        directory = self._workspace_target_directory()
        name = filedialog.asksaveasfilename(
            parent=self, title="新規ファイルを作成", initialdir=str(directory or Path.cwd()),
            initialfile="new_script.txt", defaultextension=".txt",
            filetypes=[("テキスト", "*.txt"), ("ローカライズ", "*.yml"),
                       ("GUI", "*.gui"), ("GFX", "*.gfx"), ("JSON", "*.json"), ("すべて", "*.*")])
        if not name:
            return
        path = Path(name)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                if path.suffix.casefold() in {".yml", ".yaml"}:
                    stream.write(b"\xef\xbb\xbf")
            self.refresh_workspace_tree()
            self.open_workspace_document(path)
            self.set_status(f"ファイルを作成しました: {path.name}")
        except FileExistsError:
            messagebox.showinfo("新規ファイル", "同じ名前のファイルがあるため、既存の内容を開きます。", parent=self)
            self.open_workspace_document(path)
        except OSError as exc:
            messagebox.showerror("新規ファイル", f"作成できませんでした。\n{exc}", parent=self)

    def create_workspace_folder(self):
        directory = self._workspace_target_directory()
        if directory is None:
            messagebox.showinfo("新規フォルダー", "先にMODフォルダーを開いてください。", parent=self)
            return
        name = simpledialog.askstring("新規フォルダー", "フォルダー名", parent=self)
        if not name:
            return
        if Path(name).name != name or name in (".", "..") or any(char in name for char in '<>:"/\\|?*'):
            messagebox.showerror("新規フォルダー", "フォルダー名に使えない文字が含まれています。", parent=self)
            return
        path = directory / name
        if not self._workspace_contains(path):
            messagebox.showerror("新規フォルダー", "MODフォルダーの外には作成できません。", parent=self)
            return
        try:
            path.mkdir()
            self.refresh_workspace_tree()
            self.set_status(f"フォルダーを作成しました: {path.name}")
        except FileExistsError:
            messagebox.showerror("新規フォルダー", "同じ名前がすでにあります。", parent=self)
        except OSError as exc:
            messagebox.showerror("新規フォルダー", f"作成できませんでした。\n{exc}", parent=self)

    def rename_workspace_item(self):
        path = self._workspace_selected_path()
        if path is None or path == self.workspace_root or path.is_symlink() or not self._workspace_contains(path):
            messagebox.showinfo("名前変更", "名前を変更するファイルまたはフォルダーを選択してください。", parent=self)
            return
        state_editor = self.embedded_state_editor
        if state_editor and any(loaded == path or path in loaded.parents for loaded in state_editor.states):
            messagebox.showinfo("名前変更", "ステート編集タブで読み込んでいるファイルです。別のフォルダーに切り替えてから名前を変更してください。", parent=self)
            return
        name = simpledialog.askstring("名前変更", "新しい名前", initialvalue=path.name, parent=self)
        if not name or name == path.name:
            return
        if Path(name).name != name or name in (".", "..") or any(char in name for char in '<>:"/\\|?*'):
            messagebox.showerror("名前変更", "名前に使えない文字が含まれています。", parent=self)
            return
        new_path = path.with_name(name)
        if not self._workspace_contains(new_path):
            return
        if new_path.exists():
            messagebox.showerror("名前変更", "同じ名前のファイルまたはフォルダーが既にあります。", parent=self)
            return
        try:
            path.rename(new_path)
            for doc in self.code_documents.values():
                if doc["path"] and (doc["path"] == path or path in doc["path"].parents):
                    updated = new_path if doc["path"] == path else new_path / doc["path"].relative_to(path)
                    self.code_open_paths.pop(doc["key"], None)
                    doc["path"], doc["key"] = updated, os.path.normcase(str(updated))
                    self.code_open_paths[doc["key"]] = str(doc["page"])
            self._refresh_code_tab_titles()
            self._on_workspace_editor_tab_changed()
            self.refresh_workspace_tree()
            self.set_status(f"名前を変更しました: {new_path.name}")
        except OSError as exc:
            messagebox.showerror("名前変更", f"変更できませんでした。\n{exc}", parent=self)

    def delete_workspace_item(self):
        path = self._workspace_selected_path()
        if path is None or path == self.workspace_root or path.is_symlink() or not self._workspace_contains(path):
            messagebox.showinfo("削除", "削除するファイルまたはフォルダーを選択してください。", parent=self)
            return
        if any(doc["path"] and (Path(doc["path"]) == path or path in Path(doc["path"]).parents) for doc in self.code_documents.values()):
            messagebox.showwarning("削除", "このファイルまたはフォルダー内のファイルが開いています。先にエディタータブを閉じてください。", parent=self)
            return
        kind = "フォルダーとその中身" if path.is_dir() else "ファイル"
        if not messagebox.askyesno("削除の確認", f"{kind}「{path.name}」を削除しますか？", parent=self):
            return
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            self.refresh_workspace_tree()
            self.set_status(f"削除しました: {path.name}")
        except OSError as exc:
            messagebox.showerror("削除", f"削除できませんでした。\n{exc}", parent=self)

    def _confirm_workspace_documents(self):
        dirty_docs = [doc for doc in self.code_documents.values() if doc["dirty"]]
        if not dirty_docs:
            return True
        names = "\n".join(f"・{self._code_document_name(doc)}" for doc in dirty_docs[:8])
        if len(dirty_docs) > 8:
            names += f"\n…ほか {len(dirty_docs) - 8} 件"
        answer = messagebox.askyesnocancel("未保存のコード", f"未保存のファイルがあります。\n{names}\n\n保存して続行しますか？", parent=self)
        if answer is None:
            return False
        if answer:
            for doc in dirty_docs:
                page = doc["page"]
                self.workspace_editor_notebook.select(page)
                if not self._save_code_document(doc):
                    return False
        return True

    def open_workspace_document(self, path):
        path = Path(path)
        if path.is_symlink() or not path.is_file():
            messagebox.showerror("ファイルを開く", "通常のテキストファイルを選択してください。", parent=self)
            return
        path = path.resolve()
        if self.workspace_root is None:
            self.workspace_root = path.parent
            self.workspace_root_label.configure(text=str(self.workspace_root))
            self.refresh_workspace_tree()
        key = os.path.normcase(str(path))
        if key in self.code_open_paths:
            self.workspace_editor_notebook.select(self.code_open_paths[key])
            self.notebook.select(self.tab_workspace)
            return self.code_documents[self.code_open_paths[key]]
        try:
            if path.stat().st_size > 5 * 1024 * 1024:
                raise ValueError("5 MBを超えるファイルはエディターで開けません。")
            raw = path.read_bytes()
            if b"\0" in raw:
                raise ValueError("バイナリファイルはエディターで開けません。")
            if raw.startswith(b"\xef\xbb\xbf"):
                encoding, content = "utf-8-sig", raw.decode("utf-8-sig")
            else:
                try:
                    encoding, content = "utf-8", raw.decode("utf-8")
                except UnicodeDecodeError:
                    encoding, content = "cp1252", raw.decode("cp1252")
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("ファイルを開く", f"読み込めませんでした。\n{exc}", parent=self)
            return

        return self._create_code_document(path, content, encoding, raw)

    @staticmethod
    def _code_document_name(doc):
        return Path(doc["path"]).name if doc["path"] else doc["name"]

    def new_untitled_code_document(self):
        self._untitled_number += 1
        return self._create_code_document(None, "", "utf-8", b"", f"Untitled-{self._untitled_number}.txt")

    def _create_code_document(self, path, content, encoding, raw, name=None):
        key = os.path.normcase(str(path)) if path else None
        if str(self.workspace_welcome) in self.workspace_editor_notebook.tabs():
            self.workspace_editor_notebook.forget(self.workspace_welcome)
        page = ttk.Frame(self.workspace_editor_notebook)
        self.workspace_editor_notebook.add(page, text=path.name if path else name)
        editor_row = ttk.Frame(page)
        editor_row.pack(fill=tk.BOTH, expand=True)
        gutter = tk.Canvas(editor_row, width=48, highlightthickness=0, bd=0)
        gutter.pack(side=tk.LEFT, fill=tk.Y)
        text_frame = ttk.Frame(editor_row)
        text_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        text = tk.Text(text_frame, wrap=tk.NONE, undo=True, maxundo=-1, font=("Consolas", 11),
                       padx=8, pady=7, tabs=("4c",), relief=tk.FLAT, insertwidth=2)
        ybar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL)
        xbar = ttk.Scrollbar(page, orient=tk.HORIZONTAL)
        text.configure(yscrollcommand=lambda first, last, doc_id=str(page): self._code_yview_changed(doc_id, first, last),
                       xscrollcommand=xbar.set)
        ybar.configure(command=text.yview)
        xbar.configure(command=text.xview)
        ybar.pack(side=tk.RIGHT, fill=tk.Y)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        xbar.pack(side=tk.BOTTOM, fill=tk.X)
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        text.insert("1.0", content)
        text.edit_reset()
        text.edit_modified(False)

        doc_id = str(page)
        doc = {"page": page, "path": path, "text": text, "gutter": gutter, "ybar": ybar,
               "encoding": encoding, "dirty": path is None, "key": key, "disk_bytes": raw, "font_size": 11,
               "name": name or path.name, "saved_text": content, "revision": 0,
               "newline": "\r\n" if b"\r\n" in raw else "\n", "analysis": None}
        self.code_documents[doc_id] = doc
        if key is not None:
            self.code_open_paths[key] = doc_id
        self._refresh_code_tab_titles()
        text.bind("<<Modified>>", lambda _event, current=doc_id: self._on_code_document_modified(current))
        text.bind("<KeyRelease>", lambda _event, current=doc_id: self._on_code_editor_activity(current))
        text.bind("<ButtonRelease-1>", lambda _event, current=doc_id: self._update_code_cursor_status(current))
        text.bind("<Configure>", lambda _event, current=doc_id: self._schedule_code_highlight(current))
        text.bind("<Tab>", lambda event, current=doc_id: self._expand_code_snippet(event, current))
        text.bind("<Return>", lambda event, current=doc_id: self._expand_code_snippet(event, current, allow_newline=True))
        text.bind("<Shift-Tab>", lambda _event, current=doc_id: self.indent_code(current, True))
        text.bind("<Control-f>", lambda _event: self.show_code_find())
        text.bind("<Control-h>", lambda _event: self.show_code_find(replace=True))
        text.bind("<F3>", lambda _event: self.find_code_next())
        text.bind("<Shift-F3>", lambda _event: self.find_code_next(backwards=True))
        text.bind("<Escape>", lambda _event: self.hide_code_find())
        text.bind("<Control-a>", lambda _event, w=text: self.select_all_code(w))
        text.bind("<Control-z>", lambda _event: self.code_history(False))
        text.bind("<Control-y>", lambda _event: self.code_history(True))
        text.bind("<Control-n>", lambda _event: self._code_action(self.new_untitled_code_document))
        text.bind("<Control-s>", self.context_save)
        text.bind("<Control-o>", self.context_open)
        text.bind("<Control-w>", lambda _event: self._code_action(self.close_active_code_document))
        text.bind("<Control-Shift-S>", lambda _event: self._code_action(self.save_code_document_as))
        text.bind("<Control-space>", self.show_code_completion)
        text.bind("<Control-p>", self.show_workspace_quick_open)
        text.bind("<Control-Shift-P>", self.show_editor_command_palette)
        text.bind("<Control-Shift-F>", self.show_workspace_search)
        text.bind("<Control-slash>", lambda _event: self._code_action(self.toggle_code_comment))
        text.bind("<Control-d>", lambda _event: self.duplicate_code_lines())
        text.bind("<Alt-Up>", lambda _event: self.move_code_lines(-1))
        text.bind("<Alt-Down>", lambda _event: self.move_code_lines(1))
        text.bind("<Control-g>", lambda _event: self._code_action(self.goto_code_line))
        text.bind("<Control-b>", lambda _event: self._code_action(self.toggle_code_explorer))
        text.bind("<Control-Tab>", lambda _event: self.cycle_code_tab(1))
        text.bind("<Control-Shift-Tab>", lambda _event: self.cycle_code_tab(-1))
        text.bind("<Control-MouseWheel>", lambda event: self._code_action(lambda: self.resize_code_font(1 if event.delta > 0 else -1)))
        text.bind("<BackSpace>", lambda event, current=doc_id: self._code_delete_pair(event, current))
        text.bind("<F8>", lambda _event: self.goto_next_code_problem())
        text.bind("<KeyPress>", lambda event, current=doc_id: self._code_pair_key(event, current))
        text.bind("<Button-3>", self.show_code_editor_menu)
        gutter.bind("<Button-1>", lambda event, current=doc_id: self.toggle_code_fold(current, event.y))
        text.configure(tabs=(text.tk.call("font", "measure", text.cget("font"), "    "),))
        gutter.configure(bg="#101820")
        self._apply_code_syntax_colors(doc)
        self.workspace_editor_notebook.select(page)
        self.notebook.select(self.tab_workspace)
        self._update_line_gutter(doc)
        self._schedule_code_highlight(doc_id)
        self._update_code_cursor_status(doc_id)
        self._schedule_code_analysis(doc_id)
        text.focus_set()
        return doc

    @staticmethod
    def _code_action(action):
        action()
        return "break"

    def _refresh_code_editor_controls(self):
        if not hasattr(self, "code_save_button"):
            return
        doc = self._active_code_document()
        enabled = tk.NORMAL if doc else tk.DISABLED
        self.code_save_button.configure(state=enabled, text="保存先を選ぶ…" if doc and doc["path"] is None else "保存  Ctrl+S")
        self.code_close_button.configure(state=enabled)
        self.code_undo_button.configure(state=tk.DISABLED)
        self.code_redo_button.configure(state=tk.DISABLED)
        if doc:
            text = doc["text"]
            self.code_wrap_var.set(text.cget("wrap") != "none")
            try:
                self.code_undo_button.configure(state=tk.NORMAL if text.tk.getboolean(text.edit("canundo")) else tk.DISABLED)
                self.code_redo_button.configure(state=tk.NORMAL if text.tk.getboolean(text.edit("canredo")) else tk.DISABLED)
            except tk.TclError:
                pass

    def toggle_code_explorer(self):
        split, explorer = self.workspace_split, self.workspace_explorer
        if str(explorer) in split.panes():
            split.forget(explorer)
        else:
            split.insert(1, explorer, weight=1)
        doc = self._active_code_document()
        if doc:
            doc["text"].focus_set()

    def cycle_code_tab(self, direction):
        notebook = self.workspace_editor_notebook
        tabs = list(notebook.tabs())
        if tabs:
            current = tabs.index(notebook.select()) if notebook.select() in tabs else 0
            target = tabs[(current + direction) % len(tabs)]
            notebook.select(target)
            doc = self.code_documents.get(target)
            if doc:
                doc["text"].focus_set()
        return "break"

    def insert_code_template(self, command):
        doc = self._active_code_document() or self.new_untitled_code_document()
        snippets = self._workspace_snippets(unique_focus_id=command in {"/nft", "/loc"})
        if command not in snippets:
            return
        text = doc["text"]
        text.edit_separator()
        if text.tag_ranges("sel"):
            text.mark_set("insert", "sel.first")
            text.delete("sel.first", "sel.last")
        prefix = text.get("insert linestart", "insert")
        indent = re.match(r"[ \t]*", prefix).group()
        snippet = snippets[command].replace("\n", "\n" + indent)
        if prefix.strip():
            snippet = "\n" + indent + snippet
        if text.get("insert", "insert lineend").strip():
            snippet += "\n" + indent
        text.insert("insert", snippet)
        text.edit_separator()
        self._on_code_document_modified(str(doc["page"]))
        text.see("insert")
        text.focus_set()

    def _theme_editor_list(self, listing):
        style = ttk.Style(self)
        listing.configure(background=style.lookup("Treeview", "background"),
                          foreground=style.lookup("Treeview", "foreground"),
                          selectbackground=style.lookup("Treeview", "background", ("selected",)),
                          selectforeground=style.lookup("Treeview", "foreground", ("selected",)),
                          highlightthickness=0, relief=tk.FLAT)

    def _editor_commands(self):
        return [
            ("新しい仮TXT", self.new_untitled_code_document, "Ctrl+N"),
            ("元に戻す", lambda: self.code_history(False), "Ctrl+Z"),
            ("やり直す", lambda: self.code_history(True), "Ctrl+Y"),
            ("すべて保存", self.save_all_code_documents, ""),
            ("ファイルを探す", self.show_workspace_quick_open, "Ctrl+P"),
            ("ファイル一覧を表示／隠す", self.toggle_code_explorer, "Ctrl+B"),
            ("MOD内の文字列を検索", self.show_workspace_search, "Ctrl+Shift+F"),
            ("HOI4入力補完", self.show_code_completion, "Ctrl+Space"),
            ("行へ移動", self.goto_code_line, "Ctrl+G"),
            ("選択行を複製", self.duplicate_code_lines, "Ctrl+D"),
            ("選択行を上へ移動", lambda: self.move_code_lines(-1), "Alt+↑"),
            ("選択行を下へ移動", lambda: self.move_code_lines(1), "Alt+↓"),
            ("コメントを切り替え", self.toggle_code_comment, "Ctrl+/"),
            ("ブロックのインデントを整形", self.format_code_indentation, ""),
            ("ブロックを折りたたむ／展開", self.fold_selected_code_block, ""),
            ("折りたたみをすべて解除", self.unfold_all_code, ""),
            ("アウトライン・問題パネル", self.toggle_code_inspector, ""),
            ("次の問題へ移動", self.goto_next_code_problem, "F8"),
            ("折り返しを切り替え", self.toggle_code_wrap, ""),
            ("文字を大きく", lambda: self.resize_code_font(1), ""),
            ("文字を小さく", lambda: self.resize_code_font(-1), ""),
            ("州の所有者・中核州を一括変更", self.show_workspace_state_bulk_editor, ""),
        ]

    def show_editor_command_palette(self, _event=None):
        window = tk.Toplevel(self)
        window.title("コマンドパレット")
        window.geometry("620x400")
        window.transient(self)
        query = tk.StringVar()
        entry = ttk.Entry(window, textvariable=query, font=("Yu Gothic UI", 12))
        entry.pack(fill=tk.X, padx=14, pady=14)
        listing = tk.Listbox(window, font=("Yu Gothic UI", 11), exportselection=False)
        self._theme_editor_list(listing)
        listing.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))
        commands, filtered = self._editor_commands(), []
        def refresh(*_args):
            filtered[:] = [item for item in commands if query.get().casefold() in (item[0] + item[2]).casefold()]
            listing.delete(0, tk.END)
            for label, _action, shortcut in filtered:
                listing.insert(tk.END, label + ("    " + shortcut if shortcut else ""))
            if filtered:
                listing.selection_set(0)
        def execute(_event=None):
            selected = listing.curselection()
            if selected:
                action = filtered[selected[0]][1]
                window.destroy()
                self.after_idle(action)
            return "break"
        query.trace_add("write", refresh)
        entry.bind("<Return>", execute)
        entry.bind("<Down>", lambda _e: self._code_action(listing.focus_set))
        listing.bind("<Return>", execute)
        listing.bind("<Double-1>", execute)
        window.bind("<Escape>", lambda _e: window.destroy())
        refresh()
        entry.focus_set()
        return "break"

    def show_code_editor_menu(self, event):
        menu = tk.Menu(self, tearoff=False)
        for label, action in (("元に戻す", lambda: self.code_history(False)),
                              ("やり直す", lambda: self.code_history(True)),
                              ("切り取り", lambda: event.widget.event_generate("<<Cut>>")),
                              ("コピー", lambda: event.widget.event_generate("<<Copy>>")),
                              ("貼り付け", lambda: event.widget.event_generate("<<Paste>>")),
                              ("HOI4入力補完", self.show_code_completion),
                              ("コメント切替", self.toggle_code_comment),
                              ("行を複製", self.duplicate_code_lines),
                              ("インデント整形", self.format_code_indentation)):
            menu.add_command(label=label, command=action)
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def _schedule_code_analysis(self, doc_id):
        pending = self._analysis_jobs.pop(doc_id, None)
        if pending:
            self.after_cancel(pending)
        self._analysis_jobs[doc_id] = self.after(450, lambda: self._analyze_code_document(doc_id))

    def _analyze_code_document(self, doc_id):
        pending = self._analysis_jobs.pop(doc_id, None)
        if pending:
            self.after_cancel(pending)
        doc = self.code_documents.get(doc_id)
        if not doc:
            return
        source = doc["text"].get("1.0", "end-1c")
        suffix = Path(doc["path"] or doc["name"]).suffix.lower()
        if len(source) > 500_000 or suffix not in {".txt", ".gui", ".gfx", ".asset", ".mod", ".map", ".cwt"}:
            doc["analysis"] = {"pairs": {}, "outline": [], "problems": []}
            doc["analysis_note"] = "基本構文チェックの対象外（対応するスクリプトは50万文字まで）"
        else:
            doc["analysis"] = inspect_hoi4_script(source)
            doc["analysis_note"] = ""
        doc["analysis_revision"] = doc["revision"]
        if self._active_code_document() is doc:
            self._refresh_code_inspector(doc)
        self._highlight_code_cursor(doc)
        self._update_line_gutter(doc)

    def _refresh_code_inspector(self, doc):
        if not hasattr(self, "code_outline"):
            return
        self.code_outline.delete(*self.code_outline.get_children())
        self.code_problems.delete(*self.code_problems.get_children())
        self._outline_locations, self._problem_locations = {}, {}
        data = doc.get("analysis") if doc else None
        if not data:
            self.workspace_inspector.tab(self.code_problems_page, text="問題  ·  解析待ち" if doc else "問題  0")
            return
        parents = {}
        for block in data["outline"][:2000]:
            parent = parents.get(block["depth"] - 1, "")
            iid = self.code_outline.insert(parent, "end", text=f"{block['label']}    :{block['line']}", open=block["depth"] < 1)
            parents[block["depth"]] = iid
            self._outline_locations[iid] = block
        for line, col, message in data["problems"][:1000]:
            iid = self.code_problems.insert("", "end", values=(line, message))
            self._problem_locations[iid] = (line, col)
        if doc.get("analysis_note"):
            self.code_problems.insert("", "end", values=("—", doc["analysis_note"]))
        elif not data["problems"]:
            self.code_problems.insert("", "end", values=("✓", "波括弧・引用符・同一ファイル内のNF／イベントIDに問題は見つかりません"))
        self.workspace_inspector.tab(self.code_problems_page, text=f"問題  {len(data['problems'])}")
        text = doc["text"]
        text.tag_remove("code_problem", "1.0", tk.END)
        for line, col, _message in data["problems"][:1000]:
            text.tag_add("code_problem", f"{line}.{col - 1}", f"{line}.end")

    def _goto_code_position(self, doc, line, column=1):
        self.workspace_editor_notebook.select(doc["page"])
        text = doc["text"]
        for tag in text.tag_names():
            if tag.startswith("fold_"):
                text.tag_delete(tag)
        text.mark_set("insert", f"{line}.{max(0, column - 1)}")
        text.see("insert")
        text.focus_set()
        self._update_code_cursor_status(str(doc["page"]))

    def goto_code_outline(self, _event=None):
        selected = self.code_outline.selection()
        doc = self._active_code_document()
        if selected and doc and selected[0] in self._outline_locations:
            self._goto_code_position(doc, self._outline_locations[selected[0]]["line"])
        return "break"

    def goto_code_problem(self, _event=None):
        selected = self.code_problems.selection()
        doc = self._active_code_document()
        if selected and doc and selected[0] in self._problem_locations:
            self._goto_code_position(doc, *self._problem_locations[selected[0]])
        return "break"

    def goto_next_code_problem(self):
        doc = self._active_code_document()
        if doc:
            self._analyze_code_document(str(doc["page"]))
            problems = doc["analysis"]["problems"]
            if problems:
                line = int(doc["text"].index("insert").split(".")[0])
                target = next((item for item in problems if item[0] > line), problems[0])
                self._goto_code_position(doc, *target[:2])
        return "break"

    def toggle_code_inspector(self):
        if str(self.workspace_inspector) in self.workspace_editor_split.panes():
            self.workspace_editor_split.forget(self.workspace_inspector)
        else:
            self.workspace_editor_split.add(self.workspace_inspector, weight=1)

    def _highlight_code_cursor(self, doc):
        text = doc["text"]
        text.tag_remove("current_line", "1.0", tk.END)
        text.tag_add("current_line", "insert linestart", "insert lineend+1c")
        text.tag_lower("current_line")
        text.tag_remove("matching_brace", "1.0", tk.END)
        if doc.get("analysis_revision") != doc["revision"]:
            return
        offset = int(text.count("1.0", "insert", "chars")[0]) if text.compare("insert", ">", "1.0") else 0
        pairs = (doc.get("analysis") or {}).get("pairs", {})
        position = offset if offset in pairs else offset - 1
        if position in pairs:
            for index in (position, pairs[position]):
                text.tag_add("matching_brace", f"1.0+{index}c", f"1.0+{index + 1}c")
            text.tag_raise("matching_brace")
        text.tag_raise("sel")

    def _code_pair_key(self, event, doc_id):
        if not self.code_auto_pairs_var.get():
            return None
        if event.state & 0x0c or event.char not in {'{', '}', '"'}:
            return None
        doc = self.code_documents.get(doc_id)
        if not doc:
            return None
        text = doc["text"]
        prefix = text.get("insert linestart", "insert")
        stripped = re.sub(r'"(?:\\.|[^"\\])*"', "", prefix)
        if "#" in stripped or prefix.endswith("\\"):
            return None
        if event.char in {'}', '"'} and text.get("insert", "insert+1c") == event.char:
            text.mark_set("insert", "insert+1c")
            return "break"
        if '"' in stripped:
            return None
        if event.char in {'{', '"'}:
            closing = '}' if event.char == '{' else '"'
            selection = text.get("sel.first", "sel.last") if text.tag_ranges("sel") else ""
            text.edit_separator()
            if selection:
                text.delete("sel.first", "sel.last")
            text.insert("insert", event.char + selection + closing)
            text.mark_set("insert", "insert-1c")
            text.edit_separator()
            return "break"
        return None

    def _code_delete_pair(self, event, doc_id):
        doc = self.code_documents.get(doc_id)
        if not doc or not self.code_auto_pairs_var.get() or event.state & 0x0c:
            return None
        text = doc["text"]
        if text.tag_ranges("sel") or not text.compare("insert", ">", "1.0"):
            return None
        pair = text.get("insert-1c", "insert+1c")
        if pair not in {"{}", '""'}:
            return None
        text.edit_separator()
        text.delete("insert-1c", "insert+1c")
        text.edit_separator()
        return "break"

    def duplicate_code_lines(self):
        doc = self._active_code_document()
        if doc:
            text = doc["text"]
            first, last = self._selected_code_lines(text)
            content = text.get(f"{first}.0", f"{last}.end")
            text.edit_separator()
            text.insert(f"{last}.end", "\n" + content)
            text.edit_separator()
            text.mark_set("insert", f"{last + 1}.0")
            text.see("insert")
        return "break"

    def move_code_lines(self, direction):
        doc = self._active_code_document()
        if not doc:
            return "break"
        text = doc["text"]
        first, last = self._selected_code_lines(text)
        maximum = int(text.index("end-1c").split(".")[0])
        if (direction < 0 and first == 1) or (direction > 0 and last == maximum):
            return "break"
        start, end = (first - 1, last) if direction < 0 else (first, last + 1)
        lines = text.get(f"{start}.0", f"{end}.end").split("\n")
        lines = lines[1:] + lines[:1] if direction < 0 else lines[-1:] + lines[:-1]
        text.edit_separator()
        text.replace(f"{start}.0", f"{end}.end", "\n".join(lines))
        text.edit_separator()
        text.tag_remove("sel", "1.0", tk.END)
        text.tag_add("sel", f"{first + direction}.0", f"{last + direction}.end")
        text.mark_set("insert", f"{first + direction}.0")
        text.see("insert")
        return "break"

    def format_code_indentation(self):
        doc = self._active_code_document()
        if not doc:
            return
        text = doc["text"]
        source = text.get("1.0", "end-1c")
        if Path(doc["path"] or doc["name"]).suffix.lower() not in {".txt", ".gui", ".gfx", ".asset", ".mod"}:
            self.set_status("インデント整形はHOI4スクリプトで利用できます")
            return
        info = inspect_hoi4_script(source)
        if any("ID " not in problem[2] for problem in info["problems"]):
            self.set_status("先に波括弧・引用符の問題を修正してください")
            return
        depth, offset, lines = 0, 0, []
        for line in source.split("\n"):
            stripped = line.lstrip()
            first_pos = offset + len(line) - len(stripped)
            is_close = first_pos in info["pairs"] and info["pairs"][first_pos] < first_pos
            # Keep continuation lines of quoted strings exactly as written.
            lines.append("    " * max(0, depth - int(is_close)) + stripped if stripped else "")
            for position in range(offset, offset + len(line)):
                if position in info["pairs"]:
                    depth += 1 if info["pairs"][position] > position else -1
            offset += len(line) + 1
        if any("\n" in match.group() for match in re.finditer(r'"(?:\\.|[^"\\])*"', source)):
            self.set_status("複数行の文字列を含むため整形を見送りました")
            return
        result = "\n".join(lines)
        if result != source:
            cursor = text.index("insert")
            text.edit_separator()
            text.replace("1.0", "end-1c", result)
            text.edit_separator()
            text.mark_set("insert", cursor)
        self.set_status("インデントを整形しました（Ctrl+Zで戻せます）")

    def toggle_code_fold(self, doc_id, y):
        doc = self.code_documents.get(doc_id)
        if doc:
            line = int(doc["text"].index(f"@0,{y}").split(".")[0])
            self._fold_code_at_line(doc, line)

    def fold_selected_code_block(self):
        doc = self._active_code_document()
        if doc:
            self._fold_code_at_line(doc, int(doc["text"].index("insert").split(".")[0]))

    def _fold_code_at_line(self, doc, line):
        self._analyze_code_document(str(doc["page"]))
        candidates = [block for block in doc["analysis"]["outline"] if block["line"] <= line < block["end_line"]]
        if not candidates:
            return
        block = min(candidates, key=lambda item: item["end"] - item["start"])
        text, tag = doc["text"], f"fold_{block['line']}"
        if text.tag_ranges(tag):
            text.tag_delete(tag)
        else:
            text.tag_configure(tag, elide=True)
            text.tag_add(tag, f"{block['line'] + 1}.0", f"{block['end_line']}.0")
            text.mark_set("insert", f"{block['line']}.end")
        self._update_line_gutter(doc)

    def unfold_all_code(self):
        doc = self._active_code_document()
        if doc:
            for tag in doc["text"].tag_names():
                if tag.startswith("fold_"):
                    doc["text"].tag_delete(tag)
            self._update_line_gutter(doc)

    def _dismiss_code_completion(self, _event=None):
        if self._completion_window is not None:
            try:
                self._completion_window.destroy()
            except tk.TclError:
                pass
            self._completion_window = None
        return "break"

    def show_code_completion(self, _event=None):
        doc = self._active_code_document()
        if not doc:
            return "break"
        self._dismiss_code_completion()
        text = doc["text"]
        prefix_match = re.search(r"[/A-Za-z0-9_.]*$", text.get("insert linestart", "insert"))
        prefix = prefix_match.group()
        candidates = dict(HOI4_COMPLETIONS)
        candidates.update({key: "コード雛形を展開" for key in self._workspace_snippets(False)})
        for word in set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_.]{2,}\b", text.get("1.0", "end-1c")[:500_000])):
            candidates.setdefault(word, "このファイル内の識別子")
        choices = sorted(key for key in candidates if key.casefold().startswith(prefix.casefold()))[:100]
        if not choices:
            self.set_status("一致する補完候補がありません")
            return "break"
        window = self._completion_window = tk.Toplevel(self)
        window.title("HOI4 入力補完")
        window.transient(self)
        box = text.bbox("insert") or (0, 0, 0, 20)
        x = min(text.winfo_rootx() + box[0], self.winfo_screenwidth() - 450)
        y = min(text.winfo_rooty() + box[1] + box[3], self.winfo_screenheight() - 320)
        window.geometry(f"430x270+{max(0, x)}+{max(0, y)}")
        listing = tk.Listbox(window, font=("Consolas", 11), exportselection=False)
        self._theme_editor_list(listing)
        listing.pack(fill=tk.BOTH, expand=True)
        description = tk.StringVar(value=candidates[choices[0]])
        ttk.Label(window, textvariable=description, padding=8).pack(fill=tk.X)
        for key in choices:
            listing.insert(tk.END, key)
        listing.selection_set(0)
        listing.bind("<<ListboxSelect>>", lambda _e: description.set(candidates[choices[listing.curselection()[0]]]) if listing.curselection() else None)
        revision, cursor = doc["revision"], text.index("insert")
        def accept(_event=None):
            if listing.curselection() and revision == doc["revision"]:
                choice = choices[listing.curselection()[0]]
                insertion = self._workspace_snippets(unique_focus_id=choice in {"/nft", "/loc"}).get(choice, choice)
                indent = re.match(r"[ \t]*", text.get("insert linestart", "insert")).group()
                text.edit_separator()
                text.replace(f"{cursor}-{len(prefix)}c", cursor, insertion.replace("\n", "\n" + indent))
                text.edit_separator()
            self._dismiss_code_completion()
            text.focus_set()
            return "break"
        listing.bind("<Return>", accept)
        listing.bind("<Tab>", accept)
        listing.bind("<Double-1>", accept)
        window.bind("<Escape>", lambda _e: (self._dismiss_code_completion(), text.focus_set()))
        listing.focus_set()
        return "break"

    def select_all_code(self, text):
        text.tag_add("sel", "1.0", "end-1c")
        text.mark_set("insert", "end-1c")
        return "break"

    def code_history(self, redo=False):
        doc = self._active_code_document()
        if doc:
            try:
                doc["text"].edit_redo() if redo else doc["text"].edit_undo()
            except tk.TclError:
                self.set_status("これ以上戻せる編集履歴はありません")
            self._on_code_document_modified(str(doc["page"]))
            self._refresh_code_editor_controls()
            doc["text"].focus_set()
        return "break"

    def save_all_code_documents(self):
        saved = 0
        for doc in self.code_documents.values():
            if doc["dirty"]:
                if not self._save_code_document(doc):
                    return
                saved += 1
        self.set_status(f"{saved} ファイルを保存しました")

    def _selected_code_lines(self, text):
        if text.tag_ranges("sel"):
            start = text.index("sel.first")
            end = text.index("sel.last")
            first, last = int(start.split(".")[0]), int(end.split(".")[0])
            if end.endswith(".0") and last > first:
                last -= 1
            return first, last
        line = int(text.index("insert").split(".")[0])
        return line, line

    def indent_code(self, doc_id, remove=False):
        doc = self.code_documents.get(doc_id)
        if not doc:
            return "break"
        text = doc["text"]
        first, last = self._selected_code_lines(text)
        selected = bool(text.tag_ranges("sel"))
        text.edit_separator()
        for line in range(first, last + 1):
            if remove:
                content = text.get(f"{line}.0", f"{line}.end")
                count = 1 if content.startswith("\t") else min(4, len(content) - len(content.lstrip(" ")))
                text.delete(f"{line}.0", f"{line}.{count}")
            else:
                text.insert(f"{line}.0", "    ")
        text.edit_separator()
        if selected:
            text.tag_add("sel", f"{first}.0", f"{last}.end")
        return "break"

    def toggle_code_comment(self):
        doc = self._active_code_document()
        if not doc:
            return
        text = doc["text"]
        first, last = self._selected_code_lines(text)
        lines = [(line, text.get(f"{line}.0", f"{line}.end")) for line in range(first, last + 1)]
        nonempty = [value for _, value in lines if value.strip()]
        remove = bool(nonempty) and all(value.lstrip().startswith("#") for value in nonempty)
        text.edit_separator()
        for line, value in lines:
            if not value.strip():
                continue
            col = len(value) - len(value.lstrip())
            if remove:
                count = 2 if value[col:].startswith("# ") else 1
                text.delete(f"{line}.{col}", f"{line}.{col + count}")
            else:
                text.insert(f"{line}.{col}", "# ")
        text.edit_separator()
        text.focus_set()

    def toggle_code_wrap(self):
        doc = self._active_code_document()
        if doc:
            text = doc["text"]
            text.configure(wrap=tk.WORD if text.cget("wrap") == "none" else tk.NONE)
            self._schedule_code_highlight(str(doc["page"]))
            self._refresh_code_editor_controls()

    def resize_code_font(self, delta):
        doc = self._active_code_document()
        if doc:
            doc["font_size"] = max(8, min(26, doc["font_size"] + delta))
            doc["text"].configure(font=("Consolas", doc["font_size"]))
            doc["text"].configure(tabs=(doc["text"].tk.call("font", "measure", doc["text"].cget("font"), "    "),))
            self._update_line_gutter(doc)

    def goto_code_line(self):
        doc = self._active_code_document()
        if doc:
            text = doc["text"]
            maximum = int(text.index("end-1c").split(".")[0])
            line = simpledialog.askinteger("行へ移動", f"行番号（1～{maximum}）", minvalue=1, maxvalue=maximum, parent=self)
            if line is not None:
                text.mark_set("insert", f"{line}.0")
                text.see("insert")
                text.focus_set()

    def show_code_find(self, replace=False):
        doc = self._active_code_document()
        if doc:
            text = doc["text"]
            if text.tag_ranges("sel"):
                selection = text.get("sel.first", "sel.last")
                if "\n" not in selection:
                    self.code_find_var.set(selection)
            self.code_find_panel.pack(fill=tk.X, before=self.workspace_split)
            self.code_find_visible = True
            self.code_replace_visible_var.set(replace)
            self._toggle_code_replace_row()
            self._refresh_code_find()
            self.code_find_entry.focus_set()
            self.code_find_entry.selection_range(0, tk.END)
        return "break"

    def hide_code_find(self):
        self.code_find_visible = False
        if self._code_find_job:
            self.after_cancel(self._code_find_job)
            self._code_find_job = None
        self.code_find_panel.pack_forget()
        for doc in self.code_documents.values():
            doc["text"].tag_remove("search_hit", "1.0", tk.END)
            doc["text"].tag_remove("search_all", "1.0", tk.END)
        doc = self._active_code_document()
        if doc:
            doc["text"].focus_set()
        return "break"

    def _toggle_code_replace_row(self):
        if self.code_replace_visible_var.get():
            self.code_replace_row.grid()
        else:
            self.code_replace_row.grid_remove()

    def _queue_code_find(self, *_args):
        if not self.code_find_visible:
            return
        if self._code_find_job:
            self.after_cancel(self._code_find_job)
        self._code_find_job = self.after(160, self._refresh_code_find)

    def _refresh_code_find(self, force=False):
        if self._code_find_job:
            self.after_cancel(self._code_find_job)
            self._code_find_job = None
        doc = self._active_code_document()
        if not self.code_find_visible or not doc:
            return None
        text = doc["text"]
        signature = (self.code_find_var.get(), self.code_find_case.get(), self.code_find_word.get(), doc["revision"])
        cache = doc.get("find_cache")
        if force or not cache or cache["signature"] != signature:
            if cache and cache["current"] is not None:
                text.tag_remove("sel", "1.0", tk.END)
            spans, limited = editor_search_spans(text.get("1.0", "end-1c"), *signature[:3])
            cache = doc["find_cache"] = {"signature": signature, "spans": spans, "limited": limited, "current": None}
        text.tag_remove("search_all", "1.0", tk.END)
        text.tag_remove("search_hit", "1.0", tk.END)
        ranges = [f"1.0+{offset}c" for span in cache["spans"] for offset in span]
        if ranges:
            text.tag_add("search_all", *ranges)
            current = cache["current"]
            if current is not None and current < len(cache["spans"]):
                start, end = cache["spans"][current]
                text.tag_add("search_hit", f"1.0+{start}c", f"1.0+{end}c")
        self._update_code_find_count(cache)
        return cache

    def _update_code_find_count(self, cache):
        spans = cache["spans"]
        current = cache["current"]
        total = f"{len(spans):,}" + ("+" if cache["limited"] else "")
        self.code_find_count_var.set("検索語を入力" if not self.code_find_var.get() else
                                     f"{current + 1} / {total} 件" if current is not None else f"{total} 件一致")

    def find_code_next(self, backwards=False):
        doc = self._active_code_document()
        if not doc:
            return "break"
        if not self.code_find_visible:
            self.show_code_find()
        cache = self._refresh_code_find()
        if not cache or not cache["spans"]:
            return "break"
        text = doc["text"]
        spans = cache["spans"]
        offset = int(text.count("1.0", "insert", "chars")[0]) if text.compare("insert", ">", "1.0") else 0
        current = cache["current"]
        if current is not None and offset == spans[current][1]:
            target = (current + (-1 if backwards else 1)) % len(spans)
        else:
            starts = [span[0] for span in spans]
            target = (bisect.bisect_left(starts, offset) - 1 if backwards else bisect.bisect_left(starts, offset)) % len(spans)
        start, end = spans[target]
        cache["current"] = target
        for tag in text.tag_names(f"1.0+{start}c"):
            if tag.startswith("fold_"):
                text.tag_delete(tag)
        text.tag_remove("search_hit", "1.0", tk.END)
        text.tag_add("search_hit", f"1.0+{start}c", f"1.0+{end}c")
        text.tag_remove("sel", "1.0", tk.END)
        text.tag_add("sel", f"1.0+{start}c", f"1.0+{end}c")
        text.tag_raise("search_hit")
        text.tag_raise("sel")
        text.mark_set("insert", f"1.0+{end}c")
        text.see(f"1.0+{start}c")
        self._update_code_find_count(cache)
        return "break"

    def replace_code_match(self):
        doc = self._active_code_document()
        cache = self._refresh_code_find()
        if not doc or not cache or not cache["spans"]:
            return
        text = doc["text"]
        if cache["current"] is None:
            self.find_code_next()
        start, end = cache["spans"][cache["current"]]
        text.edit_separator()
        text.replace(f"1.0+{start}c", f"1.0+{end}c", self.code_replace_var.get())
        text.edit_separator()
        self._on_code_document_modified(str(doc["page"]))
        self._refresh_code_find(force=True)
        self.find_code_next()

    def replace_all_code(self):
        doc, query = self._active_code_document(), self.code_find_var.get()
        if not doc or not query:
            return
        text = doc["text"]
        result, count = editor_literal_pattern(query, self.code_find_case.get(), self.code_find_word.get()).subn(
            lambda _match: self.code_replace_var.get(), text.get("1.0", "end-1c"))
        if count:
            text.edit_separator()
            text.delete("1.0", tk.END)
            text.insert("1.0", result)
            text.edit_separator()
            self._on_code_document_modified(str(doc["page"]))
            self._refresh_code_find(force=True)
        self.set_status(f"{count} 件を置換しました（元に戻すで取り消せます）")

    def _on_code_document_modified(self, doc_id):
        doc = self.code_documents.get(doc_id)
        if doc is None:
            return
        text = doc["text"]
        if text.edit_modified():
            doc["dirty"] = doc["path"] is None or text.get("1.0", "end-1c") != doc["saved_text"]
            doc["revision"] += 1
            text.edit_modified(False)
            for tag in text.tag_names():
                if tag.startswith("fold_"):
                    text.tag_delete(tag)
            self._update_code_tab_title(doc)
            self._schedule_code_highlight(doc_id)
            self._schedule_code_analysis(doc_id)
            self._queue_code_find()
            self._refresh_code_editor_controls()

    def _update_code_tab_title(self, doc):
        if doc["path"] is None:
            self.workspace_editor_notebook.tab(doc["page"], text="● " + doc["name"])
            return
        path = Path(doc["path"])
        duplicates = sum(bool(other["path"]) and Path(other["path"]).name.casefold() == path.name.casefold()
                         for other in self.code_documents.values()) > 1
        name = f"{path.parent.name}/{path.name}" if duplicates else path.name
        self.workspace_editor_notebook.tab(doc["page"], text=("● " if doc["dirty"] else "") + name)

    def _refresh_code_tab_titles(self):
        for doc in self.code_documents.values():
            self._update_code_tab_title(doc)

    def _code_yview_changed(self, doc_id, first, last):
        doc = self.code_documents.get(doc_id)
        if doc is None:
            return
        doc.get("ybar").set(first, last)
        self._update_line_gutter(doc)
        self._schedule_code_highlight(doc_id)

    def _update_line_gutter(self, doc):
        text, gutter = doc["text"], doc["gutter"]
        gutter.configure(width=max(48, 16 + 10 * len(text.index("end-1c").split(".")[0])))
        gutter.delete("all")
        fold_lines = {block["line"] for block in (doc.get("analysis") or {}).get("outline", []) if block["end_line"] > block["line"]}
        for line, info in self._visible_code_lines(doc):
            gutter.create_text(int(gutter.cget("width")) - 8, info[1], anchor="ne", text=str(line),
                               fill="#91a8be" if self.current_theme == "uit" else "#777777",
                               font=("Consolas", doc.get("font_size", 11)))
            if line in fold_lines:
                folded = bool(text.tag_ranges(f"fold_{line}"))
                gutter.create_text(6, info[1], anchor="nw", text="▸" if folded else "▾", fill="#6dc4d4", font=("Consolas", 10))

    def _visible_code_lines(self, doc):
        text = doc["text"]
        visible, seen = [], set()
        try:
            index = text.index("@0,0")
            for _ in range(500):
                info = text.dlineinfo(index)
                if not info or info[1] > text.winfo_height():
                    break
                line = int(index.split(".")[0])
                if line not in seen:
                    visible.append((line, info))
                    seen.add(line)
                next_index = text.index(f"{index} + 1 display lines")
                if text.compare(next_index, "<=", index):
                    break
                index = next_index
        except (tk.TclError, ValueError):
            pass
        return visible

    def _on_code_editor_activity(self, doc_id):
        self._update_code_cursor_status(doc_id)
        self._schedule_code_highlight(doc_id)

    def _update_code_cursor_status(self, doc_id):
        doc = self.code_documents.get(doc_id)
        if doc is None:
            return
        line, column = doc["text"].index("insert").split(".")
        self.set_status(f"{self._code_document_name(doc)}    Ln {line}, Col {int(column) + 1}    {doc['encoding']}{'    ● 未保存' if doc['dirty'] else ''}")
        if hasattr(self, "workspace_editor_status_var"):
            self.workspace_editor_status_var.set(
                f"Ln {line}, Col {int(column) + 1}    |    {doc['encoding']}    |    {'CRLF' if doc['newline'] == chr(13) + chr(10) else 'LF'}    |    HOI4 Script"
                + ("    |    ● 未保存" if doc["dirty"] else ""))
        self._highlight_code_cursor(doc)

    def _apply_code_syntax_colors(self, doc):
        text = doc["text"]
        palettes = {
            "dark": ("#1e1e1e", "#e5e5e5", "#007acc", "#ffffff"),
            "light": ("#ffffff", "#202020", "#0078d7", "#ffffff"),
            "cyber": ("#050a10", "#00f3ff", "#ff0055", "#ffffff"),
            "hacker": ("#001100", "#00ff00", "#003300", "#00ff00"),
            "uit": ("#0b1523", "#dce7f2", "#20485b", "#edfaff"),
        }
        bg, fg, selected, selected_fg = palettes.get(self.current_theme, palettes["dark"])
        text.configure(bg=bg, fg=fg, insertbackground=fg,
                       selectbackground=selected, selectforeground=selected_fg)
        text.tag_configure("search_hit", background=selected, foreground=selected_fg)
        text.tag_configure("search_all", background="#fff1b8" if self.current_theme == "light" else "#4c462a")
        text.tag_configure("current_line", background="#f3f5f7" if self.current_theme == "light" else "#26313a")
        text.tag_configure("matching_brace", background=selected, foreground=selected_fg)
        text.tag_configure("code_problem", underline=True, foreground="#ce4b4b" if self.current_theme == "light" else "#ff9090")
        if self.current_theme == "light":
            colors = {"comment": "#66805a", "string": "#9b4d16", "key": "#075e92", "keyword": "#7b3fa0", "number": "#9a4d66"}
            gutter_bg = "#f0f2f4"
        elif self.current_theme in {"cyber", "hacker"}:
            colors = {"comment": "#64846a", "string": "#e3b778", "key": "#50d6eb", "keyword": "#ce8cff", "number": "#f18c9c"}
            gutter_bg = "#090e14"
        else:
            colors = {"comment": "#7d9873", "string": "#d9b77a", "key": "#6dc4d4", "keyword": "#c39be8", "number": "#e592a4"}
            gutter_bg = "#101820"
        for tag, color in colors.items():
            text.tag_configure(f"hoi4_{tag}", foreground=color)
        doc["gutter"].configure(bg=gutter_bg)

    def _schedule_code_highlight(self, doc_id):
        if doc_id not in self.code_documents:
            return
        pending = self._highlight_jobs.pop(doc_id, None)
        if pending:
            try:
                self.after_cancel(pending)
            except tk.TclError:
                pass
        self._highlight_jobs[doc_id] = self.after(90, lambda current=doc_id: self._highlight_code_document(current))

    def _highlight_code_document(self, doc_id):
        self._highlight_jobs.pop(doc_id, None)
        doc = self.code_documents.get(doc_id)
        if doc is None:
            return
        text = doc["text"]
        visible = self._visible_code_lines(doc)
        tags = ("hoi4_key", "hoi4_number", "hoi4_keyword", "hoi4_string", "hoi4_comment")
        for tag in tags:
            for line, _info in visible:
                text.tag_remove(tag, f"{line}.0", f"{line + 1}.0")
        pattern = re.compile(
            r'(?P<string>"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')'
            r'|(?P<comment>\#.*$)'
            r'|(?P<key>\b[A-Za-z_][\w.-]*(?=\s*=))'
            r'|(?P<keyword>\b(?:yes|no|true|false|if|else|limit|always)\b)'
            r'|(?P<number>(?<![\w.])-?\d+(?:\.\d+)?%?)', re.IGNORECASE)
        for line_no, _info in visible:
            line = text.get(f"{line_no}.0", f"{line_no}.end")
            for match in pattern.finditer(line):
                text.tag_add("hoi4_" + match.lastgroup, f"{line_no}.{match.start()}", f"{line_no}.{match.end()}")
        for tag in tags:
            text.tag_raise(tag)
        text.tag_raise("search_all")
        text.tag_raise("search_hit")
        text.tag_raise("sel")
        self._update_line_gutter(doc)

    def _expand_code_snippet(self, event, doc_id, allow_newline=False):
        doc = self.code_documents.get(doc_id)
        if doc is None:
            return None
        text = doc["text"]
        prefix = text.get("insert linestart", "insert")
        command = prefix.strip()
        command_names = {"/nf", "/nft", "/event", "/idea", "/decision", "/loc"}
        if command not in command_names:
            if allow_newline:
                indent = re.match(r"[ \t]*", prefix).group()
                extra = "    " if prefix.rstrip().endswith("{") else ""
                suffix = text.get("insert", "insert lineend")
                if text.tag_ranges("sel"):
                    text.delete("sel.first", "sel.last")
                text.edit_separator()
                text.insert("insert", "\n" + indent + extra)
                if extra and suffix.lstrip().startswith("}"):
                    cursor = text.index("insert")
                    text.insert("insert", "\n" + indent)
                    text.mark_set("insert", cursor)
                text.edit_separator()
                text.see("insert")
                return "break"
            if text.tag_ranges("sel"):
                return self.indent_code(doc_id)
            text.insert("insert", "    ")
            return "break"
        snippets = self._workspace_snippets(unique_focus_id=command in {"/nft", "/loc"})
        indent = prefix[:len(prefix) - len(prefix.lstrip())]
        snippet = snippets[command].replace("\n", "\n" + indent)
        text.edit_separator()
        text.delete("insert linestart", "insert")
        text.insert("insert linestart", indent + snippet)
        text.see("insert")
        text.edit_separator()
        self._on_code_document_modified(doc_id)
        self._update_code_cursor_status(doc_id)
        return "break"

    def _workspace_snippets(self, unique_focus_id=True):
        tag = re.sub(r"[^A-Za-z0-9_]", "", self.ent_tag.get().strip().upper()) or "TAG"
        base_id = f"{tag}_focus_01"
        if unique_focus_id:
            used_focus_ids = {str(focus.get("id", "")) for focus in self.focuses}
            id_pattern = re.compile(r"(?m)^\s*id\s*=\s*([A-Za-z0-9_.-]+)")
            for doc in self.code_documents.values():
                used_focus_ids.update(id_pattern.findall(doc["text"].get("1.0", "end-1c")))
            number = 1
            while f"{tag}_focus_{number:02d}" in used_focus_ids:
                number += 1
            base_id = f"{tag}_focus_{number:02d}"
        event_ns = f"{tag.lower()}_events"
        return {
            "/nf": (
                "focus_tree = {\n"
                "    id = my_focus_tree\n"
                "    country = {\n"
                "        factor = 0\n"
                "        modifier = {\n"
                "            add = 10\n"
                "            tag = GER\n"
                "        }\n"
                "    }\n"
                "    default = no\n"
                "\n"
                "}"
            ),
            "/nft": (
                "focus = {\n"
                f"    id = {base_id}\n"
                "    icon = GFX_goal_unknown\n"
                "    x = 0\n"
                "    y = 0\n"
                "    cost = 5\n"
                "    completion_reward = {\n"
                "    }\n"
                "}"
            ),
            "/event": (
                "add_namespace = " + event_ns + "\n\n"
                "country_event = {\n"
                f"    id = {event_ns}.1\n"
                "    title = " + event_ns + ".1.t\n"
                "    desc = " + event_ns + ".1.d\n"
                "    is_triggered_only = yes\n"
                "    option = {\n"
                "        name = " + event_ns + ".1.a\n"
                "    }\n"
                "}"
            ),
            "/idea": (
                "ideas = {\n"
                "    country = {\n"
                f"        {tag.lower()}_national_spirit = {{\n"
                "            picture = GFX_idea_generic\n"
                "            allowed = { always = yes }\n"
                "            modifier = {\n"
                "                stability_factor = 0.05\n"
                "            }\n"
                "        }\n"
                "    }\n"
                "}"
            ),
            "/decision": (
                "decisions = {\n"
                f"    {tag.lower()}_decisions = {{\n"
                "        icon = generic_political_reform\n"
                "        allowed = { always = yes }\n"
                "        visible = { always = yes }\n"
                f"        {tag.lower()}_decision = {{\n"
                "            icon = generic_political_reform\n"
                "            available = { always = yes }\n"
                "            visible = { always = yes }\n"
                "            cost = 50\n"
                "            complete_effect = {\n"
                "                add_political_power = 25\n"
                "            }\n"
                "        }\n"
                "    }\n"
                "}"
            ),
            "/loc": (
                "l_english:\n"
                f" {base_id}:0 \"New Focus\"\n"
                f" {base_id}_desc:0 \"Describe the effects of this focus.\""
            ),
        }

    def _active_code_document(self):
        selected = self.workspace_editor_notebook.select()
        return self.code_documents.get(selected)

    def save_active_code_document(self):
        doc = self._active_code_document()
        if doc is None:
            self.set_status("保存するコードファイルを開いてください")
            return False
        return self._save_code_document(doc)

    def _save_code_document(self, doc, force=False):
        if doc["path"] is None:
            return self.save_code_document_as(doc)
        path = Path(doc["path"])
        if not doc["dirty"] and not force:
            self.set_status(f"変更はありません: {path.name}")
            return True
        try:
            if not force and (not path.exists() or path.read_bytes() != doc["disk_bytes"]):
                if not messagebox.askyesno("ファイルが変更されています", "読み込み後にファイルが外部で変更・削除されました。\nエディターの内容で上書きしますか？", parent=self):
                    return False
            editor_content = doc["text"].get("1.0", "end-1c")
            content = editor_content.replace("\n", doc["newline"])
            encoded = content.encode(doc["encoding"])
            atomic_write_text(path, content, encoding=doc["encoding"], backup=True)
            # what is really on disk: .txt files lose a BOM when they are written
            doc["disk_bytes"] = path.read_bytes()
            if doc["disk_bytes"] != encoded and not doc["disk_bytes"].startswith(b"\xef\xbb\xbf"):
                doc["encoding"] = "utf-8" if doc["encoding"] == "utf-8-sig" else doc["encoding"]
            doc["saved_text"] = editor_content
            doc["dirty"] = False
            doc["text"].edit_modified(False)
            self._update_code_tab_title(doc)
            self.set_status(f"保存しました: {path.name}")
            return True
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("保存エラー", f"ファイルを保存できませんでした。\n{exc}", parent=self)
            return False

    def save_code_document_as(self, doc=None):
        doc = doc or self._active_code_document()
        if doc is None:
            return False
        old_path = Path(doc["path"]) if doc["path"] else None
        path = filedialog.asksaveasfilename(
            parent=self, title="コードを保存", initialdir=str(old_path.parent if old_path else self.workspace_root or Path.cwd()),
            initialfile=self._code_document_name(doc), defaultextension=old_path.suffix if old_path and old_path.suffix else ".txt",
            filetypes=[("HOI4 MODテキスト", "*.txt *.yml *.gui *.gfx *.asset *.lua *.csv *.mod *.json"), ("すべてのファイル", "*.*")],
        )
        if not path:
            return False
        new_path = Path(path).resolve()
        new_key = os.path.normcase(str(new_path.resolve()))
        if new_key in self.code_open_paths and self.code_open_paths[new_key] != str(doc["page"]):
            messagebox.showerror("保存エラー", "そのファイルは別のエディタータブで開いています。", parent=self)
            return False
        encoding = "utf-8-sig" if new_path.suffix.casefold() in {".yml", ".yaml"} else doc["encoding"]
        try:
            editor_content = doc["text"].get("1.0", "end-1c")
            content = editor_content.replace("\n", doc["newline"])
            encoded = content.encode(encoding)
            atomic_write_text(new_path, content, encoding=encoding, backup=True)
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("保存エラー", f"保存できませんでした。タブの内容は保持しています。\n{exc}", parent=self)
            return False
        self.code_open_paths.pop(doc["key"], None)
        written = new_path.read_bytes()
        if written != encoded and encoding == "utf-8-sig" and not written.startswith(b"\xef\xbb\xbf"):
            encoding = "utf-8"
        doc.update(path=new_path, key=new_key, encoding=encoding, disk_bytes=written, saved_text=editor_content, dirty=False)
        doc["text"].edit_modified(False)
        self.code_open_paths[new_key] = str(doc["page"])
        self._refresh_code_tab_titles()
        self._on_workspace_editor_tab_changed()
        self.refresh_workspace_tree()
        self.set_status(f"保存しました: {new_path.name}")
        return True

    def close_active_code_document(self):
        doc = self._active_code_document()
        if doc is None:
            return
        if doc["dirty"]:
            answer = messagebox.askyesnocancel("未保存のコード", f"{self._code_document_name(doc)} の変更を保存しますか？", parent=self)
            if answer is None or (answer and not self._save_code_document(doc)):
                return
        self._remove_code_document(doc)

    def _remove_code_document(self, doc):
        doc_id = str(doc["page"])
        pending_analysis = self._analysis_jobs.pop(doc_id, None)
        if pending_analysis:
            self.after_cancel(pending_analysis)
        self._dismiss_code_completion()
        pending = self._highlight_jobs.pop(doc_id, None)
        if pending:
            try:
                self.after_cancel(pending)
            except tk.TclError:
                pass
        self.code_open_paths.pop(doc["key"], None)
        self.code_documents.pop(doc_id, None)
        self.workspace_editor_notebook.forget(doc["page"])
        doc["page"].destroy()
        self._refresh_code_tab_titles()
        if not self.code_documents and str(self.workspace_welcome) not in self.workspace_editor_notebook.tabs():
            self.workspace_editor_notebook.add(self.workspace_welcome, text="スタート")

    def _close_all_code_documents(self):
        for doc in list(self.code_documents.values()):
            self._remove_code_document(doc)

    def show_code_tab_context_menu(self, event):
        try:
            tab_index = self.workspace_editor_notebook.index(f"@{event.x},{event.y}")
            page = self.workspace_editor_notebook.tabs()[tab_index]
        except (tk.TclError, IndexError):
            return
        doc = self.code_documents.get(page)
        if doc:
            self.workspace_editor_notebook.select(page)
            menu = tk.Menu(self, tearoff=False)
            menu.add_command(label="保存", command=self.save_active_code_document)
            menu.add_command(label="別名で保存…", command=self.save_code_document_as)
            menu.add_separator()
            menu.add_command(label="閉じる  Ctrl+W", command=self.close_active_code_document)
            menu.add_command(label="ほかのタブを閉じる", command=lambda: self.close_other_code_tabs(page))
            menu.add_command(label="右側のタブを閉じる", command=lambda: self.close_other_code_tabs(page, right_only=True))
            menu.add_separator()
            menu.add_command(label="タブを左へ移動", command=lambda: self.move_code_tab(page, -1))
            menu.add_command(label="タブを右へ移動", command=lambda: self.move_code_tab(page, 1))
            menu.tk_popup(event.x_root, event.y_root)

    def close_code_tab_at_pointer(self, event):
        try:
            index = self.workspace_editor_notebook.index(f"@{event.x},{event.y}")
            self.workspace_editor_notebook.select(index)
            self.close_active_code_document()
        except tk.TclError:
            pass
        return "break"

    def close_other_code_tabs(self, keep, right_only=False):
        tabs = list(self.workspace_editor_notebook.tabs())
        candidates = tabs[tabs.index(keep) + 1:] if right_only else [page for page in tabs if page != keep]
        for page in candidates:
            if page not in self.code_documents:
                continue
            self.workspace_editor_notebook.select(page)
            self.close_active_code_document()
            if page in self.code_documents:
                return
        if keep in self.code_documents:
            self.workspace_editor_notebook.select(keep)

    def move_code_tab(self, page, direction):
        notebook = self.workspace_editor_notebook
        index = notebook.index(page)
        target = max(0, min(len(notebook.tabs()) - 1, index + direction))
        notebook.insert(target, page)
        notebook.select(page)

    def setup_menu(self):
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="開く（現在の作業）…", command=self.context_open, accelerator="Ctrl+O")
        file_menu.add_command(label="保存（現在の作業）", command=self.context_save, accelerator="Ctrl+S")
        file_menu.add_command(label="プロジェクトを別名で保存…", command=self.save_project_as)
        file_menu.add_command(label="プロジェクト全体をチェック…", command=self.check_project)
        file_menu.add_command(label="既存Focus Treeを読込…", command=self.import_focus_tree)
        file_menu.add_separator()
        file_menu.add_command(label="Focus Treeコードを書き出す…", command=self.save_code_to_file)
        file_menu.add_command(label="多言語化YAMLを書き出す…", command=self.save_yaml_to_file)
        file_menu.add_separator()
        file_menu.add_command(label="終了", command=self.close_studio)
        menu.add_cascade(label="ファイル", menu=file_menu)

        edit_menu = tk.Menu(menu, tearoff=False)
        edit_menu.add_command(label="新規作成 / NFフォームをクリア", command=self.context_new_nf, accelerator="Ctrl+N")
        edit_menu.add_command(label="選択NFを複製", command=self.copy_nf, accelerator="Ctrl+D")
        edit_menu.add_command(label="選択NFを削除", command=self.delete_nf, accelerator="Delete")
        menu.add_cascade(label="編集", menu=edit_menu)

        creation_menu = tk.Menu(menu, tearoff=False)
        creation_menu.add_command(label="キャラクター作成…", command=lambda: self.notebook.select(self.tab_characters))
        creation_menu.add_command(label="国家形成・ディシジョン作成…", command=lambda: self.notebook.select(self.tab_decisions))
        menu.add_cascade(label="作成", menu=creation_menu)
        map_menu = tk.Menu(menu, tearoff=False)
        map_menu.add_command(label="地図でステートIDを確認…", command=lambda: self.notebook.select(self.tab_map_view))
        menu.add_cascade(label="地図", menu=map_menu)
        help_menu = tk.Menu(menu, tearoff=False)
        help_menu.add_command(label="使い方", command=self.show_help)
        menu.add_cascade(label="ヘルプ", menu=help_menu)
        self.config(menu=menu)

        self.bind_all("<Control-o>", self.context_open)
        self.bind_all("<Control-s>", self.context_save)
        self.bind_all("<Control-Shift-S>", lambda _event: self.save_code_document_as() if self.notebook.select() == str(self.tab_workspace) else None)
        self.bind_all("<Control-w>", lambda _event: self.close_active_code_document() if self.notebook.select() == str(self.tab_workspace) else None)
        self.bind_all("<Control-p>", lambda event: self.show_workspace_quick_open(event) if self.notebook.select() == str(self.tab_workspace) else None)
        self.bind_all("<Control-Shift-P>", lambda event: self.show_editor_command_palette(event) if self.notebook.select() == str(self.tab_workspace) else None)
        self.bind_all("<Control-Shift-F>", lambda event: self.show_workspace_search(event) if self.notebook.select() == str(self.tab_workspace) else None)
        self.protocol("WM_DELETE_WINDOW", self.close_studio)
        self.bind_all("<Control-n>", self.context_new_nf)
        self.bind_all("<Control-d>", self.context_copy_nf)
        self.bind_all("<Delete>", self.context_delete_nf)

    def set_status(self, message):
        self.status_var.set(message)

    def copy_to_clipboard(self, text_widget, label=""):
        content = text_widget.get("1.0", tk.END).strip()
        self.clipboard_clear()
        self.clipboard_append(content)
        self.set_status(f"{label}をクリップボードにコピーしました")

    def show_help(self):
        messagebox.showinfo(
            "Mod Maker Studio の使い方",
            "1. 国家作成タブでは設定を入力し、コード生成からファイルを保存できます。\n"
            "2. ステート編集タブでは history/states を開き、既存の州を編集できます。\n"
            "3. Modワークスペースでは『＋ 仮TXT』で書き始め、『保存先を選ぶ…』で保存できます。\n"
            "   『雛形を挿入』からNF・イベントなどを追加できます。/nf と /nft のTab展開も使えます。\n"
            "   Ctrl+Fで検索、Ctrl+Hで置換、Ctrl+Pでファイル検索、Ctrl+Spaceで入力補完を使えます。\n"
            "   Ctrl+Bでファイル一覧を隠し、Ctrl+ホイールで文字サイズを変えられます。\n"
            "   州ファイルを複数選択し、右クリックから所有者・中核州を一括変更できます。\n"
            "4. NFツリーマップに移ると左のNF入力欄が表示されます。左ドラッグでNF移動、右ドラッグで視点移動、ホイールで拡大縮小できます。\n"
            "5. Ctrl+S は現在の作業を保存します。",
        )

    def context_new_nf(self, _event=None):
        if self.notebook.select() == str(self.tab_workspace):
            self.new_untitled_code_document()
            return "break"
        if self.notebook.select() in {str(self.tab_canvas), str(self.tab_list), str(self.tab_code)}:
            self.clear_nf_form()
            return "break"

    def context_copy_nf(self, _event=None):
        if self.notebook.select() == str(self.tab_workspace):
            return None
        if self.notebook.select() in {str(self.tab_canvas), str(self.tab_list), str(self.tab_code)}:
            self.copy_nf()
            return "break"

    def context_delete_nf(self, _event=None):
        focused = self.focus_get()
        editable = (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox, ttk.Spinbox)
        if self.notebook.select() == str(self.tab_list) and not isinstance(focused, editable):
            self.delete_nf()
            return "break"

    def open_nf_effect_presets(self):
        self.cmb_reward.set("カスタム (手動記述)")
        self.on_reward_type_change(None)
        return ScriptPresetDialog(self, self.custom_reward_text, "effects")

    def open_nf_condition_presets(self):
        return ScriptPresetDialog(self, self.nf_available_text, "available")

    def add_reward_to_list(self):
        r_type_jp = self.cmb_reward.get()
        r_type_key = REWARD_MAP.get(r_type_jp, "custom")

        params = {}
        if r_type_key in self.p_entries:
            _, widgets = self.p_entries[r_type_key]
            for key, widget in widgets.items():
                params[key] = widget.get().strip()

        if r_type_key == "declare_war_on":
            params["target"] = params.get("target", "").upper()
            params["war_type"] = params.get("war_type", "") or "annex_everything"
            if not re.fullmatch(r"[A-Z][A-Z0-9]{2}", params["target"]) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", params["war_type"]):
                messagebox.showwarning("宣戦布告の設定", "対象国は3文字のタグ、戦争目標の種類は有効なIDで指定してください。")
                return
        if r_type_key == "dynamic_modifier":
            # A choice may be shown as "key（name）"; keep only the key.
            params["action"] = params.get("action", "").split("（")[0].strip()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", params.get("modifier", "")) or not re.fullmatch(r"[A-Za-z0-9_]+", params["action"]):
                messagebox.showwarning("ダイナミックモディファイアの変更", "モディファイアIDと操作（add・remove・変更のキー）を選んでください。", parent=self)
                return
        if r_type_key == "super_event":
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", params.get("event", "")):
                messagebox.showwarning("スーパーイベントを表示", "表示するスーパーイベントのIDを選んでください。", parent=self)
                return
        if r_type_key == "country_name":
            try:
                nf_country_rename(self.ent_id.get(), len(self.current_nf_rewards), params)
            except ValueError as exc:
                messagebox.showwarning("国名の変更", str(exc), parent=self)
                return
        custom_reward = self.custom_reward_text.get("1.0", tk.END).strip()

        reward_item = {
            "type": r_type_key,
            "params": params,
            "custom": custom_reward if r_type_key == "custom" else "",
            "label_jp": r_type_jp,
        }

        self.current_nf_rewards.append(reward_item)
        self.update_added_rewards_listbox()
        self.set_status(f"報酬「{r_type_jp}」をリストに追加しました")

    def remove_reward_from_list(self):
        selected_idx = self.lst_added_rewards.curselection()
        if not selected_idx:
            return
        idx = selected_idx[0]
        removed = self.current_nf_rewards.pop(idx)
        self.update_added_rewards_listbox()
        self.set_status(f"報酬「{removed.get('label_jp', '効果')}」を削除しました")

    def update_added_rewards_listbox(self):
        self.lst_added_rewards.delete(0, tk.END)
        for item in self.current_nf_rewards:
            label = item.get("label_jp", REWARD_REV_MAP.get(item["type"], item["type"]))
            if item["type"] == "custom":
                detail = item.get("custom", "")[:20].replace("\n", " ")
                self.lst_added_rewards.insert(tk.END, f"{label}: {detail}...")
            else:
                params_str = ", ".join([f"{k}={v}" for k, v in item.get("params", {}).items() if v])
                self.lst_added_rewards.insert(tk.END, f"{label} ({params_str})" if params_str else label)

    def clear_nf_form(self, confirm=True):
        if confirm and not self._confirm_nf_form():
            return False
        self.nf_var_independent_only.set(False)
        self.nf_var_ai_never.set(False)
        self.nf_available_text.delete("1.0", tk.END)
        for entry in (self.ent_id, self.ent_name, self.ent_desc, self.ent_icon):
            entry.delete(0, tk.END)
        for spinner, value in ((self.spn_x, "0"), (self.spn_y, "0"), (self.spn_cost, "5")):
            spinner.delete(0, tk.END)
            spinner.insert(0, value)
        self.cmb_relative.set("")
        self.lst_prereq.clear_selection()
        self.set_prereq_mode("any")
        self.lst_exclusive.clear_selection()
        self.cmb_reward.set("国家イベント発生")
        self.on_reward_type_change(None)
        self.custom_reward_text.delete("1.0", tk.END)
        for _, widgets in self.p_entries.values():
            for widget in widgets.values():
                widget.delete(0, tk.END)
        self.current_nf_rewards.clear()
        self.update_added_rewards_listbox()
        if self.editing_nf_id is not None:
            # The NF that was being edited becomes selectable as a prerequisite/parent again.
            self.editing_nf_id = None
            self.update_ui_state()
        self._nf_form_baseline = self.nf_form_snapshot()
        self.set_status("NFフォームをクリアしました")
        return True

    def _set_entry_value(self, widget, value):
        widget.delete(0, tk.END)
        widget.insert(0, value or "")

    @staticmethod
    def _matching_brace(text, opening_brace_index):
        return inspect_hoi4_script(text)["pairs"].get(opening_brace_index, -1)

    def _extract_block_value(self, block, key):
        nodes = parse_script(block)
        parent = find_node(nodes, "focus")
        node = find_node(parent.children if parent else nodes, key)
        return block[node.value_start + 1:node.end - 1].strip() if node and node.value is None else ""

    def get_prereq_mode(self):
        label = self.cmb_prereq_mode.get()
        return next((key for key, text in PREREQ_MODES if text == label), "any")

    def set_prereq_mode(self, mode):
        self.cmb_prereq_mode.set(dict(PREREQ_MODES).get(mode if mode in dict(PREREQ_MODES) else "any"))

    def nf_form_snapshot(self):
        fields = {key: widget.get() for key, widget in (
            ("id", self.ent_id), ("name", self.ent_name), ("desc", self.ent_desc),
            ("icon", self.ent_icon), ("x", self.spn_x), ("y", self.spn_y),
            ("cost", self.spn_cost), ("relativeId", self.cmb_relative))}
        return dict(editing_id=self.editing_nf_id, fields=fields,
            prereqs=self.lst_prereq.get_selected(), prereqMode=self.get_prereq_mode(), mutualExclusives=self.lst_exclusive.get_selected(),
            independent_only=self.nf_var_independent_only.get(), ai_never=self.nf_var_ai_never.get(),
            available=self.nf_available_text.get("1.0", "end-1c"),
            rewards=copy.deepcopy(self.current_nf_rewards), reward_type=self.cmb_reward.get(),
            custom_reward=self.custom_reward_text.get("1.0", "end-1c"),
            reward_fields={key: {name: widget.get() for name, widget in widgets.items()}
                           for key, (_, widgets) in self.p_entries.items()})

    def _confirm_nf_form(self):
        current = self.nf_form_snapshot()
        if current == getattr(self, "_nf_form_baseline", current):
            return True
        answer = messagebox.askyesnocancel("NFの未登録の入力",
            "入力中のNFを一覧へ登録してから移動しますか？\n「はい」＝登録、「いいえ」＝入力を破棄、「キャンセル」＝編集を続ける", parent=self)
        if answer is None:
            return False
        return self.add_nf() if answer else True

    def restore_nf_form(self, data):
        self.clear_nf_form(confirm=False)
        if data is None:
            return
        if data.get("editing_id"):
            self.load_selected_to_form(data["editing_id"], confirm=False)
        for key, widget in (("id", self.ent_id), ("name", self.ent_name), ("desc", self.ent_desc),
                            ("icon", self.ent_icon), ("x", self.spn_x), ("y", self.spn_y),
                            ("cost", self.spn_cost), ("relativeId", self.cmb_relative)):
            if key in data.get("fields", {}):
                value = data["fields"][key]
                if widget is self.cmb_relative:
                    widget.set(value)
                else:
                    self._set_entry_value(widget, value)
        self.lst_prereq.set_selected(data.get("prereqs", []))
        self.set_prereq_mode(data.get("prereqMode", "any"))
        self.lst_exclusive.set_selected(data.get("mutualExclusives", []))
        self.nf_var_independent_only.set(data.get("independent_only", False))
        self.nf_var_ai_never.set(data.get("ai_never", False))
        self.nf_available_text.delete("1.0", tk.END)
        self.nf_available_text.insert("1.0", data.get("available", ""))
        self.current_nf_rewards = copy.deepcopy(data.get("rewards", []))
        self.update_added_rewards_listbox()
        self.cmb_reward.set(data.get("reward_type", "国家イベント発生"))
        self.on_reward_type_change(None)
        self.custom_reward_text.delete("1.0", tk.END)
        self.custom_reward_text.insert("1.0", data.get("custom_reward", ""))
        for key, group in data.get("reward_fields", {}).items():
            if key in self.p_entries:
                for name, value in group.items():
                    if name in self.p_entries[key][1]:
                        self._set_entry_value(self.p_entries[key][1][name], value)

    def _parse_imported_focus(self, block):
        root = find_node(parse_script(block), "focus")
        if root is None or root.value is not None:
            raise ValueError("Focusブロックを読み取れません。")
        def scalar(key, default=""):
            return node_value(find_node(root.children, key), default)

        nf_id = scalar("id")
        prereqs = []
        for node in root.children:
            if node.key == "prerequisite":
                prereqs.extend(node_value(child) for child in node.children if child.key == "focus")

        exclusives = []
        for node in root.children:
            if node.key == "mutually_exclusive":
                exclusives.extend(node_value(child) for child in node.children if child.key == "focus")

        custom_text = self._extract_block_value(block, "completion_reward")
        available_node = find_node(root.children, "available")
        available_source = ""
        if available_node is not None and available_node.value is None:
            begin, end = available_node.value_start + 1, available_node.end - 1
            available_source = block[begin:end]
            for child in reversed(available_node.children):
                if child.key == "is_subject" and node_value(child) == "no":
                    available_source = available_source[:child.start - begin] + available_source[child.end - begin:]
            available_source = available_source.strip()
        # Only a bare `ai_will_do = { factor = 0 }` is the "AI never takes it" switch; weighted blocks stay as written.
        ai_node = find_node(root.children, "ai_will_do")
        ai_never, ai_factor, ai_modifiers = False, "", ""
        if ai_node is not None and ai_node.value is None:
            base = next((child for child in ai_node.children if child.key in ("factor", "base") and child.value is not None), None)
            ai_factor = node_value(base) if base is not None else ""
            ai_modifiers = "\n".join(block[child.start:child.end] for child in ai_node.children if child is not base)
            try:
                if not ai_modifiers and float(ai_factor) == 0:
                    ai_never, ai_factor = True, ""
            except ValueError:
                pass
        rewards = [
            {
                "type": "custom",
                "params": {},
                "custom": custom_text,
                "label_jp": "カスタム (手動記述)",
            }
        ]

        return {
            "id": nf_id,
            "name": nf_id,
            "desc": "",
            "icon": scalar("icon"),
            "x": scalar("x", "0"),
            "y": scalar("y", "0"),
            "relativeId": scalar("relative_position_id"),
            "cost": scalar("cost", "10"),
            "prereqs": prereqs,
            "mutualExclusives": exclusives,
            "rewards": rewards,
            "rawBlock": block,
            "independent_only": any(node.key == "is_subject" and node_value(node) == "no" for node in block_nodes(root.children, "available")),
            "available": available_source,
            "ai_never": ai_never,
            "ai_factor": ai_factor,
            "ai_modifiers": ai_modifiers,
        }

    def _preserve_imported_focus(self, nf, generated):
        original = nf.get("rawBlock")
        if not original:
            return generated
        baseline = self._parse_imported_focus(original)
        root = find_node(parse_script(original), "focus")
        output = find_node(parse_script(generated), "focus")
        changes = {}
        fields = {"id": "id", "icon": "icon", "x": "x", "y": "y", "cost": "cost",
                  "relativeId": "relative_position_id", "prereqs": "prerequisite",
                  "mutualExclusives": "mutually_exclusive", "rewards": "completion_reward", "ai_never": "ai_will_do", "ai_factor": "ai_will_do", "ai_modifiers": "ai_will_do"}
        for model_key, script_key in fields.items():
            if nf.get(model_key, baseline.get(model_key)) != baseline.get(model_key):
                nodes = [node for node in output.children if node.key == script_key]
                if script_key == "prerequisite":
                    changes[script_key] = [generated[node.value_start:node.end] for node in nodes] or None
                else:
                    node = nodes[0] if nodes else None
                    changes[script_key] = generated[node.value_start:node.end] if node else None
        result = patch_state_block(original, root, changes)
        if (nf.get("independent_only", False) != baseline.get("independent_only", False)
                or nf.get("available", baseline["available"]) != baseline["available"]):
            root = find_node(parse_script(result), "focus")
            node = find_node(output.children, "available")
            result = patch_state_block(result, root, {"available": generated[node.value_start:node.end] if node else None})
        return result + "\n\n" + nf.get("rawAfter", "")

    def import_focus_tree(self):
        filepath = filedialog.askopenfilename(
            filetypes=[("Focus Tree Files", "*.txt *.gfx *.focus"), ("All Files", "*.*")],
            title="既存のFocus Treeファイルを読み込む",
        )
        if not filepath:
            return
        try:
            source = Path(filepath).read_text(encoding="utf-8-sig")
            tree = find_node(parse_script(source), "focus_tree")
            if tree is None or tree.value is not None:
                raise ValueError("focus_tree = { が見つかりません。")
            tree_open, tree_close = tree.value_start, tree.end - 1
            tree_body = source[tree_open + 1 : tree_close]
            blocks = [(node.start - tree_open - 1, node.end - tree_open - 1, source[node.start:node.end])
                      for node in tree.children if node.key == "focus" and node.value is None]
            parsed = [self._parse_imported_focus(block) for _, _, block in blocks]
            if not parsed:
                raise ValueError("編集可能なFocusブロックが見つかりません。")
            if any(not nf["id"] for nf in parsed) or len({nf["id"] for nf in parsed}) != len(parsed):
                raise ValueError("Focus IDの欠落または重複があります。")
            for index, nf in enumerate(parsed[:-1]):
                nf["rawAfter"] = tree_body[blocks[index][1]:blocks[index + 1][0]]
            if not self._confirm_project_changes():
                return
            first, last = blocks[0], blocks[-1]
            
            self.imported_tree_prefix = source[: tree_open + 1] + tree_body[: first[0]]
            self.imported_tree_suffix = tree_body[last[1] :] + source[tree_close :]
            
            self._set_entry_value(self.ent_tree_id, scalar(tree.children, "id", "imported_focus_tree"))
            self.focuses = parsed
            self.editing_nf_id = None
            self.clear_nf_form(confirm=False)
            self.is_code_edited = False
            self.update_ui_state()
            self.update_outputs()
            self.set_status(f"{len(parsed)}件の既存Focusを読み込みました: {Path(filepath).name}")
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("読み込みエラー", f"Focus Treeを読み込めませんでした。\n{exc}")

    def context_open(self, _event=None):
        current = self.notebook.select()
        if self.tab_workspace is not None and current == str(self.tab_workspace):
            self.open_workspace_file_dialog()
        elif self.tab_states is not None and current == str(self.tab_states):
            self.embedded_state_editor.open_folder()
        else:
            self.load_project()
        return "break"

    def context_save(self, _event=None):
        current = self.notebook.select()
        if self.tab_workspace is not None and current == str(self.tab_workspace):
            self.save_active_code_document()
        elif self.tab_states is not None and current == str(self.tab_states):
            self.embedded_state_editor.save_all()
        else:
            self.save_project()
        return "break"

    def save_project_as(self):
        previous = self.project_path
        self.project_path = None
        self.save_project()
        if self.project_path is None:
            self.project_path = previous

    def close_studio(self):
        if not self._confirm_project_changes():
            return
        if not self._confirm_workspace_documents():
            return
        editor = self.embedded_state_editor
        if editor is not None and not editor.resolve_pending():
            return
        for name in ("_workspace_index_cancel", "_workspace_search_cancel"):
            cancel = getattr(self, name, None)
            if cancel:
                cancel.set()
        self.destroy()

    def check_project(self):
        data = json.loads(self._project_snapshot())
        rows = project_problems(data)
        for label, source in (("NFコード", self.txt_code.get("1.0", "end-1c")),
                              ("イベントコード（現在のイベント）", self.txt_event.get("1.0", "end-1c")),
                              ("国民精神コード（全件）", self.txt_idea.get("1.0", "end-1c"))):
            for line, column, message in inspect_hoi4_script(source)["problems"]:
                rows.append(("エラー", label, f"{line}:{column} {message}"))
        window = tk.Toplevel(self)
        window.title("プロジェクト全体のチェック")
        window.geometry("860x460")
        ttk.Label(window, text=f"検出: {len(rows)}件。ゲーム側のID・DLC・効果の有効性は検証対象外です。", padding=10).pack(fill=tk.X)
        table = ttk.Treeview(window, columns=("level", "target", "message"), show="headings")
        for key, title, width in (("level", "種類", 70), ("target", "対象", 200), ("message", "内容", 540)):
            table.heading(key, text=title)
            table.column(key, width=width)
        bar = ttk.Scrollbar(window, orient=tk.VERTICAL, command=table.yview)
        table.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        table.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        for row in rows:
            table.insert("", tk.END, values=row)
        if not rows:
            table.insert("", tk.END, values=("完了", "プロジェクト", "チェック対象の問題は見つかりませんでした"))

    def _project_snapshot(self):
        """Create a stable snapshot of all project-backed editors."""
        return json.dumps(self._project_data(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def _project_data(self):
        """Collect every project-backed editor; shared by saving, autosave and the dirty check."""
        self.save_current_event_slot()
        self.save_current_idea_slot()
        data = {
            "format": "hoi4-mod-studio-project-v1",
            "unlocked_slots": self.unlocked_slots,
            "focuses": self.focuses,
            "imported_tree_prefix": self.imported_tree_prefix,
            "imported_tree_suffix": self.imported_tree_suffix,
            "tree_id": self.ent_tree_id.get(),
            "tag": self.ent_tag.get(),
            "event_slots": self.event_slots_data,
            "idea_slots": self.idea_slots_data,
            "country": self.collect_country_data(),
            "decision_builder": self.decision_builder.snapshot(),
            "character_builder": self.character_builder.snapshot(),
            "nf_draft": self.nf_form_snapshot(),
            "manual_focus_code": self.txt_code.get("1.0", "end-1c") if self.is_code_edited else None,
        }
        if getattr(self, "event_editor", None) is not None:
            data["event_builder"] = self.event_editor.snapshot()
        if hasattr(self,'bop_builder'):data['balance_of_power']=self.bop_builder.snapshot()
        if hasattr(self,'scripted_builder'):data['scripted_library']=self.scripted_builder.snapshot()
        if hasattr(self,'ai_builder'):data['ai_plans']=self.ai_builder.snapshot()
        if hasattr(self,'dynamic_builder'):data['dynamic_modifiers']=self.dynamic_builder.snapshot()
        if hasattr(self,'super_event_builder'):data['super_events']=self.super_event_builder.snapshot()
        if hasattr(self,'advisor_trait_builder'):data['advisor_traits']=self.advisor_trait_builder.snapshot()
        if hasattr(self,'shared_focus_builder'):data['shared_focus']=self.shared_focus_builder.snapshot()
        if hasattr(self,'division_builder'):data['division_builder']=self.division_builder.snapshot()
        if hasattr(self,'bookmark_builder'):data['bookmark']=self.bookmark_builder.snapshot()
        if getattr(self,'plugin_host',None) is not None:
            plugins=self.plugin_host.snapshot()
            if plugins:data['plugins']=plugins  # projects without plugin data stay as they were
        if getattr(self,'country_slot_panel',None) is not None:data['country_slots'],data['country_slot_index']=self.country_slot_panel.snapshot()
        editor = getattr(self, "embedded_state_editor", None)
        if editor is not None:
            data["state_changes"] = editor.builtin_changes()
            data["state_export"] = editor.export_settings()
        return data

    def _refresh_project_dirty_indicator(self):
        if not self.winfo_exists():
            return
        dirty = self._saved_project_snapshot is not None and self._project_snapshot() != self._saved_project_snapshot
        self.project_dirty_var.set("未保存の変更" if dirty else "保存済み")
        self.after(500, self._refresh_project_dirty_indicator)

    def _confirm_project_changes(self):
        if self._saved_project_snapshot is None or self._project_snapshot() == self._saved_project_snapshot:
            return True
        choice = messagebox.askyesnocancel(
            "未保存の変更", "プロジェクトに未保存の変更があります。\n保存して続行しますか？", parent=self
        )
        if choice is None:
            return False
        if choice:
            return self.save_project()
        return True

    def save_project(self):
        filepath = self.project_path or filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("Mod Maker Studio プロジェクト", "*.json")],
            title="プロジェクトを保存",
        )
        if not filepath:
            return False

        data = self._project_data()
        try:
            atomic_write_text(filepath, json.dumps(data, ensure_ascii=False, indent=2), backup=True)
            self.project_path = filepath
            self._saved_project_snapshot = self._project_snapshot()
            self.project_dirty_var.set("保存済み")
            self.set_status(f"プロジェクトを保存しました: {Path(filepath).name}")
            return True
        except OSError as exc:
            messagebox.showerror("保存エラー", f"プロジェクトを保存できませんでした。\n{exc}")
            return False

    def _project_will_be_replaced(self):
        """Called by load_project once the user agreed (and the old project was saved, if wanted)."""

    def load_project(self, filepath=None):
        filepath = filepath or filedialog.askopenfilename(
            filetypes=[("Mod Maker Studio プロジェクト", "*.json"), ("All Files", "*.*")],
            title="プロジェクトを開く",
        )
        if not filepath:
            return
        try:
            data = json.loads(Path(filepath).read_text(encoding="utf-8-sig"))
            validate_project_data(data)
            if not self._confirm_project_changes():
                return
            self._project_will_be_replaced()
            self.focuses = data["focuses"]
            self.unlocked_slots = data.get("unlocked_slots", 5)
            self.editing_nf_id = None
            self.imported_tree_prefix = data.get("imported_tree_prefix")
            self.imported_tree_suffix = data.get("imported_tree_suffix")
            self._set_entry_value(self.ent_tree_id, data.get("tree_id", "my_focus_tree"))
            self._set_entry_value(self.ent_tag, data.get("tag", "GER"))

            self.event_slots_data = copy.deepcopy(data.get("event_slots", self._default_event_slots))
            if getattr(self, "event_editor", None) is not None:
                self.event_editor.restore(data.get("event_builder"), legacy_slots=self.event_slots_data, idea_slots=data.get("idea_slots", self._default_idea_slots))
            self.load_event_slot(self.current_event_slot)

            self.idea_slots_data = copy.deepcopy(data.get("idea_slots", self._default_idea_slots))
            self.current_idea_slot = min(self.current_idea_slot, len(self.idea_slots_data) - 1)
            self._refresh_idea_slot_controls()
            self.load_idea_slot(self.current_idea_slot)

            self.is_code_edited = False
            self.project_path = filepath
            self.generate_event_code()
            self.generate_idea_code()
            self.country_data = copy.deepcopy(COUNTRY_DEFAULTS)
            self.country_data.update({k: str(v) for k, v in data.get("country", {}).items() if k in COUNTRY_DEFAULTS})
            self.load_country_form()
            self.decision_builder.restore(data.get("decision_builder", {}))
            self.character_builder.restore(data.get("character_builder", {}))
            if hasattr(self,'bop_builder'):self.bop_builder.restore(data.get('balance_of_power'))
            if hasattr(self,'scripted_builder'):self.scripted_builder.restore(data.get('scripted_library'))
            if hasattr(self,'ai_builder'):self.ai_builder.restore(data.get('ai_plans'))
            if hasattr(self,'dynamic_builder'):self.dynamic_builder.restore(data.get('dynamic_modifiers'))
            if hasattr(self,'super_event_builder'):self.super_event_builder.restore(data.get('super_events'))
            if hasattr(self,'advisor_trait_builder'):self.advisor_trait_builder.restore(data.get('advisor_traits'))
            if hasattr(self,'shared_focus_builder'):self.shared_focus_builder.restore(data.get('shared_focus'))
            if hasattr(self,'division_builder'):self.division_builder.restore(data.get('division_builder'))
            if hasattr(self,'bookmark_builder'):self.bookmark_builder.restore(data.get('bookmark'))
            if getattr(self,'plugin_host',None) is not None:self.plugin_host.restore(data.get('plugins'))
            if getattr(self,'country_slot_panel',None) is not None:self.country_slot_panel.restore(data.get('country_slots'),data.get('country_slot_index',0))
            if self.embedded_state_editor is not None:
                self.embedded_state_editor.restore_export_settings(data.get("state_export"))
                self.embedded_state_editor.restore_builtin_changes(data.get("state_changes") or {})
            if isinstance(data.get("manual_focus_code"), str):
                self.txt_code.delete("1.0", tk.END)
                self.txt_code.insert("1.0", data["manual_focus_code"])
                self.is_code_edited = True
            self.update_ui_state()
            self.restore_nf_form(data.get("nf_draft"))
            self._saved_project_snapshot = self._project_snapshot()
            self.project_dirty_var.set("保存済み")
            self.set_status(f"プロジェクトを開きました: {Path(filepath).name}")
            return True
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            messagebox.showerror("読み込みエラー", f"プロジェクトを開けませんでした。\n{exc}")
        return False

    def save_code_to_file(self):
        filepath = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")], title="Focus Treeコードを保存"
        )
        if filepath:
            try:
                atomic_write_text(filepath, self.txt_code.get("1.0", tk.END), encoding="utf-8", backup=True)
                self.set_status(f"コードを保存しました: {Path(filepath).name}")
            except Exception as e:
                messagebox.showerror("エラー", f"保存に失敗しました: {e}")

    def save_yaml_to_file(self):
        filepath = filedialog.asksaveasfilename(
            defaultextension=".yml", filetypes=[("YAML Files", "*.yml"), ("All Files", "*.*")], title="多言語化YAMLを保存"
        )
        if filepath:
            try:
                atomic_write_text(filepath, self.txt_loc.get("1.0", tk.END), encoding="utf-8-sig", backup=True)
                self.set_status(f"YAMLを保存しました (UTF-8 with BOM): {Path(filepath).name}")
            except Exception as e:
                messagebox.showerror("エラー", f"保存に失敗しました: {e}")

    def save_event_to_file(self):
        filepath = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")], title="イベントコードを保存"
        )
        if filepath:
            try:
                atomic_write_text(filepath, self.txt_event.get("1.0", tk.END), encoding="utf-8", backup=True)
                self.set_status(f"イベントコードを保存しました: {Path(filepath).name}")
            except Exception as e:
                messagebox.showerror("エラー", f"保存に失敗しました: {e}")

    def save_idea_to_file(self):
        filepath = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")], title="Ideaコードを保存"
        )
        if filepath:
            try:
                atomic_write_text(filepath, self.txt_idea.get("1.0", tk.END), encoding="utf-8", backup=True)
                self.set_status(f"Ideaコードを保存しました: {Path(filepath).name}")
            except Exception as e:
                messagebox.showerror("エラー", f"保存に失敗しました: {e}")

    def setup_param_inputs(self):
        self.p_entries = {}

        # イデオロギー変更
        f_ideo = ttk.Frame(self.param_frame)
        ttk.Label(f_ideo, text="主義(例: fascism):").grid(row=0, column=0, sticky="w", pady=2)
        e_id = ttk.Entry(f_ideo, width=12)
        e_id.insert(0, "fascism")
        e_id.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_ideo, text="選挙の許可 (yes/no):").grid(row=1, column=0, sticky="w", pady=2)
        e_elec = ttk.Entry(f_ideo, width=12)
        e_elec.insert(0, "no")
        e_elec.grid(row=1, column=1, padx=2, pady=2)
        self.p_entries["ideology_change"] = (f_ideo, {"ideology": e_id, "elections_allowed": e_elec})

        # 国家イベント発生 (ID指定のみ)
        f_event = ttk.Frame(self.param_frame)
        ttk.Label(f_event, text="イベントID:").grid(row=0, column=0, sticky="w", pady=2)
        e_ev = ttk.Entry(f_event, width=18)
        e_ev.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["country_event"] = (f_event, {"event_id": e_ev})

        f_war = ttk.Frame(self.param_frame)
        ttk.Label(f_war, text="対象国Tag (例: GER):").grid(row=0, column=0, sticky="w", pady=2)
        e_target = ttk.Entry(f_war, width=10)
        e_target.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_war, text="州ID (State ID):").grid(row=1, column=0, sticky="w", pady=2)
        e_state = ttk.Entry(f_war, width=10)
        e_state.grid(row=1, column=1, padx=2, pady=2)
        self.p_entries["create_wargoal"] = (f_war, {"target": e_target, "state": e_state})
        f_declare = ttk.Frame(self.param_frame)
        ttk.Label(f_declare, text="即時宣戦布告する国タグ:").grid(row=0, column=0, sticky="w", pady=2)
        declare_target = ttk.Entry(f_declare, width=12)
        declare_target.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_declare, text="種類（空欄は併合）:").grid(row=1, column=0, sticky="w", pady=2)
        war_type = ttk.Combobox(f_declare, values=("annex_everything", "puppet"), width=18)
        from jp_labels import localise_combobox, WAR_TYPES
        localise_combobox(war_type, WAR_TYPES)
        war_type.set("annex_everything")
        war_type.grid(row=1, column=1, padx=2, pady=2)
        ttk.Label(f_declare, text="NF完了時に戦争を開始します。", wraplength=280).grid(row=2, column=0, columnspan=2, sticky="w", pady=4)
        self.p_entries["declare_war_on"] = (f_declare, {"target": declare_target, "war_type": war_type})

        f_idea = ttk.Frame(self.param_frame)
        ttk.Label(f_idea, text="Idea ID (例: my_idea):").grid(row=0, column=0, sticky="w", pady=2)
        e_idea = ttk.Entry(f_idea, width=18)
        e_idea.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["add_ideas"] = (f_idea, {"idea_id": e_idea})

        f_rem_idea = ttk.Frame(self.param_frame)
        ttk.Label(f_rem_idea, text="削除する国民精神ID:").grid(row=0, column=0, sticky="w", pady=2)
        e_rem_idea = ttk.Entry(f_rem_idea, width=18)
        e_rem_idea.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["remove_ideas"] = (f_rem_idea, {"remove_id": e_rem_idea})

        f_swap_idea = ttk.Frame(self.param_frame)
        ttk.Label(f_swap_idea, text="削除する国民精神ID:").grid(row=0, column=0, sticky="w", pady=2)
        e_swap_rem = ttk.Entry(f_swap_idea, width=18)
        e_swap_rem.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_swap_idea, text="追加する国民精神ID:").grid(row=1, column=0, sticky="w", pady=2)
        e_swap_add = ttk.Entry(f_swap_idea, width=18)
        e_swap_add.grid(row=1, column=1, padx=2, pady=2)
        self.p_entries["swap_ideas"] = (f_swap_idea, {"remove_idea": e_swap_rem, "add_idea": e_swap_add})

        f_res = ttk.Frame(self.param_frame)
        ttk.Label(f_res, text="研究枠数 (例: 1):").grid(row=0, column=0, sticky="w", pady=2)
        e_res = ttk.Entry(f_res, width=12)
        e_res.insert(0, "1")
        e_res.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["add_research_slot"] = (f_res, {"value": e_res})

        f_fac = ttk.Frame(self.param_frame)
        ttk.Label(f_fac, text="陣営名 (内部名):").grid(row=0, column=0, sticky="w", pady=2)
        e_fac = ttk.Entry(f_fac, width=15)
        e_fac.insert(0, "test")
        e_fac.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["create_faction"] = (f_fac, {"faction_name": e_fac})

        f_doc = ttk.Frame(self.param_frame)
        ttk.Label(f_doc, text="ボーナス名:").grid(row=0, column=0, sticky="w", pady=2)
        e_doc_name = ttk.Entry(f_doc, width=15)
        e_doc_name.insert(0, "land_doc_bonus")
        e_doc_name.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_doc, text="軽減率 (例: 0.25):").grid(row=1, column=0, sticky="w", pady=2)
        e_doc_red = ttk.Entry(f_doc, width=15)
        e_doc_red.insert(0, "0.25")
        e_doc_red.grid(row=1, column=1, padx=2, pady=2)
        ttk.Label(f_doc, text="使用回数 (uses):").grid(row=2, column=0, sticky="w", pady=2)
        e_doc_uses = ttk.Entry(f_doc, width=15)
        e_doc_uses.insert(0, "2")
        e_doc_uses.grid(row=2, column=1, padx=2, pady=2)
        ttk.Label(f_doc, text="カテゴリ:").grid(row=3, column=0, sticky="w", pady=2)
        e_doc_cat = ttk.Entry(f_doc, width=15)
        e_doc_cat.insert(0, "land_doctrine")
        e_doc_cat.grid(row=3, column=1, padx=2, pady=2)
        self.p_entries["doctrine_bonus"] = (f_doc, {"doc_name": e_doc_name, "reduction": e_doc_red, "uses": e_doc_uses, "category": e_doc_cat})

        f_val = ttk.Frame(self.param_frame)
        ttk.Label(f_val, text="数量:").grid(row=0, column=0, sticky="w", pady=2)
        e_val = ttk.Entry(f_val, width=12)
        e_val.grid(row=0, column=1, padx=2, pady=2)

        f_stab = ttk.Frame(self.param_frame)
        ttk.Label(f_stab, text="安定度 (例: 0.1):").grid(row=0, column=0, sticky="w", pady=2)
        e_stab = ttk.Entry(f_stab, width=12)
        e_stab.insert(0, "0.1")
        e_stab.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["add_stability"] = (f_stab, {"value": e_stab})

        f_war_sup = ttk.Frame(self.param_frame)
        ttk.Label(f_war_sup, text="戦争協力度 (例: 0.1):").grid(row=0, column=0, sticky="w", pady=2)
        e_war_sup = ttk.Entry(f_war_sup, width=12)
        e_war_sup.insert(0, "0.1")
        e_war_sup.grid(row=0, column=1, padx=2, pady=2)
        self.p_entries["add_war_support"] = (f_war_sup, {"value": e_war_sup})

        self.p_entries["political_power"] = (f_val, {"value": e_val})
        self.p_entries["command_power"] = (f_val, {"value": e_val})
        self.p_entries["manpower"] = (f_val, {"value": e_val})
        self.p_entries["army_experience"] = (f_val, {"value": e_val})
        self.p_entries["navy_experience"] = (f_val, {"value": e_val})
        self.p_entries["air_experience"] = (f_val, {"value": e_val})
        self.p_entries["industrial_complex"] = (f_val, {"value": e_val})
        self.p_entries["arms_factory"] = (f_val, {"value": e_val})
        self.p_entries["dockyard"] = (f_val, {"value": e_val})
        self.p_entries["industrial_complex "] = (f_val, {"value": e_val})
        self.p_entries["arms_factory "] = (f_val, {"value": e_val})

        f_name = ttk.Frame(self.param_frame)
        rename_entries = {}
        for row, (key, label) in enumerate((("new_name", "新しい国名"), ("definite_name", "正式名（任意）"), ("adjective", "形容詞（任意）"))):
            ttk.Label(f_name, text=label).grid(row=row, column=0, sticky="w", pady=2)
            entry = ttk.Entry(f_name, width=22)
            entry.grid(row=row, column=1, sticky="ew", pady=2)
            rename_entries[key] = entry
        ttk.Label(f_name, text="国タグを維持して表示国名を変更します。\n翻訳コードも出力・保存してください。", wraplength=290).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        self.p_entries["country_name"] = (f_name, rename_entries)

        # Dynamic modifier: give it, change its values with one of its "changes", or remove it.
        f_dyn = ttk.Frame(self.param_frame)
        ttk.Label(f_dyn, text="モディファイアID:").grid(row=0, column=0, sticky="w", pady=2)
        dyn_id = ttk.Combobox(f_dyn, width=22, postcommand=lambda: dyn_id.configure(values=self.dynamic_modifier_ids()))
        dyn_id.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_dyn, text="操作:").grid(row=1, column=0, sticky="w", pady=2)
        dyn_action = ttk.Combobox(f_dyn, width=22, postcommand=lambda: dyn_action.configure(values=self.dynamic_modifier_actions(dyn_id.get().strip())))
        dyn_action.grid(row=1, column=1, padx=2, pady=2)
        dyn_action.set("add")
        ttk.Label(f_dyn, text="add＝付与（初期値で開始）、remove＝除去、そのほかはダイナミックモディファイア画面の「変更」のキー（値を増減）です。",
                  wraplength=290).grid(row=2, column=0, columnspan=2, sticky="w", pady=4)
        self.p_entries["dynamic_modifier"] = (f_dyn, {"modifier": dyn_id, "action": dyn_action})

        # Super event: show one of the super events made on the スーパーイベント screen.
        f_super = ttk.Frame(self.param_frame)
        ttk.Label(f_super, text="スーパーイベントID:").grid(row=0, column=0, sticky="w", pady=2)
        super_id = ttk.Combobox(f_super, width=22, postcommand=lambda: super_id.configure(values=self.super_event_ids()))
        super_id.grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(f_super, text="スーパーイベント画面で作った演出（大きな画像・見出し・音）を、このNFの完了時に表示します。",
                  wraplength=290).grid(row=1, column=0, columnspan=2, sticky="w", pady=4)
        self.p_entries["super_event"] = (f_super, {"event": super_id})

        f_cust = ttk.Frame(self.param_frame)
        ttk.Label(f_cust, text="カスタム効果（手動記述）", font=("Helvetica", 8)).pack(anchor="w")
        self.custom_reward_text = tk.Text(f_cust, height=4, font=("Consolas", 9), wrap=tk.NONE, relief=tk.SOLID, bd=1)
        self.custom_reward_text.pack(fill=tk.X, pady=(3, 0))
        ttk.Button(f_cust, text="ゲームの全効果から検索して入れる…", command=self.open_effect_picker).pack(anchor="w", pady=(4, 0))
        self.p_entries["custom"] = (f_cust, {})

        self.on_reward_type_change(None)

    @staticmethod
    def _read_localisation_near(script_path, wanted_keys):
        root = Path(script_path).parent.parent / "localisation"
        if not root.exists():
            return {}
        values = {}
        pattern = re.compile(r'^\s*([A-Za-z0-9_.-]+):\d+\s+"((?:\\.|[^"\\])*)"', re.MULTILINE)
        files = sorted(root.rglob("*.yml"), key=lambda p: ("japanese" not in str(p).casefold(), "english" not in str(p).casefold()))
        for path in files[:500]:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError):
                continue
            for key, raw in pattern.findall(text):
                if key in wanted_keys and key not in values:
                    escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                    values[key] = re.sub(r"\\(.)", lambda match: escapes.get(match[1], match[0]), raw)
        return values

    @staticmethod
    def _raw_node(source, node):
        return source[node.start:node.end].strip()

    def import_event_file(self):
        path = filedialog.askopenfilename(title="既存のイベントスクリプトを選択", filetypes=[("HOI4 script", "*.txt"), ("すべてのファイル", "*.*")])
        if not path:
            return
        try:
            source = Path(path).read_text(encoding="utf-8-sig")
            root_nodes = parse_script(source)
            roots = node_map(root_nodes)
            namespace = node_value(roots.get("add_namespace"), "my_namespace")
            events = [node for node in root_nodes if node.key == "country_event" and node.value is None]
            if not events:
                raise ValueError("country_event = { ... } が見つかりません。")
            base = copy.deepcopy(self.event_slots_data[0])
            for key in EVENT_FIELDS:
                base[key] = ""
            base.update({"ev_ent_ns": namespace, "ev_ent_pic": "GFX_report_event_generic_handshake", "ev_id_suffix": "", "ev_raw_extra": "", "ev_var_triggered": True, "ev_var_enable_opt_b": False, "ev_ent_opt_a_ai_factor": "100", "ev_ent_opt_b_ai_factor": "0", "ev_txt_opt_a_custom": "", "ev_txt_opt_b_custom": ""})
            slots = [copy.deepcopy(base) for _ in range(5)]
            assigned, localization_keys = [], set()
            for event in events:
                fields = node_map(event.children)
                event_id = node_value(fields.get("id"))
                match = re.match(r"^(.*)\.(\d+)$", event_id)
                event_ns, suffix = (match.group(1), match.group(2)) if match else (namespace, "")
                try:
                    index = int(suffix) - 1
                except ValueError:
                    index = -1
                if not 0 <= index < 5 or index in assigned:
                    index = next((i for i in range(5) if i not in assigned), -1)
                if index < 0:
                    continue
                assigned.append(index)
                slot = copy.deepcopy(base)
                slot["ev_ent_ns"], slot["ev_id_suffix"] = event_ns, suffix if suffix else str(index + 1)
                slot["ev_ent_pic"] = node_value(fields.get("picture"), base["ev_ent_pic"])
                slot["ev_var_triggered"] = node_value(fields.get("is_triggered_only"), "yes").lower() == "yes"
                title_key, desc_key = node_value(fields.get("title")), node_value(fields.get("desc"))
                localization_keys.update((title_key, desc_key))
                slot["ev_ent_title"], slot["ev_ent_desc"] = title_key, desc_key
                options = [node for node in event.children if node.key == "option" and node.value is None]
                for oi, option in enumerate(options[:2]):
                    suffix_letter = "a" if oi == 0 else "b"
                    prefix = f"ev_ent_opt_{suffix_letter}_"
                    data = node_map(option.children)
                    localization_key = node_value(data.get("name"))
                    localization_keys.add(localization_key)
                    slot[prefix + "name"] = localization_key
                    ai = data.get("ai_chance")
                    if ai:
                        slot[prefix + "ai_factor"] = node_value(node_map(ai.children).get("factor"), slot[prefix + "ai_factor"])
                    if suffix_letter == "b":
                        slot["ev_var_enable_opt_b"] = True
                    custom = []
                    field_by_effect = {
                        "add_state_core": "core_state", "transfer_state": "transfer_state", "puppet": "puppet_tag",
                        "add_political_power": "pp", "add_ideas": "idea", "add_stability": "stability",
                        "add_war_support": "war_support",
                    }
                    def assign_effect(effect, target=""):
                        key = effect.key
                        if key in field_by_effect:
                            destination = prefix + field_by_effect[key]
                            value = node_value(effect)
                            slot[destination] = " ".join(filter(None, (slot[destination], value)))
                            if target:
                                slot[prefix + "target_tag"] = target
                        elif key == "country_event":
                            if target:
                                slot[prefix + "send_event_tag"] = target
                            slot[prefix + "send_event_id"] = node_value(effect)
                        elif key == "ai_chance":
                            pass
                        elif key and effect.value is None and re.fullmatch(r"[A-Za-z0-9_-]{3}", key):
                            for inner in effect.children:
                                before = dict(slot)
                                assign_effect(inner, key)
                                if slot == before:
                                    custom.append(self._raw_node(source, inner))
                        else:
                            custom.append(self._raw_node(source, effect))
                    for child in option.children:
                        if child.key not in ("name", "ai_chance"):
                            assign_effect(child)
                    text_key = "ev_txt_opt_a_custom" if suffix_letter == "a" else "ev_txt_opt_b_custom"
                    slot[text_key] = "\n".join(custom)
                known_top = {"id", "title", "desc", "picture", "is_triggered_only", "option"}
                extras = [self._raw_node(source, child) for child in event.children if child.key not in known_top]
                slot["ev_raw_extra"] = "\n".join(extras)
                slots[index] = slot
            loc = self._read_localisation_near(path, localization_keys)
            for slot in slots:
                for key in ("ev_ent_title", "ev_ent_desc", "ev_ent_opt_a_name", "ev_ent_opt_b_name"):
                    slot[key] = loc.get(slot.get(key, ""), slot.get(key, ""))
            if not messagebox.askyesno("イベント読込", f"{len(assigned)} 件のイベントを読み込み、全イベントスロットを置き換えますか？"):
                return
            self.save_current_event_slot()
            self.event_slots_data = slots
            self.current_event_slot = assigned[0] if assigned else 0
            self.cmb_event_slot.current(self.current_event_slot)
            self.load_event_slot(self.current_event_slot)
            self.generate_event_code()
            self.set_status(f"{len(assigned)} 件の既存イベントを読み込みました")
            if len(events) > 5:
                messagebox.showwarning("イベント読込", "スロット上限5件のため、残りのイベントは読み込みませんでした。")
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("イベント読込", f"イベントを読み込めませんでした。\n{exc}")

    def save_current_event_slot(self):
        idx = self.current_event_slot
        slot_dict = {key: self.event_slots_data[idx].get(key, "") for key in ("ev_id_suffix", "ev_raw_extra")}
        for name in EVENT_FIELDS:
            if hasattr(self, name):
                slot_dict[name] = getattr(self, name).get()
        slot_dict["ev_var_triggered"] = self.ev_var_triggered.get()
        slot_dict["ev_var_enable_opt_b"] = self.ev_var_enable_opt_b.get()
        slot_dict["ev_txt_opt_a_custom"] = self.ev_txt_opt_a_custom.get("1.0", tk.END).strip()
        slot_dict["ev_txt_opt_b_custom"] = self.ev_txt_opt_b_custom.get("1.0", tk.END).strip()
        self.event_slots_data[idx] = slot_dict

    def load_event_slot(self, idx):
        data = self.event_slots_data[idx]
        for name in EVENT_FIELDS:
            val = data.get(name, "")
            # 互換性保持（以前の単一選択肢フィールドからの移行）
            if not val:
                old_map = {
                    "ev_ent_opt_a_name": "ev_ent_opt_name",
                    "ev_ent_opt_a_ai_factor": "ev_ent_ai_factor",
                    "ev_ent_opt_a_target_tag": "ev_ent_target_tag",
                    "ev_ent_opt_a_core_state": "ev_ent_core_state",
                    "ev_ent_opt_a_transfer_state": "ev_ent_transfer_state",
                    "ev_ent_opt_a_puppet_tag": "ev_ent_puppet_tag",
                    "ev_ent_opt_a_pp": "ev_ent_pp",
                    "ev_ent_opt_a_idea": "ev_ent_idea",
                    "ev_ent_opt_a_stability": "ev_ent_stability",
                    "ev_ent_opt_a_war_support": "ev_ent_war_support",
                }
                if name in old_map:
                    val = data.get(old_map[name], "")

            default_val = "my_namespace" if name == "ev_ent_ns" and not val else val
            if hasattr(self, name):
                self._set_entry_value(getattr(self, name), default_val)

        self.ev_var_triggered.set(data.get("ev_var_triggered", True))
        self.ev_var_enable_opt_b.set(data.get("ev_var_enable_opt_b", False))

        self.ev_txt_opt_a_custom.delete("1.0", tk.END)
        c_a = data.get("ev_txt_opt_a_custom") or data.get("ev_txt_custom", "")
        self.ev_txt_opt_a_custom.insert("1.0", c_a)

        self.ev_txt_opt_b_custom.delete("1.0", tk.END)
        c_b = data.get("ev_txt_opt_b_custom", "")
        self.ev_txt_opt_b_custom.insert("1.0", c_b)

    def on_event_slot_change(self, event=None):
        new_idx = self.cmb_event_slot.current()
        if new_idx != -1 and new_idx != self.current_event_slot:
            self.save_current_event_slot()
            self.current_event_slot = new_idx
            self.load_event_slot(new_idx)
            self.generate_event_code()

    def setup_event_tab(self, parent):
        self.event_canvas_scroll = tk.Canvas(parent, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=self.event_canvas_scroll.yview)
        scrollable_frame = ttk.Frame(self.event_canvas_scroll)

        scrollable_frame.bind("<Configure>", lambda e: self.event_canvas_scroll.configure(scrollregion=self.event_canvas_scroll.bbox("all")))
        self.event_canvas_scroll.create_window((0, 0), window=scrollable_frame, anchor="nw")
        self.event_canvas_scroll.configure(yscrollcommand=scrollbar.set)

        self.event_canvas_scroll.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        slot_frame = ttk.LabelFrame(scrollable_frame, text=" 💾 イベント保存スロット ", padding=8)
        slot_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(slot_frame, text="選択中スロット:").pack(side=tk.LEFT, padx=5)
        slot_options = [f"スロット {i+1}" for i in range(5)]
        self.cmb_event_slot = ttk.Combobox(slot_frame, state="readonly", values=slot_options, width=22)
        self.cmb_event_slot.set("スロット 1")
        self.cmb_event_slot.pack(side=tk.LEFT, padx=5)
        self.cmb_event_slot.bind("<<ComboboxSelected>>", self.on_event_slot_change)
        ttk.Button(slot_frame, text="既存イベントから読み込み…", command=self.import_event_file).pack(side=tk.RIGHT, padx=5)

        g_base = ttk.LabelFrame(scrollable_frame, text=" イベント基本設定 ", padding=8)
        g_base.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(g_base, text="Namespace:").grid(row=0, column=0, sticky="w", pady=2)
        self.ev_ent_ns = ttk.Entry(g_base, width=20)
        self.ev_ent_ns.insert(0, "my_namespace")
        self.ev_ent_ns.grid(row=0, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(g_base, text="タイトル (YAML用):").grid(row=1, column=0, sticky="w", pady=2)
        self.ev_ent_title = ttk.Entry(g_base, width=20)
        self.ev_ent_title.grid(row=1, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(g_base, text="説明 (YAML用):").grid(row=1, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_desc = ttk.Entry(g_base, width=20)
        self.ev_ent_desc.grid(row=1, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(g_base, text="画像 (picture):").grid(row=2, column=0, sticky="w", pady=2)
        self.ev_ent_pic = ttk.Entry(g_base, width=35)
        self.ev_ent_pic.insert(0, "GFX_report_event_generic_handshake")
        self.ev_ent_pic.grid(row=2, column=1, columnspan=3, sticky="w", pady=2, padx=5)

        self.ev_var_triggered = tk.BooleanVar(value=True)
        ttk.Checkbutton(g_base, text="is_triggered_only = yes", variable=self.ev_var_triggered).grid(row=3, column=0, columnspan=2, sticky="w", pady=5)

        # 選択肢設定 Notebook
        opt_notebook = ttk.Notebook(scrollable_frame)
        opt_notebook.pack(fill=tk.X, padx=10, pady=5)

        # Tab 1: Option A
        tab_opt_a = ttk.Frame(opt_notebook, padding=8)
        opt_notebook.add(tab_opt_a, text=" 選択肢 A (Option A) ")

        ttk.Label(tab_opt_a, text="選択肢名 (YAML用):").grid(row=0, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_name = ttk.Entry(tab_opt_a, width=20)
        self.ev_ent_opt_a_name.grid(row=0, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="AI確率 (ai_chance factor):").grid(row=0, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_a_ai_factor = ttk.Entry(tab_opt_a, width=10)
        self.ev_ent_opt_a_ai_factor.insert(0, "100")
        self.ev_ent_opt_a_ai_factor.grid(row=0, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="イベント送信先 Tag:").grid(row=1, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_send_event_tag = ttk.Entry(tab_opt_a, width=12)
        self.ev_ent_opt_a_send_event_tag.grid(row=1, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="送信イベント ID (例: ns.2):").grid(row=1, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_a_send_event_id = ttk.Entry(tab_opt_a, width=20)
        self.ev_ent_opt_a_send_event_id.grid(row=1, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="効果対象国 Tag:").grid(row=2, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_target_tag = ttk.Entry(tab_opt_a, width=12)
        self.ev_ent_opt_a_target_tag.grid(row=2, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="中核州追加 (複数: 123, 456):").grid(row=3, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_core_state = ttk.Entry(tab_opt_a, width=20)
        self.ev_ent_opt_a_core_state.grid(row=3, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="州の割譲 (複数: 123, 456):").grid(row=3, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_a_transfer_state = ttk.Entry(tab_opt_a, width=20)
        self.ev_ent_opt_a_transfer_state.grid(row=3, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="傀儡化対象 Tag (puppet):").grid(row=4, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_puppet_tag = ttk.Entry(tab_opt_a, width=12)
        self.ev_ent_opt_a_puppet_tag.grid(row=4, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="政治力獲得 (add_pp):").grid(row=4, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_a_pp = ttk.Entry(tab_opt_a, width=12)
        self.ev_ent_opt_a_pp.grid(row=4, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="国民精神追加 (add_ideas):").grid(row=5, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_idea = ttk.Entry(tab_opt_a, width=20)
        self.ev_ent_opt_a_idea.grid(row=5, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="安定度 (add_stability):").grid(row=6, column=0, sticky="w", pady=2)
        self.ev_ent_opt_a_stability = ttk.Entry(tab_opt_a, width=12)
        self.ev_ent_opt_a_stability.grid(row=6, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="戦争協力度 (add_war_support):").grid(row=6, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_a_war_support = ttk.Entry(tab_opt_a, width=12)
        self.ev_ent_opt_a_war_support.grid(row=6, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_a, text="カスタム効果 (手動記述):").grid(row=7, column=0, columnspan=2, sticky="w", pady=(5, 2))
        self.ev_txt_opt_a_custom = tk.Text(tab_opt_a, height=3, width=50, font=("Consolas", 9))
        self.ev_txt_opt_a_custom.grid(row=8, column=0, columnspan=4, sticky="ew", pady=2, padx=2)

        # Tab 2: Option B
        tab_opt_b = ttk.Frame(opt_notebook, padding=8)
        opt_notebook.add(tab_opt_b, text=" 選択肢 B (Option B) ")

        self.ev_var_enable_opt_b = tk.BooleanVar(value=False)
        ttk.Checkbutton(tab_opt_b, text="二つ目の選択肢 (Option B) を有効にする", variable=self.ev_var_enable_opt_b, command=self.generate_event_code).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 5))

        ttk.Label(tab_opt_b, text="選択肢名 (YAML用):").grid(row=1, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_name = ttk.Entry(tab_opt_b, width=20)
        self.ev_ent_opt_b_name.grid(row=1, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="AI確率 (ai_chance factor):").grid(row=1, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_b_ai_factor = ttk.Entry(tab_opt_b, width=10)
        self.ev_ent_opt_b_ai_factor.insert(0, "0")
        self.ev_ent_opt_b_ai_factor.grid(row=1, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="イベント送信先 Tag:").grid(row=2, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_send_event_tag = ttk.Entry(tab_opt_b, width=12)
        self.ev_ent_opt_b_send_event_tag.grid(row=2, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="送信イベント ID (例: ns.2):").grid(row=2, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_b_send_event_id = ttk.Entry(tab_opt_b, width=20)
        self.ev_ent_opt_b_send_event_id.grid(row=2, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="効果対象国 Tag:").grid(row=3, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_target_tag = ttk.Entry(tab_opt_b, width=12)
        self.ev_ent_opt_b_target_tag.grid(row=3, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="中核州追加 (複数: 123, 456):").grid(row=4, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_core_state = ttk.Entry(tab_opt_b, width=20)
        self.ev_ent_opt_b_core_state.grid(row=4, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="州の割譲 (複数: 123, 456):").grid(row=4, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_b_transfer_state = ttk.Entry(tab_opt_b, width=20)
        self.ev_ent_opt_b_transfer_state.grid(row=4, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="傀儡化対象 Tag (puppet):").grid(row=5, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_puppet_tag = ttk.Entry(tab_opt_b, width=12)
        self.ev_ent_opt_b_puppet_tag.grid(row=5, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="政治力獲得 (add_pp):").grid(row=5, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_b_pp = ttk.Entry(tab_opt_b, width=12)
        self.ev_ent_opt_b_pp.grid(row=5, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="国民精神追加 (add_ideas):").grid(row=6, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_idea = ttk.Entry(tab_opt_b, width=20)
        self.ev_ent_opt_b_idea.grid(row=6, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="安定度 (add_stability):").grid(row=7, column=0, sticky="w", pady=2)
        self.ev_ent_opt_b_stability = ttk.Entry(tab_opt_b, width=12)
        self.ev_ent_opt_b_stability.grid(row=7, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="戦争協力度 (add_war_support):").grid(row=7, column=2, sticky="w", pady=2, padx=(15, 0))
        self.ev_ent_opt_b_war_support = ttk.Entry(tab_opt_b, width=12)
        self.ev_ent_opt_b_war_support.grid(row=7, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(tab_opt_b, text="カスタム効果 (手動記述):").grid(row=8, column=0, columnspan=2, sticky="w", pady=(5, 2))
        self.ev_txt_opt_b_custom = tk.Text(tab_opt_b, height=3, width=50, font=("Consolas", 9))
        self.ev_txt_opt_b_custom.grid(row=9, column=0, columnspan=4, sticky="ew", pady=2, padx=2)

        # イベント自動更新用のバインド設定
        all_entries = [
            self.ev_ent_ns, self.ev_ent_title, self.ev_ent_desc, self.ev_ent_pic,
            self.ev_ent_opt_a_name, self.ev_ent_opt_a_ai_factor, self.ev_ent_opt_a_send_event_tag,
            self.ev_ent_opt_a_send_event_id, self.ev_ent_opt_a_target_tag, self.ev_ent_opt_a_core_state,
            self.ev_ent_opt_a_transfer_state, self.ev_ent_opt_a_puppet_tag, self.ev_ent_opt_a_pp,
            self.ev_ent_opt_a_idea, self.ev_ent_opt_a_stability, self.ev_ent_opt_a_war_support,
            self.ev_ent_opt_b_name, self.ev_ent_opt_b_ai_factor, self.ev_ent_opt_b_send_event_tag,
            self.ev_ent_opt_b_send_event_id, self.ev_ent_opt_b_target_tag, self.ev_ent_opt_b_core_state,
            self.ev_ent_opt_b_transfer_state, self.ev_ent_opt_b_puppet_tag, self.ev_ent_opt_b_pp,
            self.ev_ent_opt_b_idea, self.ev_ent_opt_b_stability, self.ev_ent_opt_b_war_support,
        ]
        for entry in all_entries:
            entry.bind("<KeyRelease>", lambda e: self.generate_event_code())

        self.ev_txt_opt_a_custom.bind("<KeyRelease>", lambda e: self.generate_event_code())
        self.ev_txt_opt_b_custom.bind("<KeyRelease>", lambda e: self.generate_event_code())

        btn_frame = ttk.Frame(scrollable_frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=8)

        ttk.Button(btn_frame, text="⚙️ コード生成", command=self.generate_event_code).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="📋 クリップボードへコピー", command=lambda: self.copy_to_clipboard(self.txt_event, "イベントコード")).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="📜 保存 (.txt)", command=self.save_event_to_file).pack(side=tk.RIGHT, padx=2)

        self.txt_event = tk.Text(scrollable_frame, font=("Consolas", 10), height=16, wrap=tk.NONE, relief=tk.SOLID, bd=1)
        self.txt_event.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    def generate_event_code(self):
        self.save_current_event_slot()
        
        events_code_list = []
        slot = self.event_slots_data[self.current_event_slot]
        main_ns = slot.get("ev_ent_ns", "").strip() or "my_namespace"

        def parse_multi_ids(text):
            if not text:
                return []
            return [item.strip() for item in re.split(r"[,\s]+", text) if item.strip()]

        def build_option_block(opt_key, opt_name, ai_factor, send_event_tag, send_event_id,
                               target_tag, core_state, transfer_state, puppet_tag,
                               pp_val, idea_val, stability_val, war_support_val, custom_val):
            effects_code = ""
            target_effects = ""

            # 複数の中核州追加に対応
            for cid in parse_multi_ids(core_state):
                target_effects += f"\t\t\tadd_state_core = {cid}\n"

            # 複数の州割譲に対応
            for tid in parse_multi_ids(transfer_state):
                target_effects += f"\t\t\ttransfer_state = {tid}\n"

            if target_effects:
                if target_tag:
                    effects_code += f"\t\t{target_tag} = {{\n{target_effects}\t\t}}\n"
                else:
                    effects_code += f"{target_effects}"

            if puppet_tag:
                if target_tag:
                    effects_code += f"\t\t{target_tag} = {{\n\t\t\tpuppet = {puppet_tag}\n\t\t}}\n"
                else:
                    effects_code += f"\t\tpuppet = {puppet_tag}\n"

            # 他国または自国へのイベント送信に対応
            if send_event_id:
                if send_event_tag:
                    effects_code += f"\t\t{send_event_tag} = {{\n\t\t\tcountry_event = {send_event_id}\n\t\t}}\n"
                else:
                    effects_code += f"\t\tcountry_event = {send_event_id}\n"

            if pp_val:
                effects_code += f"\t\tadd_political_power = {pp_val}\n"
            if idea_val:
                effects_code += self.idea_reward_code(idea_val, "\t\t")
            if stability_val:
                effects_code += f"\t\tadd_stability = {stability_val}\n"
            if war_support_val:
                effects_code += f"\t\tadd_war_support = {war_support_val}\n"
            if custom_val:
                for line in custom_val.splitlines():
                    if line.strip():
                        effects_code += f"\t\t{line}\n"

            ai_chance_str = f"\n\t\tai_chance = {{ factor = {ai_factor} }}" if ai_factor else ""

            return f"\toption = {{\n\t\tname = {opt_key}{ai_chance_str}\n{effects_code}\t}}"

        idx = self.current_event_slot
        slot = self.event_slots_data[idx]
        ns = slot.get("ev_ent_ns", "").strip() or "my_namespace"
        picture = slot.get("ev_ent_pic", "").strip() or "GFX_report_event_generic_handshake"
        triggered = "yes" if slot.get("ev_var_triggered", True) else "no"

        ev_id = f"{ns}.{slot.get('ev_id_suffix') or idx+1}"

        # 選択肢 A のパラメータ取得
        opt_a_name = slot.get("ev_ent_opt_a_name", "").strip() or slot.get("ev_ent_opt_name", "").strip()
        opt_a_ai_factor = slot.get("ev_ent_opt_a_ai_factor", "").strip() or slot.get("ev_ent_ai_factor", "100")
        opt_a_send_event_tag = slot.get("ev_ent_opt_a_send_event_tag", "").strip()
        opt_a_send_event_id = slot.get("ev_ent_opt_a_send_event_id", "").strip()
        opt_a_target_tag = slot.get("ev_ent_opt_a_target_tag", "").strip() or slot.get("ev_ent_target_tag", "").strip()
        opt_a_core_state = slot.get("ev_ent_opt_a_core_state", "").strip() or slot.get("ev_ent_core_state", "").strip()
        opt_a_transfer_state = slot.get("ev_ent_opt_a_transfer_state", "").strip() or slot.get("ev_ent_transfer_state", "").strip()
        opt_a_puppet_tag = slot.get("ev_ent_opt_a_puppet_tag", "").strip() or slot.get("ev_ent_puppet_tag", "").strip()
        opt_a_pp = slot.get("ev_ent_opt_a_pp", "").strip() or slot.get("ev_ent_pp", "").strip()
        opt_a_idea = slot.get("ev_ent_opt_a_idea", "").strip() or slot.get("ev_ent_idea", "").strip()
        opt_a_stability = slot.get("ev_ent_opt_a_stability", "").strip() or slot.get("ev_ent_stability", "").strip()
        opt_a_war_support = slot.get("ev_ent_opt_a_war_support", "").strip() or slot.get("ev_ent_war_support", "").strip()
        opt_a_custom = slot.get("ev_txt_opt_a_custom", "").strip() or slot.get("ev_txt_custom", "").strip()

        option_a_str = build_option_block(
            f"{ev_id}.a", opt_a_name, opt_a_ai_factor, opt_a_send_event_tag, opt_a_send_event_id,
            opt_a_target_tag, opt_a_core_state, opt_a_transfer_state, opt_a_puppet_tag,
            opt_a_pp, opt_a_idea, opt_a_stability, opt_a_war_support, opt_a_custom
        )

        # 選択肢 B のパラメータ取得
        enable_opt_b = slot.get("ev_var_enable_opt_b", False)
        opt_b_name = slot.get("ev_ent_opt_b_name", "").strip()
        opt_b_ai_factor = slot.get("ev_ent_opt_b_ai_factor", "").strip()
        opt_b_send_event_tag = slot.get("ev_ent_opt_b_send_event_tag", "").strip()
        opt_b_send_event_id = slot.get("ev_ent_opt_b_send_event_id", "").strip()
        opt_b_target_tag = slot.get("ev_ent_opt_b_target_tag", "").strip()
        opt_b_core_state = slot.get("ev_ent_opt_b_core_state", "").strip()
        opt_b_transfer_state = slot.get("ev_ent_opt_b_transfer_state", "").strip()
        opt_b_puppet_tag = slot.get("ev_ent_opt_b_puppet_tag", "").strip()
        opt_b_pp = slot.get("ev_ent_opt_b_pp", "").strip()
        opt_b_idea = slot.get("ev_ent_opt_b_idea", "").strip()
        opt_b_stability = slot.get("ev_ent_opt_b_stability", "").strip()
        opt_b_war_support = slot.get("ev_ent_opt_b_war_support", "").strip()
        opt_b_custom = slot.get("ev_txt_opt_b_custom", "").strip()

        has_opt_b_content = any([
            opt_b_name, opt_b_send_event_id, opt_b_target_tag, opt_b_core_state,
            opt_b_transfer_state, opt_b_puppet_tag, opt_b_pp, opt_b_idea,
            opt_b_stability, opt_b_war_support, opt_b_custom
        ])

        options_blocks = [option_a_str]
        if enable_opt_b or has_opt_b_content:
            option_b_str = build_option_block(
                f"{ev_id}.b", opt_b_name, opt_b_ai_factor, opt_b_send_event_tag, opt_b_send_event_id,
                opt_b_target_tag, opt_b_core_state, opt_b_transfer_state, opt_b_puppet_tag,
                opt_b_pp, opt_b_idea, opt_b_stability, opt_b_war_support, opt_b_custom
            )
            options_blocks.append(option_b_str)

        combined_options = "\n\n".join(options_blocks)

        block = f"""# 国家イベント (Slot {idx+1})
country_event = {{
\tid = {ev_id}
\ttitle = {ev_id}.t
\tdesc = {ev_id}.d
\tpicture = {picture}

\tis_triggered_only = {triggered}

{combined_options}
{slot.get('ev_raw_extra', '')}
}}"""
        events_code_list.append(block)

        ns_header = f"add_namespace = {main_ns}"
        full_code = f"{ns_header}\n\n" + "\n\n".join(events_code_list)

        self.txt_event.delete("1.0", tk.END)
        self.txt_event.insert(tk.END, full_code.strip())
        self.update_outputs(force_rebuild=False)
        self.set_status(f"スロット {self.current_event_slot+1} のイベントコードを生成しました")

    @staticmethod
    def _empty_idea_slot():
        return dict(id="", name="", desc="", picture="GFX_idea_generic", unavailable_if_puppet=False,
                    modifiers={}, equipment={})

    @staticmethod
    def _idea_slot_has_content(slot):
        return (any(slot.get(key, "") for key in ("id", "name", "desc", "unavailable_if_puppet"))
                or slot.get("picture", "") not in ("", "GFX_idea_generic")
                or any(value for key in ("modifiers", "equipment") for value in slot.get(key, {}).values())
                or any(value for key, value in slot.items() if key.startswith("import_")))

    def _refresh_idea_slot_controls(self):
        count = len(self.idea_slots_data)
        self.cmb_idea_slot.configure(values=[f"スロット {i+1}" for i in range(count)])
        self.current_idea_slot = max(0, min(self.current_idea_slot, count - 1))
        self.cmb_idea_slot.current(self.current_idea_slot)
        self.idea_slot_count_var.set(str(count))

    def change_idea_slot_count(self, _event=None):
        previous = len(self.idea_slots_data)
        try:
            requested = int(self.idea_slot_count_var.get())
            if not 1 <= requested <= 100:
                raise ValueError()
        except ValueError:
            self.idea_slot_count_var.set(str(previous))
            messagebox.showerror("国民精神スロット数", "スロット数は1～100で選択してください。", parent=self)
            return False
        if requested == previous:
            return True
        self.save_current_idea_slot()
        if requested < previous:
            occupied = [str(i + 1) for i, slot in enumerate(self.idea_slots_data) if i >= requested and self._idea_slot_has_content(slot)]
            if occupied and not messagebox.askyesno("国民精神スロットを減らす", "削除されるスロットに設定があります。\n対象: " + ", ".join(occupied) + "\n\nスロット数を減らして設定を削除しますか？", parent=self):
                self.idea_slot_count_var.set(str(previous))
                return False
            self.idea_slots_data = self.idea_slots_data[:requested]
        else:
            self.idea_slots_data.extend(self._empty_idea_slot() for _ in range(requested - previous))
        self._refresh_idea_slot_controls()
        self.load_idea_slot(self.current_idea_slot)
        self.generate_idea_code()
        self.set_status(f"国民精神のスロット数を{requested}に変更しました")
        return True

    def save_current_idea_slot(self):
        idx = self.current_idea_slot
        slot_dict = {key: copy.deepcopy(value) for key, value in self.idea_slots_data[idx].items() if key.startswith("import_")}
        slot_dict.update({
            "id": self.idea_ent_id.get(),
            "name": self.idea_ent_name.get(),
            "desc": self.idea_ent_desc.get(),
            "picture": self.idea_ent_pic.get(),
            "unavailable_if_puppet": self.idea_var_unavailable_if_puppet.get(),
            "modifiers": {k: e.get() for k, e in self.idea_mods.items()},
            "equipment": {k: e.get() for k, e in self.idea_eqs.items()},
        })
        self.idea_slots_data[idx] = slot_dict

    def import_idea_file(self):
        path = filedialog.askopenfilename(title="既存の国民精神スクリプトを選択", filetypes=[("HOI4 script", "*.txt"), ("すべてのファイル", "*.*")])
        if not path:
            return
        try:
            source = Path(path).read_text(encoding="utf-8-sig")
            root_nodes = parse_script(source)
            candidates = []
            def walk(nodes):
                for node in nodes:
                    if node.key and node.value is None:
                        fields = node_map(node.children)
                        if fields.get("picture") and (fields.get("removal_cost") or fields.get("modifier") or fields.get("equipment_bonus")):
                            candidates.append(node)
                        else:
                            walk(node.children)
            walk(root_nodes)
            if not candidates:
                raise ValueError("国民精神の定義が見つかりません。")
            parsed_slots, localization_keys = [], set()
            for candidate in candidates:
                fields = node_map(candidate.children)
                idea_id = candidate.key
                name_key = node_value(fields.get("name"), idea_id)
                localization_keys.update((name_key, idea_id + "_desc"))
                modifier_node = fields.get("modifier")
                all_mods = {item.key: node_value(item) for item in modifier_node.children if item.key and item.value is not None} if modifier_node else {}
                known_mods = {key: value for key, value in all_mods.items() if key in self.idea_mods}
                unknown_mods = {key: value for key, value in all_mods.items() if key not in self.idea_mods}
                equipment, equipment_extra = {}, {}
                bonus_node = fields.get("equipment_bonus")
                if bonus_node:
                    for group in bonus_node.children:
                        if not group.key or group.value is not None:
                            continue
                        group_values = {item.key: node_value(item) for item in group.children if item.key and item.value is not None}
                        for key, value in group_values.items():
                            if key in self.idea_eqs:
                                equipment[key] = value
                            else:
                                equipment_extra.setdefault(group.key, {})[key] = value
                def find_condition(node, key, value):
                    return any(child.key == key and node_value(child).lower() == value or child.value is None and find_condition(child, key, value) for child in node.children)
                unavailable = False
                available_extra = ""
                if fields.get("available"):
                    available_map = node_map(fields["available"].children)
                    subject_available = available_map.get("is_subject")
                    unavailable = bool(subject_available and node_value(subject_available).lower() == "no")
                    remaining = [item for item in fields["available"].children if item is not subject_available]
                    if remaining:
                        available_extra = " ".join(self._raw_node(source, item) for item in remaining)
                    elif not subject_available:
                        available_extra = " ".join(self._raw_node(source, item) for item in fields["available"].children)
                if fields.get("cancel") and find_condition(fields["cancel"], "is_subject", "yes"):
                    unavailable = True
                known_top = {"name", "picture", "modifier", "equipment_bonus", "removal_cost", "allowed", "allowed_civil_war", "available", "cancel"}
                raw_extra = [self._raw_node(source, item) for item in candidate.children if item.key not in known_top]
                if fields.get("cancel"):
                    cancel_conditions = [item for item in fields["cancel"].children if not (item.key == "is_subject" and node_value(item).lower() == "yes")]
                    if cancel_conditions:
                        raw_extra.append("cancel = { " + " ".join(self._raw_node(source, item) for item in cancel_conditions) + " }")
                parsed_slots.append({
                    "id": idea_id, "name": name_key, "desc": "", "picture": node_value(fields.get("picture"), "GFX_idea_generic"),
                    "unavailable_if_puppet": unavailable, "modifiers": known_mods, "equipment": equipment,
                    "import_modifier_extra": unknown_mods, "import_equipment_extra": equipment_extra,
                    "import_extra_nodes": "\n".join(raw_extra), "import_available_extra": available_extra,
                })
            localisation = self._read_localisation_near(path, localization_keys)
            for slot in parsed_slots:
                slot["name"] = localisation.get(slot["name"], slot["name"])
                slot["desc"] = localisation.get(slot["id"] + "_desc", "")
            if len(parsed_slots) > 100:
                raise ValueError("国民精神が100件を超えています。読み込むファイルを100件以下に分けてください。")
            if not messagebox.askyesno("国民精神読込", f"{len(parsed_slots)} 件を読み込み、国民精神スロットを置き換えますか？"):
                return
            self.save_current_idea_slot()
            defaults = self._empty_idea_slot()
            defaults["modifiers"] = {key: "" for key in self.idea_mods}
            defaults["equipment"] = {key: "" for key in self.idea_eqs}
            count = max(len(self.idea_slots_data), len(parsed_slots))
            slots = parsed_slots + [copy.deepcopy(defaults) for _ in range(count - len(parsed_slots))]
            for slot in slots:
                slot["modifiers"] = {**{key: "" for key in self.idea_mods}, **slot.get("modifiers", {})}
                slot["equipment"] = {**{key: "" for key in self.idea_eqs}, **slot.get("equipment", {})}
            self.idea_slots_data = slots
            self.current_idea_slot = 0
            self._refresh_idea_slot_controls()
            self.load_idea_slot(0)
            self.generate_idea_code()
            self.set_status(f"{len(parsed_slots)} 件の既存国民精神を読み込みました")
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("国民精神読込", f"国民精神を読み込めませんでした。\n{exc}")

    def load_idea_slot(self, idx):
        data = self.idea_slots_data[idx]
        self._set_entry_value(self.idea_ent_id, data.get("id", ""))
        self._set_entry_value(self.idea_ent_name, data.get("name", ""))
        self._set_entry_value(self.idea_ent_desc, data.get("desc", ""))
        self._set_entry_value(self.idea_ent_pic, data.get("picture", ""))
        self.idea_var_unavailable_if_puppet.set(data.get("unavailable_if_puppet", False))

        mods = dict(data.get("modifiers", {}))
        # Older versions offered modifier names the game does not know; carry their values over.
        for old, new in IDEA_MODIFIER_RENAMES.items():
            if mods.get(old) and not mods.get(new):
                mods[new] = mods[old]
        for k, e in self.idea_mods.items():
            self._set_entry_value(e, mods.get(k, ""))

        eqs = data.get("equipment", {})
        for k, e in self.idea_eqs.items():
            self._set_entry_value(e, eqs.get(k, ""))
        self.refresh_idea_extra()

    # --- Extra modifiers (any modifier the game knows) ----------------------------------------------

    def _idea_extra(self):
        return self.idea_slots_data[self.current_idea_slot].setdefault("import_modifier_extra", {})

    def refresh_idea_extra(self):
        table = getattr(self, "idea_extra_table", None)
        if table is None:
            return
        table.delete(*table.get_children())
        try:
            from game_catalog import load_catalog
            names = {row["name"]: row["japanese"] for row in load_catalog()["modifiers"]} if self._idea_extra() else {}
        except Exception:
            names = {}
        for key, value in self._idea_extra().items():
            table.insert("", "end", iid=key, values=(key, value, names.get(key, "")))

    def set_idea_extra(self, name, value):
        if name in self.idea_mods:
            # The modifier already has its own box on this screen: fill that box instead of adding it twice.
            self._set_entry_value(self.idea_mods[name], value)
        else:
            self._idea_extra()[name] = str(value)
        self.save_current_idea_slot()
        self.refresh_idea_extra()
        self.generate_idea_code()

    def add_idea_extra(self):
        self.save_current_idea_slot()
        from game_catalog import CatalogPicker
        return CatalogPicker(self, "modifiers", self.set_idea_extra, title="国民精神に補正を追加（ゲームの全補正から検索）")

    def edit_idea_extra(self):
        chosen = self.idea_extra_table.selection()
        if not chosen:
            return None
        from tkinter import simpledialog
        name = chosen[0]
        value = simpledialog.askstring("補正の値", f"{name} の値（例 0.1 = +10%）", initialvalue=self._idea_extra().get(name, ""), parent=self)
        if value is None:
            return None
        if not re.fullmatch(r"-?\d+(\.\d+)?", value.strip()):
            messagebox.showerror("補正の値", "数値で入力してください。", parent=self); return None
        self.set_idea_extra(name, value.strip())
        return value.strip()

    def remove_idea_extra(self):
        chosen = self.idea_extra_table.selection()
        if not chosen:
            return False
        self._idea_extra().pop(chosen[0], None)
        self.save_current_idea_slot(); self.refresh_idea_extra(); self.generate_idea_code()
        return True

    def open_effect_picker(self, target=None):
        """Search every effect the game knows and insert its example into the custom reward box."""
        from game_catalog import CatalogPicker
        target = target or self.custom_reward_text
        def insert(_name, code):
            text = target.get("1.0", "end-1c")
            target.insert("end", ("\n" if text and not text.endswith("\n") else "") + code + "\n")
        return CatalogPicker(self, "effects", insert, title="NFの報酬に効果を追加（ゲームの全効果から検索）")

    def open_idea_bulk(self):
        from idea_bulk import IdeaBulkDialog
        self.save_current_idea_slot()
        return IdeaBulkDialog(self)

    def on_idea_slot_change(self, event=None):
        new_idx = self.cmb_idea_slot.current()
        if new_idx != -1 and new_idx != self.current_idea_slot:
            self.save_current_idea_slot()
            self.current_idea_slot = new_idx
            self.load_idea_slot(new_idx)
            self.generate_idea_code()

    def setup_idea_tab(self, parent):
        self.idea_canvas_scroll = tk.Canvas(parent, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=self.idea_canvas_scroll.yview)
        scrollable_frame = ttk.Frame(self.idea_canvas_scroll)

        scrollable_frame.bind("<Configure>", lambda e: self.idea_canvas_scroll.configure(scrollregion=self.idea_canvas_scroll.bbox("all")))
        self.idea_canvas_scroll.create_window((0, 0), window=scrollable_frame, anchor="nw")
        self.idea_canvas_scroll.configure(yscrollcommand=scrollbar.set)

        self.idea_canvas_scroll.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        slot_frame = ttk.LabelFrame(scrollable_frame, text=" 💾 国民精神保存スロット ", padding=8)
        slot_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(slot_frame, text="選択中スロット:").pack(side=tk.LEFT, padx=5)
        slot_options = [f"スロット {i+1}" for i in range(len(self.idea_slots_data))]
        self.cmb_idea_slot = ttk.Combobox(slot_frame, state="readonly", values=slot_options, width=22)
        self.cmb_idea_slot.set("スロット 1")
        self.cmb_idea_slot.pack(side=tk.LEFT, padx=5)
        self.cmb_idea_slot.bind("<<ComboboxSelected>>", self.on_idea_slot_change)
        ttk.Label(slot_frame, text="スロット数:").pack(side=tk.LEFT, padx=(12, 3))
        self.idea_slot_count_var = tk.StringVar(value=str(len(self.idea_slots_data)))
        self.cmb_idea_slot_count = ttk.Combobox(slot_frame, state="readonly", width=5,
                                              values=[str(i) for i in range(1, 101)], textvariable=self.idea_slot_count_var)
        self.cmb_idea_slot_count.pack(side=tk.LEFT, padx=3)
        self.cmb_idea_slot_count.bind("<<ComboboxSelected>>", self.change_idea_slot_count)
        ttk.Button(slot_frame, text="既存国民精神から読み込み…", command=self.import_idea_file).pack(side=tk.RIGHT, padx=5)

        g_base = ttk.LabelFrame(scrollable_frame, text=" 基本設定 ", padding=8)
        g_base.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(g_base, text="国民精神ID:").grid(row=0, column=0, sticky="w", pady=2)
        self.idea_ent_id = ttk.Entry(g_base, width=20)
        self.idea_ent_id.grid(row=0, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(g_base, text="表示名 (Name):").grid(row=1, column=0, sticky="w", pady=2)
        self.idea_ent_name = ttk.Entry(g_base, width=20)
        self.idea_ent_name.grid(row=1, column=1, sticky="w", pady=2, padx=5)

        ttk.Label(g_base, text="説明文 (Desc):").grid(row=1, column=2, sticky="w", pady=2, padx=(15, 0))
        self.idea_ent_desc = ttk.Entry(g_base, width=20)
        self.idea_ent_desc.grid(row=1, column=3, sticky="w", pady=2, padx=5)

        ttk.Label(g_base, text="アイコン（GFX）:").grid(row=0, column=2, sticky="w", pady=2, padx=(15, 0))
        self.idea_ent_pic = ttk.Entry(g_base, width=20)
        self.idea_ent_pic.grid(row=0, column=3, sticky="w", pady=2, padx=5)
        self.idea_var_unavailable_if_puppet = tk.BooleanVar(value=False)
        ttk.Checkbutton(g_base, text="傀儡国・従属国では取得・維持不可", variable=self.idea_var_unavailable_if_puppet, command=self.on_idea_condition_change).grid(row=2, column=0, columnspan=2, sticky="w", pady=2)

        # Any modifier the game knows: searched from the game's own list, kept in the slot's import_modifier_extra.
        g_extra = ttk.LabelFrame(scrollable_frame, text=" ゲームの全補正から追加（下の欄にない補正） ", padding=8)
        g_extra.pack(fill=tk.X, padx=10, pady=5)
        self.idea_extra_table = ttk.Treeview(g_extra, columns=("name", "value", "japanese"), show="headings", height=5, selectmode="browse")
        for key, title, width in (("name", "補正ID", 260), ("value", "値", 80), ("japanese", "日本語名", 300)):
            self.idea_extra_table.heading(key, text=title); self.idea_extra_table.column(key, width=width)
        self.idea_extra_table.pack(fill=tk.X)
        self.idea_extra_table.bind("<Double-1>", lambda _e: self.edit_idea_extra())
        extra_buttons = ttk.Frame(g_extra); extra_buttons.pack(fill=tk.X, pady=(5, 0))
        ttk.Button(extra_buttons, text="補正を検索して追加…", command=self.add_idea_extra).pack(side=tk.LEFT)
        ttk.Button(extra_buttons, text="値を変更", command=self.edit_idea_extra).pack(side=tk.LEFT, padx=5)
        ttk.Button(extra_buttons, text="削除", command=self.remove_idea_extra).pack(side=tk.LEFT)
        ttk.Button(extra_buttons, text="表からまとめて作成…", command=self.open_idea_bulk).pack(side=tk.RIGHT)

        self.idea_mods = {}

        # 1. 政治・国家補正
        g_mod_pol = ttk.LabelFrame(scrollable_frame, text=" 政治・国家補正 ", padding=8)
        g_mod_pol.pack(fill=tk.X, padx=10, pady=5)
        pol_fields = [
            ("drift_defence_factor", "イデオロギー動揺対処力", "0.25"),
            ("political_power_factor", "政治力出力補正", "0.10"),
            ("political_power_gain", "日次政治力増加", "0.5"),
            ("stability_factor", "安定度", "0.05"),
            ("war_support_factor", "戦争協力度", "0.10"),
            ("surrender_limit", "降伏限界", "0.10"),
            ("conscription", "徴兵可能人口(徴兵法系)", "0.05"),
            ("recruitable_population_factor", "徴兵可能人口補正", "0.05"),
        ]
        for i, (key, label, placeholder) in enumerate(pol_fields):
            r = i // 2
            c = (i % 2) * 2
            ttk.Label(g_mod_pol, text=f"{label} ({key}):").grid(row=r, column=c, sticky="w", pady=2, padx=2)
            ent = ttk.Entry(g_mod_pol, width=12)
            ent.grid(row=r, column=c + 1, sticky="w", pady=2, padx=(2, 15))
            self.idea_mods[key] = ent

        # 2. 建築・経済・生産補正
        g_mod_build = ttk.LabelFrame(scrollable_frame, text=" 建築・経済・生産補正 ", padding=8)
        g_mod_build.pack(fill=tk.X, padx=10, pady=5)
        build_fields = [
            ("consumer_goods_factor", "消費財割合", "-0.05"),
            ("industrial_capacity_factory", "工場出力", "0.10"),
            ("industrial_capacity_dockyard", "造船所出力", "0.10"),
            ("production_speed_arms_factory_factor", "軍需工場建設速度", "0.10"),
            ("production_speed_industrial_complex_factor", "民需工場建設速度", "0.10"),
            ("production_speed_buildings_factor", "建造速度", "0.10"),
            ("production_factory_max_efficiency_factor", "生産効率上限", "0.10"),
            ("production_factory_efficiency_gain_factor", "生産効率成長率", "0.10"),
            ("production_factory_start_efficiency_factor", "生産効率基本値", "0.10"),
            ("line_change_production_efficiency_factor", "生産効率維持率", "0.10"),
            ("conversion_cost_civ_to_mil_factor", "民需工場軍需転換コスト", "-0.10"),
            ("local_resources_factor", "資源採掘効率", "0.10"),
        ]
        for i, (key, label, placeholder) in enumerate(build_fields):
            r = i // 2
            c = (i % 2) * 2
            ttk.Label(g_mod_build, text=f"{label} ({key}):").grid(row=r, column=c, sticky="w", pady=2, padx=2)
            ent = ttk.Entry(g_mod_build, width=12)
            ent.grid(row=r, column=c + 1, sticky="w", pady=2, padx=(2, 15))
            self.idea_mods[key] = ent

        # 3. 研究・技術補正
        g_mod_res = ttk.LabelFrame(scrollable_frame, text=" 研究・技術補正 ", padding=8)
        g_mod_res.pack(fill=tk.X, padx=10, pady=5)
        res_fields = [
            ("research_speed_factor", "研究速度", "0.05"),
        ]
        for i, (key, label, placeholder) in enumerate(res_fields):
            r = i // 2
            c = (i % 2) * 2
            ttk.Label(g_mod_res, text=f"{label} ({key}):").grid(row=r, column=c, sticky="w", pady=2, padx=2)
            ent = ttk.Entry(g_mod_res, width=12)
            ent.grid(row=r, column=c + 1, sticky="w", pady=2, padx=(2, 15))
            self.idea_mods[key] = ent

        # 4. 陸軍補正
        g_mod_army = ttk.LabelFrame(scrollable_frame, text=" 陸軍・戦闘補正 ", padding=8)
        g_mod_army.pack(fill=tk.X, padx=10, pady=5)
        army_fields = [
            ("army_attack_factor", "師団攻撃力", "0.10"),
            ("army_defence_factor", "師団防御力", "0.10"),
            ("army_core_attack_factor", "中核州での師団攻撃", "0.10"),
            ("army_core_defence_factor", "中核州での師団防御", "0.10"),
            ("army_speed_factor", "師団移動速度", "0.10"),
            ("army_org", "師団指揮統制率", "5"),
            ("army_org_factor", "陸軍組織力補正", "0.05"),
            ("army_org_regain", "陸軍指揮統制率の回復", "0.05"),
            ("org_loss_when_moving", "移動による指揮統制率の減少", "-0.10"),
            ("army_morale", "師団回復率", "0.10"),
            ("army_morale_factor", "師団回復率補正", "0.10"),
            ("breakthrough", "突破口", "10"),
            ("breakthrough_factor", "突破口補正", "0.10"),
            ("dig_in_speed", "塹壕構築速度", "1.0"),
            ("dig_in_speed_factor", "塹壕構築速度補正", "0.10"),
            ("max_dig_in", "最大塹壕陣地強度", "5"),
            ("max_dig_in_factor", "最大塹壕陣地強度補正", "0.10"),
            ("recon_factor", "偵察補正", "0.10"),
            ("recon_factor_while_entrenched", "塹壕での偵察ボーナス", "0.10"),
            ("max_planning", "最大立案", "0.10"),
            ("planning_speed", "計画立案速度", "0.10"),
            ("supply_consumption_factor", "物資消費", "-0.10"),
            ("out_of_supply_factor", "補給切れデバフ軽減", "-0.10"),
            ("no_supply_grace", "物資補給猶予", "24"),
            ("extra_marine_supply_grace", "追加の海兵隊補給猶予", "24"),
            ("extra_paratrooper_supply_grace", "追加の空挺兵補給猶予", "24"),
            ("attrition", "師団消耗", "-0.10"),
            ("winter_attrition", "冬季消耗", "-0.10"),
            ("winter_attrition_factor", "冬季消耗率補正", "-0.10"),
            ("heat_attrition", "酷暑消耗", "-0.10"),
            ("heat_attrition_factor", "酷暑消耗率補正", "-0.10"),
            ("training_time_army", "師団訓練時間", "-0.10"),
            ("training_time_army_factor", "師団訓練時間率", "-0.10"),
            ("training_time_factor", "訓練時間補正", "-0.10"),
            ("max_training", "最大訓練度", "0.10"),
            ("experience_gain_army", "日毎の陸軍経験値獲得", "0.05"),
            ("experience_gain_army_unit", "日毎の師団経験値獲得", "0.05"),
        ]
        for i, (key, label, placeholder) in enumerate(army_fields):
            r = i // 2
            c = (i % 2) * 2
            ttk.Label(g_mod_army, text=f"{label} ({key}):").grid(row=r, column=c, sticky="w", pady=2, padx=2)
            ent = ttk.Entry(g_mod_army, width=12)
            ent.grid(row=r, column=c + 1, sticky="w", pady=2, padx=(2, 15))
            self.idea_mods[key] = ent

        # 5. 海軍・強襲上陸補正
        g_mod_naval = ttk.LabelFrame(scrollable_frame, text=" 海軍・強襲上陸補正 ", padding=8)
        g_mod_naval.pack(fill=tk.X, padx=10, pady=5)
        naval_fields = [
            ("naval_invasion_capacity", "強襲上陸定員", "10"),
            ("invasion_preparation", "強襲上陸準備時間", "-0.20"),
            ("naval_invasion_prep_days", "強襲上陸準備日数", "-10"),
            ("naval_damage_factor", "海軍攻撃力", "0.05"),
            ("naval_defense_factor", "海軍防御力", "0.05"),
            ("naval_speed_factor", "艦船の速度", "0.05"),
            ("naval_hit_chance", "海軍の命中率", "0.05"),
            ("naval_detection", "海軍探知", "0.10"),
            ("spotting_chance", "敵艦隊の発見率", "0.10"),
            ("positioning", "ポジション値", "0.05"),
            ("naval_coordination", "艦隊協調性", "0.10"),
            ("naval_morale_factor", "艦船回復率", "0.10"),
            ("navy_org_factor", "海軍指揮統制率", "0.05"),
            ("naval_retreat_chance", "艦隊の撤退率", "0.10"),
            ("naval_retreat_speed", "艦隊の撤退速度", "0.10"),
            ("naval_critical_score_chance_factor", "海軍の致命打率", "0.10"),
            ("navy_capital_ship_attack_factor", "主力艦攻撃", "0.05"),
            ("navy_capital_ship_defence_factor", "主力艦防御", "0.05"),
            ("navy_screen_attack_factor", "護衛艦攻撃", "0.05"),
            ("navy_screen_defence_factor", "護衛艦防御", "0.05"),
            ("navy_submarine_attack_factor", "潜水艦攻撃", "0.10"),
            ("navy_submarine_defence_factor", "潜水艦防御", "0.10"),
            ("navy_submarine_detection_factor", "潜水艦探知", "0.10"),
            ("navy_carrier_air_attack_factor", "艦載機攻撃", "0.10"),
            ("navy_anti_air_attack_factor", "艦船の対空攻撃", "0.10"),
            ("naval_torpedo_hit_chance_factor", "魚雷命中率", "0.10"),
            ("naval_strike_attack_factor", "対艦攻撃", "0.10"),
            ("convoy_raiding_efficiency_factor", "輸送船団襲撃効率", "0.10"),
            ("convoy_escort_efficiency", "輸送船団護衛効率", "0.10"),
            ("navy_max_range_factor", "艦隊の行動範囲", "0.10"),
            ("navy_fuel_consumption_factor", "艦隊の燃料消費", "-0.10"),
            ("naval_mines_effect_reduction", "機雷の被害軽減", "0.10"),
            ("mines_planting_by_fleets_factor", "艦隊の機雷敷設", "0.10"),
            ("mines_sweeping_by_fleets_factor", "艦隊の掃海", "0.10"),
            ("repair_speed_factor", "艦船修理速度", "0.10"),
            ("refit_speed", "艦船改装速度", "0.10"),
            ("naval_doctrine_cost_factor", "海軍ドクトリン研究コスト", "-0.10"),
            ("experience_gain_navy", "日毎の海軍経験値獲得", "0.05"),
            ("experience_gain_navy_factor", "海軍経験値獲得率", "0.10"),
            ("navy_leader_start_level", "提督の初期レベル", "1"),
        ]
        for i, (key, label, placeholder) in enumerate(naval_fields):
            r = i // 2
            c = (i % 2) * 2
            ttk.Label(g_mod_naval, text=f"{label} ({key}):").grid(row=r, column=c, sticky="w", pady=2, padx=2)
            ent = ttk.Entry(g_mod_naval, width=12)
            ent.grid(row=r, column=c + 1, sticky="w", pady=2, padx=(2, 15))
            self.idea_mods[key] = ent

        # 6. 装備補正 (equipment_bonus)
        g_eq = ttk.LabelFrame(scrollable_frame, text=" equipment_bonus (装備補正) ", padding=8)
        g_eq.pack(fill=tk.X, padx=10, pady=5)

        self.idea_eqs = {}
        eq_fields = [
            ("ground_attack", "対地攻撃", "0.10"),
            ("air_attack", "対空攻撃", "1"),
            ("air_defence", "対空防御", "0.10"),
            ("soft_attack", "対軟目標攻撃", "0.10"),
            ("hard_attack", "対硬目標攻撃", "0.10"),
            ("defense", "防御力", "0.05"),
            ("maximum_speed", "最高速度", "0.10"),
            ("build_cost_ic", "製造コスト補正", "-0.05"),
        ]

        for i, (key, label, placeholder) in enumerate(eq_fields):
            r = i // 2
            c = (i % 2) * 2
            ttk.Label(g_eq, text=f"{label} ({key}):").grid(row=r, column=c, sticky="w", pady=2, padx=2)
            ent = ttk.Entry(g_eq, width=12)
            ent.grid(row=r, column=c + 1, sticky="w", pady=2, padx=(2, 15))
            self.idea_eqs[key] = ent

        for entry in (self.idea_ent_id, self.idea_ent_name, self.idea_ent_desc, self.idea_ent_pic):
            entry.bind("<KeyRelease>", lambda e: self.generate_idea_code())

        for ent in self.idea_mods.values():
            ent.bind("<KeyRelease>", lambda e: self.generate_idea_code())

        for ent in self.idea_eqs.values():
            ent.bind("<KeyRelease>", lambda e: self.generate_idea_code())

        idea_btn_frame = ttk.Frame(scrollable_frame)
        idea_btn_frame.pack(fill=tk.X, padx=10, pady=8)

        ttk.Button(idea_btn_frame, text="⚙️ 国民精神コード生成", command=self.generate_idea_code).pack(side=tk.LEFT, padx=5)
        ttk.Button(idea_btn_frame, text="📋 クリップボードへコピー", command=lambda: self.copy_to_clipboard(self.txt_idea, "Ideaコード")).pack(side=tk.RIGHT, padx=5)
        ttk.Button(idea_btn_frame, text="💡 保存 (.txt)", command=self.save_idea_to_file).pack(side=tk.RIGHT, padx=2)

        self.txt_idea = tk.Text(scrollable_frame, font=("Consolas", 10), height=15, wrap=tk.NONE, relief=tk.SOLID, bd=1)
        self.txt_idea.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    def generate_idea_code(self):
        self.save_current_idea_slot()
        
        air_eq_keys = {"ground_attack", "air_attack", "air_defence"}
        armor_eq_keys = {"soft_attack", "hard_attack", "defense", "maximum_speed", "build_cost_ic"}

        all_ideas_blocks = ""

        # Every national spirit with an ID (and the one being edited), so the file holds them all.
        for idx, slot in enumerate(self.idea_slots_data):
            if idx != self.current_idea_slot and not slot.get("id", "").strip():
                continue
            idea_id = slot.get("id", "").strip() or f"my_idea_{idx+1}"
            picture = slot.get("picture", "").strip() or "GFX_idea_generic"
            if picture == "GFX_idea_generic":  # the placeholder is not a picture the game has
                picture = "GFX_idea_generic_production_bonus"
            restriction = ""
            if slot.get("unavailable_if_puppet", False):
                restriction = f"\t\t\tavailable = {{ is_subject = no {slot.get('import_available_extra', '')} }}\n\t\t\tcancel = {{ is_subject = yes }}\n\n"
            elif slot.get("import_available_extra"):
                restriction = f"\t\t\tavailable = {{ {slot['import_available_extra']} }}\n"

            mod_code = ""
            for k, val in slot.get("modifiers", {}).items():
                v = val.strip() if isinstance(val, str) else ""
                if v:
                    mod_code += f"\t\t\t\t{k} = {v}\n"
            for k, val in slot.get("import_modifier_extra", {}).items():
                mod_code += f"\t\t\t\t{k} = {val}\n"

            air_eq_code = ""
            armor_eq_code = ""
            for k, val in slot.get("equipment", {}).items():
                v = val.strip() if isinstance(val, str) else ""
                if v:
                    if k in air_eq_keys:
                        air_eq_code += f"\t\t\t\t\t{k} = {v}\n"
                    elif k in armor_eq_keys:
                        armor_eq_code += f"\t\t\t\t\t{k} = {v}\n"
                    else:
                        armor_eq_code += f"\t\t\t\t\t{k} = {v}\n"

            imported_equipment_groups = slot.get("import_equipment_extra", {})
            for group, entries in imported_equipment_groups.items():
                rendered = "".join(f"\t\t\t\t\t{k} = {v}\n" for k, v in entries.items())
                if group == "air_equipment":
                    air_eq_code += rendered
                elif group == "armor":
                    armor_eq_code += rendered

            mod_block = f"\t\t\tmodifier = {{\n{mod_code}\t\t\t}}\n" if mod_code else ""
            
            eq_block = ""
            if air_eq_code or armor_eq_code:
                eq_block += "\t\t\tequipment_bonus = {\n"
                if armor_eq_code:
                    eq_block += f"\t\t\t\tarmor = {{\n{armor_eq_code}\t\t\t\t}}\n"
                if air_eq_code:
                    eq_block += f"\t\t\t\tair_equipment = {{\n{air_eq_code}\t\t\t\t}}\n"
                for group, entries in imported_equipment_groups.items():
                    if group not in ("air_equipment", "armor"):
                        rendered = "".join(f"\t\t\t\t\t{k} = {v}\n" for k, v in entries.items())
                        eq_block += f"\t\t\t\t{group} = {{\n{rendered}\t\t\t\t}}\n"
                eq_block += "\t\t\t}\n"

            all_ideas_blocks += f"""\t\t{idea_id} = {{
\t\t\tname = {idea_id}
\t\t\tpicture = {picture}

\t\t\tallowed = {{
\t\t\t\talways = no
\t\t\t}}

\t\t\tallowed_civil_war = {{
\t\t\t\talways = yes
\t\t\t}}

\t\t\tremoval_cost = -1

{restriction}{mod_block}{eq_block}{slot.get('import_extra_nodes', '')}\t\t}}\n\n"""

        code = f"""ideas = {{
\tcountry = {{
{all_ideas_blocks.rstrip()}\n\t}}
}}"""
        self.txt_idea.delete("1.0", tk.END)
        self.txt_idea.insert(tk.END, code)
        self.update_outputs(force_rebuild=False)
        count = all_ideas_blocks.count("\n\t\t\tname = ")
        self.set_status(f"国民精神のコードを生成しました（{count}件）")

    def on_idea_condition_change(self):
        self.generate_idea_code()
        self.generate_event_code()
        self.update_outputs()

    def idea_reward_code(self, idea_id, indent, remove_id=None):
        """Guard scripted rewards; idea availability alone does not gate effects."""
        restricted = any(
            (slot.get("id", "").strip() or f"my_idea_{i+1}") == idea_id
            and slot.get("unavailable_if_puppet", False)
            for i, slot in enumerate(self.idea_slots_data)
        )
        if remove_id is None:
            effect = f"add_ideas = {idea_id}"
        else:
            effect = f"swap_ideas = {{ remove_idea = {remove_id} add_idea = {idea_id} }}"
        if restricted:
            return f"{indent}if = {{\n{indent}\tlimit = {{ is_subject = no }}\n{indent}\t{effect}\n{indent}}}\n"
        return f"{indent}{effect}\n"

    def generate_loc_code(self):
        lines = ["l_japanese:"]

        lines.append(" # Focus Text")
        for nf in self.focuses:
            nid = nf.get("id", "")
            if nid:
                name = localisation_text(nf.get("name", ""))
                desc = localisation_text(nf.get("desc", ""))
                lines.append(f' {nid}:0 "{name}"')
                lines.append(f' {nid}_desc:0 "{desc}"')
                for index, reward in enumerate(self.get_nf_rewards(nf)):
                    if reward["type"] == "country_name":
                        _, names = nf_country_rename(nid, index, reward.get("params", {}))
                        for key, value in names.items():
                            lines.append(f' {key}:0 "{localisation_text(value)}"')

        lines.append(" # Event Text")
        if getattr(self, "event_editor", None) is not None:
            from event_model import export_localisation
            self.event_editor.commit()
            event_state = self.event_editor.snapshot()
            event_loc = export_localisation(event_state.get("events", []))
            lines.extend(event_loc.lstrip("\ufeff").splitlines()[1:])
        else:
            for idx, slot in enumerate(self.event_slots_data):
                ns = slot.get("ev_ent_ns", "").strip() or "my_namespace"
                ev_id = f"{ns}.{slot.get('ev_id_suffix') or idx+1}"

                title = slot.get("ev_ent_title", "").strip() or f"{ev_id} Title"
                desc = slot.get("ev_ent_desc", "").strip() or f"{ev_id} Description"
                opt_a = slot.get("ev_ent_opt_a_name", "").strip() or slot.get("ev_ent_opt_name", "").strip() or f"{ev_id} Option A"
                opt_b = slot.get("ev_ent_opt_b_name", "").strip()

                lines.append(f' {ev_id}.t:0 "{localisation_text(title)}"')
                lines.append(f' {ev_id}.d:0 "{localisation_text(desc)}"')
                lines.append(f' {ev_id}.a:0 "{localisation_text(opt_a)}"')

                if opt_b or slot.get("ev_var_enable_opt_b", False) or any(slot.get("ev_ent_opt_b_" + key, "").strip() for key in ("send_event_id", "target_tag", "core_state", "transfer_state", "puppet_tag", "pp", "idea", "stability", "war_support")) or slot.get("ev_txt_opt_b_custom", "").strip():
                    opt_b_val = opt_b or f"{ev_id} Option B"
                    lines.append(f' {ev_id}.b:0 "{localisation_text(opt_b_val)}"')

        lines.append(" # Idea Text")
        for idx, slot in enumerate(self.idea_slots_data):
            idea_id = slot.get("id", "").strip() or f"my_idea_{idx+1}"
            name = slot.get("name", "").strip()
            desc = slot.get("desc", "").strip()
            if idea_id:
                lines.append(f' {idea_id}:0 "{localisation_text(name)}"')
                lines.append(f' {idea_id}_desc:0 "{localisation_text(desc)}"')

        loc_text = "\n".join(lines)
        self.txt_loc.delete("1.0", tk.END)
        self.txt_loc.insert(tk.END, loc_text)

    def on_code_manual_edit(self, event=None):
        self.is_code_edited = True

    def toggle_theme(self):
        themes = ["dark", "light", "cyber", "hacker"]
        base_theme = getattr(self, "_theme_before_uit", "dark") if self.current_theme == "uit" else self.current_theme
        idx = (themes.index(base_theme) + 1) % len(themes)
        self.current_theme = themes[idx]
        self.apply_theme()
        labels = {"dark": "ダーク", "light": "ライト", "cyber": "サイバー", "hacker": "ハッカー"}
        self.set_status(f"{labels.get(self.current_theme, self.current_theme)}テーマに切り替えました")

    def apply_theme(self):
        style = ttk.Style()
        style.theme_use("clam")

        is_uit = self.current_theme == "uit"
        if is_uit:
            bg_main, bg_panel, fg_main = "#080f1b", "#111e2e", "#dce7f2"
            field_bg, select_bg, select_fg = "#0b1523", "#20485b", "#edfaff"
            border_col = "#2b4056"
        elif self.current_theme == "dark":
            bg_main, bg_panel, fg_main = "#1e1e1e", "#252526", "#ffffff"
            field_bg, select_bg, select_fg = "#3c3c3c", "#007acc", "#ffffff"
            border_col = "#555555"
        elif self.current_theme == "cyber":
            bg_main, bg_panel, fg_main = "#0d0f12", "#121820", "#00f3ff"
            field_bg, select_bg, select_fg = "#050a10", "#ff0055", "#ffffff"
            border_col = "#00f3ff"
        elif self.current_theme == "hacker":
            bg_main, bg_panel, fg_main = "#000000", "#050505", "#00ff00"
            field_bg, select_bg, select_fg = "#001100", "#003300", "#00ff00"
            border_col = "#00ff00"
        else:
            bg_main, bg_panel, fg_main = "#f3f3f3", "#ffffff", "#000000"
            field_bg, select_bg, select_fg = "#ffffff", "#0078d7", "#ffffff"
            border_col = "#cccccc"

        style.configure(".", background=bg_panel, foreground=fg_main, bordercolor=border_col, font=("Segoe UI", 10))
        style.configure("TLabel", background=bg_panel, foreground=fg_main)
        style.configure("TFrame", background=bg_panel)
        style.configure("TLabelframe", background=bg_panel, foreground=fg_main)
        style.configure("TLabelframe.Label", background=bg_panel, foreground=fg_main)
        
        btn_bg = "#3e3e42" if self.current_theme == "dark" else ("#1a2636" if self.current_theme == "cyber" else ("#002200" if self.current_theme == "hacker" else "#e1e1e1"))
        style.configure("TButton", background=btn_bg, foreground=fg_main, bordercolor=border_col, padding=(8, 5))
        style.map("TButton", background=[("active", select_bg)], foreground=[("active", select_fg)])

        style.configure("TEntry", fieldbackground=field_bg, foreground=fg_main, insertcolor=fg_main)
        style.configure("TSpinbox", fieldbackground=field_bg, foreground=fg_main, arrowcolor=fg_main)
        style.configure("TCombobox", fieldbackground=field_bg, background=field_bg, foreground=fg_main, arrowcolor=fg_main)
        style.map("TCombobox", fieldbackground=[("readonly", field_bg)], foreground=[("readonly", fg_main)])

        style.configure("Treeview", background=field_bg, foreground=fg_main, fieldbackground=field_bg, rowheight=26)
        style.configure("Treeview.Heading", background=bg_panel, foreground=fg_main)
        style.map("Treeview", background=[("selected", select_bg)], foreground=[("selected", select_fg)])

        style.configure("TNotebook", background=bg_main)
        style.configure("TNotebook.Tab", background=bg_panel, foreground=fg_main, padding=(12, 7))
        style.map("TNotebook.Tab", background=[("selected", field_bg)], foreground=[("selected", fg_main)])

        style.configure("WorkspaceHeader.TFrame", background=bg_main)
        style.configure("WorkspaceHeader.TLabel", background=bg_main, foreground=fg_main)
        style.configure("WorkspaceRail.TFrame", background=bg_main)
        style.configure("WorkspaceRail.TButton", background=bg_main, foreground=fg_main,
                        borderwidth=0, padding=(6, 8), font=("Segoe UI", 11, "bold"))
        style.map("WorkspaceRail.TButton", background=[("active", select_bg)])
        style.configure("WorkspaceBreadcrumb.TFrame", background=bg_panel)
        style.configure("WorkspaceBreadcrumb.TLabel", background=bg_panel, foreground=fg_main,
                        font=("Segoe UI", 9))
        style.configure("WorkspaceStatus.TLabel", background=select_bg, foreground=select_fg,
                        font=("Segoe UI", 9))

        self.configure(bg=bg_main)

        for tab_frame in [self.tab_canvas, self.tab_list, self.tab_code, self.tab_event, self.tab_idea, self.tab_loc]:
            tab_frame.configure(style="TFrame")

        self.canvas.config(bg=bg_main)
        if hasattr(self, 'event_canvas_scroll'):
            self.event_canvas_scroll.config(bg=bg_panel)
        if hasattr(self, 'idea_canvas_scroll'):
            self.idea_canvas_scroll.config(bg=bg_panel)
        if self.tab_country is not None:
            self.country_canvas.config(bg=bg_panel)
        if hasattr(self, "character_builder"):
            self.character_builder.canvas.configure(bg=bg_panel)
            self.character_builder.listing.configure(bg=field_bg, fg=fg_main, selectbackground=select_bg, selectforeground=select_fg)
        if hasattr(self, "decision_builder"):
            self.decision_builder.canvas.configure(bg=bg_panel)
            self.decision_builder.listing.configure(bg=field_bg, fg=fg_main, selectbackground=select_bg, selectforeground=select_fg)
            for text in self.decision_builder.texts.values():
                text.configure(bg=field_bg, fg=fg_main, insertbackground=fg_main)
        if self.embedded_state_editor is not None:
            editor = self.embedded_state_editor
            editor.file_list.config(
                bg=field_bg, fg=fg_main, selectbackground=select_bg,
                selectforeground=select_fg, highlightbackground=border_col,
            )
            for text_widget in (editor.provinces, editor.cores):
                text_widget.config(
                    bg=field_bg, fg=fg_main, insertbackground=fg_main,
                    selectbackground=select_bg, selectforeground=select_fg,
                )

        text_widgets = [
            self.txt_code, self.txt_loc, self.txt_event, self.txt_idea, self.custom_reward_text,
            getattr(self, 'ev_txt_opt_a_custom', None), getattr(self, 'ev_txt_opt_b_custom', None)
        ]
        if self.tab_country is not None:
            text_widgets += [self.country_technologies] + [output for _, output in self.country_outputs.values()]
        for txt_w in text_widgets:
            if txt_w:
                txt_w.config(bg=field_bg, fg=fg_main, insertbackground=fg_main, selectbackground=select_bg, selectforeground=select_fg)

        self.lst_added_rewards.config(bg=field_bg, fg=fg_main, selectbackground=select_bg, selectforeground=select_fg)

        for list_w in [self.lst_prereq, self.lst_exclusive]:
            list_w.apply_bg(field_bg)

        self._apply_studio_finish(style, is_uit, bg_main, bg_panel, fg_main,
                                  field_bg, select_bg, select_fg, border_col, btn_bg)
        for doc in self.code_documents.values():
            self._apply_code_syntax_colors(doc)
            self._update_line_gutter(doc)
        self.draw_tree_canvas()

    def _apply_studio_finish(self, style, enabled, bg, panel, fg, field, selected, selected_fg, border, button):
        """Keep visual-only changes reversible without rebuilding the editors."""
        accent = "#60d5dc" if enabled else fg
        gold = "#d5b775" if enabled else fg
        muted = "#91a8be" if enabled else fg
        header_bg = bg if enabled else panel
        button = "#1a2d42" if enabled else button
        style.configure("Header.TFrame", background=header_bg)
        style.configure("Brand.TLabel", background=header_bg, foreground=fg,
                        font=("Segoe UI", 20 if enabled else 17, "bold"))
        style.configure("Caption.TLabel", background=header_bg, foreground=gold, font=("Segoe UI", 8))
        style.configure("Section.TLabel", background=header_bg, foreground=accent, font=("Yu Gothic UI", 10, "bold"))
        style.configure("Status.TLabel", background=header_bg, foreground=muted)
        style.configure("ProjectState.TLabel", background=header_bg, foreground=accent if enabled else muted,
                        font=("Yu Gothic UI", 9, "bold" if enabled else "normal"))
        style.configure("TLabelframe", bordercolor=border, lightcolor=border, darkcolor=border, relief="solid" if enabled else "groove")
        style.configure("TLabelframe.Label", foreground=gold, font=("Yu Gothic UI", 10, "bold" if enabled else "normal"))
        style.configure("TButton", background=button, lightcolor=button, darkcolor=button,
                        bordercolor=border, relief="flat" if enabled else "raised")
        style.map("TButton", background=[("disabled", panel), ("pressed", selected), ("active", "#25465c" if enabled else selected)],
                  foreground=[("disabled", "#697e92" if enabled else border), ("active", selected_fg)],
                  bordercolor=[("focus", accent), ("active", accent if enabled else border)])
        style.configure("Accent.TButton", background=accent if enabled else button,
                        foreground=bg if enabled else fg, bordercolor=accent if enabled else border,
                        font=("Yu Gothic UI", 10, "bold" if enabled else "normal"))
        style.map("Accent.TButton", background=[("disabled", panel), ("pressed", "#45a9b6" if enabled else selected),
                                                ("active", "#91eef0" if enabled else selected)],
                  foreground=[("disabled", muted), ("active", bg if enabled else selected_fg)])
        for widget_style in ("TEntry", "TCombobox", "TSpinbox"):
            style.configure(widget_style, bordercolor=border, lightcolor=border, darkcolor=border)
            style.map(widget_style, bordercolor=[("focus", accent), ("active", accent if enabled else border)])
        for widget_style in ("TCheckbutton", "TRadiobutton"):
            style.configure(widget_style, indicatorbackground=field, indicatorforeground=accent)
            style.map(widget_style, background=[("active", panel)], foreground=[("disabled", muted), ("active", accent)])
        style.configure("TNotebook", bordercolor=border, lightcolor=border, darkcolor=border)
        style.configure("TNotebook.Tab", lightcolor=border, darkcolor=border, bordercolor=border)
        style.map("TNotebook.Tab", background=[("selected", "#20384c" if enabled else field), ("active", button)],
                  foreground=[("selected", accent), ("active", fg)])
        style.configure("Treeview", bordercolor=border, lightcolor=border, darkcolor=border)
        style.configure("Treeview.Heading", background=button, foreground=gold,
                        font=("Yu Gothic UI", 10, "bold" if enabled else "normal"))
        style.map("Treeview.Heading", background=[("active", selected)], foreground=[("active", selected_fg)])
        for axis in ("Vertical", "Horizontal"):
            style.configure(f"{axis}.TScrollbar", background=button, troughcolor=bg,
                            bordercolor=bg, lightcolor=button, darkcolor=button, arrowcolor=muted)
            style.map(f"{axis}.TScrollbar", background=[("active", selected), ("pressed", selected)])
        style.configure("TSeparator", background=border)
        self.focus_scroll_canvas.configure(bg=panel)
        self.option_add("*TCombobox*Listbox.background", field)
        self.option_add("*TCombobox*Listbox.foreground", fg)
        self.option_add("*TCombobox*Listbox.selectBackground", selected)
        self.option_add("*TCombobox*Listbox.selectForeground", selected_fg)
        # Apply to all nested text editors, including the integrated state editor.
        pending = list(self.winfo_children())
        while pending:
            widget = pending.pop()
            if isinstance(widget, tk.Toplevel):
                continue
            pending.extend(widget.winfo_children())
            if isinstance(widget, (tk.Text, tk.Listbox)):
                widget.configure(background=field, foreground=fg, selectbackground=selected,
                                 selectforeground=selected_fg, highlightbackground=border, highlightcolor=accent)
                if isinstance(widget, tk.Text):
                    widget.configure(insertbackground=accent)
        self.app_header.configure(padding=(16, 12, 16, 12) if enabled else (14, 10, 14, 4))
        self.brand_label.configure(text="MOD MAKER  /  STUDIO" if enabled else "Mod Maker Studio")
        if enabled:
            self.ui_trim.pack(side=tk.TOP, fill=tk.X, before=self.app_header)
            self.ui_emblem.pack(side=tk.LEFT, before=self.brand_frame, padx=(0, 12))
            self.brand_caption.pack(anchor="w", pady=(2, 0))
            self.ui_emblem.configure(bg=bg)
            self.ui_emblem.delete("all")
            self.ui_emblem.create_polygon(24, 2, 44, 13, 44, 35, 24, 46, 4, 35, 4, 13,
                                          fill="#152a3c", outline=accent, width=1)
            self.ui_emblem.create_polygon(24, 9, 37, 17, 37, 31, 24, 39, 11, 31, 11, 17,
                                          fill=bg, outline="#34556c")
            self.ui_emblem.create_line(16, 31, 24, 15, 32, 31, fill=gold, width=2)
            self.ui_emblem.create_line(19, 26, 29, 26, fill=accent, width=2)
            self._draw_ui_trim()
        else:
            self.ui_trim.pack_forget()
            self.ui_emblem.pack_forget()
            self.brand_caption.pack_forget()

    def _draw_ui_trim(self, _event=None):
        if self.current_theme != "uit":
            return
        canvas = self.ui_trim
        width = max(1, canvas.winfo_width())
        canvas.configure(bg="#1b3246")
        canvas.delete("all")
        canvas.create_rectangle(0, 0, width * .24, 4, fill="#60d5dc", outline="")
        canvas.create_rectangle(width * .24, 0, width * .31, 4, fill="#d5b775", outline="")
        for x in range(max(0, width - 100), width, 8):
            canvas.create_line(x, 4, x + 4, 0, fill="#496477")

    def super_event_ids(self):
        builder = getattr(self, "super_event_builder", None)
        return builder.ids() if builder else []

    def dynamic_modifier_ids(self):
        builder = getattr(self, "dynamic_builder", None)
        return [item["id"] for item in builder.snapshot()["items"] if item.get("id")] if builder else []

    def dynamic_modifier_actions(self, modifier_id):
        """add / each change key（name）/ remove for the chosen dynamic modifier."""
        builder = getattr(self, "dynamic_builder", None)
        item = next((i for i in builder.snapshot()["items"] if i.get("id") == modifier_id), None) if builder else None
        changes = [f'{c["key"]}（{c["name"]}）' if c.get("name") else c["key"] for c in (item or {}).get("changes", [])]
        return ["add", *changes, "remove"]

    def on_reward_type_change(self, event):
        for frame, _ in self.p_entries.values():
            frame.pack_forget()

        selected_jp = self.cmb_reward.get()
        selected_key = REWARD_MAP.get(selected_jp, "custom")

        if selected_key in self.p_entries:
            self.p_entries[selected_key][0].pack(fill=tk.X, expand=True)

    def get_abs_pos(self, nf_id, visited=None):
        if visited is None:
            visited = set()
        if nf_id in visited:
            return 0, 0
        visited.add(nf_id)

        nf = next((f for f in self.focuses if f["id"] == nf_id), None)
        if not nf:
            return 0, 0

        rx = float(nf.get("x", 0)) if nf.get("x") else 0
        ry = float(nf.get("y", 0)) if nf.get("y") else 0

        if nf.get("relativeId"):
            px, py = self.get_abs_pos(nf["relativeId"], visited)
            return px + rx, py + ry
        return rx, ry

    def creates_relative_cycle(self, nf_id, parent_id):
        seen = {nf_id}
        current = parent_id
        while current:
            if current in seen:
                return True
            seen.add(current)
            node = next((item for item in self.focuses if item["id"] == current), None)
            current = node.get("relativeId") if node else ""
        return False

    def validate_nf_form(self, nf_id):
        if not re.fullmatch(r"[A-Za-z0-9_]+", nf_id):
            return "Focus ID は英数字とアンダースコアのみで入力してください。"
        parent_id = self.cmb_relative.get()
        if parent_id == nf_id or self.creates_relative_cycle(self.editing_nf_id or nf_id, parent_id):
            return "親NFの指定が循環しています。別の親を選択してください。"
        try:
            if not all(math.isfinite(float(widget.get())) for widget in (self.spn_x, self.spn_y, self.spn_cost)):
                return "座標・コストには有限の数値を入力してください。"
            if float(self.spn_cost.get()) <= 0:
                return "コストは 0 より大きい数値にしてください。"
        except ValueError:
            return "X座標・Y座標・コストには数値を入力してください。"
        try:
            parse_script(self.nf_available_text.get("1.0", "end-1c"))
        except ValueError as exc:
            return f"NFの開始条件を確認してください: {exc}"
        return None

    def get_nf_rewards(self, nf):
        if "rewards" in nf and isinstance(nf["rewards"], list):
            return nf["rewards"]
        r_type = nf.get("rewardType", "custom")
        return [
            {
                "type": r_type,
                "params": nf.get("rewardParams", {}),
                "custom": nf.get("customReward", ""),
                "label_jp": REWARD_REV_MAP.get(r_type, r_type),
            }
        ]

    def add_nf(self):
        nf_id = self.ent_id.get().strip()
        if not nf_id:
            messagebox.showwarning("エラー", "Focus ID は必須項目です")
            return False

        err = self.validate_nf_form(nf_id)
        if err:
            messagebox.showwarning("エラー", err)
            return False

        if any(f["id"] == nf_id and f["id"] != self.editing_nf_id for f in self.focuses):
            messagebox.showwarning("エラー", "すでに存在するFocus IDです")
            return False

        nf = {
            "id": nf_id,
            "name": self.ent_name.get().strip() or nf_id,
            "desc": self.ent_desc.get().strip(),
            "icon": self.ent_icon.get().strip(),
            "x": self.spn_x.get(),
            "y": self.spn_y.get(),
            "relativeId": self.cmb_relative.get(),
            "cost": self.spn_cost.get(),
            "prereqs": self.lst_prereq.get_selected(),
            "prereqMode": self.get_prereq_mode(),
            "mutualExclusives": self.lst_exclusive.get_selected(),
            "rewards": list(self.current_nf_rewards),
            "independent_only": self.nf_var_independent_only.get(),
            "ai_never": self.nf_var_ai_never.get(),
            "available": self.nf_available_text.get("1.0", "end-1c").strip(),
        }

        if self.editing_nf_id:
            idx = next((i for i, f in enumerate(self.focuses) if f["id"] == self.editing_nf_id), -1)
            if idx != -1:
                previous = self.focuses[idx]
                # The AI weight and its conditional modifiers are edited on the AI screen, not in this form.
                for key in ("rawBlock", "rawAfter", "ai_factor", "ai_modifiers"):
                    if key in previous:
                        nf[key] = previous[key]
                old_id = self.editing_nf_id
                if old_id != nf_id:
                    for other in self.focuses:
                        for key in ("prereqs", "mutualExclusives"):
                            other[key] = [nf_id if value == old_id else value for value in other.get(key, [])]
                        if other.get("relativeId") == old_id:
                            other["relativeId"] = nf_id
                        if other.get("rawBlock") and other is not previous:
                            raw = other["rawBlock"]
                            root = find_node(parse_script(raw), "focus")
                            edits = []
                            for child in root.children:
                                targets = child.children if child.key in {"prerequisite", "mutually_exclusive"} else [child] if child.key == "relative_position_id" else []
                                for target in targets:
                                    if target.key in {"focus", "relative_position_id"} and node_value(target) == old_id:
                                        edits.append((target.value_start, target.value_end))
                            for start, end in sorted(edits, reverse=True):
                                raw = raw[:start] + nf_id + raw[end:]
                            other["rawBlock"] = raw
                for other in self.focuses:
                    if other["id"] not in nf["mutualExclusives"]:
                        other["mutualExclusives"] = [value for value in other.get("mutualExclusives", []) if value not in {old_id, nf_id}]
                self.focuses[idx] = nf
            else:
                self.focuses.append(nf)
        else:
            if any(f["id"] == nf_id for f in self.focuses):
                messagebox.showwarning("エラー", "すでに存在するFocus IDです")
                return False
            self.focuses.append(nf)

        for ex_id in nf["mutualExclusives"]:
            target_nf = next((f for f in self.focuses if f["id"] == ex_id), None)
            if target_nf and nf_id not in target_nf.get("mutualExclusives", []):
                if "mutualExclusives" not in target_nf:
                    target_nf["mutualExclusives"] = []
                target_nf["mutualExclusives"].append(nf_id)

        match = re.search(r"^(.*?)(\d+)$", nf_id)
        if match:
            prefix, num_str = match.groups()
            next_id = f"{prefix}{str(int(num_str) + 1).zfill(len(num_str))}"
        else:
            next_id = f"{nf_id}1"

        used_ids = {row['id'] for row in self.focuses}
        while next_id in used_ids:
            suffix = re.search(r'^(.*?)(\d+)$', next_id)
            next_id = suffix[1] + str(int(suffix[2]) + 1).zfill(len(suffix[2]))

        self.editing_nf_id = None
        self.clear_nf_form(confirm=False)
        self._set_entry_value(self.ent_id, next_id)
        self.update_outputs()
        carried = self._carry_nf_parent(nf)
        self._nf_form_baseline = self.nf_form_snapshot()
        self.set_status(f"Focus '{nf_id}' を保存しました" + (f"。次のNFも親「{carried}」を引き継ぎます" if carried else ""))
        return True

    def _carry_nf_parent(self, nf):
        """Keep the registered NF's parent (placement base and prerequisites) for the next NF,
        placed beside its siblings, so several children can be added in a row."""
        parent = nf.get("relativeId", "")
        prereqs = [value for value in nf.get("prereqs", []) if any(row["id"] == value for row in self.focuses)]
        if not parent and not prereqs:
            return ""
        self.cmb_relative.set(parent)
        self.lst_prereq.set_selected(prereqs)
        try:
            x, y = float(nf.get("x", 0)), float(nf.get("y", 0))
        except (TypeError, ValueError):
            return parent or prereqs[0]
        occupied = set()
        for row in self.focuses:
            if row.get("relativeId", "") == parent:
                try:
                    occupied.add((float(row.get("x", 0)), float(row.get("y", 0))))
                except (TypeError, ValueError):
                    pass
        while (x, y) in occupied:
            x += 2
        for spinner, value in ((self.spn_x, x), (self.spn_y, y)):
            self._set_entry_value(spinner, str(int(value)) if value == int(value) else str(value))
        return parent or prereqs[0]

    def copy_nf(self, source_nf_id=None):
        target_id = source_nf_id or self.editing_nf_id
        if not target_id:
            selected = self.tree_list.selection()
            if selected:
                target_id = self.tree_list.item(selected[0])["values"][0]

        if not target_id:
            messagebox.showwarning("警告", "複製対象の Focus が選択されていません。")
            return

        source_nf = next((f for f in self.focuses if f["id"] == target_id), None)
        if not source_nf:
            return

        new_nf = copy.deepcopy(source_nf)
        new_nf.pop("rawAfter", None)
        base_id = new_nf["id"] + "_copy"
        new_id = base_id
        counter = 1
        while any(f["id"] == new_id for f in self.focuses):
            counter += 1
            new_id = f"{base_id}{counter}"

        new_nf["id"] = new_id
        new_nf["name"] = f"{source_nf.get('name', target_id)} (コピー)"

        try:
            new_nf["y"] = str(int(float(new_nf.get("y", "0"))) + 1)
        except ValueError:
            pass

        self.focuses.append(new_nf)
        self.update_outputs()
        self.set_status(f"Focus '{target_id}' を '{new_id}' として複製しました")

    def delete_nf(self):
        selected = self.tree_list.selection()
        if not selected:
            return
        item = self.tree_list.item(selected[0])
        nf_id = item["values"][0]
        if messagebox.askyesno("確認", f"Focus '{nf_id}' を削除しますか？"):
            index = next(i for i, nf in enumerate(self.focuses) if nf["id"] == nf_id)
            gap = self.focuses[index].get("rawAfter", "")
            if gap:
                if index:
                    previous = self.focuses[index - 1]
                    previous["rawAfter"] = previous.get("rawAfter", "") + gap
                elif self.imported_tree_prefix is not None:
                    self.imported_tree_prefix += gap
            self.focuses = [f for f in self.focuses if f["id"] != nf_id]
            for f in self.focuses:
                if nf_id in f.get("prereqs", []):
                    f["prereqs"] = [value for value in f["prereqs"] if value != nf_id]
                if nf_id in f.get("mutualExclusives", []):
                    f["mutualExclusives"] = [value for value in f["mutualExclusives"] if value != nf_id]
                if f.get("relativeId") == nf_id:
                    f["relativeId"] = ""
            if self.editing_nf_id == nf_id:
                self.clear_nf_form(confirm=False)
            self.update_outputs()
            self.set_status(f"Focus '{nf_id}' を削除しました")

    def load_selected_to_form(self, target_id=None, confirm=True):
        if not target_id:
            selected = self.tree_list.selection()
            if not selected:
                return
            item = self.tree_list.item(selected[0])
            target_id = item["values"][0]

        nf = next((f for f in self.focuses if f["id"] == target_id), None)
        if not nf:
            return

        previous_editing = self.editing_nf_id
        pending_id = self.ent_id.get().strip()
        if confirm and not self._confirm_nf_form():
            return False
        # Registering a pending edit can replace or rename the dictionary above.
        # Never populate the form from that stale pre-confirmation reference.
        current = next((f for f in self.focuses if f['id'] == target_id), None)
        if current is None and target_id == previous_editing and pending_id:
            current = next((f for f in self.focuses if f['id'] == pending_id), None)
        if current is None:
            return False
        nf = current
        target_id = nf['id']
        self.editing_nf_id = target_id
        self._set_entry_value(self.ent_id, nf["id"])
        self._set_entry_value(self.ent_name, nf.get("name", ""))
        self._set_entry_value(self.ent_desc, nf.get("desc", ""))
        self._set_entry_value(self.ent_icon, nf.get("icon", ""))
        self.nf_var_independent_only.set(nf.get("independent_only", False))
        self.nf_var_ai_never.set(nf.get("ai_never", self._parse_imported_focus(nf["rawBlock"])["ai_never"] if nf.get("rawBlock") else False))
        available = nf.get("available", self._parse_imported_focus(nf["rawBlock"])["available"] if nf.get("rawBlock") else "")
        self.nf_available_text.delete("1.0", tk.END)
        self.nf_available_text.insert("1.0", available)
        
        self.spn_x.delete(0, tk.END)
        self.spn_x.insert(0, nf.get("x", "0"))
        self.spn_y.delete(0, tk.END)
        self.spn_y.insert(0, nf.get("y", "0"))
        self.spn_cost.delete(0, tk.END)
        self.spn_cost.insert(0, nf.get("cost", "10"))

        self.update_ui_state()
        self.cmb_relative.set(nf.get("relativeId", ""))
        self.lst_prereq.set_selected(nf.get("prereqs", []))
        self.set_prereq_mode(focus_prerequisite_mode(nf))
        self.lst_exclusive.set_selected(nf.get("mutualExclusives", []))

        self.current_nf_rewards = list(self.get_nf_rewards(nf))
        self.update_added_rewards_listbox()
        self.draw_tree_canvas()
        self._nf_form_baseline = self.nf_form_snapshot()
        self.set_status(f"Focus '{target_id}' をフォームに読み込みました")
        return True

    def update_outputs(self, force_rebuild=True):
        if force_rebuild or not self.is_code_edited:
            self.generate_focus_tree_code()
            self.is_code_edited = False
        
        self.generate_loc_code()
        self.update_ui_state()
        self.draw_tree_canvas()

    def _focus_block_code(self, nf):
        """The `\tfocus = { ... }` block of one focus, as the tree code writes it (shared focuses reuse it)."""
        nid = nf["id"]
        icon = nf.get("icon") or "GFX_goal_unknown"
        x = nf.get("x", "0")
        y = nf.get("y", "0")
        rel = nf.get("relativeId", "")
        cost = nf.get("cost", "10")

        rel_str = f"\t\trelative_position_id = {rel}\n" if rel else ""
        
        prereq_str = ""
        for group in focus_prerequisite_groups(nf):
            reqs = " ".join(f"focus = {value}" for value in group)
            prereq_str += f"\t\tprerequisite = {{ {reqs} }}\n"

        mut_str = ""
        if nf.get("mutualExclusives"):
            muts = " ".join([f"focus = {m}" for m in nf["mutualExclusives"]])
            mut_str = f"\t\tmutually_exclusive = {{ {muts} }}\n"

        rewards_code = ""
        for reward_index, r in enumerate(self.get_nf_rewards(nf)):
            rtype = r["type"]
            params = r.get("params", {})
            if rtype == "custom":
                c_text = r.get("custom", "")
                for line in c_text.splitlines():
                    if line.strip():
                        rewards_code += f"\t\t\t{line}\n"
            elif rtype == "country_name":
                effect, _ = nf_country_rename(nid, reward_index, params)
                rewards_code += f"\t\t\t{effect}\n"
            elif rtype == "country_event":
                rewards_code += f"\t\t\tcountry_event = {params.get('event_id', '')}\n"
            elif rtype == "add_ideas":
                rewards_code += self.idea_reward_code(params.get('idea_id', ''), "\t\t\t")
            elif rtype == "remove_ideas":
                rewards_code += f"\t\t\tremove_ideas = {params.get('remove_id', '')}\n"
            elif rtype == "swap_ideas":
                rewards_code += self.idea_reward_code(params.get('add_idea', ''), "\t\t\t", params.get('remove_idea', ''))
            elif rtype == "add_research_slot":
                rewards_code += f"\t\t\tadd_research_slot = {params.get('value', '1')}\n"
            elif rtype == "ideology_change":
                ideo = params.get('ideology', 'fascism') or 'fascism'
                elections = params.get('elections_allowed', 'no') or 'no'
                rewards_code += f"\t\t\tif = {{\n\t\t\t\tlimit = {{\n\t\t\t\t\tNOT = {{ has_government = {ideo} }}\n\t\t\t\t}}\n\t\t\t\tset_politics = {{\n\t\t\t\t\truling_party = {ideo}\n\t\t\t\t\telections_allowed = {elections}\n\t\t\t\t}}\n\t\t\t}}\n"
            elif rtype == "add_stability":
                rewards_code += f"\t\t\tadd_stability = {params.get('value', '0.1')}\n"
            elif rtype == "add_war_support":
                rewards_code += f"\t\t\tadd_war_support = {params.get('value', '0.1')}\n"
            elif rtype == "create_wargoal":
                rewards_code += f"\t\t\tcreate_wargoal = {{\n\t\t\t\ttype = annex_everything\n\t\t\t\ttarget = {params.get('target', '')}\n\t\t\t}}\n"
            elif rtype == "declare_war_on":
                rewards_code += f"\t\t\tdeclare_war_on = {{\n\t\t\t\ttarget = {params.get('target', '')}\n\t\t\t\ttype = {params.get('war_type') or 'annex_everything'}\n\t\t\t}}\n"
            elif rtype == "create_faction":
                rewards_code += f"\t\t\tcreate_faction = {params.get('faction_name', 'test')}\n"
            elif rtype == "political_power":
                rewards_code += f"\t\t\tadd_political_power = {params.get('value', '100')}\n"
            elif rtype == "command_power":
                rewards_code += f"\t\t\tadd_command_power = {params.get('value', '100')}\n"
            elif rtype == "manpower":
                rewards_code += f"\t\t\tadd_manpower = {params.get('value', '10000')}\n"
            elif rtype == "army_experience":
                rewards_code += f"\t\t\tarmy_experience = {params.get('value', '50')}\n"
            elif rtype == "navy_experience":
                rewards_code += f"\t\t\tnavy_experience = {params.get('value', '50')}\n"
            elif rtype == "air_experience":
                rewards_code += f"\t\t\tair_experience = {params.get('value', '50')}\n"
            elif rtype == "industrial_complex":
                rewards_code += f"\t\t\trandom_owned_controlled_state = {{\n\t\t\t\tlimit = {{ free_building_slots = {{ building = industrial_complex size > 0 }} }}\n\t\t\t\tadd_extra_state_shared_building_slots = {params.get('value', '1')}\n\t\t\t\tadd_building_construction = {{ type = industrial_complex level = {params.get('value', '1')} instant_build = yes }}\n\t\t\t}}\n"
            elif rtype == "arms_factory":
                rewards_code += f"\t\t\trandom_owned_controlled_state = {{\n\t\t\t\tlimit = {{ free_building_slots = {{ building = arms_factory size > 0 }} }}\n\t\t\t\tadd_extra_state_shared_building_slots = {params.get('value', '1')}\n\t\t\t\tadd_building_construction = {{ type = arms_factory level = {params.get('value', '1')} instant_build = yes }}\n\t\t\t}}\n"
            elif rtype == "dockyard":
                rewards_code += f"\t\t\trandom_owned_controlled_state = {{\n\t\t\t\tlimit = {{ free_building_slots = {{ building = dockyard size > 0 }} }}\n\t\t\t\tadd_extra_state_shared_building_slots = {params.get('value', '1')}\n\t\t\t\tadd_building_construction = {{ type = dockyard level = {params.get('value', '1')} instant_build = yes }}\n\t\t\t}}\n"
            elif rtype == "industrial_complex ":
                rewards_code += f"\t\t\tadd_offsite_building = {{ type = industrial_complex level = {params.get('value', '1')} }}\n"
            elif rtype == "arms_factory ":
                rewards_code += f"\t\t\tadd_offsite_building = {{ type = arms_factory level = {params.get('value', '1')} }}\n"
            elif rtype == "super_event":
                if params.get('event', '').strip():
                    rewards_code += f"\t\t\t{params['event'].strip()}_show = yes\n"
            elif rtype == "dynamic_modifier":
                modifier, action = params.get('modifier', '').strip(), params.get('action', '').strip()
                if modifier and action:
                    rewards_code += f"\t\t\t{modifier}_{action} = yes\n"
            elif rtype == "doctrine_bonus":
                doc_name = params.get('doc_name', 'land_doc_bonus')
                reduction = params.get('reduction', '0.25')
                uses = params.get('uses', '2')
                cat = params.get('category', 'land_doctrine')
                rewards_code += f"\t\t\tadd_tech_bonus = {{\n\t\t\t\tname = {doc_name}\n\t\t\t\tbonus = {reduction}\n\t\t\t\tuses = {uses}\n\t\t\t\tcategory = {cat}\n\t\t\t}}\n"

        conditions = nf.get("available", self._parse_imported_focus(nf["rawBlock"])["available"] if nf.get("rawBlock") else "").strip()
        if nf.get("independent_only", False):
            conditions = "is_subject = no\n" + conditions
        available = "\t\tavailable = {\n" + conditions + "\n\t\t}\n" if conditions else ""
        ai_factor = "0" if nf.get("ai_never", False) else str(nf.get("ai_factor", "") or "").strip()
        ai_modifiers = "" if nf.get("ai_never", False) else str(nf.get("ai_modifiers", "") or "").strip()
        if ai_modifiers:
            available += ("\t\tai_will_do = {\n\t\t\tfactor = " + (ai_factor or "1") + "\n"
                          + "".join("\t\t\t" + line + "\n" for line in ai_modifiers.splitlines() if line.strip()) + "\t\t}\n")
        elif ai_factor:
            available += "\t\tai_will_do = { factor = " + ai_factor + " }\n"
        focus_block = f"\tfocus = {{\n\t\tid = {nid}\n\t\ticon = {icon}\n{prereq_str}{mut_str}{rel_str}\t\tx = {x}\n\t\ty = {y}\n\t\tcost = {cost}\n{available}\t\tcompletion_reward = {{\n{rewards_code}\t\t}}\n\t}}\n\n"
        return self._preserve_imported_focus(nf, focus_block)

    def focus_tree_source(self, focuses, tree_id, tag, prefix=None, suffix=None):
        """The whole focus_tree file of one tree (the project can hold several trees)."""
        tree_id = (tree_id or "").strip() or "my_focus_tree"
        tag = (tag or "").strip() or "GER"

        if prefix is not None:
            code = prefix
        else:
            code = f"focus_tree = {{\n\tid = {tree_id}\n\tcountry = {{\n\t\tfactor = 0\n\t\tmodifier = {{\n\t\t\tadd = 10\n\t\t\ttag = {tag}\n\t\t}}\n\t}}\n\tdefault = no\n\n"

        for nf in focuses:
            code += self._focus_block_code(nf)

        if suffix is not None:
            code += suffix
        else:
            code += "}\n"

        shared = getattr(self, 'shared_focus_builder', None)
        if shared is not None:
            from shared_focus import add_to_tree_code
            code = add_to_tree_code(code, shared.snapshot())
        return code

    def generate_focus_tree_code(self):
        code = self.focus_tree_source(self.focuses, self.ent_tree_id.get(), self.ent_tag.get(),
                                      self.imported_tree_prefix, self.imported_tree_suffix)
        self.txt_code.delete("1.0", tk.END)
        self.txt_code.insert(tk.END, code)

    def filter_tree_list(self):
        query = self.ent_search.get().lower()
        for item in self.tree_list.get_children():
            self.tree_list.delete(item)
        for nf in self.focuses:
            nid = nf["id"]
            name = nf.get("name", "")
            if query in nid.lower() or query in name.lower():
                rx, ry = float(nf.get("x", 0)), float(nf.get("y", 0))
                ax, ay = self.get_abs_pos(nid)
                rel = nf.get("relativeId", "")
                r_count = len(self.get_nf_rewards(nf))
                self.tree_list.insert(
                    "",
                    "end",
                    values=(nid, name, rel, f"({rx:.0f}, {ry:.0f})", f"({ax:.0f}, {ay:.0f})", f"{r_count} 件"),
                )

    def update_ui_state(self):
        focus_ids = [f["id"] for f in self.focuses]
        self.cmb_relative["values"] = [""] + focus_ids
        self.lst_prereq.set_items(focus_ids, self.editing_nf_id)
        self.lst_exclusive.set_items(focus_ids, self.editing_nf_id)
        self.filter_tree_list()

    def reset_map_view(self):
        self.map_offset_x = 150
        self.map_offset_y = 100
        self.map_zoom = 1.0
        self.draw_tree_canvas()

    def zoom_map_factor(self, factor):
        self.map_zoom = max(0.3, min(3.0, self.map_zoom * factor))
        self.draw_tree_canvas()

    def zoom_map(self, event, factor):
        self.map_zoom = max(0.3, min(3.0, self.map_zoom * factor))
        self.draw_tree_canvas()

    def on_pan_start(self, event):
        self.canvas.scan_mark(event.x, event.y)
        self.canvas.configure(cursor="fleur")

    def on_pan_motion(self, event):
        self.canvas.scan_dragto(event.x, event.y, gain=1)

    def on_mousewheel(self, event):
        if event.delta > 0:
            self.zoom_map_factor(1.1)
        else:
            self.zoom_map_factor(0.9)

    def on_canvas_click(self, event):
        items = self.canvas.find_withtag("current")
        if items:
            tags = self.canvas.gettags(items[0])
            if "nf_node" not in tags:
                return
            for t in tags:
                if t not in ("nf_node", "current"):
                    self.drag_data["nf_id"] = t
                    self.drag_data["start_x"] = event.x
                    self.drag_data["start_y"] = event.y
                    self.drag_data["is_dragging"] = False
                    self.load_selected_to_form(t)
                    return

    def on_canvas_drag(self, event):
        if not self.drag_data["nf_id"]:
            return
        dx = event.x - self.drag_data["start_x"]
        dy = event.y - self.drag_data["start_y"]
        if abs(dx) > 3 or abs(dy) > 3:
            self.drag_data["is_dragging"] = True

    def on_canvas_release(self, event):
        if self.drag_data["is_dragging"] and self.drag_data["nf_id"]:
            nid = self.drag_data["nf_id"]
            dx = event.x - self.drag_data["start_x"]
            dy = event.y - self.drag_data["start_y"]
            grid_x = 120 * self.map_zoom
            grid_y = 80 * self.map_zoom
            
            shift_x = round(dx / grid_x)
            shift_y = round(dy / grid_y)

            if shift_x != 0 or shift_y != 0:
                nf = next((f for f in self.focuses if f["id"] == nid), None)
                if nf:
                    try:
                        curr_x = float(nf.get("x", "0"))
                        curr_y = float(nf.get("y", "0"))
                        nf["x"] = str(int(curr_x + shift_x))
                        nf["y"] = str(int(curr_y + shift_y))
                        if self.editing_nf_id == nid:
                            self.spn_x.delete(0, tk.END)
                            self.spn_x.insert(0, nf["x"])
                            self.spn_y.delete(0, tk.END)
                            self.spn_y.insert(0, nf["y"])
                        self.update_outputs()
                        self.set_status(f"Focus '{nid}' の位置を変更しました (X:{nf['x']}, Y:{nf['y']})")
                    except ValueError:
                        pass
        self.drag_data["nf_id"] = None
        self.drag_data["is_dragging"] = False

    def draw_tree_canvas(self):
        self.canvas.delete("all")
        if self.current_theme == "uit":
            self._draw_tactical_grid()
        if not self.focuses:
            return

        node_w, node_h = 110 * self.map_zoom, 50 * self.map_zoom
        grid_x, grid_y = 120 * self.map_zoom, 80 * self.map_zoom

        positions = {}
        for nf in self.focuses:
            ax, ay = self.get_abs_pos(nf["id"])
            cx = self.map_offset_x + ax * grid_x
            cy = self.map_offset_y + ay * grid_y
            positions[nf["id"]] = (cx, cy)

        for nf in self.focuses:
            nid = nf["id"]
            if nid not in positions:
                continue
            cx, cy = positions[nid]

            rel_id = nf.get("relativeId")
            if rel_id and rel_id in positions:
                rcx, rcy = positions[rel_id]
                self.canvas.create_line(
                    rcx, rcy + node_h / 2, cx, cy - node_h / 2,
                    fill="#888888", dash=(2, 2), width=1
                )

            for pr in nf.get("prereqs", []):
                if pr in positions:
                    pcx, pcy = positions[pr]
                    line_col = "#007acc" if self.current_theme == "dark" else ("#00f3ff" if self.current_theme in ("cyber", "hacker") else "#005a9e")
                    if self.current_theme == "uit":
                        line_col = "#60b5c2"
                    self.canvas.create_line(
                        pcx, pcy + node_h / 2, cx, cy - node_h / 2,
                        fill=line_col, width=2, arrow=tk.LAST
                    )

            for ex in nf.get("mutualExclusives", []):
                if ex in positions and nid < ex:
                    ecx, ecy = positions[ex]
                    self.canvas.create_line(
                        cx + node_w / 2, cy, ecx - node_w / 2, ecy,
                        fill="#ff4444", dash=(4, 2), width=2
                    )

        for nf in self.focuses:
            nid = nf["id"]
            if nid not in positions:
                continue
            cx, cy = positions[nid]
            x1, y1 = cx - node_w / 2, cy - node_h / 2
            x2, y2 = cx + node_w / 2, cy + node_h / 2

            is_selected = (nid == self.editing_nf_id)
            if self.current_theme == "uit":
                bg_col = "#132739" if not is_selected else "#234557"
                outline_col = "#497589" if not is_selected else "#7feaf0"
                txt_col = "#e1ecf4"
            elif self.current_theme == "cyber":
                bg_col = "#122030" if not is_selected else "#ff0055"
                outline_col = "#00f3ff" if not is_selected else "#ffffff"
                txt_col = "#00f3ff" if not is_selected else "#ffffff"
            elif self.current_theme == "hacker":
                bg_col = "#002200" if not is_selected else "#006600"
                outline_col = "#00ff00"
                txt_col = "#00ff00"
            elif self.current_theme == "dark":
                bg_col = "#2d2d30" if not is_selected else "#007acc"
                outline_col = "#007acc" if not is_selected else "#ffffff"
                txt_col = "#ffffff"
            else:
                bg_col = "#e1e1e1" if not is_selected else "#0078d7"
                outline_col = "#0078d7" if not is_selected else "#004578"
                txt_col = "#000000" if not is_selected else "#ffffff"

            if self.current_theme == "uit":
                cut = 8 * self.map_zoom
                points = (x1 + cut, y1, x2, y1, x2, y2 - cut, x2 - cut, y2, x1, y2, x1, y1 + cut)
                if is_selected:
                    self.canvas.create_polygon(*points, fill="", outline="#1e5362", width=7,
                                               tags=("nf_node", nid))
                self.canvas.create_polygon(*points, fill=bg_col, outline=outline_col,
                                           width=2 if is_selected else 1, tags=("nf_node", nid))
                self.canvas.create_line(x1 + cut + 3, y1 + 5, x1 + cut + 24 * self.map_zoom, y1 + 5,
                                        fill="#d5b775", width=2, tags=("nf_node", nid))
            else:
                self.canvas.create_rectangle(
                    x1, y1, x2, y2, fill=bg_col, outline=outline_col, width=2 if is_selected else 1, tags=("nf_node", nid)
                )

            disp_text = nf.get("name") or nid
            if len(disp_text) > 12:
                disp_text = disp_text[:10] + ".."
            
            font_size = max(7, int(9 * self.map_zoom))
            self.canvas.create_text(
                cx, cy, text=disp_text, fill=txt_col, font=("Helvetica", font_size, "bold"), tags=("nf_node", nid)
            )

    def _draw_tactical_grid(self):
        canvas = self.canvas
        width, height = canvas.winfo_width(), canvas.winfo_height()
        step = max(24, round(40 * self.map_zoom))
        for x in range(round(self.map_offset_x) % step, width, step):
            canvas.create_line(x, 0, x, height, fill="#111f30")
        for y in range(round(self.map_offset_y) % step, height, step):
            canvas.create_line(0, y, width, y, fill="#111f30")
        for x, y, dx, dy in ((14, 14, 1, 1), (width - 14, 14, -1, 1),
                              (14, height - 14, 1, -1), (width - 14, height - 14, -1, -1)):
            canvas.create_line(x, y + dy * 18, x, y, x + dx * 18, y, fill="#36566c", width=2)
        canvas.create_text(28, 28, anchor="nw", text="F O C U S   /   N E T W O R K",
                           fill="#7896ac", font=("Segoe UI", 9, "bold"))
        canvas.create_text(width - 28, height - 28, anchor="se",
                           text=f"{len(self.focuses):03d} NODES    /    {self.map_zoom:.0%}",
                           fill="#7896ac", font=("Consolas", 9))
        if not self.focuses:
            cx, cy = width / 2, height / 2
            canvas.create_polygon(cx, cy - 74, cx + 20, cy - 54, cx, cy - 34, cx - 20, cy - 54,
                                  fill="#12283a", outline="#60d5dc")
            canvas.create_text(cx, cy, text="国家方針を設計する", fill="#dce7f2", font=("Yu Gothic UI", 18, "bold"))
            canvas.create_text(cx, cy + 34, text="左のフォームからNFを追加、または既存のツリーを読み込んでください。",
                               width=max(180, width - 80), fill="#91a8be", font=("Yu Gothic UI", 10))


if __name__ == "__main__":
    app = HOI4NFGeneratorAdvanced()
    app.mainloop()
