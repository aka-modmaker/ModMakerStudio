"""Every modifier and effect the installed game knows, with Japanese names, and a search dialog for them.

Read at run time from the game's own documentation (documentation/modifiers_documentation.md and
effects_documentation.md) and Japanese localisation, so nothing of the game is bundled. Without the game
the dialog says so and nothing else changes."""
from __future__ import annotations
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

import hoi4modstudio as core

_CACHE = {}
_LOCK = threading.Lock()
LOC_LINE = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*$')
CATEGORY_LABELS = {
    'country': '国家', 'politics': '政治', 'war_production': '生産', 'army': '陸軍', 'naval': '海軍', 'air': '空軍', 'state': 'ステート',
    'aggressive': '攻撃', 'defensive': '防御', 'unit_leader': '指揮官', 'character': 'キャラクター', 'ai': 'AI', 'autonomy': '自治',
    'faction': '陣営', 'government_in_exile': '亡命政府', 'intelligence_agency': '情報部', 'military_advancements': '軍事技術',
    'peace': '講和', 'scientist': '科学者', 'COUNTRY': '国家', 'STATE': 'ステート', 'CHARACTER': 'キャラクター', 'any': 'どこでも',
}


def _sections(text):
    """[(name, body lines)] for every '## name' heading after the table of contents."""
    rows, name, body = [], None, []
    for line in text.splitlines():
        if line.startswith('## '):
            if name:
                rows.append((name, body))
            name, body = line[3:].strip(), []
        elif name:
            body.append(line)
    if name:
        rows.append((name, body))
    return rows


def japanese_names(root):
    names = {}
    folder = Path(root) / 'localisation' / 'japanese'
    for path in folder.rglob('*.yml') if folder.is_dir() else []:
        try:
            text = path.read_text(encoding='utf-8-sig', errors='replace')
        except OSError:
            continue
        for line in text.splitlines():
            match = LOC_LINE.match(line)
            if match:
                names.setdefault(match[1].lower(), re.sub(r'§.|\$|£\w+', '', match[2]).strip())
    return names


def load_catalog(root=None):
    """{'modifiers': [...], 'effects': [...], 'error': str|None}. Cached per game folder."""
    root = root if root is not None else core.find_hoi4_install()
    key = str(root or '')
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
        result = dict(modifiers=[], effects=[], error=None)
        docs = Path(root) / 'documentation' if root else None
        if not docs or not (docs / 'modifiers_documentation.md').is_file():
            result['error'] = 'HOI4 本体が見つからないため、補正・効果の一覧を読み込めません（ゲームのフォルダーを設定してください）。'
            _CACHE[key] = result
            return result
        names = japanese_names(root)
        try:
            text = (docs / 'modifiers_documentation.md').read_text(encoding='utf-8', errors='replace')
            for name, body in _sections(text):
                if name.startswith(('Modifiers for scope', 'Table of Content')) or not re.fullmatch(r'[A-Za-z0-9_]+', name):
                    continue
                joined = '\n'.join(body)
                categories = re.search(r'\*\*Categories\*\*:\s*(.+)', joined)
                decimals = re.search(r'Number with (\d+) decimal', joined)
                jp = names.get(f'modifier_{name}'.lower()) or names.get(name.lower()) or ''
                result['modifiers'].append(dict(name=name, japanese=jp, categories=[c.strip() for c in categories[1].split(',')] if categories else [],
                                                percent=bool(decimals and decimals[1] != '0' and ('factor' in name or 'percent' in joined.lower()))))
        except OSError as exc:
            result['error'] = f'補正の一覧を読み込めません：{exc}'
        try:
            text = (docs / 'effects_documentation.md').read_text(encoding='utf-8', errors='replace')
            for name, body in _sections(text):
                if name.startswith(('Effects for scope', 'Table of Content')) or not re.fullmatch(r'[A-Za-z0-9_]+', name):
                    continue
                joined = '\n'.join(body)
                scopes = re.search(r'Supported Scopes:\s*(.+)', joined)
                block = re.search(r'```\n(.*?)```', joined, re.S)
                description, example = '', ''
                if block:
                    parts = block[1].strip().split('Example:', 1)
                    description = parts[0].strip()
                    example = parts[1].strip() if len(parts) > 1 else ''
                result['effects'].append(dict(name=name, scopes=[s.strip() for s in scopes[1].split(',')] if scopes else [],
                                              description=description, example=example))
        except OSError:
            pass
        result['modifiers'].sort(key=lambda r: r['name']); result['effects'].sort(key=lambda r: r['name'])
        _CACHE[key] = result
        return result


def search(rows, query, category=''):
    words = [w for w in query.casefold().split() if w]
    found = []
    for row in rows:
        if category and category not in row.get('categories', row.get('scopes', [])):
            continue
        haystack = ' '.join([row['name'], row.get('japanese', ''), row.get('description', '')]).casefold()
        if all(word in haystack for word in words):
            found.append(row)
    return found


class CatalogPicker(tk.Toplevel):
    """Search the game's modifiers (kind='modifiers') or effects (kind='effects') and hand the choice back.

    on_pick(name, value) for modifiers; on_pick(name, code) for effects (code = the example or 'name = ')."""

    def __init__(self, master, kind, on_pick, title=None):
        super().__init__(master)
        self.kind, self.on_pick = kind, on_pick
        self.title(title or ('補正を検索して追加' if kind == 'modifiers' else '効果を検索して追加'))
        self.geometry('860x600'); self.transient(master.winfo_toplevel())
        body = ttk.Frame(self, padding=10); body.pack(fill='both', expand=True)
        top = ttk.Frame(body); top.pack(fill='x')
        ttk.Label(top, text='検索（日本語名・ID。空白で区切ると全部を含むもの）').pack(side='left')
        self.query = tk.StringVar(); entry = ttk.Entry(top, textvariable=self.query, width=30); entry.pack(side='left', padx=6)
        self.category = ttk.Combobox(top, state='readonly', width=18); self.category.pack(side='left')
        self.count = tk.StringVar(); ttk.Label(top, textvariable=self.count).pack(side='right')
        columns = ('name', 'japanese', 'group') if kind == 'modifiers' else ('name', 'group', 'japanese')
        self.table = ttk.Treeview(body, columns=columns, show='headings', selectmode='browse')
        for key, title_, width in (('name', 'ID', 300), ('japanese', '日本語名' if kind == 'modifiers' else '説明', 330), ('group', '分類' if kind == 'modifiers' else '使える場所', 160)):
            self.table.heading(key, text=title_); self.table.column(key, width=width)
        scroll = ttk.Scrollbar(body, command=self.table.yview); self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side='top', fill='both', expand=True, pady=6)
        self.detail = tk.Text(body, highlightthickness=1, height=6, wrap='word', font=('Consolas', 9)); self.detail.pack(fill='x')
        bottom = ttk.Frame(body); bottom.pack(fill='x', pady=(6, 0))
        if kind == 'modifiers':
            ttk.Label(bottom, text='値').pack(side='left')
            self.value = ttk.Entry(bottom, width=10); self.value.insert(0, '0.1'); self.value.pack(side='left', padx=6)
            ttk.Label(bottom, text='（割合の補正は 0.1 = +10%）').pack(side='left')
        ttk.Button(bottom, text='追加', command=self.pick, style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bottom, text='閉じる', command=self.destroy).pack(side='right', padx=6)
        self.status = tk.StringVar(); ttk.Label(body, textvariable=self.status, style='RemakeMuted.TLabel').pack(anchor='w')
        self.rows, self.shown = [], []
        self.query.trace_add('write', lambda *_: self.refresh())
        self.category.bind('<<ComboboxSelected>>', lambda _: self.refresh())
        self.table.bind('<<TreeviewSelect>>', lambda _: self.show_detail()); self.table.bind('<Double-1>', lambda _: self.pick())
        entry.focus_set()
        if hasattr(master, '_style_plain_widgets'):
            try:
                master._style_plain_widgets(self)
            except Exception:
                pass
        self.load()

    def load(self):
        catalog = load_catalog()
        if catalog['error']:
            self.status.set(catalog['error'])
        self.rows = catalog[self.kind]
        groups = sorted({g for row in self.rows for g in row.get('categories', row.get('scopes', []))})
        self.category.configure(values=['すべて'] + [f'{g}（{CATEGORY_LABELS.get(g, g)}）' for g in groups]); self.category.set('すべて')
        self.refresh()

    def refresh(self):
        chosen = self.category.get()
        group = '' if chosen in ('', 'すべて') else chosen.split('（', 1)[0]
        self.shown = search(self.rows, self.query.get(), group)[:600]
        self.table.delete(*self.table.get_children())
        for index, row in enumerate(self.shown):
            groups = '・'.join(CATEGORY_LABELS.get(g, g) for g in row.get('categories', row.get('scopes', [])))
            if self.kind == 'modifiers':
                values = (row['name'], row['japanese'] or '（日本語名なし）', groups)
            else:
                values = (row['name'], groups, row['description'].splitlines()[0] if row['description'] else '')
            self.table.insert('', 'end', iid=str(index), values=values)
        total = len(search(self.rows, self.query.get(), group))
        self.count.set(f'{total}件' + ('（先頭600件を表示）' if total > 600 else ''))

    def selected(self):
        chosen = self.table.selection()
        return self.shown[int(chosen[0])] if chosen else None

    def show_detail(self):
        row = self.selected()
        self.detail.delete('1.0', 'end')
        if not row:
            return
        if self.kind == 'modifiers':
            self.detail.insert('1.0', f'{row["name"]}\n{row["japanese"]}\n分類: {", ".join(row["categories"])}')
        else:
            self.detail.insert('1.0', f'{row["name"]}（{", ".join(row["scopes"])}）\n{row["description"]}\n\n{row["example"] or ""}')

    def pick(self):
        row = self.selected()
        if not row:
            messagebox.showinfo(self.title(), '一覧から選んでください。', parent=self); return None
        if self.kind == 'modifiers':
            value = self.value.get().strip()
            if not re.fullmatch(r'-?\d+(\.\d+)?', value):
                messagebox.showerror(self.title(), '値は数値で入力してください（例 0.1、-5）。', parent=self); return None
            self.on_pick(row['name'], value)
            self.status.set(f'{row["name"]} = {value} を追加しました。続けて追加できます。')
        else:
            code = row['example'] if row['example'] and '=' in row['example'] else f'{row["name"]} = '
            self.on_pick(row['name'], code)
            self.status.set(f'{row["name"]} を入れました。値を書き換えてください。')
        return row
