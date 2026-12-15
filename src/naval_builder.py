"""Initial navy (Man the Guns style): ship designs (create_equipment_variant with modules) and the fleets
the country starts with (set_naval_oob). Stored in the initial-division data under 'ship_designs' and 'ships'."""
from __future__ import annotations
import re
import tkinter as tk
from tkinter import ttk, messagebox
import hoi4modstudio as core

ID_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
DESIGN_FIELDS = ('name', 'hull', 'modules')
SHIP_FIELDS = ('name', 'definition', 'design', 'count', 'fleet', 'task_force', 'base', 'experience')
DEFINITIONS = (('destroyer', '駆逐艦'), ('light_cruiser', '軽巡洋艦'), ('heavy_cruiser', '重巡洋艦'), ('battle_cruiser', '巡洋戦艦'),
               ('battleship', '戦艦'), ('carrier', '空母'), ('submarine', '潜水艦'))
# Which ship roles (definition) a hull family can fill.
HULL_FAMILIES = (('ship_hull_light', ('destroyer',)), ('ship_hull_cruiser_submarine', ('submarine',)), ('ship_hull_cruiser', ('light_cruiser', 'heavy_cruiser')),
                 ('ship_hull_super_heavy', ('battleship',)), ('ship_hull_heavy', ('battleship', 'battle_cruiser')), ('ship_hull_pre_dreadnought', ('battleship',)),
                 ('ship_hull_carrier', ('carrier',)), ('ship_hull_submarine', ('submarine',)))

HULL_PRESETS = {
    'ship_hull_light_1': 'fixed_ship_battery_slot = ship_light_battery_1\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = light_ship_engine_1\nfixed_ship_torpedo_slot = ship_torpedo_1\nmid_1_custom_slot = empty\nrear_1_custom_slot = empty',
    'ship_hull_light_2': 'fixed_ship_battery_slot = ship_light_battery_1\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = light_ship_engine_2\nfixed_ship_torpedo_slot = ship_torpedo_1\nmid_1_custom_slot = empty\nrear_1_custom_slot = ship_depth_charge_1',
    'ship_hull_light_3': 'fixed_ship_battery_slot = dp_light_battery_2\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = ship_sonar_2\nfixed_ship_engine_slot = light_ship_engine_2\nfixed_ship_torpedo_slot = ship_torpedo_1\nfront_1_custom_slot = empty\nmid_1_custom_slot = ship_torpedo_2\nrear_1_custom_slot = ship_depth_charge_2',
    'ship_hull_cruiser_1': 'fixed_ship_battery_slot = ship_medium_battery_1\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = cruiser_ship_engine_2\nfixed_ship_armor_slot = ship_armor_cruiser_1\nfixed_ship_secondaries_slot = empty\nmid_1_custom_slot = ship_medium_battery_1\nmid_2_custom_slot = ship_airplane_launcher_1\nrear_1_custom_slot = ship_anti_air_1',
    'ship_hull_cruiser_2': 'fixed_ship_battery_slot = ship_medium_battery_1\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = cruiser_ship_engine_2\nfixed_ship_armor_slot = ship_armor_cruiser_1\nfixed_ship_secondaries_slot = empty\nmid_1_custom_slot = ship_medium_battery_1\nmid_2_custom_slot = ship_airplane_launcher_1\nrear_1_custom_slot = ship_anti_air_1',
    'ship_hull_cruiser_3': 'fixed_ship_battery_slot = ship_light_medium_battery_2\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_1\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = cruiser_ship_engine_2\nfixed_ship_armor_slot = ship_armor_cruiser_2\nfront_1_custom_slot = ship_anti_air_1\nmid_1_custom_slot = ship_torpedo_1\nmid_2_custom_slot = dp_ship_secondaries_2\nrear_1_custom_slot = ship_light_medium_battery_2\nrear_2_custom_slot = ship_anti_air_1',
    'ship_hull_heavy_1': 'fixed_ship_battery_slot = ship_heavy_battery_1\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = heavy_ship_engine_1\nfixed_ship_secondaries_slot = ship_secondaries_1\nfixed_ship_armor_slot = ship_armor_bb_1\nfront_1_custom_slot = ship_anti_air_1\nmid_1_custom_slot = ship_secondaries_1\nmid_2_custom_slot = empty\nrear_1_custom_slot = ship_heavy_battery_1',
    'ship_hull_heavy_2': 'fixed_ship_battery_slot = ship_heavy_battery_2\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = heavy_ship_engine_3\nfixed_ship_secondaries_slot = ship_secondaries_2\nfixed_ship_armor_slot = ship_armor_bb_2\nfront_1_custom_slot = ship_anti_air_1\nmid_1_custom_slot = ship_secondaries_2\nmid_2_custom_slot = ship_airplane_launcher_2\nrear_1_custom_slot = ship_heavy_battery_2',
    'ship_hull_heavy_3': 'fixed_ship_battery_slot = ship_heavy_battery_3\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_fire_control_system_slot = ship_fire_control_system_0\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = heavy_ship_engine_2\nfixed_ship_secondaries_slot = dp_ship_secondaries_2\nfixed_ship_armor_slot = ship_armor_bb_2\nfront_1_custom_slot = ship_heavy_battery_3\nmid_1_custom_slot = empty\nmid_2_custom_slot = dp_ship_secondaries_2\nmid_3_custom_slot = empty\nrear_1_custom_slot = ship_airplane_launcher_1',
    'ship_hull_super_heavy_1': 'fixed_ship_battery_slot = ship_super_heavy_battery_1\nfixed_ship_anti_air_slot = ship_anti_air_2\nfixed_ship_fire_control_system_slot = ship_fire_control_system_1\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = heavy_ship_engine_2\nfixed_ship_secondaries_slot = ship_secondaries_2\nfixed_ship_armor_slot = ship_armor_shbb\nfront_1_custom_slot = ship_anti_air_1\nfront_2_custom_slot = empty\nmid_1_custom_slot = empty\nmid_2_custom_slot = ship_secondaries_2\nmid_3_custom_slot = dp_ship_secondaries_2\nrear_1_custom_slot = ship_super_heavy_battery_1\nrear_2_custom_slot = ship_airplane_launcher_1',
    'ship_hull_carrier_1': 'fixed_ship_deck_slot_1 = ship_deck_space\nfixed_ship_deck_slot_2 = ship_deck_space\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = carrier_ship_engine_2\nfixed_ship_secondaries_slot = dp_ship_secondaries_2\nfront_1_custom_slot = ship_deck_space',
    'ship_hull_carrier_2': 'fixed_ship_deck_slot_1 = ship_deck_space\nfixed_ship_deck_slot_2 = ship_deck_space\nfixed_ship_anti_air_slot = ship_anti_air_1\nfixed_ship_radar_slot = empty\nfixed_ship_engine_slot = carrier_ship_engine_2\nfixed_ship_secondaries_slot = dp_ship_secondaries_2\nfront_1_custom_slot = ship_deck_space\nmid_1_custom_slot = ship_armor_carrier_deck',
    'ship_hull_submarine_1': 'fixed_ship_torpedo_slot = ship_torpedo_sub_1\nfixed_ship_engine_slot = sub_ship_engine_1\nrear_1_custom_slot = empty',
    'ship_hull_submarine_2': 'fixed_ship_torpedo_slot = ship_torpedo_sub_1\nfixed_ship_engine_slot = sub_ship_engine_1\nrear_1_custom_slot = ship_torpedo_sub_1',
    'ship_hull_submarine_3': 'fixed_ship_torpedo_slot = ship_torpedo_sub_2\nfixed_ship_engine_slot = sub_ship_engine_3\nfront_1_custom_slot = ship_mine_layer_sub\nrear_1_custom_slot = ship_torpedo_sub_2',
}


def allowed_definitions(hull):
    for prefix, kinds in HULL_FAMILIES:
        if hull.startswith(prefix):
            return kinds
    return tuple(code for code, _ in DEFINITIONS)


def validate_navy(data):
    for key, fields in (('ship_designs', DESIGN_FIELDS), ('ships', SHIP_FIELDS)):
        rows = data.get(key, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) or any(not isinstance(row.get(f, ''), str) for f in fields) for row in rows):
            raise ValueError('初期海軍のデータが不正です。')


def _quote(value, label):
    value = value.strip()
    if not value or any(ch in value for ch in '"\\\r\n'):
        raise ValueError(f'{label}には空欄・引用符・改行・バックスラッシュを使えません。')
    return value


def parse_modules(text):
    rows = []
    for line in text.splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([A-Za-z_][A-Za-z0-9_]*)', line)
        if not match:
            raise ValueError(f'モジュールは「スロット = モジュール」を1行ずつ入力してください（{line}）。')
        rows.append((match[1], match[2]))
    return rows


def build_navy(tag, data):
    """(variants code for the country history, oob path, oob source, oob id) or None when there is no navy."""
    validate_navy(data)
    designs, ships = data.get('ship_designs', []), data.get('ships', [])
    if not designs and not ships:
        return None
    by_name, variants = {}, []
    for number, row in enumerate(designs, 1):
        label = f'艦艇の設計{number}行目'
        name = _quote(row['name'], f'{label}の設計名')
        if name in by_name:
            raise ValueError(f'艦艇の設計名「{name}」が重複しています。')
        hull = row['hull'].strip()
        if not ID_RE.fullmatch(hull) or not hull.startswith('ship_hull'):
            raise ValueError(f'{label}：船体は ship_hull_… の形で選んでください（例 ship_hull_light_1）。')
        modules = parse_modules(row['modules'])
        if not modules:
            raise ValueError(f'{label}（{name}）：モジュールを入力してください。「例を入れる」で船体に合う例を入れられます。')
        by_name[name] = hull
        variants.append('\n'.join(['\tcreate_equipment_variant = {', f'\t\tname = "{name}"', f'\t\ttype = {hull}', '\t\tparent_version = 0',
                                   '\t\tmodules = {', *[f'\t\t\t{slot} = {module}' for slot, module in modules], '\t\t}', '\t}']))
    fleets, used_names = {}, set()
    for number, row in enumerate(ships, 1):
        label = f'艦艇{number}行目'
        name = _quote(row['name'], f'{label}の艦名')
        design = row['design'].strip()
        if design not in by_name:
            raise ValueError(f'{label}（{name}）：設計を「艦艇の設計」の一覧から選んでください。')
        definition = row['definition'].strip()
        if definition not in allowed_definitions(by_name[design]):
            choices = '・'.join(dict(DEFINITIONS)[k] for k in allowed_definitions(by_name[design]))
            raise ValueError(f'{label}（{name}）：船体 {by_name[design]} の艦種は {choices} から選んでください。')
        if not re.fullmatch(r'\d+', row['count'].strip() or '1') or not 1 <= int(row['count'].strip() or '1') <= 200:
            raise ValueError(f'{label}（{name}）：隻数は1～200にしてください。')
        base = row['base'].strip()
        if not re.fullmatch(r'\d+', base) or int(base) < 1:
            raise ValueError(f'{label}（{name}）：母港は港のあるプロビンスIDで指定してください。')
        try:
            experience = float(row['experience'].strip() or '0')
            if not 0 <= experience <= 1:
                raise ValueError
        except ValueError:
            raise ValueError(f'{label}（{name}）：経験度は0～1にしてください。') from None
        fleet = _quote(row['fleet'] or '本国艦隊', f'{label}の艦隊名')
        task_force = _quote(row['task_force'] or fleet, f'{label}の任務部隊名')
        count = int(row['count'].strip() or '1')
        for i in range(count):
            ship_name = name if count == 1 else f'{name} {i + 1}'
            if ship_name in used_names:
                raise ValueError(f'艦名「{ship_name}」が重複しています。')
            used_names.add(ship_name)
            line = (f'\t\t\tship = {{ name = "{ship_name}" definition = {definition} start_experience_factor = {experience:g} '
                    f'equipment = {{ {by_name[design]} = {{ amount = 1 owner = {tag} version_name = "{design}" }} }} }}')
            fleets.setdefault((fleet, base), {}).setdefault(task_force, []).append(line)
    variants_code = ''
    if variants:
        variants_code = '\n'.join(['# 初期海軍の艦艇の設計（Man the Guns）', 'if = {', '\tlimit = { has_dlc = "Man the Guns" }', *variants, '}'])
    if not fleets:
        return variants_code, None, None, None
    blocks = []
    for (fleet, base), forces in fleets.items():
        lines = ['\tfleet = {', f'\t\tname = "{fleet}"', f'\t\tnaval_base = {base}']
        for force, ship_lines in forces.items():
            lines += ['\t\ttask_force = {', f'\t\t\tname = "{force}"', f'\t\t\tlocation = {base}', *ship_lines, '\t\t}']
        blocks.append('\n'.join(lines + ['\t}']))
    source = 'units = {\n' + '\n\n'.join(blocks) + '\n}\n'
    core.parse_script(source)
    oob_id = f'{tag}_studio_naval'
    return variants_code, f'history/units/{oob_id}.txt', source, oob_id


def game_hull_examples(root):
    """{hull: modules text} from the game's own designs (history/countries), added to the built-in examples."""
    found = {}
    if not root:
        return found
    from pathlib import Path
    folder = Path(root) / 'history' / 'countries'

    def walk(nodes):
        for node in nodes:
            if node.key == 'create_equipment_variant' and node.value is None:
                fields = {child.key: child for child in node.children if child.key}
                hull = core.node_value(fields['type']) if 'type' in fields else ''
                if hull.startswith('ship_hull') and 'modules' in fields and hull not in found:
                    found[hull] = '\n'.join(f'{m.key} = {core.node_value(m)}' for m in fields['modules'].children if m.key)
            elif node.value is None and node.children:
                walk(node.children)
    try:
        for path in sorted(folder.glob('*.txt')):
            try:
                walk(core.parse_script(path.read_text(encoding='utf-8-sig')))
            except (OSError, UnicodeError, ValueError, RecursionError):
                continue
    except OSError:
        pass
    return found


class NavalTab:
    """④ 初期海軍: ① the ship designer (the game's look: hull picture, slots, stats) ② ships, fleets and task forces."""

    def __init__(self, builder, notebook):
        from ship_designer import ShipDesigner
        self.builder = builder
        self.examples = dict(HULL_PRESETS)
        self._game_loaded = False
        page = self.page = ttk.Frame(notebook, padding=8)
        notebook.add(page, text='④ 初期海軍')
        ttk.Label(page, wraplength=1100, justify='left', text='開始時の艦艇の設計と艦隊です（Man the Guns の方式）。①で艦の設計を作って「一覧へ追加／更新」→ ②で艦艇を艦隊に入れます。'
                  '設計に使う船体・モジュールの技術は、国家の初期技術で持たせてください。').pack(anchor='w')
        self.inner = ttk.Notebook(page); self.inner.pack(fill='both', expand=True, pady=(6, 0))
        design_page = ttk.Frame(self.inner, padding=8); self.inner.add(design_page, text='① 艦艇の設計')
        ship_page = ttk.Frame(self.inner, padding=8); self.inner.add(ship_page, text='② 艦艇と艦隊')

        # ① designs: list and form on the left, the designer on the right
        left = ttk.Frame(design_page, width=330); left.pack(side='left', fill='y'); left.pack_propagate(False)
        self.design_table = ttk.Treeview(left, columns=('name', 'hull'), show='headings', height=5, selectmode='browse')
        for key, title, width in (('name', '設計名', 140), ('hull', '船体', 170)):
            self.design_table.heading(key, text=title); self.design_table.column(key, width=width)
        self.design_table.pack(fill='x'); self.design_table.bind('<<TreeviewSelect>>', lambda _: self.load_design())
        buttons = ttk.Frame(left); buttons.pack(fill='x', pady=(6, 0))
        for text, command in (('一覧へ追加／更新', self.save_design), ('新規入力', self.new_design), ('選択を削除', self.remove_design)):
            ttk.Button(buttons, text=text, command=command).pack(side='left', padx=(0, 4))
        self.design_name = ttk.Entry(left)
        self.hull = ttk.Combobox(left, values=sorted(self.examples), postcommand=self._load_game_examples)
        for label, widget in (('設計名（艦級の名前。例 吹雪型）', self.design_name), ('船体（type）', self.hull)):
            ttk.Label(left, text=label).pack(anchor='w', pady=(6, 2)); widget.pack(fill='x')
        self.hull.bind('<<ComboboxSelected>>', lambda _e: self.change_hull())
        self.hull.bind('<FocusOut>', lambda _e: self.change_hull())
        row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='モジュール（テキスト）').pack(side='left')
        ttk.Button(row, text='例を入れる', command=self.fill_example).pack(side='right')
        self.modules = tk.Text(left, highlightthickness=1, height=8, width=40, wrap='none', font=('Consolas', 9)); self.modules.pack(fill='both', expand=True)
        self.modules.bind('<KeyRelease>', lambda _e: self._text_changed())
        ttk.Label(left, text='右の絵のスロットをクリックしても選べます。テキストを直すと絵にも反映されます。', wraplength=320, justify='left').pack(anchor='w', pady=(4, 0))
        self.designer = ShipDesigner(design_page, on_change=self._designer_changed)
        self.designer.pack(side='left', fill='both', expand=True, padx=(10, 0))

        # ② ships
        self.ship_table = ttk.Treeview(ship_page, columns=('name', 'definition', 'design', 'count', 'fleet', 'task_force', 'base'), show='headings', height=6, selectmode='browse')
        for key, title, width in (('name', '艦名', 120), ('definition', '艦種', 80), ('design', '設計', 110), ('count', '隻数', 45),
                                  ('fleet', '艦隊', 100), ('task_force', '任務部隊', 100), ('base', '母港', 60)):
            self.ship_table.heading(key, text=title); self.ship_table.column(key, width=width, minwidth=40)
        self.ship_table.pack(fill='x'); self.ship_table.bind('<<TreeviewSelect>>', lambda _: self.load_ship())
        buttons = ttk.Frame(ship_page); buttons.pack(fill='x', pady=6)
        for text, command in (('一覧へ追加／更新', self.save_ship), ('新規入力', self.new_ship), ('選択を削除', self.remove_ship)):
            ttk.Button(buttons, text=text, command=command).pack(side='left', padx=(0, 6))
        self.design_hint = tk.StringVar()
        hint = ttk.Frame(ship_page); hint.pack(fill='x', pady=(0, 4))
        ttk.Label(hint, textvariable=self.design_hint).pack(side='left')
        self.design_hint_button = ttk.Button(hint, text='① 艦艇の設計を開く', command=lambda: self.inner.select(0))
        form = ttk.Frame(ship_page); form.pack(fill='x', pady=(2, 0))
        self.ship_fields = {}
        labels = dict(DEFINITIONS)
        for index, (key, label) in enumerate((('name', '艦名（2隻以上なら番号を付けます）'), ('design', '設計'), ('definition', '艦種'),
                                              ('count', '隻数（1～200）'), ('fleet', '艦隊名'), ('task_force', '任務部隊名（空欄＝艦隊名）'),
                                              ('base', '母港のプロビンスID（港のある沿岸）'), ('experience', '経験度（0～1）'))):
            if key == 'definition':
                widget = ttk.Combobox(form, state='readonly', values=[f'{code}（{name}）' for code, name in DEFINITIONS])
            elif key == 'design':
                widget = ttk.Combobox(form, state='readonly', postcommand=self._design_choices)
                widget.bind('<<ComboboxSelected>>', lambda _e: self._design_chosen())
            else:
                widget = ttk.Entry(form)
            ttk.Label(form, text=label).grid(row=index, column=0, sticky='w', padx=(0, 8), pady=2)
            widget.grid(row=index, column=1, sticky='ew', pady=2); self.ship_fields[key] = widget
        form.columnconfigure(1, weight=1)
        self.labels = labels
        self.status = tk.StringVar(); ttk.Label(page, textvariable=self.status).pack(anchor='w', pady=(4, 0))
        self.new_design(); self.new_ship(); self.refresh()

    # data
    @property
    def designs(self):
        return self.builder.state.setdefault('ship_designs', [])

    @property
    def ships(self):
        return self.builder.state.setdefault('ships', [])

    def _load_game_examples(self):
        if self._game_loaded:
            return
        self._game_loaded = True
        for hull, text in game_hull_examples(core.find_hoi4_install()).items():
            self.examples.setdefault(hull, text)
        catalog = self.designer.ensure_catalog()
        if catalog.ready:
            from ship_designer import _natural
            hulls = sorted(catalog.hulls, key=lambda h: (catalog.hulls[h]['archetype'], _natural(h)))
            self.hull.configure(values=[catalog.hull_label(h) for h in hulls] + sorted(h for h in self.examples if h not in catalog.hulls))
        else:
            self.hull.configure(values=sorted(self.examples))

    def hull_id(self):
        return self.hull.get().split('（', 1)[0].strip()

    def _show_hull(self, hull):
        catalog = self.designer.catalog
        self.hull.set(catalog.hull_label(hull) if catalog is not None and hull in catalog.hulls else hull)

    def _example(self, hull):
        """The example modules for a hull, without slots the hull does not have."""
        text = self.examples.get(hull, '')
        catalog = self.designer.ensure_catalog()
        if text and catalog.ready and hull in catalog.hulls:
            slots = catalog.hulls[hull]['slots']
            text = '\n'.join(f'{slot} = {module}' for slot, module in parse_modules(text) if slot in slots)
        return text

    def _chosen_from_text(self):
        try:
            return dict(parse_modules(self.modules.get('1.0', 'end-1c')))
        except ValueError:
            return None

    def _set_text(self, text):
        self.modules.delete('1.0', 'end'); self.modules.insert('1.0', text)

    def _text_changed(self):
        chosen = self._chosen_from_text()
        if chosen is not None:
            self.designer.set_design(self.hull_id(), chosen)

    def _designer_changed(self):
        self._set_text(self.designer.modules_text())

    def change_hull(self):
        """Another hull: the hull's example, with the modules that still fit (same slot, allowed category) kept."""
        hull = self.hull_id()
        if hull == self.designer.hull:
            return
        catalog = self.designer.ensure_catalog()
        chosen = self._chosen_from_text() or {}
        if catalog.ready and hull in catalog.hulls:
            slots = catalog.hulls[hull]['slots']
            kept = {slot: module for slot, module in chosen.items() if slot in slots and
                    (module == 'empty' or catalog.modules.get(module, {}).get('category') in slots[slot]['categories'])}
            chosen = dict(parse_modules(self._example(hull))) if self._example(hull) else {}
            chosen.update({slot: module for slot, module in kept.items() if module != 'empty' or slot not in chosen})
            self._set_text('\n'.join(f'{slot} = {module}' for slot, module in chosen.items()))
            self._show_hull(hull)
        self.designer.set_design(hull, chosen)

    def _design_choices(self):
        self.ship_fields['design'].configure(values=[row['name'] for row in self.designs])

    def _design_chosen(self):
        """Choosing a design also picks a ship role that fits its hull."""
        design = next((row for row in self.designs if row['name'] == self.ship_fields['design'].get()), None)
        if design is None:
            return
        kinds = allowed_definitions(design['hull'])
        if self.ship_form()['definition'] not in kinds:
            self.ship_fields['definition'].set(f'{kinds[0]}（{self.labels.get(kinds[0], kinds[0])}）')

    def refresh(self):
        self.design_table.delete(*self.design_table.get_children())
        for i, row in enumerate(self.designs):
            self.design_table.insert('', 'end', iid=str(i), values=(row['name'], row['hull']))
        self.ship_table.delete(*self.ship_table.get_children())
        for i, row in enumerate(self.ships):
            self.ship_table.insert('', 'end', iid=str(i), values=(row['name'], self.labels.get(row['definition'], row['definition']), row['design'],
                                                                   row['count'], row['fleet'], row['task_force'] or row['fleet'], row['base']))
        self._design_choices()
        if self.designs:
            self.design_hint.set(''); self.design_hint_button.pack_forget()
        else:
            self.design_hint.set('設計がまだありません。先に「① 艦艇の設計」で設計を作り、「一覧へ追加／更新」を押してください。')
            self.design_hint_button.pack(side='left', padx=8)

    def _selected(self, table):
        chosen = table.selection()
        return int(chosen[0]) if chosen else None

    # designs
    def fill_example(self):
        self._load_game_examples()
        hull = self.hull_id()
        if hull not in self.examples:
            messagebox.showinfo('艦艇の設計', 'この船体には例がありません。右の絵のスロットをクリックして選んでください。', parent=self.page); return False
        if self.modules.get('1.0', 'end-1c').strip() and not messagebox.askyesno('艦艇の設計', 'いまのモジュールを例で置き換えますか？', parent=self.page):
            return False
        self._set_text(self._example(hull)); self._text_changed(); return True

    def design_form(self):
        return dict(name=self.design_name.get().strip(), hull=self.hull_id(), modules=self.modules.get('1.0', 'end-1c').strip())

    def new_design(self):
        self.design_table.selection_remove(*self.design_table.selection())
        self.design_name.delete(0, 'end'); self._show_hull('ship_hull_light_1')
        self._set_text(self._example('ship_hull_light_1') if self.designer.catalog is not None else self.examples['ship_hull_light_1'])
        self._text_changed()

    def load_design(self):
        index = self._selected(self.design_table)
        if index is None or index >= len(self.designs):
            return
        row = self.designs[index]
        self.design_name.delete(0, 'end'); self.design_name.insert(0, row['name']); self._show_hull(row['hull'])
        self._set_text(row['modules']); self._text_changed()

    def save_design(self):
        row = self.design_form()
        try:
            _quote(row['name'], '設計名')
            if not row['hull'].startswith('ship_hull') or not ID_RE.fullmatch(row['hull']):
                raise ValueError('船体は ship_hull_… を選んでください。')
            if not parse_modules(row['modules']):
                raise ValueError('モジュールを入力してください（右の絵のスロットをクリックするか、「例を入れる」を使います）。')
            catalog = self.designer.catalog
            if catalog is not None and catalog.ready and row['hull'] in catalog.hulls:
                problems = catalog.problems(row['hull'], dict(parse_modules(row['modules'])))
                if problems and not messagebox.askyesno('艦艇の設計', 'ゲームの船体と合わないところがあります。\n\n' + '\n'.join(problems[:8]) + '\n\nこのまま登録しますか？', parent=self.page):
                    return False
        except ValueError as exc:
            messagebox.showerror('艦艇の設計', str(exc), parent=self.page); return False
        index = self._selected(self.design_table)
        same = next((i for i, r in enumerate(self.designs) if r['name'] == row['name']), None)
        if index is None:
            index = same
        elif same is not None and same != index:
            messagebox.showerror('艦艇の設計', '同じ設計名がすでにあります。', parent=self.page); return False
        if index is None:
            self.designs.append(row); index = len(self.designs) - 1
        else:
            old = self.designs[index]['name']
            self.designs[index] = row
            for ship in self.ships:
                if ship['design'] == old:
                    ship['design'] = row['name']
        self.refresh(); self.design_table.selection_set(str(index)); self.status.set(f'設計「{row["name"]}」を登録しました。')
        self.builder.studio.schedule_country_preview() if hasattr(self.builder.studio, 'schedule_country_preview') else None
        return True

    def remove_design(self):
        index = self._selected(self.design_table)
        if index is None:
            return False
        name = self.designs[index]['name']
        if any(ship['design'] == name for ship in self.ships):
            messagebox.showerror('艦艇の設計', 'この設計を使っている艦艇があります。先に艦艇を削除してください。', parent=self.page); return False
        self.designs.pop(index); self.refresh(); self.new_design(); return True

    # ships
    def ship_form(self):
        row = {key: widget.get().strip() for key, widget in self.ship_fields.items()}
        row['definition'] = row['definition'].split('（', 1)[0]
        return row

    def new_ship(self):
        self.ship_table.selection_remove(*self.ship_table.selection())
        defaults = dict(name='', definition='destroyer（駆逐艦）', design='', count='1', fleet='本国艦隊', task_force='', base='', experience='0.25')
        for key, widget in self.ship_fields.items():
            if isinstance(widget, ttk.Combobox):
                widget.set(defaults[key])
            else:
                widget.delete(0, 'end'); widget.insert(0, defaults[key])

    def load_ship(self):
        index = self._selected(self.ship_table)
        if index is None or index >= len(self.ships):
            return
        row = self.ships[index]
        for key, widget in self.ship_fields.items():
            value = row.get(key, '')
            if key == 'definition':
                value = f'{value}（{self.labels.get(value, value)}）'
            if isinstance(widget, ttk.Combobox):
                widget.set(value)
            else:
                widget.delete(0, 'end'); widget.insert(0, value)

    def save_ship(self):
        row = self.ship_form()
        trial = dict(self.builder.state, ships=[row], ship_designs=self.designs)
        try:
            build_navy('TAG', trial)
        except ValueError as exc:
            messagebox.showerror('艦艇', str(exc).replace('艦艇1行目', '入力中の艦艇'), parent=self.page); return False
        index = self._selected(self.ship_table)
        if index is None:
            self.ships.append(row); index = len(self.ships) - 1
        else:
            self.ships[index] = row
        self.refresh(); self.ship_table.selection_set(str(index)); self.status.set(f'艦艇「{row["name"]}」を登録しました。')
        return True

    def remove_ship(self):
        index = self._selected(self.ship_table)
        if index is None:
            return False
        self.ships.pop(index); self.refresh(); self.new_ship(); return True
