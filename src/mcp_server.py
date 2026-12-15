"""MCP server (stdio, JSON-RPC 2.0) so Claude can work with Mod Maker Studio.

Start with `ModMakerStudio_1.0.exe --mcp` (or `python remake_entry.py --mcp`).
Tools that edit the open project are forwarded to the running app through claude_bridge;
the Mod check and the script check run here without the app."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

import remake_support as support
from changelog import APP_VERSION

PROTOCOL_VERSION = '2025-06-18'
NOT_RUNNING = ('Mod Maker Studio が起動していないか、「Claude連携」がオフです。'
               'Mod Maker Studio を起動し、上部の「Claude連携」でオンにしてから、もう一度実行してください。')

S = {'type': 'string'}
N = {'type': ['number', 'string']}
B = {'type': 'boolean'}
STRINGS = {'type': 'array', 'items': S}


def tool(name, description, properties=None, required=(), live=True):
    return dict(name=name, description=description, live=live,
                inputSchema=dict(type='object', properties=properties or {}, required=list(required), additionalProperties=False))


TOOLS = [
    tool('studio_status', '開いているプロジェクトの概要（保存先・未保存の変更・国家方針/イベント/国民精神/キャラクター/ディシジョン/師団編成の件数・表示中の画面）を返します。最初にこれで状態を確認してください。'),
    tool('list_focuses', '国家方針（NF）の一覧（ID・名前・座標・配置基準・前提・コスト）を返します。'),
    tool('get_focus', '国家方針1件の詳細（説明・アイコン・実行条件・報酬スクリプト）を返します。', {'id': S}, ['id']),
    tool('upsert_focus', '国家方針を追加、または同じIDのものを更新します。指定しなかった項目は変更しません。'
         'x/y は relative_to（配置基準）からの相対位置です。prerequisites に複数指定すると「どれか1つを完了していればよい」（OR）になります（新しく作る国家方針の場合）。両方必要にしたい場合は、片方を前提にした中間の国家方針を挟んでください。reward_script は completion_reward の中身（HOI4スクリプト）です。'
         'cost の日数は cost×7 日です。',
         {'id': S, 'name': S, 'desc': S, 'x': N, 'y': N, 'relative_to': S, 'prerequisites': STRINGS, 'mutually_exclusive': STRINGS,
          'cost': N, 'icon': {'type': 'string', 'description': '例 GFX_goal_generic_construct_civ_factory'},
          'available': {'type': 'string', 'description': '実行条件（available の中身）'}, 'reward_script': S,
          'ai_never': {'type': 'boolean', 'description': 'true でAIがこの国家方針を選ばなくなります（ai_will_do = { factor = 0 }）'},
          'ai_factor': {'type': ['number', 'string'], 'description': 'AIの優先度の倍率（ai_will_do の factor。0＝選ばない、1＝標準、大きいほど選ばれやすい）'},
          'ai_modifiers': {'type': 'string', 'description': 'ai_will_do の条件付き補正（例 modifier = { factor = 3 has_war = yes }）'}}, ['id']),
    tool('delete_focus', '国家方針を削除します。ほかの国家方針の前提・排他から外し、配置基準にしていた子は位置を保ったまま付け替えます。', {'id': S}, ['id']),
    tool('list_events', 'イベントの一覧（ID・種類・タイトル・選択肢の数）を返します。'),
    tool('get_event', 'イベント1件の詳細（本文・画像・発生条件・選択肢と効果）を返します。', {'id': S}, ['id']),
    tool('upsert_event', 'イベントを追加、または同じIDのものを更新します。id を省略すると namespace の次の番号で作成します。'
         'options を指定すると選択肢を順番どおりに置き換えます（各要素 name・effects・trigger・ai_chance）。'
         '別のイベントを呼ぶには effects に country_event = { id = 名前空間.番号 } を書きます。',
         {'id': S, 'namespace': S, 'title': S, 'desc': S, 'picture': {'type': 'string', 'description': '例 GFX_report_event_generic_handshake'},
          'type': {'type': 'string', 'enum': ['country_event', 'news_event']}, 'is_triggered_only': B, 'fire_only_once': B, 'hidden': B,
          'trigger': S, 'mean_time_to_happen': S, 'immediate': S,
          'options': {'type': 'array', 'items': {'type': 'object', 'properties': {'name': S, 'effects': S, 'trigger': S, 'ai_chance': S}, 'additionalProperties': False}}}),
    tool('delete_event', 'イベントを削除します。', {'id': S}, ['id']),
    tool('list_ideas', '国民精神の一覧（ID・名前・画像・補正）を返します。'),
    tool('upsert_idea', '国民精神を追加、または同じIDのものを更新します。modifiers は {"stability_factor": 0.05} のような補正です。',
         {'id': S, 'name': S, 'desc': S, 'picture': S, 'modifiers': {'type': 'object', 'additionalProperties': N}, 'unavailable_if_puppet': B}, ['id']),
    tool('list_characters', 'キャラクター（指導者・将軍・提督・顧問）の一覧を返します。'),
    tool('upsert_character', 'キャラクターを追加、または同じIDのものを更新します。role は 国家指導者・将軍・元帥・提督・顧問（country_leader / general / field_marshal / admiral / advisor も可）。'
         'そのほか ideology・skill・attack_skill・defense_skill・planning_skill・logistics_skill・traits（空白区切り）・portrait_large・portrait_small・slot・cost・expire などを指定できます。',
         {'id': S, 'name': S, 'tag': S, 'role': S, 'ideology': S, 'skill': N, 'attack_skill': N, 'defense_skill': N, 'planning_skill': N,
          'logistics_skill': N, 'maneuvering_skill': N, 'coordination_skill': N, 'traits': S, 'portrait_large': S, 'portrait_small': S, 'slot': S, 'ledger': S, 'cost': N, 'gender': S, 'expire': S}, ['id']),
    tool('list_decisions', '国家形成・ディシジョンの一覧（ID・名前・種類・対象国・コスト）を返します。'),
    tool('get_decision', 'ディシジョン1件の全項目を返します。', {'id': S}, ['id']),
    tool('upsert_decision', '国家形成・ディシジョンを追加、または同じIDのものを更新します。kind は formable（国家形成）か decision（ディシジョン、既定）。'
         '国家形成には required_states（必要な州ID）と formed_name（形成後の国家名）が必要です。ディシジョンには effects（実行時の効果）が必要です。'
         'once を false にすると cooldown 日ごとに再実行できます。'
         'kind を mission にすると期限つきミッションになります：activation（開始条件。省略すると他から activate_mission = ID で開始）、available（達成条件）、'
         'mission_days（期限の日数）、effects（達成時の効果）、timeout_effects（失敗時の効果）、next_success / next_fail（達成・失敗時に続けて始めるミッションのID）。',
         {'id': S, 'kind': {'type': 'string', 'enum': ['formable', 'decision', 'mission']}, 'mission_days': N, 'activation': S, 'timeout_effects': S,
          'next_success': S, 'next_fail': S, 'name': S, 'desc': S, 'tag': S, 'category_name': S, 'cost': N,
          'once': B, 'cooldown': N, 'required_states': {'type': ['array', 'string'], 'items': N}, 'core_states': {'type': ['array', 'string'], 'items': N},
          'cosmetic_tag': S, 'formed_name': S, 'adjective': S, 'available': S, 'effects': S}, ['id']),
    tool('delete_decision', '国家形成・ディシジョンを削除します。', {'id': S}, ['id']),
    tool('get_balance_of_power', '勢力均衡の設定（ID・左右の勢力・初期値・段階）を返します。'),
    tool('set_balance_of_power', '勢力均衡を更新します。指定しなかった項目は変更しません。ranges を指定すると段階をすべて置き換えます。'
         '段階は -1 から 1 までを隙間・重なりなく覆ってください（side が left の段階は0以下、right は0以上）。',
         {'id': S, 'name': S, 'tag': S, 'initial': N, 'category': S, 'left_name': S, 'right_name': S, 'left_icon': S, 'right_icon': S,
          'ranges': {'type': 'array', 'items': {'type': 'object', 'properties': {
              'key': S, 'name': S, 'side': {'type': 'string', 'enum': ['left', 'center', 'right']}, 'min': N, 'max': N,
              'modifier': S, 'on_activate': S, 'on_deactivate': S}, 'additionalProperties': False}}}),
    tool('list_divisions', '初期師団の編成（大隊・支援中隊）と初期配備の一覧を返します（国家作成で選択中の国の分）。'),
    tool('upsert_division_template', '師団編成を追加、または同じ名前のものを更新します。regiments は {"infantry": 9} のような大隊の数（合計1～25）、support は支援中隊のID（最大5種類）です。',
         {'name': S, 'regiments': {'type': ['object', 'string'], 'additionalProperties': N}, 'support': STRINGS}, ['name', 'regiments']),
    tool('delete_division_template', '師団編成を削除します（初期配備で使用中のものは削除できません）。', {'name': S}, ['name']),
    tool('upsert_deployment', '初期配備を追加、または同じ師団名のものを更新します。template は登録済みの師団編成名、province は配置先のプロビンスID（ステートIDではありません）、count は師団数（1～1000）、experience・equipment は0～1です。',
         {'name': S, 'template': S, 'province': N, 'count': N, 'experience': N, 'equipment': N}, ['name']),
    tool('delete_deployment', '初期配備を削除します。', {'name': S}, ['name']),
    tool('get_bookmark', '国家選択画面（ブックマーク）の設定と、並んでいる国の一覧を返します。'),
    tool('set_bookmark', '国家選択画面のシナリオ名・説明・開始日（例 1936.1.1.12）・画像・最初に選択される国を更新します。', {'name': S, 'desc': S, 'date': S, 'picture': S, 'default_country': S, 'file': S}),
    tool('upsert_bookmark_country', '国家選択画面に国を追加、または同じタグの国を更新します。kind は major（上段の大国）・minor（旗の一覧の小国）・other（その他の国家、タグは ---）。'
         'description は選択時に表示する解説文、ideas・focuses は表示する国民精神・国家方針のID、position は並び順（0が先頭）です。',
         {'tag': S, 'kind': {'type': 'string', 'enum': ['major', 'minor', 'other']}, 'ideology': S, 'ideas': STRINGS, 'focuses': STRINGS,
          'description': S, 'position': {'type': 'integer'}}, ['tag']),
    tool('delete_bookmark_country', '国家選択画面から国を外します。', {'tag': S}, ['tag']),
    tool('list_scripted', 'Scripted effects / triggers（くり返し使う効果・条件の部品）の一覧を返します。uses はプロジェクト内で呼び出している回数です。'),
    tool('upsert_scripted', 'Scripted effect / trigger を追加、または同じIDのものを更新します。kind は effect（効果、既定）か trigger（条件）。body は中身のHOI4スクリプトです。'
         '登録した部品は、国家方針の報酬やイベントの効果・条件に「ID = yes」と書いて呼び出します。ゲームで使うには、アプリの Scripted 画面から「Modへ出力」してください。',
         {'id': S, 'kind': {'type': 'string', 'enum': ['effect', 'trigger']}, 'name': {'type': 'string', 'description': '一覧用のメモ（ゲームには表示されません）'},
          'body': S, 'file': {'type': 'string', 'description': '出力ファイル名（.txt なし）'}}, ['id']),
    tool('delete_scripted', 'Scripted effect / trigger を削除します。still_called は、削除後もプロジェクト内に残っている呼び出しの数です。',
         {'id': S, 'kind': {'type': 'string', 'enum': ['effect', 'trigger']}}, ['id']),
    tool('list_dynamic_modifiers', 'ダイナミックモディファイア（ゲーム中に値が変わる補正）の一覧を返します。calls は国家方針やイベントの効果に書く呼び出しコード、tooltips はゲームに表示される文面です。'),
    tool('upsert_dynamic_modifier', 'ダイナミックモディファイアを追加、または同じIDのものを更新します。modifiers は補正の一覧（key は stability_factor などの補正ID、initial は初期値で 0.05＝5%）。'
         'changes は値を増減する「変更」の一覧で、ゲームでは「<表示名>に以下の修正:」という文面で表示されます（deltas は {補正ID: 変化量}）。'
         '国家方針やイベントからは「<ID>_add = yes」で付与し、「<ID>_<変更のkey> = yes」で値を変えます。modifiers・changes を指定すると、それぞれ全体を置き換えます。'
         'ゲームで使うには、アプリのダイナミックモディファイア画面から「Modへ出力」してください。',
         {'id': S, 'name': S, 'icon': S, 'enable': {'type': 'string', 'description': '有効になる条件（既定 always = yes）'},
          'modifiers': {'type': 'array', 'items': {'type': 'object', 'properties': {
              'key': S, 'initial': N, 'label': {'type': 'string', 'description': '文面に出す名前（主な補正は省略可）'}, 'percent': B, 'higher_is_good': B},
              'required': ['key'], 'additionalProperties': False}},
          'changes': {'type': 'array', 'items': {'type': 'object', 'properties': {
              'key': S, 'name': S, 'deltas': {'type': 'object', 'additionalProperties': N}}, 'required': ['key', 'deltas'], 'additionalProperties': False}},
          'file': S}, ['id']),
    tool('delete_dynamic_modifier', 'ダイナミックモディファイアを削除します。', {'id': S}, ['id']),
    tool('list_ai_plans', 'AI戦略プラン（ai_strategy_plans）の一覧を返します。'),
    tool('upsert_ai_plan', 'AI戦略プランを追加、または同じIDのものを更新します。focuses は取得する国家方針のIDを順番に並べた配列です。'
         'focus_factors・research・ideas は {"ID": 数値} の形で、それぞれ国家方針ごとの倍率・研究カテゴリーの重み・国民精神や法律の重みです。'
         'historical が true（既定）なら「歴史的AI」がオンのときだけ使われます。enable・abort は追加の条件、weight はプランの重みです。',
         {'id': S, 'name': S, 'desc': S, 'tag': S, 'historical': B, 'focuses': STRINGS, 'focus_factors': {'type': ['object', 'string'], 'additionalProperties': N},
          'research': {'type': ['object', 'string'], 'additionalProperties': N}, 'ideas': {'type': ['object', 'string'], 'additionalProperties': N},
          'enable': S, 'abort': S, 'weight': N, 'weight_modifiers': S, 'extra': S, 'file': S}, ['id']),
    tool('delete_ai_plan', 'AI戦略プランを削除します。', {'id': S}, ['id']),
    tool('analyze_focus_tree', '国家方針ツリーのバランス分析を返します。summary（NF数・合計日数・報酬の合計）、branches（排他的な分岐ごとのNF数・合計日数・報酬の目安・AIが選ぶ割合）、'
         'warnings（効果のないNF・取得できないNF・分岐の日数や報酬の偏り）、focuses（NFごとの日数・最短の完了日・報酬）。報酬の目安は工場や政治力などを点数にした概算です。'),
    tool('delete_idea', '国民精神を削除します。', {'id': S}, ['id']),
    tool('set_idea_equipment', '国民精神の装備補正（equipment_bonus）をすべて置き換えます。equipment_bonus は {"装備グループ": {"能力": 値}} の形です'
         '（例 {"infantry_equipment": {"soft_attack": 0.1}, "capital_ship": {"lg_attack": 0.05}}）。空の {} で装備補正を消します。',
         {'id': S, 'equipment_bonus': {'type': 'object', 'additionalProperties': {'type': 'object', 'additionalProperties': N}}}, ['id', 'equipment_bonus']),
    tool('delete_character', 'キャラクターを削除します。', {'id': S}, ['id']),
    tool('get_country', '国家作成の設定（国名・タグ・首都・政党支持率・指導者・陣営・傀儡・法律・技術など）を返します（国家作成で選択中の国）。'),
    tool('set_country', '国家作成の設定を更新します。指定しなかった項目は変更しません。使える項目は get_country の fields です'
         '（例 country_name・tag・capital・stability・war_support・ruling_party・fascism/neutrality/democratic/communism・leader_name・economic_law・technologies）。',
         {'country_name': S, 'country_adjective': S, 'tag': S, 'filename': S, 'capital': N, 'research_slots': N, 'stability': N, 'war_support': N,
          'ruling_party': S, 'last_election': S, 'election_frequency': N, 'elections_allowed': {'type': ['boolean', 'string']},
          'fascism': N, 'neutrality': N, 'democratic': N, 'communism': N, 'name_fascism': S, 'name_neutrality': S, 'name_democratic': S, 'name_communism': S,
          'leader_name': S, 'leader_desc': S, 'leader_picture': S, 'leader_expire': S, 'leader_ideology': S, 'leader_traits': S,
          'graphical_culture': S, 'graphical_culture_2d': S, 'color': S, 'subject_mode': S, 'overlord_tag': S, 'subject_tags': S, 'autonomy_state': S,
          'freedom_level': S, 'faction_mode': S, 'faction_leader_tag': S, 'faction_name': S, 'faction_id': S, 'faction_members': S, 'faction_format': S,
          'economic_law': S, 'conscription_law': S, 'initial_ideas': S, 'flag_source': S, 'start_dates': S, 'technologies': S}),
    tool('list_shared_focuses', '共有NF（shared_focus）の共有ツリーと、その中の国家方針の一覧を返します。'),
    tool('upsert_shared_branch', '共有ツリーを追加、または同じファイル名のものを更新します。file は出力ファイル名（英数字）、include_in_project_tree はこのプロジェクトのツリーに取り込むか、'
         'offsets は国のツリーごとの位置のずらし（{tree: focus_tree の ID, x, y} の配列）です。',
         {'file': S, 'label': S, 'include_in_project_tree': B,
          'offsets': {'type': 'array', 'items': {'type': 'object', 'properties': {'tree': S, 'x': N, 'y': N}, 'required': ['tree'], 'additionalProperties': False}}}, ['file']),
    tool('upsert_shared_focus', '共有ツリーに国家方針を追加、または同じIDのものを更新します。項目の意味は upsert_focus と同じです（relative_to は同じ共有ツリーの国家方針）。',
         {'file': S, 'id': S, 'name': S, 'desc': S, 'icon': S, 'x': N, 'y': N, 'relative_to': S, 'prerequisites': STRINGS, 'mutually_exclusive': STRINGS,
          'cost': N, 'available': S, 'reward_script': S}, ['file', 'id']),
    tool('delete_shared_focus', '共有ツリーから国家方針を削除します（ほかの国家方針の前提・排他からも外します）。', {'file': S, 'id': S}, ['file', 'id']),
    tool('delete_shared_branch', '共有ツリーをまるごと削除します。', {'file': S}, ['file']),
    tool('list_advisor_traits', '政治顧問の特性の一覧（ID・名前・補正・ゲームでの表示）を返します。'),
    tool('upsert_advisor_trait', '政治顧問の特性を追加、または同じIDのものを更新します。modifiers は {"political_power_factor": 0.1} のような補正、extra はそのほかのHOI4スクリプトです。'
         'IDの末尾を「_数字」にしないでください（ゲームが同じ特性の段階とみなします）。',
         {'id': S, 'name': S, 'desc': S, 'random': B, 'modifiers': {'type': 'object', 'additionalProperties': N}, 'extra': S, 'file': S}, ['id']),
    tool('delete_advisor_trait', '政治顧問の特性を削除します。characters_still_using は、まだこの特性を付けているキャラクターです。', {'id': S}, ['id']),
    tool('list_states', 'ゲーム本体の標準ステート（history/states）の一覧（ID・所有国・中核・人的資源・カテゴリ・プロビンス・資源・建物）を返します。owner・ids・changed_only・query（ID・名前キー・ファイル名・所有国の一部）で絞り込めます。'
         'province_ids を渡すと、そのプロビンスを含むステートだけを返し、province_to_state に「プロビンスID→ステートID」の対応を付けます（地図の画面の代わり）。',
         {'owner': S, 'ids': {'type': 'array', 'items': {'type': 'integer'}}, 'changed_only': B, 'limit': {'type': 'integer'},
          'province_ids': {'type': 'array', 'items': {'type': 'integer'}}, 'query': S}),
    tool('set_state_details', '標準ステートの人的資源（manpower）・カテゴリ（category: rural・town・city など）・資源（resources: {"oil": 10}）・建物を変更します。'
         'buildings はステート全体の建物（{"infrastructure": 3, "arms_factory": 2}）、province_buildings はプロビンスごとの建物（{"1234": {"naval_base": 3}}）です。'
         '値を 0 か null にするとその項目を消します。指定しなかった項目と日付つきの履歴はそのまま残します。',
         {'id': {'type': 'integer'}, 'manpower': {'type': 'integer'}, 'category': S,
          'resources': {'type': 'object', 'additionalProperties': N}, 'buildings': {'type': 'object', 'additionalProperties': N},
          'province_buildings': {'type': 'object', 'additionalProperties': {'type': 'object', 'additionalProperties': N}}}, ['id']),
    tool('list_super_events', 'スーパーイベント（大きな画像・見出し・引用文・音で演出する特別なイベント）の一覧を返します。call は国家方針の報酬やイベント・ディシジョンの効果に書く表示コードです。'),
    tool('upsert_super_event', 'スーパーイベントを追加、または同じIDのものを更新します。画面いっぱいの窓に、上の黒い帯の見出し（title）、画像（picture）、'
         '半透明の欄の引用文・本文（quote、改行は \\n）、右下の発言者（author）、閉じるボタン（button）を表示し、音（sound）を鳴らします。'
         'picture はこのPCの画像ファイル（PNG・JPG など）の絶対パスで、枠に合わせて切り取って .dds に変換します（空欄なら暗い背景）。'
         'sound は .wav（効果音）か .ogg（音楽）の絶対パスです。audience は all（全プレイヤー、既定）か self（実行した国のプレイヤーだけ）。'
         '表示するには、国家方針の報酬・イベントの選択肢やimmediate・ディシジョンの効果に「<ID>_show = yes」と書きます。'
         'ゲームで使うには export_mod か、アプリのスーパーイベント画面の「Modへ出力」で書き出してください。',
         {'id': S, 'title': {'type': 'string', 'description': '見出し（上の黒い帯に大きく出る）'},
          'quote': {'type': 'string', 'description': '引用文・本文（灰色の欄に出る）'}, 'author': {'type': 'string', 'description': '発言者・出典（例 ― 首相の演説より）'},
          'button': {'type': 'string', 'description': '閉じるボタンの文字（既定 閉じる）'},
          'picture': {'type': 'string', 'description': '画像ファイルの絶対パス。空文字で画像なし'},
          'sound': {'type': 'string', 'description': '.wav（効果音）か .ogg（音楽）の絶対パス。空文字で音なし'},
          'volume': {'type': ['number', 'string'], 'description': '音量 0〜2（既定 0.8）'},
          'audience': {'type': 'string', 'enum': ['all', 'self']},
          'size': {'type': ['integer', 'string'], 'description': '窓の大きさ（%）。50〜120、既定 100（1034×882）。高さ900未満の画面のPC向けには 80 前後'},
          'file': {'type': 'string', 'description': '出力ファイル名（既定 studio_super_events）'}}, ['id']),
    tool('delete_super_event', 'スーパーイベントを削除します。', {'id': S}, ['id']),
    tool('export_mod', 'プロジェクトの内容をすべてModフォルダーへ出力します（アプリの「すべてをModへ出力」と同じ）。'
         'アプリに確認画面を出し、使っている人が「はい」を押したときだけ書き出します（答えを最大10分待ちます）。'
         'directory を省くと前回の出力先、なければ「Modファイル」画面で開いているフォルダーに出します。エラーがあるときは出力せず、その一覧を返します。',
         {'directory': S}),
    tool('set_state_owner', '標準ステートの所有国・中核を変更します。cores_mode は add（追加）・remove（削除）・replace（置き換え）。controller が true（既定）なら支配国も所有国に合わせます。'
         '変更はプロジェクトに保存され、Modへはステート編集の「変更した州だけ書き出す」で出力します。',
         {'ids': {'type': 'array', 'items': {'type': 'integer'}}, 'owner': S, 'cores': STRINGS,
          'cores_mode': {'type': 'string', 'enum': ['add', 'remove', 'replace']}, 'controller': B}, ['ids']),
    tool('list_mod_files', 'アプリの「Modファイル」画面で開いているModフォルダーのファイル一覧を返します（最大500件）。folder はModフォルダーからの相対パス、pattern は *.txt など。',
         {'folder': S, 'pattern': S}),
    tool('read_mod_file', 'Modフォルダーの文字のファイル（.txt・.yml・.gui・.gfx など）を読みます。path はModフォルダーからの相対パスです。', {'path': S}, ['path']),
    tool('write_mod_file', 'Modフォルダーのファイルを書き込みます（無ければ作成）。元の内容は同じフォルダーの .studio_backups に残します。'
         '.txt・.gui・.gfx は構文エラーがあると書き込みません（check_script を false にすると確認を省きます）。.yml は BOM 付き UTF-8 で書きます。',
         {'path': S, 'text': S, 'check_script': B}, ['path', 'text']),
    tool('get_localisation', '国家方針の名前・説明から作った翻訳（YAML）を返します。'),
    tool('check_project', 'プロジェクト全体の問題点（IDの重複・前提の不備など）を一覧にします。'),
    tool('save_project', 'プロジェクトを保存します。まだ保存先がない場合は path（.json）を指定してください。', {'path': S}),
    tool('open_page', 'アプリの画面を切り替えます（home・country・focus・characters・events・ideas・sharednf・advtraits・decisions・bop・scripted・dynmod・ai・bookmark・map・states・workspace・localisation・modcheck・modtest）。', {'page': S}, ['page']),
    tool('check_mod', 'Modフォルダー全体の整合性チェック（ID重複・参照切れ・画像の未定義・日本語翻訳の抜け・構文エラー）を実行します。アプリの起動は不要です。初回はゲーム本体の読み込みに30秒ほどかかります。',
         {'mod_path': S, 'max_results': {'type': 'integer', 'description': '返す件数の上限（既定 200）'}}, ['mod_path'], live=False),
    tool('validate_script', 'HOI4スクリプトの構文（括弧の対応など）を確認します。アプリの起動は不要です。', {'script': S}, ['script'], live=False),
]
LIVE = {t['name'] for t in TOOLS if t['live']}


def call_app(name, arguments, timeout=90):
    try:
        info = json.loads((support.data_dir() / 'bridge.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise RuntimeError(NOT_RUNNING) from None
    request = urllib.request.Request(f"http://127.0.0.1:{info['port']}/call", data=json.dumps(dict(tool=name, arguments=arguments)).encode('utf-8'),
                                     headers={'Content-Type': 'application/json', 'X-Studio-Token': info.get('token', '')}, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            reply = json.loads(response.read().decode('utf-8'))
    except (urllib.error.URLError, OSError, ValueError):
        raise RuntimeError(NOT_RUNNING) from None
    if not reply.get('ok'):
        raise RuntimeError(reply.get('error', '失敗しました。'))
    return reply.get('result')


def run_local(name, arguments):
    import hoi4modstudio as core
    if name == 'validate_script':
        problems = core.inspect_hoi4_script(arguments['script'])['problems']
        return dict(ok=not problems, problems=[dict(line=l, column=c, message=m) for l, c, m in problems])
    if name == 'check_mod':
        from mod_checker import check_mod
        rows = check_mod(arguments['mod_path'], core.find_hoi4_install())
        limit = max(1, int(arguments.get('max_results') or 200))
        counts = {}
        for row in rows:
            counts[row[0]] = counts.get(row[0], 0) + 1
        return dict(counts=counts, total=len(rows), shown=min(limit, len(rows)),
                    results=[dict(level=r[0], category=r[1], message=r[2], file=r[3], line=r[4]) for r in rows[:limit]])
    raise RuntimeError(f'未対応の操作です: {name}')


def handle(message):
    """One JSON-RPC message -> response dict (or None for notifications)."""
    method, params, mid = message.get('method'), message.get('params') or {}, message.get('id')
    if mid is None:
        return None
    if method == 'initialize':
        return dict(jsonrpc='2.0', id=mid, result=dict(
            protocolVersion=params.get('protocolVersion') or PROTOCOL_VERSION,
            capabilities=dict(tools=dict(listChanged=False)),
            serverInfo=dict(name='mod-maker-studio', version=APP_VERSION),
            instructions='Mod Maker Studio（Hearts of Iron IV のMod制作ツール）と連携します。'
                         'まず studio_status で状態を確認してください。追加・更新はアプリで開いているプロジェクトに反映され、save_project で保存されます。'
                         'ゲームに出すには export_mod を使うか（アプリで使っている人が確認します）、アプリの各画面から「Modへ出力」してください。'))
    if method == 'ping':
        return dict(jsonrpc='2.0', id=mid, result={})
    if method == 'tools/list':
        return dict(jsonrpc='2.0', id=mid, result=dict(tools=[{k: v for k, v in t.items() if k != 'live'} for t in TOOLS]))
    if method == 'tools/call':
        name, arguments = params.get('name', ''), params.get('arguments') or {}
        try:
            if name not in {t['name'] for t in TOOLS}:
                raise RuntimeError(f'未対応の操作です: {name}')
            if name not in LIVE:
                result = run_local(name, arguments)
            else:  # export_mod waits up to 10 minutes for the user's answer in the app
                result = call_app(name, arguments, timeout=620 if name == 'export_mod' else 90)
            text, error = json.dumps(result, ensure_ascii=False, indent=1), False
        except Exception as exc:
            text, error = str(exc), True
        return dict(jsonrpc='2.0', id=mid, result=dict(content=[dict(type='text', text=text)], isError=error))
    return dict(jsonrpc='2.0', id=mid, error=dict(code=-32601, message=f'Method not found: {method}'))


def main(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    if stdin is None or stdout is None:
        return 1
    for stream in (stdin, stdout):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', newline='\n')
    # Anything else that prints must not corrupt the JSON-RPC stream.
    sys.stdout = sys.stderr if sys.stderr is not None else open(os.devnull, 'w')
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = dict(jsonrpc='2.0', id=None, error=dict(code=-32700, message='Parse error'))
        else:
            reply = handle(message) if isinstance(message, dict) else dict(jsonrpc='2.0', id=None, error=dict(code=-32600, message='Invalid Request'))
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + '\n')
            stdout.flush()
    return 0
