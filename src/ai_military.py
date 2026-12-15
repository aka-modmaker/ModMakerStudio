"""AI military behaviour: ai_strategy (how the AI fights and what it builds), ai_templates (the division
templates the AI works towards) and ai_equipment (the land / naval / air designs the AI creates).

The rows live inside the AI screen's data (ai_plans) under 'strategies', 'templates' and 'designs',
so older projects simply have none of them."""
from __future__ import annotations
import re
import tkinter as tk
from tkinter import ttk, messagebox
import hoi4modstudio as core

ID_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
TAG_RE = re.compile(r'[A-Z][A-Z0-9]{2}')
TOKEN_RE = re.compile(r'[A-Za-z0-9_.\-:@]+')
NUMBER_RE = re.compile(r'-?\d+(?:\.\d+)?')

STRATEGY_DEFAULTS = dict(id='', tag='MYC', enable='', abort='', rows='')
TEMPLATE_DEFAULTS = dict(name='', tag='MYC', role='infantry', prio='1', regiments='infantry = 9', support='engineer = 1\nrecon = 1',
                         reinforce_prio='1', enable='')
DESIGN_DEFAULTS = dict(name='', tag='MYC', category='land', roles='land_light_tank', priority='1000', type='', modules='',
                       match_value='1000', allowed_modules='', enable='')
KINDS = {'strategies': STRATEGY_DEFAULTS, 'templates': TEMPLATE_DEFAULTS, 'designs': DESIGN_DEFAULTS}

# Common ai_strategy types with a Japanese explanation and an example line (type id value).
STRATEGY_HELP = (
    ('role_ratio', '師団の役割の割合（id=役割、value=割合%）', 'role_ratio infantry 60'),
    ('unit_ratio', '兵科の割合（id=兵科の種類、value=割合）', 'unit_ratio armor 20'),
    ('template_prio', '師団編成の優先度（id=役割）', 'template_prio armor 50'),
    ('front_unit_request', '前線に送る師団の量（id=国タグ、value=増減）', 'front_unit_request ENG 50'),
    ('front_control', '前線の動かし方（攻勢・防勢など。そのまま書きます）', 'type = front_control ratio = 0 priority = 100 ordertype = front execution_type = rush manual_attack = yes'),
    ('area_priority', '地域の重要度（id=地域、value=重み）', 'area_priority europe 50'),
    ('invade', '上陸作戦の相手（id=国タグ）', 'invade ENG 100'),
    ('conquer', '征服したい国（id=国タグ）', 'conquer POL 100'),
    ('declare_war', '宣戦したい国（id=国タグ）', 'declare_war POL 100'),
    ('prepare_for_war', '戦争の準備（id=国タグ）', 'prepare_for_war POL 100'),
    ('antagonize', '敵視する国（id=国タグ）', 'antagonize FRA 100'),
    ('befriend', '仲良くしたい国（id=国タグ）', 'befriend ITA 100'),
    ('alliance', '同盟したい国（id=国タグ）', 'alliance ITA 100'),
    ('protect', '守りたい国（id=国タグ）', 'protect AUS 100'),
    ('ignore', '無視する国（id=国タグ）', 'ignore SWI 100'),
    ('equipment_production_factor', '装備の生産の重み（id=装備の種類）', 'equipment_production_factor armor 50'),
    ('equipment_production_min_factories', '装備に回す最低の工場数（id=装備の種類）', 'equipment_production_min_factories armor 10'),
    ('research_weight_factor', '研究の重み（id=研究の分類）', 'research_weight_factor armor 2'),
    ('build_building', '建てたい建物（id=建物）', 'build_building arms_factory 50'),
    ('naval_dominance', '制海権を取りたい海域（id=海域ID）', 'naval_dominance 1 100'),
    ('put_unit_buffers', '守りの師団を置く（そのまま書きます）', 'type = put_unit_buffers order_id = 1 ratio = 0.1 states = { 64 } subtract_invasions_from_need = yes'),
    ('force_concentration_factor', '戦力の集中度', 'force_concentration_factor 50'),
)
TEMPLATE_ROLES = ('infantry', 'armor', 'mobile', 'motorized', 'mechanized', 'marines', 'mountaineers', 'paratroopers', 'cavalry',
                  'garrison', 'suicide', 'artillery')
DESIGN_CATEGORIES = ('land', 'naval', 'air')
DESIGN_ROLES = {
    'land': ('land_light_tank', 'land_medium_tank', 'land_heavy_tank', 'land_modern_tank', 'land_light_td', 'land_medium_td', 'land_heavy_td',
             'land_light_art', 'land_medium_art', 'land_heavy_art', 'land_light_aa', 'land_medium_aa', 'land_heavy_aa', 'land_flame_tank'),
    'naval': ('naval_screen_dd', 'naval_screen_cl', 'naval_capital_bb', 'naval_capital_bc', 'naval_capital_ca', 'naval_carrier_cv',
              'naval_submarine', 'naval_convoy_raiding_sub', 'naval_torpedo_cl', 'naval_anti_air_dd'),
    'air': ('fighter', 'cas', 'naval_bomber', 'tactical_bomber', 'heavy_bomber', 'heavy_fighter', 'cv_fighter', 'cv_cas', 'cv_naval_bomber',
            'scout_plane', 'transport_plane'),
}


def _lines(text):
    return [line.split('#', 1)[0].strip() for line in (text or '').splitlines() if line.split('#', 1)[0].strip()]


def _script(label, text):
    try:
        core.parse_script(text or '')
    except ValueError as exc:
        raise ValueError(f'{label}：{exc}') from None
    return [line.rstrip() for line in (text or '').strip('\n').splitlines() if line.strip()]


def _counts(text, label):
    rows = []
    for line in _lines(text):
        match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\d+)', line)
        if not match:
            raise ValueError(f'{label}は「ID = 数」を1行ずつ入力してください（{line}）。')
        rows.append((match[1], match[2]))
    return rows


def _number(text, label, minimum=0.0):
    text = str(text).strip()
    if not NUMBER_RE.fullmatch(text) or float(text) < minimum:
        raise ValueError(f'{label}は{minimum:g}以上の数値で指定してください。')
    return text


def _tag(row):
    tag = row.get('tag', '').strip().upper()
    if not TAG_RE.fullmatch(tag):
        raise ValueError('対象国は3文字の国家タグで指定してください。')
    return tag


def validate_rows(data):
    for key, defaults in KINDS.items():
        rows = data.get(key, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) or any(not isinstance(row.get(k, ''), str) for k in defaults) for row in rows):
            raise ValueError('AIの軍事設定のデータ形式が不正です。')


def strategy_line(line):
    """One ai_strategy body from 'type id value', 'type value' or a raw 'type = ... value = ...' line."""
    if '=' in line:
        core.parse_script(line)
        if not re.search(r'(^|\s)type\s*=', line):
            raise ValueError(f'戦略の行には type = … を入れてください（{line}）。')
        return line
    parts = line.split()
    if len(parts) == 3 and ID_RE.fullmatch(parts[0]) and TOKEN_RE.fullmatch(parts[1]) and NUMBER_RE.fullmatch(parts[2]):
        ident = f'"{parts[1]}"' if TAG_RE.fullmatch(parts[1]) else parts[1]
        return f'type = {parts[0]} id = {ident} value = {parts[2]}'
    if len(parts) == 2 and ID_RE.fullmatch(parts[0]) and NUMBER_RE.fullmatch(parts[1]):
        return f'type = {parts[0]} value = {parts[1]}'
    raise ValueError(f'戦略は「種類 ID 値」（例 role_ratio infantry 60）か「type = … value = …」で書いてください（{line}）。')


def build_strategies(rows, file):
    blocks, seen = [], set()
    for row in rows:
        ident = row['id'].strip()
        label = f'AI戦略「{ident or "IDなし"}」'
        try:
            if not ID_RE.fullmatch(ident):
                raise ValueError('IDは英字または_で始め、英字・数字・_で指定してください。')
            if ident in seen:
                raise ValueError('同じIDが重複しています。')
            seen.add(ident)
            tag = _tag(row)
            bodies = [strategy_line(line) for line in _lines(row['rows'])]
            if not bodies:
                raise ValueError('戦略を1行以上入力してください。')
            enable = _script('有効になる条件', row['enable']) or ['always = yes']
            abort = _script('中止する条件', row['abort']) or ['always = no']
        except ValueError as exc:
            raise ValueError(f'{label}：{exc}') from None
        lines = [f'{ident} = {{', f'\tallowed = {{ original_tag = {tag} }}', '\tenable = {', *['\t\t' + l for l in enable], '\t}',
                 '\tabort = {', *['\t\t' + l for l in abort], '\t}', '']
        lines += [f'\tai_strategy = {{ {body} }}' for body in bodies]
        blocks.append('\n'.join(lines + ['}']))
    return {f'common/ai_strategy/{file}.txt': '\n\n'.join(blocks) + '\n'} if blocks else {}


def build_templates(rows, file):
    groups, seen = {}, set()
    for row in rows:
        name = row['name'].strip()
        label = f'AIの師団編成「{name or "名前なし"}」'
        try:
            if not ID_RE.fullmatch(name):
                raise ValueError('名前は英字または_で始め、英字・数字・_で指定してください。')
            if name in seen:
                raise ValueError('同じ名前が重複しています。')
            seen.add(name)
            tag = _tag(row)
            role = row['role'].strip()
            if not ID_RE.fullmatch(role):
                raise ValueError('役割（role）は英字・数字・_で指定してください。')
            regiments = _counts(row['regiments'], '戦闘大隊')
            support = _counts(row['support'], '支援中隊')
            if not regiments:
                raise ValueError('戦闘大隊を1つ以上入力してください。')
            if sum(int(n) for _, n in regiments) > 25 or sum(int(n) for _, n in support) > 5:
                raise ValueError('戦闘大隊は合計25個まで、支援中隊は合計5個までです。')
            prio = _number(row['prio'], '優先度')
            reinforce = row['reinforce_prio'].strip() or '1'
            if reinforce not in ('0', '1', '2'):
                raise ValueError('補充の優先度は 0（低）・1（普通）・2（高）です。')
            enable = _script('使う条件', row['enable'])
        except ValueError as exc:
            raise ValueError(f'{label}：{exc}') from None
        body = [f'\t{name} = {{', f'\t\treinforce_prio = {reinforce}', f'\t\tupgrade_prio = {{ factor = {prio} }}']
        if enable:
            body += ['\t\tenable = {', *['\t\t\t' + l for l in enable], '\t\t}']
        body += ['\t\ttarget_template = {']
        if support:
            body += ['\t\t\tsupport = {', *[f'\t\t\t\t{k} = {v}' for k, v in support], '\t\t\t}']
        body += ['\t\t\tregiments = {', *[f'\t\t\t\t{k} = {v}' for k, v in regiments], '\t\t\t}', '\t\t}', '\t}']
        groups.setdefault((tag, role), []).append('\n'.join(body))
    blocks = []
    for (tag, role), bodies in groups.items():
        blocks.append('\n'.join([f'{file}_{tag}_{role} = {{', f'\tavailable_for = {{ {tag} }}', f'\trole = {role}',
                                 '\tupgrade_prio = { factor = 1 }', '', '\n\n'.join(bodies), '}']))
    return {f'common/ai_templates/{file}.txt': '\n\n'.join(blocks) + '\n'} if blocks else {}


def _modules(text, label):
    rows = []
    for line in _lines(text):
        match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\s*([=<>])\s*([A-Za-z_][A-Za-z0-9_]*)', line)
        if not match:
            raise ValueError(f'{label}は「スロット = モジュール」を1行ずつ入力してください（{line}）。')
        rows.append(f'{match[1]} {match[2]} {match[3]}')
    return rows


def build_designs(rows, file):
    blocks, seen = [], set()
    for row in rows:
        name = row['name'].strip()
        label = f'AIの装備設計「{name or "名前なし"}」'
        try:
            if not ID_RE.fullmatch(name):
                raise ValueError('名前は英字または_で始め、英字・数字・_で指定してください。')
            if name in seen:
                raise ValueError('同じ名前が重複しています。')
            seen.add(name)
            tag = _tag(row)
            category = row['category'].strip()
            if category not in DESIGN_CATEGORIES:
                raise ValueError('種類は land（陸）・naval（海）・air（空）です。')
            roles = [part for part in re.split(r'[,\s]+', row['roles']) if part]
            if not roles or any(not ID_RE.fullmatch(r) for r in roles):
                raise ValueError('役割（roles）を1つ以上、英字・数字・_で入力してください。')
            kind = row['type'].strip()
            if not ID_RE.fullmatch(kind):
                raise ValueError('車体・船体・機体の種類（type）を入力してください（例 light_tank_chassis_1）。')
            modules = _modules(row['modules'], 'モジュール')
            allowed = [part for part in re.split(r'[,\s]+', row['allowed_modules']) if part]
            if any(not ID_RE.fullmatch(m) for m in allowed):
                raise ValueError('追加で使ってよいモジュールは英字・数字・_で、空白区切りで入力してください。')
            priority = _number(row['priority'], '優先度')
            match_value = _number(row['match_value'], '一致したときの価値')
            enable = _script('使う条件', row['enable'])
        except ValueError as exc:
            raise ValueError(f'{label}：{exc}') from None
        lines = [f'{file}_{tag}_{name}_group = {{', f'\tcategory = {category}', f'\tavailable_for = {{ {tag} }}',
                 '\troles = { ' + ' '.join(roles) + ' }', f'\tpriority = {{ factor = {priority} }}', '', f'\t{name} = {{', '\t\tpriority = { factor = 1 }']
        if enable:
            lines += ['\t\tenable = {', *['\t\t\t' + l for l in enable], '\t\t}']
        lines += ['\t\ttarget_variant = {', f'\t\t\tmatch_value = {match_value}', f'\t\t\ttype = {kind}']
        if modules:
            lines += ['\t\t\tmodules = {', *['\t\t\t\t' + m for m in modules], '\t\t\t}']
        lines += ['\t\t}']
        if allowed:
            lines += ['\t\tallowed_modules = { ' + ' '.join(allowed) + ' }']
        lines += ['\t}', '}']
        blocks.append('\n'.join(lines))
    return {f'common/ai_equipment/{file}.txt': '\n\n'.join(blocks) + '\n'} if blocks else {}


def build_military_files(data):
    validate_rows(data)
    file = (data.get('file') or 'studio_ai_plans').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]+', file):
        raise ValueError('出力ファイル名は英字・数字・_・- で指定してください。')
    files = {}
    files.update(build_strategies(data.get('strategies', []), file))
    files.update(build_templates(data.get('templates', []), file.replace('-', '_')))
    files.update(build_designs(data.get('designs', []), file.replace('-', '_')))
    for code in files.values():
        core.parse_script(code)
    return files


def military_problems(data):
    try:
        build_military_files(data)
    except ValueError as exc:
        return [('エラー', str(exc))]
    return []


# --- Screen: three tabs added to the AI screen ---------------------------------------------------

class RowsTab:
    """A list on the left and a form on the right, for one kind of rows (strategies, templates or designs)."""

    def __init__(self, editor, key, title, fields, intro):
        self.editor, self.key, self.fields = editor, key, fields
        self.selected, self.loading = -1, False
        page = self.page = ttk.Frame(editor.tabs, padding=8)
        editor.tabs.add(page, text=title)
        ttk.Label(page, text=intro, wraplength=900, justify='left', style='RemakeMuted.TLabel').pack(anchor='w', pady=(0, 6))
        bar = ttk.Frame(page); bar.pack(fill='x', pady=(0, 6))
        ttk.Button(bar, text='＋ 追加', command=self.add).pack(side='left')
        ttk.Button(bar, text='複製', command=self.duplicate).pack(side='left', padx=5)
        ttk.Button(bar, text='削除', command=self.remove).pack(side='left')
        ttk.Button(bar, text='コードを確認', command=editor.preview_plans).pack(side='right')
        split = ttk.PanedWindow(page, orient='horizontal'); split.pack(fill='both', expand=True)
        left = ttk.Frame(split); split.add(left, weight=1)
        self.listbox = tk.Listbox(left, exportselection=False, width=28); self.listbox.pack(fill='both', expand=True)
        self.listbox.bind('<<ListboxSelect>>', self.select)
        right = ttk.Frame(split); split.add(right, weight=4)
        canvas = tk.Canvas(right, highlightthickness=0); scroll = ttk.Scrollbar(right, command=canvas.yview); canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y'); canvas.pack(fill='both', expand=True)
        form = self.form = ttk.Frame(canvas, padding=10); window = canvas.create_window(0, 0, window=form, anchor='nw')
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(window, width=e.width))
        form.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        self.widgets = {}
        for name, label, kind, extra in fields:
            ttk.Label(form, text=label).pack(anchor='w', pady=(8, 2))
            if kind == 'text':
                widget = tk.Text(form, highlightthickness=1, height=extra or 4, width=40, wrap='none', font=('Consolas', 10), undo=True)
                widget.bind('<FocusOut>', lambda _: self.touch())
            elif kind == 'combo':
                widget = ttk.Combobox(form, values=extra or ())
                widget.bind('<<ComboboxSelected>>', lambda _: self.touch()); widget.bind('<FocusOut>', lambda _: self.touch())
            else:
                widget = ttk.Entry(form); widget.bind('<FocusOut>', lambda _: self.touch())
            widget.pack(fill='x'); self.widgets[name] = widget
        self.set_enabled(False)

    @property
    def rows(self):
        return self.editor.data.setdefault(self.key, [])

    def current(self):
        return self.rows[self.selected] if 0 <= self.selected < len(self.rows) else None

    def set_enabled(self, enabled):
        for widget in self.widgets.values():
            widget.configure(state='normal' if enabled else 'disabled')

    def label(self, row):
        return f'{row.get("id") or row.get("name") or "（名前なし）"}  [{row.get("tag", "")}]'

    def refresh(self):
        self.listbox.delete(0, 'end')
        for row in self.rows:
            self.listbox.insert('end', self.label(row))
        if self.current() is not None:
            self.listbox.selection_set(self.selected)

    def load(self):
        self.loading = True
        row = self.current()
        self.set_enabled(True)
        for name, widget in self.widgets.items():
            value = row.get(name, '') if row else ''
            if isinstance(widget, tk.Text):
                widget.delete('1.0', 'end'); widget.insert('1.0', value)
            else:
                widget.delete(0, 'end'); widget.insert(0, value)
        self.set_enabled(row is not None)
        self.loading = False

    def commit(self):
        row = self.current()
        if row is None or self.loading:
            return
        for name, widget in self.widgets.items():
            row[name] = widget.get('1.0', 'end-1c') if isinstance(widget, tk.Text) else widget.get().strip()
        if 'tag' in row:
            row['tag'] = row['tag'].upper()

    def touch(self):
        if self.current() is None or self.loading:
            return
        self.commit(); self.refresh()

    def select(self, _=None):
        chosen = self.listbox.curselection()
        if not chosen or chosen[0] == self.selected:
            return
        self.commit(); self.selected = chosen[0]; self.load()

    def new_row(self):
        tag = (self.editor.studio.ent_tag.get().strip().upper() if hasattr(self.editor.studio, 'ent_tag') else '') or 'MYC'
        row = dict(KINDS[self.key], tag=tag)
        key = 'id' if 'id' in row else 'name'
        used = {r.get(key) for r in self.rows}
        base = {'strategies': f'{tag}_ai_strategy', 'templates': f'{tag}_ai_infantry', 'designs': f'{tag}_ai_design'}[self.key]
        i = 1
        while f'{base}_{i}' in used:
            i += 1
        row[key] = f'{base}_{i}'
        return row

    def add(self, row=None):
        self.commit()
        self.rows.append(row or self.new_row())
        self.selected = len(self.rows) - 1; self.load(); self.refresh(); self.editor.tabs.select(self.page)

    def duplicate(self):
        self.commit(); row = self.current()
        if row is None:
            return
        copy_row = dict(row); key = 'id' if 'id' in row else 'name'
        copy_row[key] = (row[key] or 'row') + '_copy'
        self.add(copy_row)

    def remove(self):
        self.commit(); row = self.current()
        if row is None or not messagebox.askyesno('削除', f'「{row.get("id") or row.get("name")}」を削除しますか？', parent=self.page):
            return
        self.rows.pop(self.selected); self.selected = min(self.selected, len(self.rows) - 1); self.load(); self.refresh()

    def reset(self):
        self.selected = 0 if self.rows else -1; self.load(); self.refresh()


class MilitaryTabs:
    def __init__(self, editor):
        hint = '\n'.join(f'{key}：{text}（例 {example}）' for key, text, example in STRATEGY_HELP[:8])
        self.strategies = RowsTab(editor, 'strategies', 'AIの戦略（戦い方）', [
            ('id', '戦略ID（例 MYC_attack_poland）', 'entry', None), ('tag', '対象国タグ', 'entry', None),
            ('rows', '戦略（1行に1つ。「種類 ID 値」か「type = … value = …」）', 'text', 8),
            ('enable', '有効になる条件（空欄なら常に有効）', 'text', 3), ('abort', '中止する条件（空欄なら中止しない）', 'text', 3)],
            'AIの戦い方・師団の役割の割合・攻める国などを決めます（common/ai_strategy）。よく使う種類：\n' + hint)
        ttk.Label(self.strategies.form, text='ほかの種類：' + '、'.join(f'{k}（{t}）' for k, t, _ in STRATEGY_HELP[8:]), wraplength=760,
                  justify='left', style='RemakeMuted.TLabel').pack(anchor='w', pady=(8, 0))
        self.templates = RowsTab(editor, 'templates', 'AIの師団編成', [
            ('name', '編成の名前（例 MYC_inf_late）', 'entry', None), ('tag', '対象国タグ', 'entry', None),
            ('role', '役割（role。AIの戦略の role_ratio で割合を決めます）', 'combo', TEMPLATE_ROLES),
            ('regiments', '最終的に目指す戦闘大隊（1行に ID = 数）', 'text', 4), ('support', '支援中隊（1行に ID = 数）', 'text', 3),
            ('prio', '優先度（同じ役割に複数あるとき、大きいほうを先に目指す）', 'entry', None),
            ('reinforce_prio', '補充の優先度（0 低・1 普通・2 高）', 'combo', ('0', '1', '2')), ('enable', '使う条件（空欄なら常に）', 'text', 3)],
            'AIが経験値を使って師団編成を作り直すとき、最終的に目指す形を決めます（common/ai_templates）。'
            'ゲーム本体の汎用テンプレートも同じ役割を使うので、自分の国だけの役割名（例 MYC_infantry）にして、戦略の role_ratio で割合を指定すると確実です。')
        self.designs = RowsTab(editor, 'designs', 'AIの装備設計', [
            ('name', '設計の名前（例 MYC_medium_tank）', 'entry', None), ('tag', '対象国タグ', 'entry', None),
            ('category', '種類（land 陸・naval 海・air 空）', 'combo', DESIGN_CATEGORIES),
            ('roles', '役割（roles。空白区切り）', 'combo', sum(DESIGN_ROLES.values(), ())),
            ('type', '車体・船体・機体（type。例 medium_tank_chassis_1 / ship_hull_heavy_1 / small_plane_airframe_1）', 'entry', None),
            ('modules', 'モジュール（1行に「スロット = モジュール」。< > で以下・以上も指定可）', 'text', 8),
            ('allowed_modules', '空いたスロットに使ってよいモジュール（空白区切り）', 'entry', None),
            ('priority', '優先度（大きいほど先に設計）', 'entry', None), ('match_value', '一致したときの価値', 'entry', None),
            ('enable', '使う条件（空欄なら常に）', 'text', 3)],
            'AIが戦車・艦艇・航空機を設計するときの形を決めます（common/ai_equipment）。モジュールのスロット名と中身は、ゲームの設計画面やゲーム本体の common/ai_equipment を参考にしてください。')
        self.tabs = (self.strategies, self.templates, self.designs)

    def commit(self):
        for tab in self.tabs:
            tab.commit()

    def reset(self):
        for tab in self.tabs:
            tab.reset()
