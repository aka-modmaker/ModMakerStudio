"""Pro character workspace: quick add, batch add, auto-applied editing, portrait browser and
one-click export (definitions, translations, portraits and recruitment in the country history)."""
from __future__ import annotations

import copy
import queue
import random
import re
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core
from jp_labels import localise_combobox, SUB_IDEOLOGIES
from character_editor import (CharacterEditor, PARTY_LABELS, ideology_family, merge_character_files, patch_character_history,
                              remove_character_references, stale_characters)

ROLES = list(core.CHARACTER_ROLES)
ROLE_GLYPH = {'国家指導者': '★', '将軍': '▲', '元帥': '◆', '提督': '≈', '顧問': '●'}
ROLE_SLUG = {'国家指導者': 'leader', '将軍': 'general', '元帥': 'marshal', '提督': 'admiral', '顧問': 'advisor'}
ROLE_ALIASES = {'指導者': '国家指導者', 'リーダー': '国家指導者', 'leader': '国家指導者', '将軍': '将軍', 'general': '将軍', '元帥': '元帥',
                'marshal': '元帥', '提督': '提督', 'admiral': '提督', '顧問': '顧問', 'advisor': '顧問', '国家指導者': '国家指導者'}
ARMY_STATS = ('attack_skill', 'defense_skill', 'planning_skill', 'logistics_skill')
NAVY_STATS = ('attack_skill', 'defense_skill', 'maneuvering_skill', 'coordination_skill')
STAT_LABELS = {'skill': '総合', 'attack_skill': '攻撃', 'defense_skill': '防御', 'planning_skill': '計画', 'logistics_skill': '補給',
               'maneuvering_skill': '機動', 'coordination_skill': '連携'}
PRESETS = {'新任': 1, '標準': 2, '優秀': 3, '名将': 4, '伝説': 5}
LEDGER_LABELS = {'': '自動（最高司令部は陸軍）', 'army': '陸軍', 'navy': '海軍', 'air': '空軍'}
SLOT_LABELS = {'political_advisor': '政治顧問', 'theorist': '理論家', 'army_chief': '陸軍参謀総長', 'navy_chief': '海軍参謀総長',
               'air_chief': '空軍参謀総長', 'high_command': '最高司令部'}
PORTRAIT_SIZE = (156, 210)


def stats_for(role):
    return NAVY_STATS if role == '提督' else ARMY_STATS


def skill_spread(level, rng=None):
    """Four stats whose sum follows the game's usual pattern (3 x level + 1)."""
    level = max(1, min(10, int(level)))
    total = 3 * level + 1
    cap = min(10, level + 2)
    if rng is None:
        values = [total // 4 + (1 if i < total % 4 else 0) for i in range(4)]
        return [max(1, min(cap, v)) for v in values]
    values = [1, 1, 1, 1]
    for _ in range(total - 4):
        open_slots = [i for i, v in enumerate(values) if v < cap]
        if not open_slots:
            break
        values[rng.choice(open_slots)] += 1
    return values


def level_from_stats(values):
    return max(1, min(10, round((sum(values) - 1) / 3)))


def make_character(name, role, tag, level=2, used_ids=(), rng=None):
    """A complete character row from the few things the quick-add bar asks for."""
    tag = tag.strip().upper()
    slug = re.sub('[^a-z0-9]+', '_', name.lower()).strip('_')
    used = set(used_ids)
    if slug and not slug[0].isdigit():
        candidate, index = f'{tag}_{slug}', 2
        while candidate in used:
            candidate, index = f'{tag}_{slug}_{index}', index + 1
    else:  # Japanese names cannot become IDs: number them per role instead.
        index = 1
        candidate = f'{tag}_{ROLE_SLUG[role]}_{index:02d}'
        while candidate in used:
            index += 1
            candidate = f'{tag}_{ROLE_SLUG[role]}_{index:02d}'
    row = dict(core.CHARACTER_DEFAULTS, id=candidate, name=name.strip(), tag=tag, role=role)
    if role in ('将軍', '元帥', '提督'):
        row['skill'] = str(level)
        for key, value in zip(stats_for(role), skill_spread(level, rng)):
            row[key] = str(value)
    return core.normalise_character(row)


def parse_batch(text, default_role):
    """Lines of `名前` or `名前, 役職` -> [(name, role)]; unknown roles raise ValueError."""
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = [p.strip() for p in re.split(r'[,、\t]', line) if p.strip()]
        role = default_role
        if len(parts) > 1:
            role = ROLE_ALIASES.get(parts[1].casefold(), ROLE_ALIASES.get(parts[1]))
            if role is None:
                raise ValueError(f'{number}行目: 役職「{parts[1]}」が分かりません（指導者・将軍・元帥・提督・顧問）。')
        rows.append((parts[0], role))
    return rows


def write_portrait(source, target):
    """Convert any image to a 156x210 DDS (centre-cropped to the portrait shape)."""
    from PIL import Image
    with Image.open(source) as picture:
        picture = picture.convert('RGBA')
    width, height = picture.size
    ratio = PORTRAIT_SIZE[0] / PORTRAIT_SIZE[1]
    if width / height > ratio:
        crop = int(height * ratio)
        left = (width - crop) // 2
        picture = picture.crop((left, 0, left + crop, height))
    else:
        crop = int(width / ratio)
        top = max(0, (height - crop) // 5)  # faces sit in the upper part
        picture = picture.crop((0, top, width, top + crop))
    picture = picture.resize(PORTRAIT_SIZE, Image.Resampling.LANCZOS)
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    picture.save(target, format='DDS')


class PortraitPicker(tk.Toplevel):
    """Portraits under gfx/leaders of the game and the Mod, one page at a time."""
    PAGE, COLUMNS = 18, 6

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.title('肖像を選ぶ')
        self.geometry('900x720')
        self.transient(studio.winfo_toplevel())
        self.images, self.files, self.page = [], [], 0
        self.folders = {}
        for root in studio.portrait_roots():
            base = Path(root) / 'gfx/leaders'
            if base.is_dir():
                for folder in sorted(p for p in base.iterdir() if p.is_dir()):
                    self.folders.setdefault(folder.name, []).append(folder)
        top = ttk.Frame(self, padding=10)
        top.pack(fill='x')
        ttk.Label(top, text='フォルダー').pack(side='left')
        self.folder = ttk.Combobox(top, state='readonly', width=16, values=sorted(self.folders, key=str.casefold))
        self.folder.pack(side='left', padx=6)
        self.folder.bind('<<ComboboxSelected>>', lambda _e: self.load())
        ttk.Label(top, text='検索').pack(side='left')
        self.query = tk.StringVar()
        ttk.Entry(top, textvariable=self.query).pack(side='left', fill='x', expand=True, padx=6)
        self.query.trace_add('write', lambda *_: self.load())
        ttk.Button(top, text='画像ファイルから作る…', command=self.from_file).pack(side='left')
        self.grid_frame = ttk.Frame(self, padding=10)
        self.grid_frame.pack(fill='both', expand=True)
        for column in range(self.COLUMNS):
            self.grid_frame.columnconfigure(column, weight=1, uniform='p')
        foot = ttk.Frame(self, padding=10)
        foot.pack(fill='x')
        ttk.Button(foot, text='← 前', command=lambda: self.turn(-1)).pack(side='left')
        self.page_label = tk.StringVar()
        ttk.Label(foot, textvariable=self.page_label).pack(side='left', padx=8)
        ttk.Button(foot, text='次 →', command=lambda: self.turn(1)).pack(side='left')
        ttk.Label(foot, text='クリックで選択中のキャラクターの肖像に設定します。').pack(side='right')
        tag = studio.variables['tag'].get().strip().upper()
        if self.folders:
            self.folder.set(tag if tag in self.folders else sorted(self.folders, key=str.casefold)[0])
        self.load()
        if hasattr(studio.studio, '_style_plain_widgets'):
            studio.studio._style_plain_widgets(self)

    def load(self):
        query = self.query.get().strip().casefold()
        seen, files = set(), []
        for folder in self.folders.get(self.folder.get(), []):
            for path in sorted(folder.iterdir()):
                if path.suffix.lower() in ('.dds', '.tga', '.png') and path.name.casefold() not in seen and query in path.name.casefold():
                    seen.add(path.name.casefold())
                    files.append(path)
        self.files, self.page = files, 0
        self.show()

    def turn(self, step):
        pages = max(1, -(-len(self.files) // self.PAGE))
        self.page = (self.page + step) % pages
        self.show()

    def show(self):
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.images.clear()
        pages = max(1, -(-len(self.files) // self.PAGE))
        self.page_label.set(f'{self.page + 1} / {pages} ページ（{len(self.files)}件）')
        if not self.files:
            ttk.Label(self.grid_frame, text='肖像がありません。HOI4本体が見つからない場合は「画像ファイルから作る…」を使ってください。').grid(row=0, column=0, columnspan=self.COLUMNS, pady=40)
            return
        for index, path in enumerate(self.files[self.page * self.PAGE:(self.page + 1) * self.PAGE]):
            cell = ttk.Frame(self.grid_frame, padding=3)
            cell.grid(row=index // self.COLUMNS, column=index % self.COLUMNS, sticky='n', padx=2, pady=2)
            image = self.studio.load_image(path, (104, 140), self)
            self.images.append(image)
            picture = ttk.Label(cell, image=image, text='' if image else '表示不可')
            picture.pack()
            name = re.sub(r'(?i)^portrait_', '', path.stem)
            caption = ttk.Label(cell, text=name, wraplength=120, justify='center', font=('Segoe UI', 7))
            caption.pack()
            for widget in (cell, picture, caption):
                widget.bind('<Button-1>', lambda _e, p=path: self.choose(p))

    def choose(self, path):
        relative = 'gfx/leaders/' + path.parent.name + '/' + path.name
        self.studio.variables['portrait_large'].set(relative)
        self.studio.studio.set_status(f'肖像を設定しました: {relative}')
        self.destroy()

    def from_file(self):
        if self.studio.portrait_from_file(parent=self):
            self.destroy()


class BatchDialog(tk.Toplevel):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.title('キャラクターをまとめて追加')
        self.geometry('560x520')
        self.transient(studio.winfo_toplevel())
        body = ttk.Frame(self, padding=14)
        body.pack(fill='both', expand=True)
        ttk.Label(body, wraplength=520, text='名前を1行に1人ずつ入力（貼り付け）してください。行ごとに役職を変える場合は「名前, 役職」と書きます（例：山田太郎, 提督）。'
                  'IDと能力は自動で決まり、追加後に1人ずつ調整できます。').pack(anchor='w')
        row = ttk.Frame(body)
        row.pack(fill='x', pady=8)
        ttk.Label(row, text='役職').pack(side='left')
        self.role = ttk.Combobox(row, state='readonly', values=ROLES, width=10)
        self.role.set(studio.quick_role.get())
        self.role.pack(side='left', padx=(4, 12))
        ttk.Label(row, text='国タグ').pack(side='left')
        self.tag = ttk.Entry(row, width=6)
        self.tag.insert(0, studio.quick_tag.get())
        self.tag.pack(side='left', padx=(4, 12))
        ttk.Label(row, text='強さ').pack(side='left')
        self.level = ttk.Combobox(row, state='readonly', values=[*PRESETS, 'ランダム'], width=8)
        self.level.set(studio.quick_level.get())
        self.level.pack(side='left', padx=4)
        self.text = tk.Text(body, height=14, font=('Yu Gothic UI', 10))
        self.text.pack(fill='both', expand=True)
        foot = ttk.Frame(body)
        foot.pack(fill='x', pady=(10, 0))
        ttk.Button(foot, text='まとめて追加', command=self.accept, style='Accent.TButton').pack(side='right')
        ttk.Button(foot, text='キャンセル', command=self.destroy).pack(side='right', padx=6)
        self.text.focus_set()
        if hasattr(studio.studio, '_style_plain_widgets'):
            studio.studio._style_plain_widgets(self)

    def accept(self):
        try:
            added = self.studio.add_batch(self.text.get('1.0', 'end-1c'), self.role.get(), self.tag.get(), self.level.get())
        except ValueError as exc:
            messagebox.showerror('まとめて追加', str(exc), parent=self)
            return
        if added:
            self.destroy()


class CharacterStudio(CharacterEditor):
    def __init__(self, parent, studio):
        ttk.Frame.__init__(self, parent)
        self.studio = studio
        self.items, self.editing_id = [], None
        self.variables, self.field_widgets, self.visible_indices, self.leader_installations = {}, {}, [], {}
        self.portrait_sources = {}      # 'gfx/leaders/TAG/x.dds' -> image file chosen by the user
        self.export_root = None
        self._loading = self._refreshing = False
        self._preview_job = self._commit_job = None
        self._image_cache, self._sprites = {}, None
        self._card_image = None
        self.catalog = {'ideologies': [], 'traits': {}, 'names': {}, 'skipped': []}
        self.rng = random.Random()
        self.listing = tk.Listbox(self)  # not shown: the inherited theme code still styles the old list widget
        default_tag = str(getattr(studio, 'country_data', {}).get('tag', '') or core.CHARACTER_DEFAULTS['tag']).upper()

        # --- Quick add -----------------------------------------------------------------------
        quick = ttk.LabelFrame(self, text=' クイック追加（名前を入れて Enter） ', padding=8)
        quick.pack(fill='x', padx=8, pady=(6, 4))
        self.quick_name = ttk.Entry(quick, width=24)
        self.quick_role = ttk.Combobox(quick, state='readonly', values=ROLES, width=10)
        self.quick_role.set('将軍')
        self.quick_tag = ttk.Entry(quick, width=6)
        self.quick_tag.insert(0, default_tag)
        self.quick_level = ttk.Combobox(quick, state='readonly', values=[*PRESETS, 'ランダム'], width=8)
        self.quick_level.set('標準')
        for label, widget in (('名前', self.quick_name), ('役職', self.quick_role), ('国タグ', self.quick_tag), ('強さ', self.quick_level)):
            ttk.Label(quick, text=label).pack(side='left', padx=(0, 4))
            widget.pack(side='left', padx=(0, 10))
        ttk.Button(quick, text='＋ 追加', command=self.quick_add, style='Accent.TButton').pack(side='left')
        ttk.Button(quick, text='まとめて追加…', command=lambda: BatchDialog(self)).pack(side='left', padx=6)
        ttk.Button(quick, text='既存キャラクターから…', command=self.import_template).pack(side='left')
        self.export_button = ttk.Button(quick, text='Modへ出力', command=self.export_all, style='RemakePrimary.TButton')
        self.export_button.pack(side='right')
        ttk.Button(quick, text='出力先…', command=self.choose_export_root).pack(side='right', padx=6)
        for widget in (self.quick_name, self.quick_tag):
            widget.bind('<Return>', lambda _e: (self.quick_add(), 'break')[1])

        split = ttk.PanedWindow(self, orient='horizontal')
        split.pack(fill='both', expand=True, padx=8)

        # --- List ------------------------------------------------------------------------------
        left = ttk.Frame(split, width=370)
        split.add(left, weight=0)
        filters = ttk.Frame(left)
        filters.pack(fill='x', pady=(4, 6))
        self.search = tk.StringVar()
        ttk.Entry(filters, textvariable=self.search).pack(side='left', fill='x', expand=True)
        self.role_filter = ttk.Combobox(filters, state='readonly', values=['すべての役職', *ROLES], width=11)
        self.role_filter.set('すべての役職')
        self.role_filter.pack(side='left', padx=(6, 0))
        self.role_filter.bind('<<ComboboxSelected>>', lambda _e: self.refresh())
        frame = ttk.Frame(left)
        frame.pack(fill='both', expand=True)
        self.table = ttk.Treeview(frame, columns=('role', 'name', 'tag', 'info'), show='headings', selectmode='extended')
        for key, title, width in (('role', '役職', 96), ('name', '名前', 120), ('tag', '国', 40), ('info', '能力・枠', 96)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=30, stretch=key == 'name')
        bar = ttk.Scrollbar(frame, command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.bind('<<TreeviewSelect>>', self.select)
        self.table.bind('<Delete>', lambda _e: self.remove())
        actions = ttk.Frame(left)
        actions.pack(fill='x', pady=6)
        for text, command in (('複製', self.duplicate), ('削除', self.remove)):
            ttk.Button(actions, text=text, command=command).pack(side='left', padx=(0, 5))
        self.list_count = tk.StringVar()
        ttk.Label(left, textvariable=self.list_count, style='RemakeMuted.TLabel', wraplength=310).pack(anchor='w')

        # --- Form ------------------------------------------------------------------------------
        center = ttk.Frame(split, padding=(10, 0, 0, 0))
        split.add(center, weight=1)
        self.summary = tk.StringVar()
        ttk.Label(center, textvariable=self.summary, style='RemakeCardTitle.TLabel', wraplength=520).pack(anchor='w', pady=(4, 2))
        self.edit_status = tk.StringVar()
        self.validation_status = tk.StringVar(value='編集した内容は自動で反映されます。')
        ttk.Label(center, textvariable=self.validation_status, style='RemakeMuted.TLabel', wraplength=520).pack(anchor='w', pady=(0, 6))
        self.empty = ttk.Label(center, text='上の「クイック追加」に名前を入れて Enter を押すと、キャラクターを追加できます。', wraplength=480, padding=30)
        holder = self.form_holder = ttk.Frame(center)
        self.canvas = tk.Canvas(holder, highlightthickness=0)
        scroll = ttk.Scrollbar(holder, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.canvas.pack(fill='both', expand=True)
        form = ttk.Frame(self.canvas, padding=(2, 2, 10, 10))
        window = self.canvas.create_window(0, 0, window=form, anchor='nw')
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(window, width=e.width))
        form.bind('<Configure>', lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        for key, value in core.CHARACTER_DEFAULTS.items():
            self.variables[key] = tk.StringVar(value=value)
        self.sections = {}

        def section(key, title):
            box = self.sections[key] = ttk.LabelFrame(form, text=f' {title} ', padding=8)
            box.columnconfigure(1, weight=1)
            box.columnconfigure(3, weight=1)
            return box

        def field(box, row, column, key, label, choices=None, width=None, editable=False):
            ttk.Label(box, text=label).grid(row=row, column=column * 2, sticky='w', padx=(0, 6), pady=3)
            if choices is not None:
                widget = ttk.Combobox(box, textvariable=self.variables[key], values=choices, state='normal' if editable else 'readonly', width=width or 16)
            else:
                widget = ttk.Entry(box, textvariable=self.variables[key], width=width or 16)
            widget.grid(row=row, column=column * 2 + 1, sticky='ew', padx=(0, 12), pady=3)
            self.field_widgets[key] = widget
            return widget

        def japanese_choices(widget, key, labels):
            """Show `labels` (ID -> Japanese) in the combobox while the variable keeps the ID."""
            return localise_combobox(widget, labels)

        basic = section('basic', '基本')
        field(basic, 0, 0, 'name', '名前')
        field(basic, 0, 1, 'role', '役職', ROLES)
        field(basic, 1, 0, 'tag', '国タグ', width=8)
        japanese_choices(field(basic, 1, 1, 'gender', '性別', ['male', 'female']), 'gender', {'male': '男性', 'female': '女性'})
        field(basic, 2, 0, 'id', 'ID')
        ttk.Button(basic, text='IDを作り直す', command=self.generate_id).grid(row=2, column=2, columnspan=2, sticky='w')

        leader = section('leader', '国家指導者')
        japanese_choices(field(leader, 0, 0, 'ideology', 'イデオロギー', ['conservatism', 'liberalism', 'socialism', 'marxism', 'leninism', 'stalinism', 'nazism', 'fascism_ideology', 'despotism', 'oligarchism'], width=24, editable=True), 'ideology', SUB_IDEOLOGIES)
        field(leader, 0, 1, 'expire', '失効日', width=12)
        ttk.Button(leader, text='この指導者を国の指導者に就任させる…', command=lambda: self.install(promote=True)).grid(row=1, column=0, columnspan=4, sticky='w', pady=(6, 0))

        advisor = section('advisor', '顧問')
        japanese_choices(field(advisor, 0, 0, 'slot', '顧問の枠', list(SLOT_LABELS), width=28), 'slot', SLOT_LABELS)
        field(advisor, 0, 1, 'cost', '政治力コスト', width=8)
        self.ledger_box = japanese_choices(field(advisor, 1, 0, 'ledger', '軍種（ledger）', ['', 'army', 'navy', 'air'], width=28), 'ledger', LEDGER_LABELS)
        self.slot_hint = ttk.Label(advisor, text='', style='RemakeMuted.TLabel')
        self.slot_hint.grid(row=2, column=0, columnspan=4, sticky='w')

        military = section('military', '能力（1～10）')
        self.stat_widgets = {}
        for index, key in enumerate(('skill', 'attack_skill', 'defense_skill', 'planning_skill', 'logistics_skill', 'maneuvering_skill', 'coordination_skill')):
            label = ttk.Label(military, text=STAT_LABELS[key])
            spin = ttk.Spinbox(military, from_=1, to=10, width=5, textvariable=self.variables[key])
            self.stat_widgets[key] = (label, spin)
            self.field_widgets[key] = spin
        for column in (1, 3):
            military.columnconfigure(column, weight=0)
        presets = self.preset_row = ttk.Frame(military)
        ttk.Label(presets, text='プリセット').pack(side='left', padx=(0, 6))
        for name in (*PRESETS, 'ランダム'):
            ttk.Button(presets, text=name, width=6, command=lambda n=name: self.apply_preset(n)).pack(side='left', padx=(0, 3))
        self.level_button = ttk.Button(military, text='総合を能力から計算', command=self.sync_level)

        traits = section('traits', '特性')
        row = ttk.Frame(traits)
        row.grid(row=0, column=0, columnspan=4, sticky='ew')
        self.trait_choice = ttk.Combobox(row, values=core.CHARACTER_FALLBACK_TRAITS['将軍'],
                                         postcommand=lambda: self.show_trait_choices())
        localise_combobox(self.trait_choice, {})
        self.trait_choice.pack(side='left', fill='x', expand=True)
        self.trait_choice.bind('<Return>', lambda _e: (self.add_trait(), 'break')[1])
        ttk.Button(row, text='追加', command=self.add_trait).pack(side='left', padx=5)
        ttk.Button(row, text='特性を検索…', command=lambda: core.CharacterTraitDialog(self)).pack(side='left')
        self.trait_chips = ttk.Frame(traits)
        self.trait_chips.grid(row=1, column=0, columnspan=4, sticky='ew', pady=(6, 0))
        self.catalog_status = tk.StringVar(value='')
        ttk.Label(traits, textvariable=self.catalog_status, style='RemakeMuted.TLabel', wraplength=480).grid(row=2, column=0, columnspan=4, sticky='w', pady=(4, 0))
        self.catalog_button = ttk.Button(traits, text='本体の候補を読み込む…', command=self.load_catalog)

        portrait = section('portrait', '肖像')
        field(portrait, 0, 0, 'portrait_large', '肖像（大）')
        field(portrait, 1, 0, 'portrait_small', '肖像（小・任意）')
        buttons = ttk.Frame(portrait)
        buttons.grid(row=2, column=0, columnspan=4, sticky='w', pady=(4, 0))
        ttk.Button(buttons, text='一覧から選ぶ…', command=lambda: PortraitPicker(self)).pack(side='left', padx=(0, 5))
        ttk.Button(buttons, text='画像ファイルから作る…', command=self.portrait_from_file).pack(side='left')
        ttk.Label(portrait, text='画像ファイルから作った肖像は、「Modへ出力」のときにModの gfx/leaders へ保存します。', style='RemakeMuted.TLabel', wraplength=480).grid(row=3, column=0, columnspan=4, sticky='w', pady=(4, 0))

        # --- Preview card ----------------------------------------------------------------------
        right = ttk.Frame(split, padding=(10, 0, 0, 0))
        split.add(right, weight=0)
        ttk.Label(right, text='プレビュー', style='RemakeCardTitle.TLabel', padding=(0, 4)).pack(anchor='w')
        self.card = tk.Canvas(right, width=260, height=470, highlightthickness=0, background='#1b1a16')
        self.card.pack(fill='both', expand=True)
        self.card.bind('<Configure>', lambda _e: self.draw_card())
        self.deployment_status = tk.StringVar(value='「Modへ出力」で、定義・翻訳・肖像の保存と国家ファイルへの登録をまとめて行います。')
        ttk.Label(right, textvariable=self.deployment_status, style='RemakeMuted.TLabel', wraplength=250).pack(anchor='w', pady=6)
        ttk.Button(right, text='出力コードを確認', command=self.preview).pack(fill='x')

        self.search.trace_add('write', lambda *_: self.refresh())
        for key, var in self.variables.items():
            var.trace_add('write', lambda *_a, k=key: self.on_change(k))
        self.bind('<Map>', self._first_show, add='+')
        self.sync_role()
        self.refresh()
        self.show_form()

    # --- Small helpers -------------------------------------------------------------------------

    def _first_show(self, _event=None):
        if getattr(self, '_catalog_started', False):
            return
        self._catalog_started = True
        game = core.find_hoi4_install()
        if not game:
            self.catalog_status.set('HOI4本体が見つからないため、特性は代表的な候補だけを表示します。')
            self.catalog_button.grid(row=3, column=0, columnspan=4, sticky='w', pady=(4, 0))
            return
        self.catalog_status.set('本体の特性を読み込んでいます…')
        result = queue.Queue()

        def load():
            try:
                result.put(core.character_catalog_details(game))
            except Exception:  # the fallback candidates stay usable
                result.put(None)
        threading.Thread(target=load, daemon=True).start()

        def poll():
            try:
                catalog = result.get_nowait()
            except queue.Empty:
                self.after(120, poll)
                return
            if catalog:
                self.catalog = catalog
                localise_combobox(self.field_widgets['ideology'], self.ideology_names(catalog['ideologies']), catalog['ideologies'])
                self.show_trait_choices()
                self.catalog_status.set(f'本体の特性 {len(catalog["traits"])}件を読み込みました。日本語名でも検索できます。')
                self.draw_chips()
                self.draw_card()
            else:
                self.catalog_status.set('本体の特性を読み込めませんでした。代表的な候補を表示します。')
        self.after(120, poll)

    def index_of(self, character_id):
        return next((i for i, row in enumerate(self.items) if row['id'] == character_id), None)

    def current(self):
        index = self.index_of(self.editing_id) if self.editing_id else None
        return self.items[index] if index is not None else None

    def show_form(self):
        if self.current() is None:
            self.form_holder.pack_forget()
            self.empty.pack(fill='x')
        else:
            self.empty.pack_forget()
            self.form_holder.pack(fill='both', expand=True)
        self.update_summary()
        self.draw_chips()
        self.draw_card()

    def update_summary(self):
        row = self.current()
        if row is None:
            self.summary.set('キャラクターを追加・選択してください')
            return
        family = ideology_family(row['ideology']) if row['role'] == '国家指導者' else None
        self.summary.set(f'{ROLE_GLYPH[row["role"]]} {row["name"]}  ·  {row["role"]}  ·  {row["tag"]}' + (f'  ·  {PARTY_LABELS[family]}系' if family else ''))

    def ideology_label(self, ideology):
        """「保守主義（conservatism）」 for a sub-ideology ID."""
        if not hasattr(self, '_ideology_labels'):
            self._ideology_labels = self.ideology_names(SUB_IDEOLOGIES)
        if ideology not in self._ideology_labels:
            self._ideology_labels.update(self.ideology_names([ideology]))
        name = self._ideology_labels.get(ideology)
        return f'{name}（{ideology}）' if name else ideology

    # --- Editing (auto-applied) ----------------------------------------------------------------

    def show_trait_choices(self):
        """Trait candidates for the role, shown with their Japanese names."""
        values = self.trait_candidates()
        localise_combobox(self.trait_choice, {key: self.catalog['names'][key] for key in values if self.catalog['names'].get(key)}, values)

    def ideology_names(self, ids):
        """Japanese names of sub-ideologies: the game's localisation, else the built-in list."""
        game = core.find_hoi4_install()
        names = dict(SUB_IDEOLOGIES)
        if game:
            from tech_picker import localised
            names.update({key: name for key in ids for name in [localised(game, (key,))] if name})
        return {key: name for key, name in names.items() if key in ids or key in SUB_IDEOLOGIES}

    def project_traits(self):
        """Advisor traits made on the 政治顧問の特性 screen: id -> name."""
        builder = getattr(self.studio, 'advisor_trait_builder', None)
        if builder is None:
            return {}
        return {item['id']: item['name'] for item in builder.snapshot()['items'] if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', item['id'])}

    def trait_candidates(self, query=''):
        """The game's traits for the role; advisors also get this project's own traits, listed first."""
        values = super().trait_candidates(query)
        if self.variables['role'].get() != '顧問':
            return values
        own = self.project_traits()
        self.catalog['names'].update({key: name for key, name in own.items() if name})
        words = query.strip().casefold()
        return [key for key, name in own.items() if words in (key + ' ' + name).casefold()] + [key for key in values if key not in own]

    def sync_role(self):
        role = self.variables['role'].get()
        for frame in self.sections.values():
            frame.pack_forget()
        for key in ('basic', {'国家指導者': 'leader', '顧問': 'advisor'}.get(role, 'military'), 'traits', 'portrait'):
            self.sections[key].pack(fill='x', pady=(0, 10))
        shown = ('skill', *stats_for(role))
        for label, spin in self.stat_widgets.values():
            label.grid_forget(); spin.grid_forget()
        for index, key in enumerate(shown):
            label, spin = self.stat_widgets[key]
            label.grid(row=index // 3, column=index % 3 * 2, sticky='e', padx=(0, 4), pady=3)
            spin.grid(row=index // 3, column=index % 3 * 2 + 1, sticky='w', padx=(0, 14), pady=3)
        self.preset_row.grid(row=2, column=0, columnspan=6, sticky='w', pady=(6, 0))
        self.level_button.grid(row=3, column=0, columnspan=6, sticky='w', pady=(4, 0))
        slot = self.variables['slot'].get()
        fixed = core.ADVISOR_LEDGERS.get(slot)
        self.ledger_box.configure(state='disabled' if fixed or slot == 'political_advisor' else 'readonly')
        ledger = core.advisor_ledger({'slot': slot, 'ledger': self.variables['ledger'].get()})
        self.slot_hint.configure(text='枠: ' + SLOT_LABELS.get(slot, '') + ('　軍種: ' + LEDGER_LABELS.get(ledger, ledger) + ('（自動）' if fixed else '') if ledger else ''))
        self.show_trait_choices()

    def on_change(self, key=None):
        if self._loading:
            return
        if key in ('role', 'slot', 'ledger'):
            self.sync_role()
        if key == 'traits':
            self.draw_chips()
        if self._commit_job:
            self.after_cancel(self._commit_job)
        self._commit_job = self.after(350, self.commit)

    def commit(self):
        """Apply the form to the selected character when it is valid."""
        if self._commit_job:
            self.after_cancel(self._commit_job)
        self._commit_job = None
        index = self.index_of(self.editing_id) if self.editing_id else None
        if index is None:
            return True
        row = core.normalise_character(self.draft())
        previous = self.items[index]
        if row == previous:
            return True
        trial = self.items[:index] + [row] + self.items[index + 1:]
        try:
            core.build_character_files(trial)
        except ValueError as exc:
            self.validation_status.set(f'まだ反映していません：{exc}')
            return False
        self.items[index] = row
        self.editing_id = row['id']
        for tag, cid in list(self.leader_installations.items()):
            if cid == previous['id']:
                del self.leader_installations[tag]
                if row['role'] == '国家指導者':
                    self.leader_installations[row['tag']] = row['id']
        self.validation_status.set('反映しました。')
        self.refresh()
        self.update_summary()
        self.draw_card()
        return True

    def is_dirty(self):
        self.commit()
        return False

    def reload_current(self):
        row = self.current()
        if row is not None:
            self.load_draft(row)
        self.show_form()

    def load_draft(self, row):
        self._loading = True
        try:
            for key, var in self.variables.items():
                var.set(row.get(key, core.CHARACTER_DEFAULTS[key]))
        finally:
            self._loading = False
        self.sync_role()
        self.draw_chips()

    def reset_draft(self):
        self.editing_id = None
        self.load_draft(core.CHARACTER_DEFAULTS)
        self.show_form()

    def new(self):
        self.quick_name.focus_set()

    def generate_id(self):
        row = self.current()
        if row is None:
            return
        used = {r['id'] for r in self.items if r['id'] != row['id']}
        fresh = make_character(self.variables['name'].get() or row['name'], self.variables['role'].get(), self.variables['tag'].get() or row['tag'], used_ids=used)
        self.variables['id'].set(fresh['id'])

    def apply_preset(self, name):
        role = self.variables['role'].get()
        level = self.rng.choice((1, 2, 2, 3, 3, 4)) if name == 'ランダム' else PRESETS[name]
        values = skill_spread(level, self.rng if name == 'ランダム' else None)
        self._loading = True
        try:
            self.variables['skill'].set(str(level))
            for key, value in zip(stats_for(role), values):
                self.variables[key].set(str(value))
        finally:
            self._loading = False
        self.on_change()

    def sync_level(self):
        try:
            values = [int(self.variables[key].get()) for key in stats_for(self.variables['role'].get())]
        except ValueError:
            return
        self.variables['skill'].set(str(level_from_stats(values)))

    def draw_chips(self):
        for child in self.trait_chips.winfo_children():
            child.destroy()
        traits = [t for t in re.split(r'[\s,]+', self.variables['traits'].get().strip()) if t]
        if not traits:
            ttk.Label(self.trait_chips, text='特性はありません。上の欄から追加できます。', style='RemakeMuted.TLabel').pack(anchor='w')
            return
        for index, trait in enumerate(traits):
            label = self.catalog['names'].get(trait, trait)
            ttk.Button(self.trait_chips, text=f'{label}  ×', command=lambda t=trait: self.remove_trait(t)).grid(row=index // 3, column=index % 3, sticky='w', padx=(0, 4), pady=2)

    def remove_trait(self, trait):
        traits = [t for t in re.split(r'[\s,]+', self.variables['traits'].get().strip()) if t and t != trait]
        self.variables['traits'].set(' '.join(traits))

    # --- List ----------------------------------------------------------------------------------

    def _info(self, row):
        if row['role'] in ('将軍', '元帥', '提督'):
            return f"Lv{row['skill']}  " + '/'.join(row[key] for key in stats_for(row['role']))
        if row['role'] == '顧問':
            return SLOT_LABELS.get(row['slot'], row['slot'])
        return self.ideology_label(row['ideology'])

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        try:
            query = self.search.get().casefold().strip()
            role = self.role_filter.get()
            self.visible_indices = [i for i, row in enumerate(self.items)
                                    if query in ' '.join((row['name'], row['id'], row['role'], row['tag'])).casefold()
                                    and (role == 'すべての役職' or row['role'] == role)]
            selected = set(self.table.selection())
            self.table.delete(*self.table.get_children())
            for index in self.visible_indices:
                row = self.items[index]
                self.table.insert('', 'end', iid=str(index), values=(f'{ROLE_GLYPH[row["role"]]} {row["role"]}', row['name'], row['tag'], self._info(row)))
            current = self.index_of(self.editing_id) if self.editing_id else None
            keep = [iid for iid in selected if self.table.exists(iid)]
            if current is not None and self.table.exists(str(current)) and str(current) not in keep:
                keep.append(str(current))
            if keep:
                self.table.selection_set(keep)
            counts = {r: sum(1 for row in self.items if row['role'] == r) for r in ROLES}
            self.list_count.set(f'全{len(self.items)}人（表示 {len(self.visible_indices)}人）　' + '　'.join(f'{ROLE_GLYPH[r]}{n}' for r, n in counts.items() if n))
            self.export_button.configure(text=f'Modへ出力（{len(self.items)}人）' if self.items else 'Modへ出力')
        finally:
            self._refreshing = False

    def select(self, _event=None):
        if self._refreshing:
            return
        chosen = self.table.selection()
        if not chosen:
            return
        focus = self.table.focus() if self.table.focus() in chosen else chosen[0]
        index = int(focus)
        if index >= len(self.items) or self.items[index]['id'] == self.editing_id:
            return
        if not self.commit():
            self.validation_status.set('入力に不備があったため、直前の変更は反映していません。')
        self.editing_id = self.items[index]['id']
        self.load_draft(self.items[index])
        self.show_form()

    def select_id(self, character_id):
        index = self.index_of(character_id)
        if index is None:
            return False
        self.commit()
        self.editing_id = character_id
        self.load_draft(self.items[index])
        self.search.set('')
        self.role_filter.set('すべての役職')
        self.refresh()
        self.table.selection_set(str(index))
        self.table.see(str(index))
        self.show_form()
        return True

    # --- Adding and removing -------------------------------------------------------------------

    def insert(self, row, select=True):
        row = core.normalise_character(row)
        core.build_character_files(self.items + [row])   # raises ValueError with a readable message
        self.items.append(row)
        if select:
            self.select_id(row['id'])
        else:
            self.refresh()
        return row

    def _level(self, label):
        return self.rng.choice((1, 2, 2, 3, 3, 4)) if label == 'ランダム' else PRESETS.get(label, 2)

    def quick_add(self):
        name = self.quick_name.get().strip()
        if not name:
            self.validation_status.set('名前を入力してから Enter を押してください。')
            self.quick_name.focus_set()
            return None
        self.commit()
        label = self.quick_level.get()
        try:
            row = make_character(name, self.quick_role.get(), self.quick_tag.get(), self._level(label), {r['id'] for r in self.items},
                                 self.rng if label == 'ランダム' else None)
            row = self.insert(row)
        except ValueError as exc:
            messagebox.showerror('キャラクターの追加', str(exc), parent=self)
            return None
        self.quick_name.delete(0, 'end')
        self.quick_name.focus_set()
        self.studio.set_status(f'{row["role"]}「{row["name"]}」を追加しました（ID {row["id"]}）。続けて名前を入力できます。')
        return row

    def add_batch(self, text, role, tag, level_label):
        names = parse_batch(text, role)
        if not names:
            raise ValueError('名前を1行に1人ずつ入力してください。')
        self.commit()
        used = {r['id'] for r in self.items}
        rows = []
        for name, line_role in names:
            row = make_character(name, line_role, tag, self._level(level_label), used, self.rng if level_label == 'ランダム' else None)
            used.add(row['id'])
            rows.append(row)
        core.build_character_files(self.items + rows)
        self.items.extend(rows)
        self.select_id(rows[0]['id'])
        self.studio.set_status(f'{len(rows)}人をまとめて追加しました。')
        return rows

    def duplicate(self):
        row = self.current()
        if row is None:
            return None
        self.commit()
        clone = copy.deepcopy(self.current())
        clone['id'] = self.unique_id(clone['id'] + '_copy')
        clone['name'] += '（コピー）'
        try:
            return self.insert(clone)
        except ValueError as exc:
            messagebox.showerror('複製', str(exc), parent=self)
            return None

    def remove(self):
        chosen = sorted((int(i) for i in self.table.selection()), reverse=True)
        if not chosen:
            return False
        names = '、'.join(self.items[i]['name'] for i in sorted(chosen)[:5]) + (' ほか' if len(chosen) > 5 else '')
        if not messagebox.askyesno('削除', f'{len(chosen)}人（{names}）を一覧から削除しますか？', parent=self):
            return False
        removed = {self.items[i]['id'] for i in chosen}
        if self.editing_id not in removed:
            self.commit()   # keep what was just typed for the character that stays open
        elif self._commit_job:
            self.after_cancel(self._commit_job)
            self._commit_job = None
        chosen = sorted((i for i, row in enumerate(self.items) if row['id'] in removed), reverse=True)
        for index in chosen:
            del self.items[index]
        ids = {r['id'] for r in self.items}
        self.leader_installations = {tag: cid for tag, cid in self.leader_installations.items() if cid in ids}
        if self.editing_id not in ids:
            self.editing_id = self.items[min(chosen[-1], len(self.items) - 1)]['id'] if self.items else None
            self.load_draft(self.current() or core.CHARACTER_DEFAULTS)
        self.table.selection_set(())
        self.refresh()
        self.show_form()
        return True

    def import_template(self):
        path = filedialog.askopenfilename(title='元にする common/characters のTXTを選択', filetypes=[('HOI4キャラクター', '*.txt'), ('すべて', '*.*')], parent=self)
        if not path:
            return None
        try:
            source = Path(path).read_text(encoding='utf-8-sig')
            rows = core.character_template_rows(source, default_tag=self.quick_tag.get())
            root = next((p for p in Path(path).resolve().parents if (p / 'common/characters').is_dir()), None)
            if root:
                names = core.read_character_localisation(root, {r['name'] for r in rows})
                for row in rows:
                    row['name'] = names.get(row['name'], row['name'])
            dialog = core.CharacterTemplateDialog(self, rows)
            self.wait_window(dialog)
            row = dialog.result
            if row is None:
                return None
            row['id'] = self.unique_id(row['id'] + '_copy', extra=(r['id'] for r in rows))
            return self.insert(row)
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror('テンプレート読込', str(exc), parent=self)
            return None

    # --- Project data ----------------------------------------------------------------------------

    def snapshot(self):
        self.commit()
        data = dict(items=copy.deepcopy(self.items), draft=dict(self.current() or core.CHARACTER_DEFAULTS), editing_id=self.editing_id,
                    leader_installations=dict(self.leader_installations), portrait_sources=dict(self.portrait_sources),
                    export_root=str(self.export_root or ''))
        return data

    def restore(self, data):
        core.validate_character_state(data)
        if self._commit_job:
            self.after_cancel(self._commit_job)
            self._commit_job = None
        self.items = [core.normalise_character(r) for r in copy.deepcopy(data.get('items', []))]
        self.leader_installations = dict(data.get('leader_installations', {}))
        sources = data.get('portrait_sources', {})
        self.portrait_sources = {k: v for k, v in sources.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(sources, dict) else {}
        root = data.get('export_root') if isinstance(data.get('export_root'), str) else ''
        self.export_root = Path(root) if root else None
        self.editing_id = data.get('editing_id') if self.index_of(data.get('editing_id')) is not None else (self.items[0]['id'] if self.items else None)
        self.load_draft(self.current() or core.CHARACTER_DEFAULTS)
        self.refresh()
        self.show_form()

    def preview_rows(self):
        self.commit()
        if not self.items:
            raise ValueError('キャラクターを追加してください。')
        return copy.deepcopy(self.items)

    def output(self):
        self.commit()
        if not self.items:
            raise ValueError('先にキャラクターを追加してください。')
        return core.build_character_files(self.items)

    # --- Portraits ---------------------------------------------------------------------------------

    def portrait_roots(self):
        roots = [r for r in (getattr(self.studio, 'workspace_root', None), self.export_root, core.find_hoi4_install()) if r]
        return list(dict.fromkeys(str(r) for r in roots))

    def load_image(self, path, size, master):
        key = (str(path), size)
        if key not in self._image_cache:
            try:
                from PIL import Image, ImageTk
                with Image.open(path) as source:
                    picture = source.convert('RGB')
                picture.thumbnail(size)
                self._image_cache[key] = ImageTk.PhotoImage(picture, master=master)
            except (OSError, ValueError, ImportError):
                self._image_cache[key] = None
        return self._image_cache[key]

    def resolve_portrait(self, value):
        """File behind a portrait value (path or GFX sprite), or None."""
        value = value.strip()
        if not value:
            return None
        if value in self.portrait_sources and Path(self.portrait_sources[value]).is_file():
            return Path(self.portrait_sources[value])
        relative = value
        if not value.lower().startswith('gfx/'):
            if self._sprites is None:  # sprite names: read only the portrait definition files, once
                self._sprites = {}
                for root in self.portrait_roots():
                    for path in sorted((Path(root) / 'interface').glob('*portrait*.gfx')):
                        try:
                            text = path.read_text(encoding='utf-8-sig', errors='replace')
                        except OSError:
                            continue
                        for block in re.finditer(r'spriteType\s*=\s*\{(.*?)\}', text, re.IGNORECASE | re.DOTALL):
                            name = re.search(r'\bname\s*=\s*"?([A-Za-z0-9_.\-]+)', block[1])
                            texture = re.search(r'texturefile\s*=\s*"([^"]+)"', block[1], re.IGNORECASE)
                            if name and texture:
                                self._sprites.setdefault(name[1], texture[1].replace('\\', '/'))
            relative = self._sprites.get(value)
            if not relative:
                return None
        for root in self.portrait_roots():
            candidate = Path(root) / relative
            if candidate.is_file():
                return candidate
        return None

    def portrait_from_file(self, parent=None):
        row = self.current()
        if row is None:
            return False
        path = filedialog.askopenfilename(parent=parent or self, title='肖像にする画像を選択', filetypes=[('画像', '*.png *.jpg *.jpeg *.bmp *.webp *.dds *.tga'), ('すべて', '*.*')])
        if not path:
            return False
        return self.set_portrait_source(path)

    def set_portrait_source(self, path):
        row = self.current()
        if row is None:
            return False
        try:
            from PIL import Image
            with Image.open(path) as picture:
                picture.verify()
        except Exception as exc:
            messagebox.showerror('肖像', f'画像を読み込めませんでした。\n{exc}', parent=self)
            return False
        relative = f"gfx/leaders/{row['tag']}/Portrait_{row['id']}.dds"
        self.portrait_sources[relative] = str(path)
        self._image_cache = {k: v for k, v in self._image_cache.items() if k[0] != str(path)}
        self.variables['portrait_large'].set(relative)
        self.commit()
        self.draw_card()
        self.studio.set_status(f'肖像を設定しました。「Modへ出力」で {relative} として保存します。')
        return True

    def draw_card(self):
        canvas = self.card
        canvas.delete('all')
        row = self.current()
        width = max(canvas.winfo_width(), 240)
        gold, paper, ink = '#8a6a2c', '#d9ccaa', '#2d2618'
        if row is None:
            canvas.create_text(width / 2, 120, text='キャラクターを選ぶと\nここに表示します。', fill='#bdb6a0', justify='center')
            return
        canvas.create_rectangle(8, 8, width - 8, 262, fill='#24231d', outline=gold)
        path = self.resolve_portrait(self.variables['portrait_large'].get())
        self._card_image = self.load_image(path, (156, 210), canvas) if path else None
        if self._card_image:
            canvas.create_image(width / 2, 22, anchor='n', image=self._card_image)
        else:
            canvas.create_rectangle(width / 2 - 78, 22, width / 2 + 78, 232, outline=gold, dash=(3, 3))
            canvas.create_text(width / 2, 127, text='肖像なし' if not self.variables['portrait_large'].get().strip() else '肖像を表示できません\n（ゲーム内では表示される\n場合があります）', fill='#bdb6a0', justify='center', font=('Yu Gothic UI', 8))
        canvas.create_text(width / 2, 247, text=f'{ROLE_GLYPH[row["role"]]} {row["role"]} ・ {row["tag"]}', fill='#d4a84a', font=('Yu Gothic UI', 9, 'bold'))
        canvas.create_rectangle(8, 268, width - 8, 300, fill='#2b2a24', outline=gold)
        canvas.create_text(width / 2, 284, text=row['name'], fill='#f0e6c8', font=('Yu Gothic UI', 11, 'bold'), width=width - 30)
        y = 310
        body = canvas.create_rectangle(8, 304, width - 8, 460, fill=paper, outline=gold)
        if row['role'] in ('将軍', '元帥', '提督'):
            for key in ('skill', *stats_for(row['role'])):
                try:
                    value = max(0, min(10, int(row[key])))
                except ValueError:
                    value = 0
                canvas.create_text(18, y + 7, anchor='w', text=STAT_LABELS[key], fill=ink, font=('Yu Gothic UI', 9, 'bold' if key == 'skill' else 'normal'))
                canvas.create_rectangle(62, y + 2, width - 44, y + 12, outline='#a8996f')
                canvas.create_rectangle(62, y + 2, 62 + (width - 106) * value / 10, y + 12, fill='#8a6417' if key == 'skill' else '#5d6b3d', outline='')
                canvas.create_text(width - 20, y + 7, anchor='e', text=str(value), fill=ink, font=('Segoe UI', 9, 'bold'))
                y += 19
        elif row['role'] == '顧問':
            canvas.create_text(18, y, anchor='nw', text=f"枠: {SLOT_LABELS.get(row['slot'], row['slot'])}\n政治力コスト: {row['cost']}", fill=ink, font=('Yu Gothic UI', 9))
            y += 40
        else:
            installed = self.leader_installations.get(row['tag']) == row['id']
            canvas.create_text(18, y, anchor='nw', text=f"イデオロギー: {self.ideology_label(row['ideology'])}\n失効日: {row['expire']}\n{'この国の指導者に就任済み' if installed else '就任は「指導者に就任させる」から'}", fill=ink, font=('Yu Gothic UI', 9), width=width - 36)
            y += 58
        traits = [self.catalog['names'].get(t, t) for t in row['traits'].split()]
        text = canvas.create_text(18, y + 4, anchor='nw', text='特性: ' + ('、'.join(traits) if traits else 'なし'), fill=ink, font=('Yu Gothic UI', 8), width=width - 36)
        bottom = canvas.bbox(text)[3] + 8
        canvas.coords(body, 8, 304, width - 8, max(bottom, 360))

    # --- Export ------------------------------------------------------------------------------------

    def _confirm_stale(self, stale):
        """Ask before deleting characters the project no longer has: True delete, False keep, None cancel."""
        names = '\n'.join(f'・{cid}' for cid in stale[:15]) + (f'\nほか {len(stale) - 15}人' if len(stale) > 15 else '')
        return messagebox.askyesnocancel('プロジェクトにないキャラクター',
                                         'Modのキャラクターファイルに、プロジェクトにないキャラクターが残っています'
                                         '（IDを変えた・削除したキャラクターの古い定義です）。\n\n' + names +
                                         '\n\n削除しますか？（翻訳と国家ファイルの登録も一緒に削除します）\n'
                                         'はい：削除して出力　いいえ：残したまま出力　キャンセル：出力しない', parent=self)

    def choose_export_root(self):
        folder = filedialog.askdirectory(parent=self, title='キャラクターを出力するModフォルダー', initialdir=str(self.export_root or '') or None)
        if not folder:
            return None
        self.export_root = Path(folder)
        self.deployment_status.set(f'出力先: {self.export_root}')
        return self.export_root

    def export_all(self, folder=None):
        """Definitions, translations, portraits and recruit_character lines in one step."""
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showinfo('Modへ出力', str(exc), parent=self)
            return False
        root = Path(folder) if folder else (self.export_root if self.export_root and Path(self.export_root).is_dir() else self.choose_export_root())
        if not root:
            return False
        root = Path(root)
        try:
            if (root / 'hoi4.exe').exists():
                raise ValueError('HOI4本体ではなくModフォルダーを選択してください。')
            conflicts = core.character_export_conflicts(root, files) if (root / 'common/characters').is_dir() else []
            if conflicts:
                raise ValueError('Modの別のファイルに同じキャラクターIDがあります。IDを変えてください。\n' + '\n'.join(conflicts[:15]))
            stale = stale_characters(root, files, {row['id'] for row in self.items})
            if stale:
                answer = self._confirm_stale(stale)
                if answer is None:
                    return False
                stale = stale if answer else []
            files = merge_character_files(root, files, stale)
            for relative, text in files.items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_write_text(target, text, encoding='utf-8-sig' if target.suffix == '.yml' else 'utf-8', backup=True)
            used = {row['portrait_large'] for row in self.items} | {row['portrait_small'] for row in self.items}
            portraits, missing = 0, []
            for relative, source in self.portrait_sources.items():
                if relative not in used:
                    continue
                if not Path(source).is_file():
                    missing.append(Path(source).name)
                    continue
                write_portrait(source, root / relative)
                portraits += 1
            registered, pending = [], []
            for tag in sorted({row['tag'] for row in self.items}):
                rows = [row for row in self.items if row['tag'] == tag]
                folder_path = root / 'history/countries'
                matches = [p for p in sorted(folder_path.glob('*.txt')) if re.match(rf'^{re.escape(tag)}(?:\s|\.|-|_|$)', p.stem + ' ', re.IGNORECASE)] if folder_path.is_dir() else []
                if len(matches) != 1:
                    pending.append(tag)
                    continue
                source = matches[0].read_text(encoding='utf-8-sig')
                updated, _added = patch_character_history(remove_character_references(source, stale) if stale else source, rows)
                if updated != source:
                    core.atomic_write_text(matches[0], updated, backup=True)
                registered.append(tag)
        except (ValueError, OSError, UnicodeError) as exc:
            messagebox.showerror('Modへ出力', str(exc), parent=self)
            return False
        self.export_root = root
        lines = [f'{len(self.items)}人の定義と日本語名を保存しました。']
        if portraits:
            lines.append(f'肖像 {portraits}枚を gfx/leaders に保存しました。')
        if missing:
            lines.append('元の画像が見つからず保存できなかった肖像: ' + '、'.join(missing))
        if registered:
            lines.append('国家ファイルへ登録済み: ' + ' '.join(registered))
        if pending:
            lines.append('国家ファイル（history/countries/タグ…txt）が見つからない国: ' + ' '.join(pending) + '。国家作成から国家ファイルを出力した後、もう一度「Modへ出力」を押すと登録します。')
        self.last_export = dict(registered=registered, pending=pending, portraits=portraits, missing=missing)
        self.deployment_status.set('\n'.join(lines) + f'\n出力先: {root}')
        self.studio.set_status(f'キャラクター {len(self.items)}人をModへ出力しました: {root}')
        return True
