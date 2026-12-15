"""Pro event workspace: three-pane editor with a live in-game style preview, an event chain map,
an event picture browser and one-click export. Data handling is inherited from EventEditor."""
from __future__ import annotations

from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core
import event_model as model
from event_editor import EventEditor

CALL_RE = re.compile(r'\b(?:country_event|news_event)\s*=\s*(?:\{[^{}]*?\bid\s*=\s*([A-Za-z_][A-Za-z0-9_]*\.[0-9]+)|([A-Za-z_][A-Za-z0-9_]*\.[0-9]+))')
_PICTURES = None


def event_calls(event):
    """[(option index or None for immediate, called event id)] in order of appearance."""
    calls = []
    for match in CALL_RE.finditer(event.get('immediate', '')):
        calls.append((None, match[1] or match[2]))
    for index, option in enumerate(event.get('options', [])):
        for match in CALL_RE.finditer(option.get('effects', '') + '\n' + option.get('extra', '')):
            calls.append((index, match[1] or match[2]))
    return calls


def chain_layout(events):
    """Column = depth from events nobody calls; returns {id: (column, row)} plus missing targets."""
    ids = [event['id'] for event in events]
    edges = {event['id']: [target for _, target in event_calls(event)] for event in events}
    called = {target for targets in edges.values() for target in targets}
    missing = sorted(called - set(ids))
    depth = {}
    roots = [i for i in ids if i not in called] or ids[:1]
    queue = [(root, 0) for root in roots]
    while queue:
        node, level = queue.pop(0)
        if node in depth and depth[node] >= level:
            continue
        if level > len(ids) + len(missing):  # cycles
            continue
        depth[node] = level
        queue.extend((target, level + 1) for target in edges.get(node, []))
    for node in ids + missing:
        depth.setdefault(node, 0)
    rows, positions = {}, {}
    for node in ids + missing:
        column = depth[node]
        positions[node] = (column, rows.get(column, 0))
        rows[column] = rows.get(column, 0) + 1
    return positions, edges, missing


def event_pictures(roots):
    """{GFX name: texture path} for event pictures (report_event / news_event sprites)."""
    global _PICTURES
    key = tuple(str(r) for r in roots)
    if _PICTURES and _PICTURES[0] == key:
        return _PICTURES[1]
    pictures = {}
    for root in [Path(r) for r in roots if r]:
        folder = root / 'interface'
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob('*.gfx')):
            if 'event' not in path.name.lower():
                continue
            try:
                text = path.read_text(encoding='utf-8-sig', errors='replace')
            except OSError:
                continue
            for block in re.finditer(r'spriteType\s*=\s*\{(.*?)\}', text, re.IGNORECASE | re.DOTALL):
                name = re.search(r'\bname\s*=\s*"?([A-Za-z0-9_.\-]+)', block[1])
                texture = re.search(r'texturefile\s*=\s*"([^"]+)"', block[1], re.IGNORECASE)
                if name and texture and name[1].startswith('GFX_'):
                    relative = Path(texture[1].replace('\\', '/'))
                    if relative.is_absolute() or '..' in relative.parts:
                        continue
                    image = next((Path(r) / relative for r in roots if r and (Path(r) / relative).is_file()), None)
                    pictures.setdefault(name[1], image)
    _PICTURES = (key, dict(sorted(pictures.items())))
    return _PICTURES[1]


def load_picture(path, size, master):
    try:
        from PIL import Image, ImageTk
        with Image.open(path) as source:
            picture = source.convert('RGB')
            picture.thumbnail(size)
            return ImageTk.PhotoImage(picture, master=master)
    except (OSError, ValueError, ImportError):
        return None


class PicturePicker(tk.Toplevel):
    def __init__(self, studio, current, on_choose):
        super().__init__(studio.app)
        self.studio, self.on_choose, self.image = studio, on_choose, None
        self.title('イベント画像を選ぶ')
        self.geometry('760x520')
        self.transient(studio.app)
        self.pictures = event_pictures(studio.picture_roots())
        top = ttk.Frame(self, padding=10)
        top.pack(fill='x')
        ttk.Label(top, text='検索').pack(side='left')
        self.query = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query)
        entry.pack(side='left', fill='x', expand=True, padx=6)
        self.query.trace_add('write', lambda *_: self.refresh())
        body = ttk.Frame(self, padding=(10, 0))
        body.pack(fill='both', expand=True)
        self.list = ttk.Treeview(body, columns=('name',), show='headings', selectmode='browse')
        self.list.heading('name', text=f'画像（{len(self.pictures)}件）')
        self.list.column('name', width=330)
        bar = ttk.Scrollbar(body, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        self.list.pack(side='left', fill='y')
        bar.pack(side='left', fill='y')
        self.canvas = tk.Canvas(body, width=360, height=340, highlightthickness=0, background='#1a1d22')
        self.canvas.pack(side='left', fill='both', expand=True, padx=(10, 0))
        self.list.bind('<<TreeviewSelect>>', lambda _e: self.preview())
        self.list.bind('<Double-1>', lambda _e: self.choose())
        foot = ttk.Frame(self, padding=10)
        foot.pack(fill='x')
        ttk.Button(foot, text='この画像を使う', command=self.choose, style='Accent.TButton').pack(side='right')
        self.status = tk.StringVar(value='' if self.pictures else 'HOI4本体が見つからないため、画像を一覧にできません。GFX名を直接入力してください。')
        ttk.Label(foot, textvariable=self.status).pack(side='left')
        self.refresh(current)
        entry.focus_set()
        if hasattr(studio.app, '_style_plain_widgets'):
            studio.app._style_plain_widgets(self)

    def refresh(self, select=''):
        query = self.query.get().strip().casefold()
        self.list.delete(*self.list.get_children())
        for name in self.pictures:
            if not query or query in name.casefold():
                self.list.insert('', 'end', iid=name, values=(name,))
        if select and self.list.exists(select):
            self.list.selection_set(select)
            self.list.see(select)

    def preview(self):
        self.canvas.delete('all')
        selected = self.list.selection()
        if not selected:
            return
        path = self.pictures.get(selected[0])
        self.image = load_picture(path, (340, 300), self) if path else None
        if self.image:
            self.canvas.create_image(180, 170, image=self.image)
        else:
            self.canvas.create_text(180, 170, text='画像ファイルを表示できません', fill='#ccc')

    def choose(self):
        selected = self.list.selection()
        if selected:
            self.on_choose(selected[0])
            self.destroy()


class EventStudio(EventEditor):
    PREVIEW_WIDTH = 360

    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.events, self.preamble = [], ''
        self.selected, self.selected_option = -1, -1
        self.loading, self.job = True, None
        self.variables, self.texts, self.option_variables, self.option_texts = {}, {}, {}, {}
        self.export_root, self.file_stem = None, 'studio_events'
        self._images = {}
        self._hit = []
        toolbar = ttk.Frame(parent, padding=(8, 6)); toolbar.pack(fill='x')
        for label, command in [('＋ 追加', self.new), ('複製', self.duplicate), ('削除', self.delete), ('読み込み・追加…', self.import_file)]:
            ttk.Button(toolbar, text=label, command=command).pack(side='left', padx=(0, 5))
        ttk.Button(toolbar, text='選択肢から次のイベントを作成', command=self.create_next_event).pack(side='left', padx=(12, 0))
        self.export_button = ttk.Button(toolbar, text='Modへ出力', command=self.export_mod, style='RemakePrimary.TButton')
        self.export_button.pack(side='right')
        ttk.Button(toolbar, text='出力先を変更…', command=self.choose_export_root).pack(side='right', padx=6)
        self.export_label = tk.StringVar()
        ttk.Label(toolbar, textvariable=self.export_label, style='RemakeMuted.TLabel').pack(side='right', padx=6)

        self.split = ttk.PanedWindow(parent, orient='horizontal'); self.split.pack(fill='both', expand=True, padx=8)
        left = ttk.Frame(self.split, width=240); self.split.add(left, weight=0)
        ttk.Label(left, text='イベント一覧', style='RemakeCardTitle.TLabel', padding=(2, 8)).pack(anchor='w')
        ttk.Label(left, text='検索（ID・タイトル・本文）').pack(anchor='w')
        self.search = tk.StringVar()
        ttk.Entry(left, textvariable=self.search).pack(fill='x', pady=(0, 6))
        self.search.trace_add('write', lambda *_: self.refresh_list())
        frame = ttk.Frame(left); frame.pack(fill='both', expand=True)
        self.list = ttk.Treeview(frame, columns=('state', 'id', 'title'), show='headings', selectmode='browse')
        for key, title, width in (('state', '', 26), ('id', 'ID', 100), ('title', 'タイトル', 120)):
            self.list.heading(key, text=title)
            self.list.column(key, width=width, minwidth=20, stretch=key == 'title')
        self.list.tag_configure('error', foreground='#e07a6a')
        self.list.tag_configure('warning', foreground='#d9b45a')
        bar = ttk.Scrollbar(frame, command=self.list.yview); self.list.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y'); self.list.pack(fill='both', expand=True)
        self.list.bind('<<TreeviewSelect>>', self.on_select)
        self.list_count = tk.StringVar()
        ttk.Label(left, textvariable=self.list_count, style='RemakeMuted.TLabel').pack(anchor='w', pady=(4, 0))

        center = ttk.Frame(self.split, padding=(10, 0, 0, 0)); self.split.add(center, weight=1)
        self.heading = tk.StringVar(value='イベントを作成してください')
        ttk.Label(center, textvariable=self.heading, style='RemakeCardTitle.TLabel', padding=(0, 8)).pack(anchor='w')
        self.issues = tk.StringVar()
        ttk.Label(center, textvariable=self.issues, wraplength=560, style='RemakeMuted.TLabel', padding=(0, 6)).pack(side='bottom', fill='x')
        self.empty = ttk.Frame(center, padding=30)
        ttk.Label(self.empty, text='イベントを追加して、物語と選択肢を作成しましょう。', wraplength=420).pack(pady=20)
        ttk.Button(self.empty, text='最初のイベントを作成', command=self.new, style='RemakePrimary.TButton').pack()
        self.tabs = ttk.Notebook(center)

        basic = self.page('基本・本文')
        row = ttk.Frame(basic); row.pack(fill='x')
        idbox = ttk.Frame(row); idbox.pack(side='left', fill='x', expand=True)
        self.entry(idbox, 'id', 'イベントID（名前空間.番号 例：MY_events.1）')
        typebox = ttk.Frame(row); typebox.pack(side='left', padx=(10, 0))
        self.entry(typebox, 'type', '種類', choices=tuple(self.TYPE_LABELS))
        self.entry(basic, 'title', 'タイトル')
        self.text(basic, 'desc', '本文', height=8, code=False)
        picture = ttk.Frame(basic); picture.pack(fill='x')
        self.entry(picture, 'picture', '画像のGFX名')
        ttk.Button(picture, text='画像を一覧から選ぶ…', command=self.pick_picture).pack(anchor='w', pady=(6, 0))

        conditions = self.page('発生・条件')
        ttk.Label(conditions, text='発生のしかた', style='RemakeCardTitle.TLabel').pack(anchor='w')
        for key, label in [('is_triggered_only', 'NF・ディシジョン・他のイベントなどの効果から呼び出す（推奨）'),
                           ('fire_only_once', '一度だけ発生'), ('hidden', '画面に表示しないイベント（裏で効果だけ実行）')]:
            var = self.variables[key] = tk.BooleanVar()
            ttk.Checkbutton(conditions, text=label, variable=var).pack(anchor='w', pady=3)
            var.trace_add('write', self.schedule)
        ttk.Label(conditions, text='呼び出しにチェックがない場合は、発生条件と平均発生時間でゲーム中に自動発生します。', style='RemakeMuted.TLabel', wraplength=520).pack(anchor='w', pady=(2, 6))
        self.text(conditions, 'trigger', '発生条件', preset='available', height=5)
        self.text(conditions, 'mtth', '平均発生時間（例：days = 30）', height=3)
        self.text(conditions, 'immediate', '発生直後の効果', preset='effects', height=5)

        options_page = self.page('選択肢')
        actions = ttk.Frame(options_page); actions.pack(fill='x')
        for label, fn in [('＋ 追加', self.add_option), ('複製', self.duplicate_option), ('削除', self.delete_option),
                          ('↑', lambda: self.move_option(-1)), ('↓', lambda: self.move_option(1))]:
            ttk.Button(actions, text=label, width=7 if len(label) > 1 else 3, command=fn).pack(side='left', padx=(0, 4))
        ttk.Button(actions, text='この選択肢から次のイベントを作成', command=self.create_next_event).pack(side='right')
        self.option_list = tk.Listbox(options_page, height=4, exportselection=False)
        self.option_list.pack(fill='x', pady=8); self.option_list.bind('<<ListboxSelect>>', self.on_option_select)
        self.option_form = ttk.Frame(options_page); self.option_form.pack(fill='both', expand=True)
        self.entry(self.option_form, 'name', '選択肢の表示文', option=True)
        self.text(self.option_form, 'effects', '選択したときの効果', option=True, preset='effects', height=6)
        self.option_calls = tk.StringVar()
        ttk.Label(self.option_form, textvariable=self.option_calls, style='RemakeMuted.TLabel').pack(anchor='w')
        self.text(self.option_form, 'trigger', 'この選択肢の表示条件', option=True, preset='available', height=4)
        self.text(self.option_form, 'ai_chance', 'AIの選択比率・条件（例：factor = 100）', option=True, height=3)
        self.entry(self.option_form, 'name_key', '翻訳キー', option=True)
        self.text(self.option_form, 'extra', '追加属性（tooltip・defaultなど）', option=True, height=3)

        chain = ttk.Frame(self.tabs, padding=6); self.tabs.add(chain, text='イベントチェーン')
        ttk.Label(chain, text='矢印は「選択肢（または発生直後の効果）からどのイベントを呼ぶか」です。クリックで選択、点線の未作成イベントはダブルクリックで作成します。',
                  wraplength=560, style='RemakeMuted.TLabel').pack(anchor='w', pady=(0, 6))
        chain_frame = ttk.Frame(chain); chain_frame.pack(fill='both', expand=True)
        self.chain = tk.Canvas(chain_frame, highlightthickness=0, background='#10151d')
        cy = ttk.Scrollbar(chain_frame, command=self.chain.yview); cx = ttk.Scrollbar(chain, orient='horizontal', command=self.chain.xview)
        self.chain.configure(yscrollcommand=cy.set, xscrollcommand=cx.set)
        cy.pack(side='right', fill='y'); self.chain.pack(fill='both', expand=True); cx.pack(fill='x')
        self.chain.bind('<Button-1>', self._chain_click)
        self.chain.bind('<Double-1>', self._chain_double)
        self.chain.bind('<Map>', lambda _e: self.draw_chain())

        details = self.page('詳細')
        self.entry(details, 'title_key', 'タイトルの翻訳キー')
        self.entry(details, 'desc_key', '本文の翻訳キー')
        self.text(details, 'extra', '追加属性・読み込んだ設定', height=8)
        ttk.Label(details, text='出力ファイル名（events/ と localisation/japanese/ に保存）').pack(anchor='w', pady=(12, 4))
        self.stem_entry = ttk.Entry(details); self.stem_entry.pack(fill='x')
        self.stem_entry.bind('<KeyRelease>', lambda _e: self._update_export_label())
        self.preamble_text = tk.Text(details, height=5, width=30, wrap='none', undo=True, font=('Consolas', 10))
        ttk.Label(details, text='ファイル共通の定義（全イベントに共通）').pack(anchor='w', pady=(12, 4))
        self.preamble_text.pack(fill='x'); self.preamble_text.bind('<<Modified>>', self.modified)

        output = ttk.Frame(self.tabs, padding=8); self.tabs.add(output, text='出力コード')
        outbar = ttk.Frame(output); outbar.pack(fill='x')
        self.output_scope = tk.StringVar(value='選択中')
        scope = ttk.Combobox(outbar, textvariable=self.output_scope, values=('選択中', 'すべて'), width=9, state='readonly')
        scope.pack(side='left'); scope.bind('<<ComboboxSelected>>', lambda _: self.refresh())
        for label, fn in [('コピー', self.copy_output), ('TXT保存…', self.save_script), ('翻訳保存…', self.save_loc)]:
            ttk.Button(outbar, text=label, command=fn).pack(side='left', padx=(5, 0))
        self.code_tabs = ttk.Notebook(output); self.code_tabs.pack(fill='both', expand=True, pady=(8, 0))
        self.code = self.output_text('イベントコード'); self.localisation = self.output_text('日本語翻訳')

        right = ttk.Frame(self.split, padding=(10, 0, 0, 0)); self.split.add(right, weight=0)
        ttk.Label(right, text='ゲーム内の見た目（プレビュー）', style='RemakeCardTitle.TLabel', padding=(0, 8)).pack(anchor='w')
        self.preview = tk.Canvas(right, width=self.PREVIEW_WIDTH, height=560, highlightthickness=0, background='#1b1a16')
        self.preview.pack(fill='both', expand=True)
        self.preview.bind('<Button-1>', self._preview_click)
        self.preview.bind('<Configure>', lambda _e: self.draw_preview())
        self.loading = False
        self.restore(legacy_slots=app.event_slots_data)

    # --- Persistence of export settings -------------------------------------------------------

    def snapshot(self):
        data = super().snapshot()
        data.update(export_root=str(self.export_root or ''), file_stem=self._stem())
        return data

    def restore(self, data=None, legacy_slots=None, idea_slots=None):
        super().restore(data, legacy_slots, idea_slots)
        data = data or {}
        root = data.get('export_root') if isinstance(data.get('export_root'), str) else ''
        self.export_root = Path(root) if root else None
        stem = data.get('file_stem') if isinstance(data.get('file_stem'), str) else ''
        self.stem_entry.delete(0, 'end'); self.stem_entry.insert(0, stem or 'studio_events')
        self._update_export_label()

    def _stem(self):
        stem = self.stem_entry.get().strip() if hasattr(self, 'stem_entry') else 'studio_events'
        return stem or 'studio_events'

    def _update_export_label(self):
        target = f'出力先: {self.export_root}' if self.export_root else '出力先: 未設定（初回の出力で選択）'
        self.export_label.set(target)

    # --- List, preview, chain -------------------------------------------------------------------

    def _issue_levels(self):
        levels = {}
        for issue in model.validate_events(self.events):
            level = 'error' if issue['severity'] in ('error', 'エラー') else 'warning'
            if levels.get(issue['event_id']) != 'error':
                levels[issue['event_id']] = level
        return levels

    def refresh_list(self):
        query = self.search.get().strip().casefold()
        levels = self._issue_levels()
        selected = str(self.selected)
        self.list.delete(*self.list.get_children())
        shown = 0
        for index, row in enumerate(self.events):
            if query and query not in f"{row.get('id', '')} {row.get('title', '')} {row.get('desc', '')}".casefold():
                continue
            level = levels.get(row.get('id', ''))
            mark = '●' if level else ''
            icon = '▣' if row.get('type') == 'news_event' else ''
            self.list.insert('', 'end', iid=str(index), values=(mark, (icon + ' ' if icon else '') + (row.get('id') or '（ID未入力）'), row.get('title') or '（タイトル未入力）'),
                             tags=(level,) if level else ())
            shown += 1
        if self.list.exists(selected):
            self.list.selection_set(selected); self.list.see(selected)
        errors = sum(1 for v in levels.values() if v == 'error')
        self.list_count.set(f'{len(self.events)}件' + (f'（検索結果 {shown}件）' if query else '') + (f' ・ ●要確認 {len(levels)}件' if levels else ''))
        return errors

    def refresh(self):
        if self.job: self.app.after_cancel(self.job); self.job = None
        self.commit(); self.refresh_list()
        event = self.current()
        self.heading.set(f'{event.get("id") or "ID未入力"}  ·  選択肢 {len(event["options"])}個' if event else 'イベントを作成してください')
        if event:
            for i, option in enumerate(event['options']):
                label = f'{i+1}  {option.get("name") or option.get("name_key") or "（未入力）"}'
                if self.option_list.get(i) != label:
                    self.option_list.delete(i); self.option_list.insert(i, label)
            if self.selected_option >= 0: self.option_list.selection_set(self.selected_option)
            calls = [target for index, target in event_calls(event) if index == self.selected_option]
            self.option_calls.set('この選択肢が呼ぶイベント: ' + '、'.join(calls) if calls else '')
        rows = self.output_rows()
        try:
            self.put(self.code, model.export_events(rows, self.preamble), True)
            self.put(self.localisation, model.export_localisation(rows).lstrip('﻿'), True)
        except (ValueError, TypeError) as exc:
            self.put(self.code, '# 入力を確認してください\n# ' + str(exc), True)
            self.put(self.localisation, '', True)
        issues = [row for row in model.validate_events(self.events) if not event or row['event_id'] == event.get('id')]
        self.issues.set(('このイベントの確認: ' + ' / '.join(row['message'] for row in issues[:3]) + (f' ほか{len(issues)-3}件' if len(issues) > 3 else ''))
                        if issues else f'{len(self.events)}件のイベント  ·  入力はプロジェクト保存の対象です')
        self.draw_preview()
        if self.chain.winfo_ismapped():
            self.draw_chain()
        if hasattr(self.app, 'txt_loc'): self.app.generate_loc_code()

    def picture_roots(self):
        return [r for r in (getattr(self.app, 'workspace_root', None), self.export_root, core.find_hoi4_install()) if r]

    def _picture(self, name, size):
        key = (name, size)
        if key not in self._images:
            path = event_pictures(self.picture_roots()).get(name) if name else None
            self._images[key] = load_picture(path, size, self.preview) if path else None
        return self._images[key]

    def draw_preview(self):
        canvas = self.preview
        canvas.delete('all')
        self._hit = []
        event = self.current()
        width = max(canvas.winfo_width(), 300)
        if event is None:
            canvas.create_text(width / 2, 120, text='イベントを選ぶと、ここにゲーム内の見た目を表示します。', fill='#bdb6a0', width=width - 40)
            return
        paper, ink, gold, button = '#d9ccaa', '#2d2618', '#8a6a2c', '#3b3a33'
        news = event.get('type') == 'news_event'
        x0, y0, x1 = 10, 10, width - 10
        canvas.create_rectangle(x0, y0, x1, y0 + 34, fill='#2b2a24', outline=gold)
        canvas.create_text((x0 + x1) / 2, y0 + 17, text=event.get('title') or event.get('title_key') or 'タイトル未入力', fill='#f0e6c8',
                           font=('Yu Gothic UI', 11, 'bold'), width=x1 - x0 - 16)
        top = y0 + 40
        picture_size = (x1 - x0 - 20, 150) if news else (150, 126)
        image = self._picture(event.get('picture', ''), picture_size)
        body_top = top
        if image:
            if news:
                canvas.create_image((x0 + x1) / 2, top + 4, anchor='n', image=image); body_top = top + image.height() + 12
            else:
                canvas.create_image(x0 + 8, top + 4, anchor='nw', image=image)
        else:
            w, h = picture_size
            canvas.create_rectangle(x0 + 8, top + 4, x0 + 8 + w, top + 4 + h, outline=gold, dash=(3, 3))
            canvas.create_text(x0 + 8 + w / 2, top + 4 + h / 2, text=event.get('picture') or '画像なし', fill='#bdb6a0', width=w - 10, font=('Consolas', 8))
            if news:
                body_top = top + h + 12
        text_x = x0 + 8
        desc_top = body_top if news else top + 4 + picture_size[1] + 10
        desc = event.get('desc') or event.get('desc_key') or '本文未入力'
        text_id = canvas.create_text(text_x, desc_top, anchor='nw', text=desc, fill=ink, font=('Yu Gothic UI', 9), width=x1 - x0 - 16)
        bbox = canvas.bbox(text_id)
        paper_id = canvas.create_rectangle(x0, top, x1, max(bbox[3] + 10, desc_top + 40), fill=paper, outline=gold)
        canvas.tag_lower(paper_id)
        y = max(bbox[3] + 16, desc_top + 46)
        for index, option in enumerate(event['options']):
            label = option.get('name') or option.get('name_key') or '選択肢'
            selected = index == self.selected_option
            item = canvas.create_text((x0 + x1) / 2, y + 15, text=label, fill='#f0e6c8', font=('Yu Gothic UI', 9, 'bold' if selected else 'normal'), width=x1 - x0 - 30)
            box = canvas.bbox(item)
            rect = canvas.create_rectangle(x0 + 6, y, x1 - 6, max(box[3] + 7, y + 30), fill=button, outline=gold if selected else '#5c5a4e', width=2 if selected else 1)
            canvas.tag_lower(rect, item)
            self._hit.append((x0 + 6, y, x1 - 6, max(box[3] + 7, y + 30), index))
            y = max(box[3] + 7, y + 30) + 6
        flags = [label for key, label in (('is_triggered_only', '効果から呼び出し'), ('fire_only_once', '一度だけ'), ('hidden', '非表示')) if event.get(key)]
        canvas.create_text(x0, y + 8, anchor='nw', text='設定: ' + ('・'.join(flags) if flags else '自動発生'), fill='#bdb6a0', font=('Yu Gothic UI', 8))

    def _preview_click(self, event):
        for x1, y1, x2, y2, index in self._hit:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2 and index != self.selected_option:
                self.commit(); self.selected_option = index; self.load_option(); self.refresh()
                self.tabs.select(2)
                return

    def draw_chain(self):
        canvas = self.chain
        canvas.delete('all')
        self._chain_boxes = []
        if not self.events:
            canvas.create_text(20, 20, anchor='nw', text='イベントがありません。', fill='#bdb6a0')
            return
        positions, edges, missing = chain_layout(self.events)
        titles = {event['id']: event.get('title') or '' for event in self.events}
        bw, bh, gx, gy = 170, 52, 70, 20
        def box(node):
            column, row = positions[node]
            x, y = 20 + column * (bw + gx), 20 + row * (bh + gy)
            return x, y, x + bw, y + bh
        for event in self.events:
            for option, target in event_calls(event):
                if target not in positions:
                    continue
                ax1, ay1, ax2, ay2 = box(event['id']); bx1, by1, bx2, by2 = box(target)
                canvas.create_line(ax2, (ay1 + ay2) / 2, bx1, (by1 + by2) / 2, fill='#d4a84a', arrow='last', width=1.5, smooth=True)
                canvas.create_text((ax2 + bx1) / 2, (ay1 + ay2 + by1 + by2) / 4 - 8, text='直後' if option is None else f'選択肢{option + 1}', fill='#9a9a8c', font=('Yu Gothic UI', 8))
        current = (self.current() or {}).get('id')
        for node in list(positions):
            x1, y1, x2, y2 = box(node)
            if node in missing:
                canvas.create_rectangle(x1, y1, x2, y2, outline='#9a9a8c', dash=(4, 3))
                canvas.create_text(x1 + 8, y1 + 8, anchor='nw', text=f'{node}\n（未作成）', fill='#9a9a8c', font=('Yu Gothic UI', 8))
            else:
                selected = node == current
                canvas.create_rectangle(x1, y1, x2, y2, fill='#1c2534', outline='#d4a84a' if selected else '#2a3446', width=2 if selected else 1)
                canvas.create_text(x1 + 8, y1 + 6, anchor='nw', text=node, fill='#e9e6dc', font=('Consolas', 9, 'bold'))
                canvas.create_text(x1 + 8, y1 + 26, anchor='nw', text=(titles[node] or '（タイトル未入力）')[:18], fill='#9a9a8c', font=('Yu Gothic UI', 8))
            self._chain_boxes.append((x1, y1, x2, y2, node))
        canvas.configure(scrollregion=canvas.bbox('all'))

    def _chain_hit(self, event):
        x, y = self.chain.canvasx(event.x), self.chain.canvasy(event.y)
        return next((node for x1, y1, x2, y2, node in getattr(self, '_chain_boxes', []) if x1 <= x <= x2 and y1 <= y <= y2), None)

    def select_event(self, event_id):
        index = next((i for i, row in enumerate(self.events) if row['id'] == event_id), None)
        if index is None or index == self.selected:
            return index is not None
        self.commit(); self.selected = index; self.selected_option = 0; self.load_current()
        return True

    def _chain_click(self, event):
        node = self._chain_hit(event)
        if node:
            self.select_event(node); self.draw_chain()

    def _chain_double(self, event):
        node = self._chain_hit(event)
        if node and not any(row['id'] == node for row in self.events):
            created = model.new_event(self.events, namespace=node.rsplit('.', 1)[0])
            created.update(id=node, title_key=f'{node}.t', desc_key=f'{node}.d')
            created['options'] = [model.new_option(node)]
            self.commit(); self.events.append(created); self.selected = len(self.events) - 1; self.selected_option = 0
            self.load_current(); self.draw_chain()
            self.app.set_status(f'イベント {node} を作成しました。')

    # --- Workflow helpers -------------------------------------------------------------------------

    def create_next_event(self):
        """New event called from the selected option (country_event = { id = ... }), then open it."""
        self.commit(); event = self.current()
        if event is None:
            return None
        if not event['options']:
            self.add_option()
        option = event['options'][max(self.selected_option, 0)]
        namespace = event['id'].rsplit('.', 1)[0] if '.' in event['id'] else 'MY_events'
        created = model.new_event(self.events, namespace=namespace)
        call = f"{'news_event' if created['type'] == 'news_event' else 'country_event'} = {{ id = {created['id']} }}"
        option['effects'] = (option.get('effects', '').rstrip() + '\n' + call).strip()
        parent_id = event['id']
        self.events.append(created)
        self.selected = len(self.events) - 1; self.selected_option = 0
        self.search.set(''); self.load_current(); self.tabs.select(0)
        self.app.set_status(f'{parent_id} の選択肢から呼ぶイベント {created["id"]} を作成しました。タイトル・本文を入力してください。')
        return created['id']

    def pick_picture(self):
        def chosen(name):
            self.variables['picture'].set(name)
        return PicturePicker(self, self.variables['picture'].get(), chosen)

    # --- Export ---------------------------------------------------------------------------------

    def choose_export_root(self):
        folder = filedialog.askdirectory(parent=self.app, title='イベントを出力するModフォルダー', initialdir=str(self.export_root or '') or None)
        if not folder:
            return None
        self.export_root = Path(folder); self._update_export_label()
        return self.export_root

    def export_mod(self, folder=None):
        try:
            script, loc = self.checked_output(all_events=True)
        except ValueError as exc:
            messagebox.showerror('イベント出力', str(exc), parent=self.app); return False
        stem = self._stem()
        if not re.fullmatch(r'[A-Za-z0-9_\-]+', stem):
            messagebox.showerror('イベント出力', '出力ファイル名は英数字・_・- で入力してください（詳細タブ）。', parent=self.app); return False
        root = Path(folder) if folder else (self.export_root if self.export_root and Path(self.export_root).is_dir() else self.choose_export_root())
        if not root:
            return False
        root = Path(root)
        if (root / 'hoi4.exe').exists():
            messagebox.showerror('イベント出力', 'HOI4本体ではなくModフォルダーを選んでください。', parent=self.app); return False
        files = [(root / 'events' / f'{stem}.txt', script, 'utf-8'),
                 (root / 'localisation/japanese' / f'{stem}_l_japanese.yml', loc, 'utf-8-sig')]
        written = []
        try:
            for path, text, encoding in files:
                path.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_write_text(path, text, encoding=encoding, backup=True); written.append(str(path))
        except OSError as exc:
            messagebox.showerror('出力エラー', str(exc) + '\n保存済み: ' + '\n'.join(written), parent=self.app); return False
        self.export_root = root; self._update_export_label()
        self.app.set_status(f'{len(self.events)}件のイベントと日本語翻訳を出力しました（既存はバックアップ）: {root}')
        return True

    def duplicate(self):
        super().duplicate()
        self.refresh()
