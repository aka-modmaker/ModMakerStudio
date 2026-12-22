"""NF templates: save selected national focuses under a name and add them to any tree later.

Templates are shared by every project, so they live in the settings folder (nf_templates.json).
Saving keeps only links inside the selection (prerequisites, exclusions, relative positions) and stores
positions relative to the selection. Adding renames the IDs (a prefix such as JAP_ -> GER_, then _2, _3 ...
when an ID is taken), rewrites every reference between the template's NFs and places them right of the tree."""
from __future__ import annotations

import copy
import json
import os
import re
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, simpledialog, ttk

import remake_support
from focus_layout import compute_layout

FILE_NAME = 'nf_templates.json'
TEXT_KEYS_KEPT = ('name', 'desc')   # shown text is copied as it is; every other string gets the new IDs


def templates_path():
    return remake_support.data_dir() / FILE_NAME


def load_templates():
    try:
        data = json.loads(templates_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [row for row in data.get('templates', []) if isinstance(row, dict) and row.get('name') and isinstance(row.get('focuses'), list)]


def save_templates(templates):
    path = templates_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps({'templates': templates}, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number


def _text(number):
    return str(int(number)) if number == int(number) else str(number)


def make_template(name, focuses, ids):
    """A template dict from the NFs with these IDs (in tree order). Raises ValueError when nothing is chosen."""
    chosen = [row for row in focuses if row.get('id') in set(ids)]
    if not chosen:
        raise ValueError('テンプレートにするNFを選択してください。')
    inside = {row['id'] for row in chosen}
    positions = compute_layout(focuses).positions
    rows = []
    for source in chosen:
        row = copy.deepcopy(source)
        row.pop('rawAfter', None)
        row['prereqs'] = [value for value in row.get('prereqs', []) if value in inside]
        row['mutualExclusives'] = [value for value in row.get('mutualExclusives', []) if value in inside]
        if row.get('relativeId') not in inside:
            x, y = positions.get(row['id'], (_number(row.get('x')), _number(row.get('y'))))
            row['relativeId'], row['x'], row['y'] = '', _text(x), _text(y)
        rows.append(row)
    roots = [row for row in rows if not row.get('relativeId')]
    left = min(_number(row['x']) for row in roots)
    top = min(_number(row['y']) for row in roots)
    for row in roots:
        row['x'], row['y'] = _text(_number(row['x']) - left), _text(_number(row['y']) - top)
    return dict(name=name.strip(), saved=datetime.now().strftime('%Y-%m-%d %H:%M'), focuses=rows)


def common_prefix(ids):
    """The shared 'TAG_' style start of the IDs (empty when there is none)."""
    found = [match[0] for value in ids if (match := re.match(r'[A-Za-z0-9]+_', value))]
    return found[0] if found and len(found) == len(ids) and len(set(found)) == 1 else ''


def instantiate(template, existing_ids, old='', new='', x_offset=0.0):
    """New NF rows for a tree: renamed IDs, references rewritten, roots moved right by x_offset."""
    rows = copy.deepcopy(template['focuses'])
    taken, mapping = set(existing_ids), {}
    for row in rows:
        base = row['id']
        if old and base.startswith(old):
            base = new + base[len(old):]
        elif new and not old:
            base = new + base
        candidate, number = base, 1
        while candidate in taken:
            number += 1
            candidate = f'{base}_{number}'
        taken.add(candidate)
        mapping[row['id']] = candidate
    pattern = re.compile(r'(?<![A-Za-z0-9_])(' + '|'.join(sorted(map(re.escape, mapping), key=len, reverse=True)) + r')(?![A-Za-z0-9_])')

    def rename(value, key=None):
        if isinstance(value, str):
            return value if key in TEXT_KEYS_KEPT else pattern.sub(lambda m: mapping[m[1]], value)
        if isinstance(value, list):
            return [rename(item) for item in value]
        if isinstance(value, dict):
            return {k: rename(v, k) for k, v in value.items()}
        return value

    result = []
    for row in rows:
        row = rename(row)
        if not row.get('relativeId'):
            row['x'] = _text(_number(row.get('x')) + x_offset)
        result.append(row)
    return result


def right_edge(focuses):
    """Where a new block can start: two columns right of the tree's rightmost NF (0 for an empty tree)."""
    positions = compute_layout(focuses).positions
    return max((x for x, _y in positions.values()), default=-2.0) + 2 if positions else 0.0


# --- screen -------------------------------------------------------------------------------------------------------
def register_selected(app):
    """「テンプレート登録」: save the NFs selected in the tree (or the one being edited)."""
    view = getattr(app, 'focus_tree', None)
    ids = set(getattr(view, 'selected_ids', set()) or ())
    if not ids and getattr(app, 'editing_nf_id', None):
        ids = {app.editing_nf_id}
    ids &= {row['id'] for row in app.focuses}
    if not ids:
        messagebox.showinfo('NFテンプレート', 'ツリーでテンプレートにするNFを選択してください。\nCtrl+クリックや、空いている所からのドラッグで、まとめて選べます。', parent=app)
        return None
    name = simpledialog.askstring('NFテンプレート登録', f'選択中のNF {len(ids)}件をテンプレートとして保存します。\nテンプレートの名前：', parent=app)
    if not name or not name.strip():
        return None
    templates = load_templates()
    if any(row['name'] == name.strip() for row in templates):
        if not messagebox.askyesno('NFテンプレート登録', f'「{name.strip()}」はもうあります。上書きしますか？', parent=app):
            return None
        templates = [row for row in templates if row['name'] != name.strip()]
    template = make_template(name, app.focuses, ids)
    templates.append(template)
    save_templates(templates)
    app.set_status(f'NFテンプレート「{template["name"]}」（{len(template["focuses"])}件）を保存しました。「テンプレートから追加」で呼び出せます。')
    return template


def taken_ids(app):
    """Every NF ID of the project (all trees and shared branches): IDs must be unique across trees."""
    ids = [row['id'] for row in app.focuses]
    groups = list(app.all_focus_trees()) if hasattr(app, 'all_focus_trees') else []
    groups += list(app.shared_branches()) if hasattr(app, 'shared_branches') else []
    for group in groups:
        ids += [row['id'] for row in (group or {}).get('focuses') or [] if isinstance(row, dict) and row.get('id')]
    return ids


class TemplateDialog(tk.Toplevel):
    """「テンプレートから追加」: choose a template, set the ID replacement and add it to the current tree."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title('NFテンプレートから追加')
        self.geometry('720x520')
        self.transient(app)
        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(body)
        left.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Label(left, text='テンプレート').pack(anchor='w')
        self.listbox = tk.Listbox(left, width=30, height=18, exportselection=False)
        self.listbox.pack(fill=tk.Y, expand=True)
        self.listbox.bind('<<ListboxSelect>>', lambda _e: self.show())
        self.listbox.bind('<Double-Button-1>', lambda _e: self.add())
        ttk.Button(left, text='削除', command=self.delete).pack(fill=tk.X, pady=(6, 0))
        right = ttk.Frame(body, padding=(12, 0, 0, 0))
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ttk.Label(right, text='含まれるNF').pack(anchor='w')
        self.preview = tk.Listbox(right, height=12)
        self.preview.pack(fill=tk.BOTH, expand=True)
        form = ttk.Frame(right)
        form.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(form, text='IDの頭を置き換え').grid(row=0, column=0, sticky='w')
        self.old = tk.StringVar()
        self.new = tk.StringVar()
        ttk.Entry(form, textvariable=self.old, width=12).grid(row=0, column=1, padx=4)
        ttk.Label(form, text='→').grid(row=0, column=2)
        ttk.Entry(form, textvariable=self.new, width=12).grid(row=0, column=3, padx=4)
        ttk.Label(right, wraplength=380, text='例：JAP_ → GER_。空欄ならIDはそのままです（同じIDがあるときは _2 などを付けます）。'
                  'テンプレート内のNF同士の前提・排他・条件の中のIDも置き換わります。報酬で使うイベントや国民精神は一緒にはコピーされません。').pack(anchor='w', pady=(6, 0))
        buttons = ttk.Frame(right)
        buttons.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(buttons, text='閉じる', command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(buttons, text='ツリーに追加', command=self.add).pack(side=tk.RIGHT, padx=6)
        self.templates = []
        self.reload()

    def reload(self):
        self.templates = load_templates()
        self.listbox.delete(0, tk.END)
        for row in self.templates:
            self.listbox.insert(tk.END, f'{row["name"]}（{len(row["focuses"])}件）')
        if self.templates:
            self.listbox.selection_set(0)
        self.show()

    def current(self):
        chosen = self.listbox.curselection()
        return self.templates[chosen[0]] if chosen else None

    def show(self):
        self.preview.delete(0, tk.END)
        template = self.current()
        if not template:
            self.preview.insert(tk.END, 'テンプレートがありません。ツリーでNFを選んで「テンプレート登録」を押すと作れます。')
            return
        for row in template['focuses']:
            self.preview.insert(tk.END, f'{row.get("name") or row["id"]}（{row["id"]}）')
        old = common_prefix([row['id'] for row in template['focuses']])
        tag = self.app.ent_tag.get().strip() if hasattr(self.app, 'ent_tag') else ''
        self.old.set(old)
        self.new.set(f'{tag}_' if old and tag else old)

    def add(self):
        template = self.current()
        if not template:
            return []
        new_rows = instantiate(template, taken_ids(self.app), self.old.get().strip(), self.new.get().strip(),
                               right_edge(self.app.focuses))
        self.app.focuses.extend(new_rows)
        self.app.update_outputs()
        view = getattr(self.app, 'focus_tree', None)
        if view is not None:
            view.selected_ids = {row['id'] for row in new_rows}
            view.primary = new_rows[0]['id']
            if hasattr(view, 'render'):
                view.render()
            if hasattr(view, 'fit_nodes'):
                self.app.after_idle(lambda: view.fit_nodes([row['id'] for row in new_rows]))
        self.app.set_status(f'テンプレート「{template["name"]}」から NF {len(new_rows)}件を追加しました（{new_rows[0]["id"]} など）。')
        self.destroy()
        return new_rows

    def delete(self):
        template = self.current()
        if not template or not messagebox.askyesno('NFテンプレート', f'テンプレート「{template["name"]}」を削除しますか？', parent=self):
            return
        save_templates([row for row in self.templates if row is not template])
        self.reload()


def open_dialog(app):
    return TemplateDialog(app)
