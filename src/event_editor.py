"""List based event workspace. Drafts are project data; generated output is read-only."""
from __future__ import annotations

import copy
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core
import event_model as model


class EventEditor:
    TYPE_LABELS = {'国家イベント': 'country_event', 'ニュースイベント': 'news_event'}

    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.events, self.preamble = [], ''
        self.selected, self.selected_option = -1, -1
        self.loading, self.job = True, None
        self.variables, self.texts, self.option_variables, self.option_texts = {}, {}, {}, {}
        toolbar = ttk.Frame(parent, padding=(8, 6)); toolbar.pack(fill='x')
        for label, command in [('＋ 追加', self.new), ('複製', self.duplicate), ('削除', self.delete),
                               ('読み込み・追加…', self.import_file)]:
            ttk.Button(toolbar, text=label, command=command).pack(side='left', padx=(0, 5))
        ttk.Button(toolbar, text='Modへまとめて出力…', command=self.export_mod, style='RemakePrimary.TButton').pack(side='right')
        self.split = ttk.PanedWindow(parent, orient='horizontal'); self.split.pack(fill='both', expand=True, padx=8)
        left = ttk.Frame(self.split, width=205); self.split.add(left, weight=0)
        ttk.Label(left, text='イベント一覧', padding=(2, 8)).pack(anchor='w')
        ttk.Label(left, text='検索（ID・タイトル）').pack(anchor='w')
        self.search = tk.StringVar()
        ttk.Entry(left, textvariable=self.search, width=22).pack(fill='x', pady=(0, 6))
        self.search.trace_add('write', lambda *_: self.refresh_list())
        self.list = ttk.Treeview(left, show='tree', selectmode='browse', height=8)
        self.list.column('#0', width=205, minwidth=100, stretch=True)
        bar = ttk.Scrollbar(left, command=self.list.yview); self.list.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y'); self.list.pack(fill='both', expand=True)
        self.list.bind('<<TreeviewSelect>>', self.on_select)
        right = ttk.Frame(self.split, padding=(10, 0, 0, 0)); self.split.add(right, weight=1)
        self.heading = tk.StringVar(value='イベントを作成してください')
        ttk.Label(right, textvariable=self.heading, style='RemakeCardTitle.TLabel', padding=(0, 8)).pack(anchor='w')
        self.empty = ttk.Frame(right, padding=30)
        ttk.Label(self.empty, text='イベントを追加して、物語と選択肢を作成しましょう。', wraplength=420).pack(pady=20)
        ttk.Button(self.empty, text='最初のイベントを作成', command=self.new, style='RemakePrimary.TButton').pack()
        self.tabs = ttk.Notebook(right)
        basic = self.page('基本・本文')
        self.entry(basic, 'id', 'イベントID')
        ttk.Label(basic, text='名前空間.番号 の形式（例：MY_events.1）', style='RemakeMuted.TLabel').pack(anchor='w')
        self.entry(basic, 'type', '種類', choices=tuple(self.TYPE_LABELS))
        self.entry(basic, 'title', 'タイトル')
        self.text(basic, 'desc', '本文', height=7, code=False)
        self.entry(basic, 'picture', '画像のGFX名')
        ttk.Label(basic, text='本文・選択肢は日本語の翻訳ファイルへ出力されます。', style='RemakeMuted.TLabel').pack(anchor='w', pady=8)
        conditions = self.page('発生・条件')
        for key, label in [('is_triggered_only', 'NF・ディシジョンなどの効果から呼び出す'),
                           ('fire_only_once', '一度だけ発生'), ('hidden', '画面に表示しないイベント')]:
            var = self.variables[key] = tk.BooleanVar()
            ttk.Checkbutton(conditions, text=label, variable=var).pack(anchor='w', pady=4)
            var.trace_add('write', self.schedule)
        self.text(conditions, 'trigger', '発生条件', preset='available', height=5)
        self.text(conditions, 'mtth', '平均発生時間（例：days = 30）', height=3)
        self.text(conditions, 'immediate', '発生直後の効果', preset='effects', height=5)
        options_page = self.page('選択肢')
        actions = ttk.Frame(options_page); actions.pack(fill='x')
        for label, fn in [('＋ 追加', self.add_option), ('複製', self.duplicate_option), ('削除', self.delete_option),
                          ('↑', lambda: self.move_option(-1)), ('↓', lambda: self.move_option(1))]:
            ttk.Button(actions, text=label, width=7 if len(label)>1 else 3, command=fn).pack(side='left', padx=(0, 4))
        self.option_list = tk.Listbox(options_page, height=4, exportselection=False)
        self.option_list.pack(fill='x', pady=8); self.option_list.bind('<<ListboxSelect>>', self.on_option_select)
        self.option_form = ttk.Frame(options_page); self.option_form.pack(fill='both', expand=True)
        self.entry(self.option_form, 'name', '選択肢の表示文', option=True)
        self.text(self.option_form, 'effects', '選択したときの効果', option=True, preset='effects', height=6)
        self.text(self.option_form, 'trigger', 'この選択肢の表示条件', option=True, preset='available', height=4)
        self.text(self.option_form, 'ai_chance', 'AIの選択比率・条件（例：factor = 100）', option=True, height=3)
        self.entry(self.option_form, 'name_key', '翻訳キー', option=True)
        self.text(self.option_form, 'extra', '追加属性（tooltip・defaultなど）', option=True, height=3)
        details = self.page('詳細')
        self.entry(details, 'title_key', 'タイトルの翻訳キー')
        self.entry(details, 'desc_key', '本文の翻訳キー')
        self.text(details, 'extra', '追加属性・読み込んだ設定', height=10)
        self.preamble_text = tk.Text(details, height=6, width=30, wrap='none', undo=True, font=('Consolas', 10))
        ttk.Label(details, text='ファイル共通の定義（全イベントに共通）').pack(anchor='w', pady=(12, 4))
        self.preamble_text.pack(fill='x'); self.preamble_text.bind('<<Modified>>', self.modified)
        ttk.Label(details, text='複雑な条件付きタイトルなど、基本画面で扱わない記述も読み込み時に保持します。', wraplength=540, style='RemakeMuted.TLabel').pack(anchor='w', pady=10)
        self.preview_page = self.page('表示プレビュー')
        ttk.Label(self.preview_page, text='文章と選択肢の確認用です。画像・ゲーム内条件の評価は行いません。', wraplength=520, style='RemakeMuted.TLabel').pack(anchor='w', pady=8)
        self.preview_card = ttk.LabelFrame(self.preview_page, text='イベント', padding=20); self.preview_card.pack(fill='x', pady=8)
        self.preview_title = ttk.Label(self.preview_card, style='RemakeCardTitle.TLabel', wraplength=510)
        self.preview_title.pack(anchor='w', pady=(0, 15))
        self.preview_desc = ttk.Label(self.preview_card, wraplength=510, justify='left'); self.preview_desc.pack(anchor='w', pady=(0, 15))
        self.preview_options = ttk.Frame(self.preview_card); self.preview_options.pack(fill='x')
        self.preview_card.bind('<Configure>', lambda e: self.resize_preview(e.width))
        output = ttk.Frame(self.tabs, padding=8); self.tabs.add(output, text='出力コード')
        outbar = ttk.Frame(output); outbar.pack(fill='x')
        self.output_scope = tk.StringVar(value='選択中')
        scope = ttk.Combobox(outbar, textvariable=self.output_scope, values=('選択中', 'すべて'), width=9, state='readonly')
        scope.pack(side='left'); scope.bind('<<ComboboxSelected>>', lambda _: self.refresh())
        for label, fn in [('コピー', self.copy_output), ('TXT保存…', self.save_script), ('翻訳保存…', self.save_loc)]:
            ttk.Button(outbar, text=label, command=fn).pack(side='left', padx=(5, 0))
        self.code_tabs = ttk.Notebook(output); self.code_tabs.pack(fill='both', expand=True, pady=(8, 0))
        self.code = self.output_text('イベントコード'); self.localisation = self.output_text('日本語翻訳')
        self.issues = tk.StringVar()
        ttk.Label(right, textvariable=self.issues, wraplength=570, style='RemakeMuted.TLabel', padding=(0, 8)).pack(side='bottom', fill='x')
        self.loading = False
        self.restore(legacy_slots=app.event_slots_data)

    def page(self, title):
        frame = ttk.Frame(self.tabs); self.tabs.add(frame, text=title)
        canvas = tk.Canvas(frame, highlightthickness=0, bd=0)
        bar = ttk.Scrollbar(frame, command=canvas.yview); canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y'); canvas.pack(fill='both', expand=True)
        body = ttk.Frame(canvas, padding=10)
        win = canvas.create_window(0, 0, window=body, anchor='nw')
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win, width=e.width))
        body.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        return body

    def entry(self, parent, key, label, option=False, choices=None):
        ttk.Label(parent, text=label).pack(anchor='w', pady=(9, 3))
        variables = self.option_variables if option else self.variables
        var = variables[key] = tk.StringVar()
        field = ttk.Combobox(parent, textvariable=var, values=choices, state='readonly') if choices else ttk.Entry(parent, textvariable=var)
        field.pack(fill='x'); var.trace_add('write', self.schedule)
        return field

    def text(self, parent, key, label, option=False, preset=None, height=5, code=True):
        head = ttk.Frame(parent); head.pack(fill='x', pady=(10, 3))
        ttk.Label(head, text=label).pack(side='left')
        box = ttk.Frame(parent); box.pack(fill='x')
        widget = tk.Text(box, height=height, width=30, wrap='word' if not code else 'none', undo=True,
                         font=('Consolas', 10) if code else ('Yu Gothic UI', 10))
        bar = ttk.Scrollbar(box, command=widget.yview); widget.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y'); widget.pack(fill='x', expand=True)
        if code:
            xbar = ttk.Scrollbar(parent, orient='horizontal', command=widget.xview)
            widget.configure(xscrollcommand=xbar.set); xbar.pack(fill='x')
        (self.option_texts if option else self.texts)[key] = widget
        widget.bind('<<Modified>>', self.modified)
        if preset:
            ttk.Button(head, text='プリセットから追加…', command=lambda: self.open_preset(widget, preset)).pack(side='right')
        return widget

    def output_text(self, label):
        frame = ttk.Frame(self.code_tabs); self.code_tabs.add(frame, text=label)
        widget = tk.Text(frame, width=25, height=12, wrap='none', font=('Consolas', 10), state='disabled')
        y = ttk.Scrollbar(frame, command=widget.yview); x = ttk.Scrollbar(frame, orient='horizontal', command=widget.xview)
        widget.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        y.pack(side='right', fill='y'); x.pack(side='bottom', fill='x'); widget.pack(fill='both', expand=True)
        return widget

    @staticmethod
    def put(widget, value, readonly=False):
        widget.configure(state='normal'); widget.delete('1.0', 'end'); widget.insert('1.0', value)
        widget.edit_reset(); widget.edit_modified(False)
        if readonly: widget.configure(state='disabled')

    def modified(self, event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False); self.schedule()

    def schedule(self, *_):
        if self.loading: return
        if self.job: self.app.after_cancel(self.job)
        self.job = self.app.after(180, self.refresh)

    def current(self):
        return self.events[self.selected] if 0 <= self.selected < len(self.events) else None

    def commit(self):
        if self.loading: return
        self.preamble = self.preamble_text.get('1.0', 'end-1c')
        event = self.current()
        if event is None: return
        old_id = event.get('id', '')
        for key, var in self.variables.items():
            event[key] = self.TYPE_LABELS.get(var.get(), var.get()) if key == 'type' else var.get()
        for key, text in self.texts.items(): event[key] = text.get('1.0', 'end-1c')
        if 0 <= self.selected_option < len(event['options']):
            option = event['options'][self.selected_option]
            option.update({key: var.get() for key, var in self.option_variables.items()})
            option.update({key: text.get('1.0', 'end-1c') for key, text in self.option_texts.items()})
        # Keep conventional generated translation keys aligned when the ID changes.
        new_id = event['id']
        if old_id and old_id != new_id:
            for key in ('title_key', 'desc_key'):
                if event[key].startswith(old_id + '.'):
                    event[key] = new_id + event[key][len(old_id):]
                    self.loading = True; self.variables[key].set(event[key]); self.loading = False
            for index, option in enumerate(event['options']):
                if option.get('name_key', '').startswith(old_id + '.'):
                    option['name_key'] = new_id + option['name_key'][len(old_id):]
                    if index == self.selected_option:
                        self.loading = True; self.option_variables['name_key'].set(option['name_key']); self.loading = False
        self.preamble = self.preamble_text.get('1.0', 'end-1c')

    def snapshot(self):
        self.commit()
        return copy.deepcopy(dict(events=self.events, preamble=self.preamble, selected=self.selected, selected_option=self.selected_option))

    def restore(self, data=None, legacy_slots=None, idea_slots=None):
        if self.job: self.app.after_cancel(self.job); self.job = None
        if data is not None:
            model.validate_event_project(data)
            self.events = copy.deepcopy(data['events']); self.preamble = data.get('preamble', '')
            for event in self.events:event.setdefault('options', [])
            self.selected = min(max(data.get('selected', 0), 0), len(self.events)-1)
            self.selected_option = data.get('selected_option', 0)
        else:
            self.events = model.from_legacy_slots(legacy_slots or [], idea_slots=idea_slots if idea_slots is not None else getattr(self.app, 'idea_slots_data', ()))
            self.preamble = ''; self.selected = 0 if self.events else -1; self.selected_option = 0
        self.search.set(''); self.load_current()

    def load_current(self):
        self.loading = True
        self.put(self.preamble_text, self.preamble)
        event = self.current()
        if event is None:
            self.tabs.pack_forget(); self.empty.pack(fill='both', expand=True)
        else:
            self.empty.pack_forget(); self.tabs.pack(fill='both', expand=True)
            for key, var in self.variables.items():
                value = event.get(key, False if isinstance(var, tk.BooleanVar) else '')
                if key == 'type': value = next((k for k,v in self.TYPE_LABELS.items() if v == value), '国家イベント')
                var.set(value)
            for key, text in self.texts.items(): self.put(text, event.get(key, ''))
            self.put(self.preamble_text, self.preamble)
            self.selected_option = min(max(self.selected_option, 0), len(event['options'])-1)
        self.load_option()
        self.loading = False
        self.refresh()

    def load_option(self):
        previous = self.loading; self.loading = True
        event = self.current(); options = event['options'] if event else []
        self.option_list.delete(0, 'end')
        for i, row in enumerate(options): self.option_list.insert('end', f'{i+1}  {row.get("name") or row.get("name_key") or "（未入力）"}')
        if 0 <= self.selected_option < len(options):
            self.option_form.pack(fill='both', expand=True)
            self.option_list.selection_set(self.selected_option)
            self.option_list.see(self.selected_option)
            option = options[self.selected_option]
            for key, var in self.option_variables.items(): var.set(option.get(key, ''))
            for key, widget in self.option_texts.items(): self.put(widget, option.get(key, ''))
        else: self.option_form.pack_forget()
        self.loading = previous

    def refresh_list(self):
        query = self.search.get().strip().casefold()
        desired = [(str(i), f'{row.get("id") or "（ID未入力）"}\n{row.get("title") or "（タイトル未入力）"}')
                   for i,row in enumerate(self.events) if query in (row.get('id','')+' '+row.get('title','')).casefold()]
        ids = [i for i,_ in desired]
        for item in self.list.get_children():
            if item not in ids: self.list.delete(item)
        for pos, (item, label) in enumerate(desired):
            if self.list.exists(item): self.list.item(item, text=label); self.list.move(item, '', pos)
            else: self.list.insert('', 'end', iid=item, text=label)
        if str(self.selected) in ids: self.list.selection_set(str(self.selected))

    def refresh(self):
        if self.job: self.app.after_cancel(self.job); self.job = None
        self.commit(); self.refresh_list()
        event = self.current()
        self.heading.set(f'{event.get("id") or "ID未入力"}  ·  選択肢 {len(event["options"])}個' if event else 'イベントを作成してください')
        if event:
            self.preview_title.configure(text=event.get('title') or event.get('title_key') or 'タイトル未入力')
            self.preview_desc.configure(text=event.get('desc') or event.get('desc_key') or '本文未入力')
            for child in self.preview_options.winfo_children(): child.destroy()
            for i, option in enumerate(event['options']):
                label = ttk.Label(self.preview_options, text=f'{i+1}.  {option.get("name") or option.get("name_key") or "選択肢"}',
                                  padding=10, wraplength=480, style='RemakeMuted.TLabel')
                label.pack(fill='x', pady=4)
            # Update list labels without touching the focused input or its undo history.
            for i, option in enumerate(event['options']):
                label = f'{i+1}  {option.get("name") or option.get("name_key") or "（未入力）"}'
                if self.option_list.get(i) != label:
                    self.option_list.delete(i); self.option_list.insert(i, label)
            if self.selected_option >= 0: self.option_list.selection_set(self.selected_option)
        rows = self.output_rows()
        try:
            self.put(self.code, model.export_events(rows, self.preamble), True)
            self.put(self.localisation, model.export_localisation(rows).lstrip('\ufeff'), True)
        except (ValueError, TypeError) as exc:
            self.put(self.code, '# 入力を確認してください\n# '+str(exc), True)
            self.put(self.localisation, '', True)
        issues = model.validate_events(self.events)
        self.issues.set(('確認: ' + ' / '.join(row['message'] for row in issues[:2]) + (f' ほか{len(issues)-2}件' if len(issues)>2 else ''))
                        if issues else f'{len(self.events)}件のイベント  ·  入力はプロジェクト保存の対象です')
        if hasattr(self.app, 'txt_loc'): self.app.generate_loc_code()

    def resize_preview(self, width):
        for widget in (self.preview_title, self.preview_desc, *self.preview_options.winfo_children()):
            widget.configure(wraplength=max(120, width-60))

    def on_select(self, _=None):
        chosen = self.list.selection()
        if self.loading or not chosen or int(chosen[0]) == self.selected: return
        self.commit(); self.selected = int(chosen[0]); self.selected_option = 0; self.load_current()

    def on_option_select(self, _=None):
        chosen = self.option_list.curselection()
        if self.loading or not chosen or chosen[0] == self.selected_option: return
        self.commit(); self.selected_option = chosen[0]; self.load_option()

    def new(self):
        self.commit()
        namespace = (self.current() or {}).get('id', 'MY_events.1').rsplit('.', 1)[0]
        self.events.append(model.new_event(self.events, namespace=namespace))
        self.search.set(''); self.selected = len(self.events)-1; self.selected_option = 0; self.load_current()
        self.tabs.select(0)

    def duplicate(self):
        self.commit(); event = self.current()
        if event is None: return
        duplicate = copy.deepcopy(event)
        old_id = event['id']; new_id = model.new_event(self.events, namespace=old_id.rsplit('.', 1)[0])['id']
        # Retain raw/baseline metadata so complex imported fields also survive duplication.
        duplicate['id'] = new_id; duplicate['title_key'] = new_id+'.t'; duplicate['desc_key'] = new_id+'.d'
        for i, option in enumerate(duplicate['options']):
            option['name_key'] = model.new_option(new_id, i)['name_key']
        self.events.append(duplicate); self.search.set(''); self.selected = len(self.events)-1; self.selected_option = 0; self.load_current()

    def delete(self):
        event = self.current()
        if event is None or not messagebox.askyesno('イベントを削除', f'{event["id"]} を削除しますか？', parent=self.app): return
        self.events.pop(self.selected); self.selected = min(self.selected, len(self.events)-1); self.selected_option = 0; self.load_current()

    def add_option(self):
        self.commit(); event = self.current()
        if event is None: return
        used = {o.get('name_key') for o in event['options']}; index = len(event['options'])
        option = model.new_option(event['id'], index)
        while option['name_key'] in used:
            index += 1; option = model.new_option(event['id'], index)
        event['options'].append(option); self.selected_option = len(event['options'])-1; self.load_option(); self.refresh()

    def duplicate_option(self):
        self.commit(); event = self.current()
        if event is None or self.selected_option < 0: return
        duplicate = copy.deepcopy(event['options'][self.selected_option])
        self.add_option(); duplicate['name_key'] = event['options'][-1]['name_key']
        # Keep raw source/baseline so nonstandard imported option metadata survives.
        event['options'][-1] = duplicate; self.load_option(); self.refresh()

    def delete_option(self):
        self.commit(); event = self.current()
        if event is None or self.selected_option < 0: return
        if not messagebox.askyesno('選択肢を削除', '選択中の選択肢を削除しますか？', parent=self.app): return
        event['options'].pop(self.selected_option); self.selected_option = min(self.selected_option, len(event['options'])-1)
        self.load_option(); self.refresh()

    def move_option(self, delta):
        self.commit(); event = self.current()
        if event is None: return
        i = self.selected_option; j = i+delta
        if not 0 <= i < len(event['options']) or not 0 <= j < len(event['options']): return
        event['options'][i], event['options'][j] = event['options'][j], event['options'][i]
        self.selected_option = j; self.load_option(); self.refresh()

    def open_preset(self, target, kind):
        dialog = core.ScriptPresetDialog(self.app, target, kind, self.schedule)
        if hasattr(self.app, 'colors'): self.app._style_plain_widgets(dialog)

    def import_file(self, path=None):
        path = path or filedialog.askopenfilename(parent=self.app, title='イベントを読み込み・追加', filetypes=[('HOI4イベント', '*.txt')])
        if not path: return False
        try:
            source = Path(path).read_text(encoding='utf-8-sig')
            wanted = set()
            def keys(nodes):
                for node in nodes:
                    if node.key in {'title', 'desc', 'name', 'text'} and node.value is not None: wanted.add(core.node_value(node))
                    keys(node.children)
            keys(core.parse_script(source))
            data = model.import_events(source, self.app._read_localisation_near(path, wanted))
            self.commit()
            used = {row['id'] for row in self.events}
            duplicates = [row['id'] for row in data['events'] if row['id'] in used]
            if duplicates: raise ValueError('同じIDがすでにあります: '+', '.join(duplicates))
            start = len(self.events); self.events.extend(data['events'])
            self.preamble = '\n\n'.join(filter(None, (self.preamble, data.get('preamble', ''))))
            self.selected = start; self.selected_option = 0; self.search.set(''); self.load_current()
            self.app.set_status(f'{len(data["events"])}件のイベントを追加しました')
            return True
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror('イベント読込', str(exc), parent=self.app); return False

    def output_rows(self):
        return self.events if self.output_scope.get() == 'すべて' else ([self.current()] if self.current() else [])

    def checked_output(self, all_events=False):
        self.commit(); rows = self.events if all_events else self.output_rows()
        if not rows: raise ValueError('出力するイベントを作成してください。')
        issues = model.validate_events(rows)
        errors = [row for row in issues if row['severity'] in ('error', 'エラー')]
        if errors: raise ValueError('\n'.join(f'{r["event_id"]}: {r["message"]}' for r in errors[:12]))
        core.parse_script(self.preamble)
        script = model.export_events(rows, self.preamble)
        core.parse_script(script)
        return script, model.export_localisation(rows).lstrip('\ufeff')

    def copy_output(self):
        try:
            script, loc = self.checked_output()
            value = loc if self.code_tabs.index('current') == 1 else script
            self.app.clipboard_clear(); self.app.clipboard_append(value); self.app.set_status('イベントの出力をコピーしました')
        except ValueError as exc: messagebox.showerror('イベント出力', str(exc), parent=self.app)

    def save_script(self): self.save_output(False)
    def save_loc(self): self.save_output(True)

    def save_output(self, localisation=False):
        try: script, loc = self.checked_output()
        except ValueError as exc:
            messagebox.showerror('イベント出力', str(exc), parent=self.app); return False
        path = filedialog.asksaveasfilename(parent=self.app, title='日本語翻訳を保存' if localisation else 'イベントを保存',
                    defaultextension='.yml' if localisation else '.txt', initialfile='studio_events_l_japanese.yml' if localisation else 'studio_events.txt',
                    filetypes=[('日本語翻訳', '*.yml')] if localisation else [('HOI4イベント', '*.txt')])
        if not path: return False
        try:
            core.atomic_write_text(path, loc if localisation else script, encoding='utf-8-sig' if localisation else 'utf-8', backup=True)
            self.app.set_status(f'保存しました: {Path(path).name}'); return True
        except OSError as exc: messagebox.showerror('保存エラー', str(exc), parent=self.app); return False

    def export_mod(self):
        try: script, loc = self.checked_output(all_events=True)
        except ValueError as exc:
            messagebox.showerror('イベント出力', str(exc), parent=self.app); return False
        folder = filedialog.askdirectory(parent=self.app, title='出力先のModフォルダーを選択')
        if not folder: return False
        root = Path(folder)
        files = [(root/'events/studio_events.txt', script, 'utf-8'),
                 (root/'localisation/japanese/studio_events_l_japanese.yml', loc, 'utf-8-sig')]
        existing = [str(p) for p,_,_ in files if p.exists()]
        if existing and not messagebox.askyesno('出力先を確認', '次のファイルをバックアップして更新します。\n\n'+'\n'.join(existing), parent=self.app): return False
        written = []
        try:
            for path, text, encoding in files:
                path.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_write_text(path, text, encoding=encoding, backup=True); written.append(str(path))
            self.app.set_status(f'{len(self.events)}件のイベントと日本語翻訳を出力しました: {root}')
            messagebox.showinfo('出力完了', '\n'.join(written), parent=self.app); return True
        except OSError as exc:
            messagebox.showerror('出力エラー', str(exc)+'\n保存済み: '+'\n'.join(written), parent=self.app); return False
