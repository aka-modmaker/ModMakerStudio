"""Pro: several countries per project. Each slot keeps the country form and its initial divisions."""
from __future__ import annotations
import copy
import re
import tkinter as tk
from tkinter import ttk, messagebox

import hoi4modstudio as core

MAX_SLOTS = 60


class CountrySlotsPanel:
    def __init__(self, app, parent):
        self.app = app
        self.slots = []
        self.index = 0
        ttk.Label(parent, text='国家スロット', style='RemakeCardTitle.TLabel', padding=(2, 8, 2, 2)).pack(anchor='w')
        ttk.Label(parent, text='1つのプロジェクトで複数の国を作れます。', style='RemakeMuted.TLabel', wraplength=210).pack(anchor='w', padx=2, pady=(0, 6))
        self.search = tk.StringVar()
        ttk.Entry(parent, textvariable=self.search).pack(fill=tk.X, padx=2, pady=(0, 6))
        self.search.trace_add('write', lambda *_: self.refresh())
        buttons = ttk.Frame(parent)
        buttons.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        ttk.Button(buttons, text='＋ 国を追加', command=self.add, style='Accent.TButton').grid(row=0, column=0, columnspan=2, sticky='ew', padx=2, pady=2)
        ttk.Button(buttons, text='複製', command=self.duplicate).grid(row=1, column=0, sticky='ew', padx=2, pady=2)
        ttk.Button(buttons, text='削除', command=self.delete).grid(row=1, column=1, sticky='ew', padx=2, pady=2)
        buttons.columnconfigure((0, 1), weight=1)
        self.count = tk.StringVar()
        ttk.Label(parent, textvariable=self.count, style='RemakeMuted.TLabel').pack(side=tk.BOTTOM, anchor='w', padx=2)
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True)
        self.list = ttk.Treeview(frame, columns=('tag', 'name'), show='headings', selectmode='browse')
        for key, title, width in (('tag', 'タグ', 52), ('name', '国家名', 140)):
            self.list.heading(key, text=title)
            self.list.column(key, width=width, minwidth=40)
        bar = ttk.Scrollbar(frame, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        self.list.pack(fill=tk.BOTH, expand=True)
        self.list.bind('<<TreeviewSelect>>', self.on_select)
        # The form is not filled yet: start from the country data instead of reading empty widgets.
        self.slots, self.index = [{'country': copy.deepcopy(app.country_data), 'division': None}], 0
        self.refresh()

    # --- Data -----------------------------------------------------------------------------------

    def _live(self):
        division = getattr(self.app, 'division_builder', None)
        return {'country': self.app.collect_country_data(), 'division': division.snapshot() if division else None}

    def capture(self):
        """Copy the form of the current country into its slot."""
        if self.slots:
            self.slots[self.index] = self._live()
        return self.slots

    def snapshot(self):
        return copy.deepcopy(self.capture()), self.index

    def _apply(self, slot):
        app = self.app
        app.country_data = copy.deepcopy(core.COUNTRY_DEFAULTS)
        app.country_data.update({k: str(v) for k, v in slot.get('country', {}).items() if k in core.COUNTRY_DEFAULTS})
        app.load_country_form()
        division = getattr(app, 'division_builder', None)
        if division:
            division.restore(slot.get('division'))

    def restore(self, slots=None, index=0):
        """Project load: the form already holds the saved current country; keep the others."""
        valid = isinstance(slots, list) and slots and all(isinstance(s, dict) and isinstance(s.get('country'), dict) for s in slots)
        if valid:
            self.slots = copy.deepcopy(slots)[:MAX_SLOTS]
            self.index = index if isinstance(index, int) and 0 <= index < len(self.slots) else 0
            self.slots[self.index] = self._live()
        else:
            self.slots, self.index = [self._live()], 0
        self.refresh()

    # --- List -----------------------------------------------------------------------------------

    def _label(self, i):
        if i == self.index:
            entries = self.app.country_entries
            tag = entries['tag'].get().strip().upper() if 'tag' in entries else ''
            name = entries['country_name'].get().strip() if 'country_name' in entries else ''
        else:
            country = self.slots[i]['country']
            tag, name = country.get('tag', ''), country.get('country_name', '')
        return tag or '???', name or '（国家名未入力）'

    def refresh(self):
        query = self.search.get().strip().casefold()
        self.list.delete(*self.list.get_children())
        for i in range(len(self.slots)):
            tag, name = self._label(i)
            if query and query not in f'{tag} {name}'.casefold():
                continue
            self.list.insert('', 'end', iid=str(i), values=(tag, name))
        self.count.set(f'{len(self.slots)}か国（最大{MAX_SLOTS}）')
        if self.list.exists(str(self.index)):
            self.list.selection_set(str(self.index))
            self.list.see(str(self.index))

    def update_current_row(self):
        iid = str(self.index)
        if self.list.exists(iid) and tuple(self.list.item(iid, 'values')) != self._label(self.index):
            self.list.item(iid, values=self._label(self.index))

    def switch(self, index):
        if index == self.index or not 0 <= index < len(self.slots):
            return False
        self.capture()
        self.index = index
        self._apply(self.slots[index])
        self.refresh()
        tag, name = self._label(index)
        self.app.set_status(f'国家スロット「{tag} {name}」に切り替えました。')
        return True

    def on_select(self, _event=None):
        selected = self.list.selection()
        if selected and int(selected[0]) != self.index:
            self.switch(int(selected[0]))

    # --- Actions --------------------------------------------------------------------------------

    def _free_tag(self):
        self.capture()
        used = {slot['country'].get('tag', '').upper() for slot in self.slots}
        number = 1
        while f'X{number:02d}' in used:
            number += 1
        return f'X{number:02d}'

    def _insert(self, slot):
        if len(self.slots) >= MAX_SLOTS:
            messagebox.showinfo('国家スロット', f'国家スロットは最大{MAX_SLOTS}か国です。', parent=self.app)
            return None
        self.slots.append(slot)
        index = len(self.slots) - 1
        self.index = index
        self._apply(slot)
        self.search.set('')
        self.refresh()
        return index

    def add(self):
        tag = self._free_tag()
        country = copy.deepcopy(core.COUNTRY_DEFAULTS)
        country.update(tag=tag, country_name='新しい国家')
        index = self._insert({'country': country, 'division': None})
        if index is not None:
            self.app.set_status(f'国家スロットを追加しました（仮のタグ {tag}）。タグと国家名を入力してください。')
        return index

    def duplicate(self):
        tag = self._free_tag()
        slot = copy.deepcopy(self.slots[self.index])
        slot['country']['tag'] = tag
        name = slot['country'].get('country_name', '')
        slot['country']['country_name'] = f'{name}（複製）' if name else '新しい国家'
        index = self._insert(slot)
        if index is not None:
            self.app.set_status(f'国家を複製しました（タグ {tag}）。同じタグは使えないので変更してください。')
        return index

    def delete(self):
        if len(self.slots) <= 1:
            messagebox.showinfo('国家スロット', '最後の1か国は削除できません。', parent=self.app)
            return False
        tag, name = self._label(self.index)
        if not messagebox.askyesno('国家スロットの削除', f'「{tag} {name}」をプロジェクトから削除しますか？\n（出力済みのModファイルは削除しません）', parent=self.app):
            return False
        del self.slots[self.index]
        self.index = min(self.index, len(self.slots) - 1)
        self._apply(self.slots[self.index])
        self.refresh()
        return True

    def duplicate_tags(self):
        self.capture()
        tags = [slot['country'].get('tag', '').strip().upper() for slot in self.slots]
        return sorted({tag for tag in tags if tag and tags.count(tag) > 1 and re.fullmatch(r'[A-Z0-9]{3}', tag)})
