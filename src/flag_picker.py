"""Pro: reuse an existing country's flag for a new country (copied into the Mod under the new tag)."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import re
import shutil
import tkinter as tk
from tkinter import ttk

import hoi4modstudio as core
from bookmark_editor import read_localisation

IDEOLOGY_SUFFIXES = ('', '_communism', '_democratic', '_fascism', '_neutrality')
SIZE_FOLDERS = ('', 'medium', 'small')
FLAG_NAME = re.compile(r'([A-Z][A-Z0-9]{2})(_(?:communism|democratic|fascism|neutrality))?\.tga', re.IGNORECASE)


def flag_roots(*extra):
    roots = [Path(r) for r in extra if r]
    game = core.find_hoi4_install()
    if game:
        roots.append(Path(game))
    return roots


def available_flags(roots):
    """{TAG: root} for every tag that has at least one flag file; earlier roots win."""
    found = {}
    for root in roots:
        folder = Path(root) / 'gfx/flags'
        if not folder.is_dir():
            continue
        for path in folder.glob('*.tga'):
            match = FLAG_NAME.fullmatch(path.name)
            if match:
                found.setdefault(match[1].upper(), Path(root))
    return found


def flag_files(root, tag):
    """Existing flag files of a tag under one root: [(relative folder, suffix, path)]."""
    files = []
    for size in SIZE_FOLDERS:
        for suffix in IDEOLOGY_SUFFIXES:
            path = Path(root) / 'gfx/flags' / size / f'{tag}{suffix}.tga'
            if path.is_file():
                files.append((size, suffix, path))
    return files


def copy_flags(source_tag, target_tag, destination, roots):
    """Copy every flag variant of source_tag to destination/gfx/flags as target_tag. Returns written relative paths."""
    source_tag, target_tag = source_tag.strip().upper(), target_tag.strip().upper()
    if not source_tag or source_tag == target_tag:
        return []
    root = next((Path(r) for r in roots if flag_files(r, source_tag)), None)
    if root is None:
        raise ValueError(f'国旗が見つかりません: {source_tag}（gfx/flags/{source_tag}.tga など）')
    written = []
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    for size, suffix, path in flag_files(root, source_tag):
        relative = Path('gfx/flags') / size / f'{target_tag}{suffix}.tga'
        target = Path(destination) / relative
        if target.resolve() == path.resolve():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            backups = target.parent / '.studio_backups'
            backups.mkdir(exist_ok=True)
            shutil.copy2(target, backups / f'{target.name}.{stamp}.bak')
        shutil.copyfile(path, target)
        written.append(relative.as_posix())
    return written


class FlagPicker(tk.Toplevel):
    """Searchable list of existing flags with the four ideology variants previewed."""

    def __init__(self, app, current='', on_choose=None):
        super().__init__(app)
        self.app, self.on_choose = app, on_choose
        self.title('既存国家の国旗を選ぶ')
        self.geometry('720x520')
        self.transient(app)
        self.roots = flag_roots(getattr(app, 'workspace_root', None))
        self.flags = available_flags(self.roots)
        self.names = read_localisation([p for r in self.roots if (Path(r) / 'localisation/japanese').is_dir()
                                        for p in sorted((Path(r) / 'localisation/japanese').glob('*countries*.yml'))])
        self.images = []
        ttk.Label(self, text='新しい国の国旗として使う国を選んでください。保存時にModへ新しいタグ名でコピーします。', padding=10, wraplength=680).pack(anchor='w')
        body = ttk.Frame(self, padding=(10, 0))
        body.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(body)
        left.pack(side=tk.LEFT, fill=tk.Y)
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill=tk.X)
        self.query.trace_add('write', lambda *_: self.refresh())
        self.list = ttk.Treeview(left, columns=('tag', 'name'), show='headings', selectmode='browse', height=16)
        for key, title, width in (('tag', 'タグ', 60), ('name', '国名', 170)):
            self.list.heading(key, text=title)
            self.list.column(key, width=width)
        self.list.pack(fill=tk.Y, expand=True, pady=6)
        self.list.bind('<<TreeviewSelect>>', lambda _e: self.preview())
        self.list.bind('<Double-1>', lambda _e: self.choose())
        self.canvas = tk.Canvas(body, width=380, height=330, highlightthickness=0, background='#151a22')
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))
        buttons = ttk.Frame(self, padding=10)
        buttons.pack(fill=tk.X)
        ttk.Button(buttons, text='この国旗を使う', command=self.choose, style='Accent.TButton').pack(side=tk.RIGHT)
        ttk.Button(buttons, text='使わない（自分で用意）', command=lambda: self.choose('')).pack(side=tk.RIGHT, padx=6)
        self.status = tk.StringVar(value=f'{len(self.flags)}か国の国旗があります。' if self.flags else 'HOI4本体が見つからないため、国旗を表示できません。')
        ttk.Label(buttons, textvariable=self.status).pack(side=tk.LEFT)
        self.refresh(current.strip().upper())
        entry.focus_set()
        if hasattr(app, '_style_plain_widgets'):
            app._style_plain_widgets(self)

    def name(self, tag):
        return self.names.get(tag) or self.names.get(f'{tag}_neutrality') or self.names.get(f'{tag}_DEF') or ''

    def refresh(self, select=''):
        query = self.query.get().strip().casefold()
        self.list.delete(*self.list.get_children())
        for tag in sorted(self.flags):
            name = self.name(tag)
            if query and query not in f'{tag} {name}'.casefold():
                continue
            self.list.insert('', 'end', iid=tag, values=(tag, name))
        if select and self.list.exists(select):
            self.list.selection_set(select)
            self.list.see(select)

    def preview(self):
        self.canvas.delete('all')
        self.images.clear()
        selected = self.list.selection()
        if not selected:
            return
        tag = selected[0]
        files = {suffix: path for size, suffix, path in flag_files(self.flags[tag], tag) if size == ''}
        labels = (('', '共通'), ('_neutrality', '非同盟'), ('_democratic', '民主主義'), ('_fascism', 'ファシズム'), ('_communism', '共産主義'))
        shown = [(suffix, label) for suffix, label in labels if suffix in files][:4]
        try:
            from PIL import Image, ImageTk
        except ImportError:
            self.canvas.create_text(190, 160, text='画像を表示できません（Pillowなし）', fill='#ddd')
            return
        for index, (suffix, label) in enumerate(shown):
            x, y = 20 + (index % 2) * 180, 20 + (index // 2) * 150
            try:
                image = ImageTk.PhotoImage(Image.open(files[suffix]).convert('RGB').resize((164, 104)), master=self)
            except (OSError, ValueError):
                continue
            self.images.append(image)
            self.canvas.create_image(x, y, anchor='nw', image=image)
            self.canvas.create_text(x, y + 112, anchor='nw', text=label, fill='#e9e6dc', font=('Yu Gothic UI', 9))
        self.status.set(f'{tag} {self.name(tag)}：{len(files)}種類の国旗（大・中・小をまとめてコピーします）')

    def choose(self, tag=None):
        if tag is None:
            selected = self.list.selection()
            if not selected:
                return
            tag = selected[0]
        if self.on_choose:
            self.on_choose(tag)
        self.destroy()
