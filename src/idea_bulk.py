"""Make many national spirits at once from a table (one line per spirit, pasted from Excel or typed).

Columns, separated by tabs (Excel) or by ' | ':
    ID | 名前 | 説明 | 補正（political_power_factor=0.1 stability_factor=0.05 …） | アイコン（任意）
"""
from __future__ import annotations
import re
import tkinter as tk
from tkinter import ttk, messagebox

ID_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
PAIR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(-?\d+(?:\.\d+)?)')
EXAMPLE = ('MYC_industrial_push\t工業化の推進\t工場の建設を急ぐ。\tproduction_speed_buildings_factor=0.1 consumer_goods_factor=0.05\n'
           'MYC_national_unity\t国民の団結\t国がひとつにまとまる。\tstability_factor=0.1 war_support_factor=0.05\tGFX_idea_generic\n')
MAX_SLOTS = 100


def split_line(line):
    parts = line.split('\t') if '\t' in line else line.split(' | ') if ' | ' in line else line.split('|')
    return [part.strip() for part in parts]


def parse_table(text, known_modifiers=None):
    """([row dicts], [(line number, message)]). Each row: id, name, desc, picture, modifiers {name: value}."""
    rows, problems, seen = [], [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        parts = split_line(line) + [''] * 5
        ident, name, desc, mods, picture = parts[:5]
        if ident in ('ID', 'id'):
            continue  # a header row copied from Excel
        if not ID_RE.fullmatch(ident):
            problems.append((number, f'IDが不正です（{ident or "空欄"}）。英字または_で始め、英字・数字・_で書いてください。')); continue
        if ident in seen:
            problems.append((number, f'ID {ident} が表の中で重複しています。')); continue
        if any(ch in name + desc for ch in '"\\'):
            problems.append((number, '名前・説明に " や \\ は使えません。')); continue
        rest = PAIR_RE.sub('', mods).replace(',', ' ').replace(';', ' ').replace('、', ' ').strip()
        if rest:
            problems.append((number, f'補正は「ID=数値」を空白区切りで書いてください（読めなかった部分: {rest[:30]}）。')); continue
        modifiers = {key: value for key, value in PAIR_RE.findall(mods)}
        if known_modifiers:
            unknown = [key for key in modifiers if key not in known_modifiers]
            if unknown:
                problems.append((number, f'注意：ゲームの補正一覧にない名前があります（{", ".join(unknown[:4])}）。Modで追加した補正でなければ確認してください。'))
        if picture and not ID_RE.fullmatch(picture):
            problems.append((number, f'アイコンは GFX_… の形で書いてください（{picture}）。')); continue
        seen.add(ident)
        rows.append(dict(id=ident, name=name or ident, desc=desc, picture=picture, modifiers=modifiers))
    return rows, problems


def apply_rows(app, rows):
    """Put the rows into the national spirit slots: same ID → updated, otherwise the first empty slot or a new one.
    Returns (created, updated). Raises ValueError when more than 100 slots would be needed."""
    app.save_current_idea_slot()
    slots = app.idea_slots_data
    by_id = {slot.get('id', '').strip(): index for index, slot in enumerate(slots) if slot.get('id', '').strip()}
    empty = [index for index, slot in enumerate(slots) if not app._idea_slot_has_content(slot)]
    needed = sum(1 for row in rows if row['id'] not in by_id)
    if len(slots) + max(0, needed - len(empty)) > MAX_SLOTS:
        raise ValueError(f'国民精神は最大{MAX_SLOTS}件です。空きが足りません（新しく {needed}件、空き {len(empty)}件）。')
    created = updated = 0
    for row in rows:
        if row['id'] in by_id:
            slot = slots[by_id[row['id']]]; updated += 1
        else:
            if empty:
                index = empty.pop(0)
            else:
                slots.append(app._empty_idea_slot()); index = len(slots) - 1
            slot = slots[index] = app._empty_idea_slot(); slot['id'] = row['id']; by_id[row['id']] = index; created += 1
        slot['name'] = row['name']; slot['desc'] = row['desc']
        if row['picture']:
            slot['picture'] = row['picture']
        modifiers = slot.setdefault('modifiers', {}); extra = slot.setdefault('import_modifier_extra', {})
        for key, value in row['modifiers'].items():
            if key in app.idea_mods:
                modifiers[key] = value
            else:
                extra[key] = value
    if hasattr(app, '_refresh_idea_slot_controls'):
        app._refresh_idea_slot_controls()
    app.load_idea_slot(app.current_idea_slot)
    if hasattr(app, 'idea_list'):
        app.idea_list.refresh()
    app.generate_idea_code()
    return created, updated


class IdeaBulkDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title('国民精神を表からまとめて作成'); self.geometry('900x620'); self.transient(app.winfo_toplevel())
        body = ttk.Frame(self, padding=12); body.pack(fill='both', expand=True)
        ttk.Label(body, wraplength=860, justify='left', text='1行に1つの国民精神です。Excel から貼り付けるとタブ区切りになります（手で書くときは「 | 」で区切れます）。\n'
                  '列：ID ｜ 名前 ｜ 説明 ｜ 補正（例 political_power_factor=0.1 stability_factor=0.05）｜ アイコン（任意）\n'
                  '同じIDの国民精神があれば上書きし、なければ空いているスロットに追加します。補正名は「補正を検索…」で調べて入れられます。').pack(anchor='w')
        bar = ttk.Frame(body); bar.pack(fill='x', pady=6)
        ttk.Button(bar, text='例を入れる', command=self.fill_example).pack(side='left')
        ttk.Button(bar, text='補正を検索して入れる…', command=self.insert_modifier).pack(side='left', padx=6)
        ttk.Button(bar, text='確認', command=self.check).pack(side='left')
        self.text = tk.Text(body, highlightthickness=1, height=14, wrap='none', font=('Consolas', 10), undo=True); self.text.pack(fill='both', expand=True)
        ttk.Label(body, text='確認の結果').pack(anchor='w', pady=(8, 2))
        self.result = tk.Text(body, highlightthickness=1, height=7, wrap='word', font=('Yu Gothic UI', 9), state='disabled'); self.result.pack(fill='x')
        bottom = ttk.Frame(body); bottom.pack(fill='x', pady=(8, 0))
        ttk.Button(bottom, text='作成する', command=self.create, style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bottom, text='閉じる', command=self.destroy).pack(side='right', padx=6)
        if hasattr(app, '_style_plain_widgets'):
            try:
                app._style_plain_widgets(self)
            except Exception:
                pass

    def known_modifiers(self):
        try:
            from game_catalog import load_catalog
            return {row['name'] for row in load_catalog()['modifiers']}
        except Exception:
            return set()

    def fill_example(self):
        if self.text.get('1.0', 'end-1c').strip() and not messagebox.askyesno('例を入れる', 'いまの内容を例で置き換えますか？', parent=self):
            return
        self.text.delete('1.0', 'end'); self.text.insert('1.0', EXAMPLE)

    def insert_modifier(self):
        from game_catalog import CatalogPicker
        return CatalogPicker(self, 'modifiers', lambda name, value: self.text.insert('insert', f' {name}={value}'), title='補正を検索して表に入れる')

    def show(self, lines):
        self.result.configure(state='normal'); self.result.delete('1.0', 'end'); self.result.insert('1.0', '\n'.join(lines)); self.result.configure(state='disabled')

    def check(self):
        rows, problems = parse_table(self.text.get('1.0', 'end-1c'), self.known_modifiers())
        lines = [f'読み取れた国民精神：{len(rows)}件'] + [f'{n}行目：{m}' for n, m in problems]
        self.show(lines)
        return rows, problems

    def create(self):
        rows, problems = self.check()
        errors = [p for p in problems if not p[1].startswith('注意')]
        if errors:
            messagebox.showerror('国民精神の一括作成', '直す必要のある行があります。確認の結果を見てください。', parent=self); return None
        if not rows:
            messagebox.showinfo('国民精神の一括作成', '作成する行がありません。', parent=self); return None
        try:
            created, updated = apply_rows(self.app, rows)
        except ValueError as exc:
            messagebox.showerror('国民精神の一括作成', str(exc), parent=self); return None
        self.app.set_status(f'国民精神を {created}件作成、{updated}件更新しました。')
        self.show([f'{created}件を作成、{updated}件を更新しました。'])
        return created, updated
