"""Searchable national spirit list with an add button, replacing the slot number selector.

The project still stores up to 100 slots (idea_slots_data); the list shows only slots in use."""
from __future__ import annotations
import copy
import re
import tkinter as tk
from tkinter import ttk, messagebox

MAX_IDEAS = 100


class IdeaListPanel:
    def __init__(self, app, parent):
        self.app = app
        self._job = None
        # The old slot selector stays as hidden state (project files and code generation use it).
        app.cmb_idea_slot.master.pack_forget()
        ttk.Label(parent, text='国民精神一覧', style='RemakeCardTitle.TLabel', padding=(2, 8, 2, 4)).pack(anchor='w')
        ttk.Label(parent, text='検索（ID・名前・説明）').pack(anchor='w', padx=2)
        self.search = tk.StringVar()
        ttk.Entry(parent, textvariable=self.search).pack(fill=tk.X, padx=2, pady=(2, 6))
        self.search.trace_add('write', lambda *_: self.refresh())
        buttons = ttk.Frame(parent)
        buttons.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        ttk.Button(buttons, text='＋ 追加', command=self.add, style='Accent.TButton').grid(row=0, column=0, columnspan=2, sticky='ew', padx=2, pady=2)
        for index, (text, command) in enumerate((('複製', self.duplicate), ('削除', self.delete))):
            ttk.Button(buttons, text=text, command=command).grid(row=1, column=index, sticky='ew', padx=2, pady=2)
        ttk.Button(buttons, text='既存の国民精神から読み込み…', command=app.import_idea_file).grid(row=2, column=0, columnspan=2, sticky='ew', padx=2, pady=2)
        buttons.columnconfigure((0, 1), weight=1)
        self.count = tk.StringVar()
        ttk.Label(parent, textvariable=self.count, style='RemakeMuted.TLabel').pack(side=tk.BOTTOM, anchor='w', padx=2)
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True)
        self.list = ttk.Treeview(frame, columns=('id', 'name'), show='headings', selectmode='browse')
        for key, title, width in (('id', 'ID', 120), ('name', '名前', 110)):
            self.list.heading(key, text=title)
            self.list.column(key, width=width, minwidth=60)
        bar = ttk.Scrollbar(frame, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        self.list.pack(fill=tk.BOTH, expand=True)
        self.list.bind('<<TreeviewSelect>>', self.on_select)
        for widget in (app.idea_ent_id, app.idea_ent_name):
            widget.bind('<KeyRelease>', self._typed, add='+')
        self.refresh()

    @staticmethod
    def _in_use(slot):
        return bool(slot.get('id', '').strip() or slot.get('name', '').strip())

    def _row(self, index):
        app = self.app
        if index == app.current_idea_slot:
            idea_id, name = app.idea_ent_id.get().strip(), app.idea_ent_name.get().strip()
        else:
            slot = app.idea_slots_data[index]
            idea_id, name = slot.get('id', '').strip(), slot.get('name', '').strip()
        return idea_id or '（ID未入力）', name

    def refresh(self):
        app = self.app
        query = self.search.get().strip().casefold()
        self.list.delete(*self.list.get_children())
        shown = 0
        for index, slot in enumerate(app.idea_slots_data):
            current = index == app.current_idea_slot
            if not current and not self._in_use(slot):
                continue
            idea_id, name = self._row(index)
            desc = app.idea_ent_desc.get() if current else slot.get('desc', '')
            if query and query not in f'{idea_id} {name} {desc}'.casefold():
                continue
            self.list.insert('', 'end', iid=str(index), values=(idea_id, name))
            shown += 1
        used = sum(self._in_use(slot) for slot in app.idea_slots_data)
        self.count.set(f'{used}件（最大{MAX_IDEAS}件）' + (f' ・ 検索結果 {shown}件' if query else ''))
        if self.list.exists(str(app.current_idea_slot)):
            self.list.selection_set(str(app.current_idea_slot))
            self.list.see(str(app.current_idea_slot))

    def _typed(self, _event=None):
        iid = str(self.app.current_idea_slot)
        if self.list.exists(iid):
            self.list.item(iid, values=self._row(self.app.current_idea_slot))

    def show(self, index):
        """Switch the form to a slot (saving the current one) and select it in the list."""
        app = self.app
        if index != app.current_idea_slot:
            app.cmb_idea_slot.current(index)
            app.on_idea_slot_change()
        self.refresh()

    def on_select(self, _event=None):
        selected = self.list.selection()
        if selected and int(selected[0]) != self.app.current_idea_slot:
            self.show(int(selected[0]))

    def _free_slot(self):
        app = self.app
        app.save_current_idea_slot()
        if not self._in_use(app.idea_slots_data[app.current_idea_slot]):
            return app.current_idea_slot
        index = next((i for i, slot in enumerate(app.idea_slots_data) if not self._in_use(slot)), None)
        if index is None:
            if len(app.idea_slots_data) >= MAX_IDEAS:
                messagebox.showinfo('国民精神', f'国民精神は最大{MAX_IDEAS}件です。使わないものを削除してください。', parent=app)
                return None
            app.idea_slots_data.append(app._empty_idea_slot())
            app._refresh_idea_slot_controls()
            index = len(app.idea_slots_data) - 1
        return index

    def _next_id(self, base='my_idea_'):
        used = {slot.get('id', '') for slot in self.app.idea_slots_data}
        tag = self.app.ent_tag.get().strip() if hasattr(self.app, 'ent_tag') else ''
        prefix = f'{tag}_idea_' if re.fullmatch(r'[A-Z][A-Z0-9]{2}', tag) else base
        number = 1
        while f'{prefix}{number}' in used:
            number += 1
        return f'{prefix}{number}'

    def add(self):
        index = self._free_slot()
        if index is None:
            return None
        app = self.app
        slot = app._empty_idea_slot()
        slot['id'] = self._next_id()
        app.idea_slots_data[index] = slot
        app.current_idea_slot = -1  # force the form to reload the new slot without saving over it
        app.cmb_idea_slot.current(index)
        app.current_idea_slot = index
        app.load_idea_slot(index)
        app.generate_idea_code()
        self.search.set('')
        self.refresh()
        app.idea_ent_name.focus_set()
        app.set_status(f'国民精神 {slot["id"]} を追加しました。名前・画像・補正を入力してください。')
        return index

    def duplicate(self):
        app = self.app
        app.save_current_idea_slot()
        source = copy.deepcopy(app.idea_slots_data[app.current_idea_slot])
        if not self._in_use(source):
            return None
        index = self._free_slot()
        if index is None:
            return None
        used = {slot.get('id', '') for slot in app.idea_slots_data}
        new_id = source.get('id', 'idea') + '_copy'
        while new_id in used:
            new_id += '_copy'
        source['id'] = new_id
        app.idea_slots_data[index] = source
        self.show(index)
        app.generate_idea_code()
        return index

    def delete(self):
        app = self.app
        app.save_current_idea_slot()
        index = app.current_idea_slot
        slot = app.idea_slots_data[index]
        label = slot.get('id') or slot.get('name') or '入力中の国民精神'
        if self._in_use(slot) and not messagebox.askyesno('国民精神の削除', f'「{label}」を削除しますか？', parent=app):
            return False
        app.idea_slots_data[index] = app._empty_idea_slot()
        app.load_idea_slot(index)
        others = [i for i, s in enumerate(app.idea_slots_data) if self._in_use(s)]
        if others:
            target = min(others, key=lambda i: abs(i - index))
            app.cmb_idea_slot.current(target)
            app.current_idea_slot = target
            app.load_idea_slot(target)
        app.generate_idea_code()
        self.refresh()
        app.set_status(f'「{label}」を削除しました。')
        return True
