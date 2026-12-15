"""Pro: starting production lines (add_equipment_production in the country's history/units file)."""
from __future__ import annotations
import copy
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk, messagebox

import hoi4modstudio as core

FIELDS = ('type', 'factories', 'progress', 'efficiency', 'creator', 'manufacturer')
COMMON_EQUIPMENT = (
    ('infantry_equipment_1', '歩兵装備 I'), ('support_equipment_1', '支援装備'), ('artillery_equipment_1', '野砲 I'),
    ('anti_tank_equipment_1', '対戦車砲 I'), ('anti_air_equipment_1', '対空砲 I'), ('motorized_equipment_1', '自動車'),
    ('train_equipment_1', '機関車 I'), ('convoy_1', '輸送船'), ('gw_tank_equipment', '第一次大戦型戦車'),
    ('light_tank_equipment_1', '軽戦車 I'), ('fighter_equipment_0', '戦間期戦闘機'), ('fighter_equipment_1', '戦闘機 I'),
    ('tac_bomber_equipment_1', '戦術爆撃機 I'), ('CAS_equipment_1', '近接航空支援機 I'), ('naval_bomber_equipment_1', '海軍爆撃機 I'),
)


def new_line():
    return dict(type='infantry_equipment_1', factories='5', progress='0', efficiency='50', creator='', manufacturer='')


def validate_lines(rows):
    if not isinstance(rows, list) or any(not isinstance(row, dict) or any(not isinstance(row.get(field), str) for field in FIELDS) for row in rows):
        raise ValueError('生産ラインのデータが不正です。')


def check_line(row, number=None):
    name = f'{number}行目の生産ライン: ' if number else ''
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', row['type'].strip()):
        raise ValueError(name + '装備IDは英数字と _ で入力してください（例 infantry_equipment_1）。')
    if not re.fullmatch(r'[0-9]+', row['factories'].strip()) or not 1 <= int(row['factories']) <= 500:
        raise ValueError(name + '工場数は1～500の整数で入力してください。')
    for field, label, top in (('progress', '生産進捗', 1), ('efficiency', '生産効率', 100)):
        try:
            value = Decimal(row[field].strip())
            if not value.is_finite() or not 0 <= value <= top:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            raise ValueError(f'{name}{label}は0～{top}の数値で入力してください。') from None
    if row['creator'].strip() and not re.fullmatch(r'[A-Z][A-Z0-9]{2}', row['creator'].strip()):
        raise ValueError(name + '製造国は大文字3文字のタグで入力してください（空欄なら自国）。')
    if row['manufacturer'].strip() and not re.fullmatch(r'(mio:)?[A-Za-z_][A-Za-z0-9_]*', row['manufacturer'].strip()):
        raise ValueError(name + '企業は mio:GER_mauser_organization のようなIDで入力してください。')


def build_production(tag, rows):
    """`instant_effect` block for history/units; None when there are no lines."""
    validate_lines(rows)
    if not rows:
        return None
    blocks = []
    for number, row in enumerate(rows, 1):
        check_line(row, number)
        lines = ['\tadd_equipment_production = {', '\t\tequipment = {', f'\t\t\ttype = {row["type"].strip()}',
                 f'\t\t\tcreator = "{row["creator"].strip() or tag}"', '\t\t}', f'\t\trequested_factories = {int(row["factories"])}',
                 f'\t\tprogress = {row["progress"].strip()}', f'\t\tefficiency = {row["efficiency"].strip()}']
        if row['manufacturer'].strip():
            manufacturer = row['manufacturer'].strip()
            lines.append(f'\t\tindustrial_manufacturer = {manufacturer if manufacturer.startswith("mio:") else "mio:" + manufacturer}')
        blocks.append('\n'.join(lines + ['\t}']))
    return 'instant_effect = {\n' + '\n\n'.join(blocks) + '\n}'


def game_equipment(game):
    """Equipment IDs from the game (archetypes are skipped: they cannot be produced)."""
    folder = Path(game) / 'common/units/equipment' if game else None
    found = []
    if not folder or not folder.is_dir():
        return found
    for path in sorted(folder.glob('*.txt')):
        try:
            nodes = core.parse_script(path.read_text(encoding='utf-8-sig'))
        except (OSError, UnicodeError, ValueError):
            continue
        for container in nodes:
            if container.key != 'equipments' or container.value is not None:
                continue
            for item in container.children:
                if item.key and item.value is None and core.scalar(item.children, 'is_archetype') != 'yes':
                    found.append(item.key)
    return sorted(set(found))


class ProductionTab:
    def __init__(self, builder, notebook):
        self.builder = builder
        self.selected = None
        page = ttk.Frame(notebook, padding=10)
        notebook.add(page, text='③ 生産ライン')
        ttk.Label(page, text='ゲーム開始時の生産ライン（工場の割り当て）です。初期師団と同じ history/units ファイルに出力します。', wraplength=820).pack(anchor='w')
        self.table = ttk.Treeview(page, columns=('type', 'factories', 'progress', 'efficiency', 'creator'), show='headings', height=7, selectmode='browse')
        for key, title, width in (('type', '装備', 260), ('factories', '工場数', 70), ('progress', '進捗', 70), ('efficiency', '効率', 70), ('creator', '製造国', 80)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=50)
        self.table.pack(fill='x', pady=(8, 8))
        self.table.bind('<<TreeviewSelect>>', self.on_select)
        form = ttk.Frame(page)
        form.pack(fill='x')
        labels = {code: f'{code}（{name}）' for code, name in COMMON_EQUIPMENT}
        self.labels = labels
        values = list(labels.values()) + [code for code in game_equipment(core.find_hoi4_install()) if code not in labels]
        self.fields = {}
        for row, (key, label, widget) in enumerate((('type', '装備ID（一覧から選択・直接入力も可）', ttk.Combobox(form, values=values)),
                                                    ('factories', '工場数（1～500）', ttk.Entry(form)), ('progress', '生産進捗（0～1）', ttk.Entry(form)),
                                                    ('efficiency', '生産効率（0～100）', ttk.Entry(form)), ('creator', '製造国タグ（空欄＝自国）', ttk.Entry(form)),
                                                    ('manufacturer', '企業（任意 例 mio:GER_mauser_organization）', ttk.Entry(form)))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky='w', padx=(0, 8), pady=3)
            widget.grid(row=row, column=1, sticky='ew', pady=3)
            self.fields[key] = widget
        form.columnconfigure(1, weight=1)
        self.status = tk.StringVar()
        ttk.Label(page, textvariable=self.status).pack(anchor='w', pady=(6, 0))
        controls = ttk.Frame(page)
        controls.pack(fill='x', pady=8)
        for text, command in (('一覧へ追加／更新', self.save), ('新規入力', self.new), ('選択を削除', self.remove), ('↑', lambda: self.move(-1)), ('↓', lambda: self.move(1))):
            ttk.Button(controls, text=text, command=command).pack(side='left', padx=(0, 6))
        self.new()
        self.refresh()

    @property
    def rows(self):
        return self.builder.state.setdefault('production', [])

    def _form(self):
        row = {key: widget.get().strip() for key, widget in self.fields.items()}
        row['type'] = row['type'].split('（', 1)[0].strip()
        return row

    def _load(self, row):
        for key, widget in self.fields.items():
            value = self.labels.get(row[key], row[key]) if key == 'type' else row[key]
            if isinstance(widget, ttk.Combobox):
                widget.set(value)
            else:
                widget.delete(0, 'end')
                widget.insert(0, value)

    def refresh(self):
        self.table.delete(*self.table.get_children())
        for index, row in enumerate(self.rows):
            self.table.insert('', 'end', iid=str(index), values=(self.labels.get(row['type'], row['type']), row['factories'], row['progress'], row['efficiency'], row['creator'] or '自国'))
        if self.selected is not None and self.table.exists(str(self.selected)):
            self.table.selection_set(str(self.selected))
        total = sum(int(row['factories']) for row in self.rows if row['factories'].isdigit())
        self.status.set(f'{len(self.rows)}ライン・軍需工場 合計{total}' if self.rows else '生産ラインはまだありません。装備と工場数を入力して「一覧へ追加」を押してください。')

    def on_select(self, _event=None):
        chosen = self.table.selection()
        if chosen:
            self.selected = int(chosen[0])
            self._load(self.rows[self.selected])

    def new(self):
        self.selected = None
        self.table.selection_remove(*self.table.selection())
        self._load(new_line())

    def save(self):
        row = self._form()
        try:
            check_line(row)
        except ValueError as exc:
            messagebox.showerror('生産ライン', str(exc), parent=self.table.winfo_toplevel())
            return False
        if self.selected is None:
            self.rows.append(row)
            self.selected = len(self.rows) - 1
        else:
            self.rows[self.selected] = row
        self.refresh()
        return True

    def remove(self):
        if self.selected is None:
            return
        del self.rows[self.selected]
        self.new()
        self.refresh()

    def move(self, step):
        if self.selected is None:
            return
        target = self.selected + step
        if 0 <= target < len(self.rows):
            self.rows[self.selected], self.rows[target] = self.rows[target], self.rows[self.selected]
            self.selected = target
            self.refresh()

    def snapshot(self):
        return copy.deepcopy(self.rows)
