"""見本プラグイン：かんたんイベント作成。プラグインから Mod のコードを作る見本です。

・入力した内容から、イベントのファイル（events/）と日本語の翻訳ファイル（localisation/japanese/）を作ります。
・export_files() で返したファイルは、アプリの「すべてをModへ出力」に入り、チェックやModテストもかかります。
  NFの報酬で country_event = ID と書けば、チェックでも「ない」とは言われません。
・入力はプロジェクトと一緒に保存されます（snapshot / restore）。"""
import re
import tkinter as tk
from tkinter import ttk

PLUGIN = {
    'id': 'simple_events',
    'name': 'かんたんイベント作成（見本）',
    'version': '1.0',
    'author': 'Mod Maker Studio',
    'description': 'タイトル・本文・選択肢と効果を入れるだけで、国家イベントのコードと翻訳を作ります。「すべてをModへ出力」に入ります（プラグインでコードを作る見本）。',
}

NAME = re.compile(r'[a-z_][a-z0-9_]*')
PICTURE = 'GFX_report_event_generic_read_write'


def new_event(number):
    return dict(number=str(number), title='新しいイベント', desc='', options='わかった | add_political_power = 10')


class EventsPage(ttk.Frame):
    def __init__(self, parent, api):
        super().__init__(parent)
        self.api = api
        self.data = dict(file='plugin_events', namespace='plugin_ev', events=[new_event(1)])
        self.current = 0
        head = ttk.Frame(self)
        head.pack(fill='x', pady=(0, 6))
        self.file = tk.StringVar()
        self.namespace = tk.StringVar()
        ttk.Label(head, text='ファイル名').pack(side='left')
        ttk.Entry(head, textvariable=self.file, width=20).pack(side='left', padx=(4, 12))
        ttk.Label(head, text='名前空間').pack(side='left')
        ttk.Entry(head, textvariable=self.namespace, width=16).pack(side='left', padx=(4, 12))
        ttk.Button(head, text='コード生成', command=self.preview).pack(side='right')
        body = ttk.PanedWindow(self, orient='horizontal')
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body, width=200)
        body.add(left, weight=0)
        self.listbox = tk.Listbox(left, exportselection=False, width=26)
        self.listbox.pack(fill='both', expand=True)
        self.listbox.bind('<<ListboxSelect>>', lambda _e: self.choose())
        buttons = ttk.Frame(left)
        buttons.pack(fill='x', pady=(4, 0))
        ttk.Button(buttons, text='＋ 追加', command=self.add).pack(side='left')
        ttk.Button(buttons, text='削除', command=self.delete).pack(side='left', padx=4)
        form = ttk.Frame(body, padding=(10, 0, 0, 0))
        body.add(form, weight=1)
        self.number = tk.StringVar()
        self.title = tk.StringVar()
        row = ttk.Frame(form)
        row.pack(fill='x')
        ttk.Label(row, text='番号').pack(side='left')
        ttk.Entry(row, textvariable=self.number, width=6).pack(side='left', padx=(4, 12))
        ttk.Label(row, text='タイトル').pack(side='left')
        ttk.Entry(row, textvariable=self.title).pack(side='left', fill='x', expand=True, padx=(4, 0))
        ttk.Label(form, text='本文').pack(anchor='w', pady=(8, 2))
        self.desc = tk.Text(form, height=6, wrap='word', font=('Yu Gothic UI', 10))
        self.desc.pack(fill='x')
        ttk.Label(form, text='選択肢（1行に1つ。「選択肢の文 | 効果」。効果はHOI4のコード、なくてもよい）').pack(anchor='w', pady=(8, 2))
        self.options = tk.Text(form, height=5, wrap='none', font=('Consolas', 10))
        self.options.pack(fill='x')
        ttk.Label(form, text='生成コード').pack(anchor='w', pady=(8, 2))
        self.code = tk.Text(form, height=12, wrap='none', font=('Consolas', 9), state='disabled')
        self.code.pack(fill='both', expand=True)
        self.message = tk.StringVar()
        ttk.Label(form, textvariable=self.message, foreground='#b5651d').pack(anchor='w', pady=(4, 0))
        self.load_form()

    # --- form <-> data ------------------------------------------------------------------------------
    def commit(self):
        self.data['file'] = self.file.get().strip()
        self.data['namespace'] = self.namespace.get().strip()
        if self.data['events']:
            self.data['events'][self.current] = dict(number=self.number.get().strip(), title=self.title.get(),
                                                     desc=self.desc.get('1.0', 'end-1c'), options=self.options.get('1.0', 'end-1c'))

    def load_form(self):
        self.file.set(self.data.get('file', ''))
        self.namespace.set(self.data.get('namespace', ''))
        events = self.data['events']
        self.listbox.delete(0, 'end')
        for event in events:
            self.listbox.insert('end', f'{event.get("number")}  {event.get("title")}')
        self.current = min(self.current, max(0, len(events) - 1))
        event = events[self.current] if events else new_event(1)
        self.number.set(event.get('number', ''))
        self.title.set(event.get('title', ''))
        for widget, key in ((self.desc, 'desc'), (self.options, 'options')):
            widget.delete('1.0', 'end')
            widget.insert('1.0', event.get(key, ''))
        if events:
            self.listbox.selection_clear(0, 'end')
            self.listbox.selection_set(self.current)

    def choose(self):
        picked = self.listbox.curselection()
        if picked and picked[0] != self.current:
            self.commit()
            self.current = picked[0]
            self.load_form()

    def add(self):
        self.commit()
        used = {int(e['number']) for e in self.data['events'] if str(e.get('number', '')).isdigit()}
        self.data['events'].append(new_event(max(used, default=0) + 1))
        self.current = len(self.data['events']) - 1
        self.load_form()

    def delete(self):
        if self.data['events']:
            del self.data['events'][self.current]
            self.current = max(0, self.current - 1)
            self.load_form()

    # --- code -------------------------------------------------------------------------------------
    def build(self):
        """{path: text}。入力に誤りがあれば ValueError（アプリが「出力できません」と表示します）。"""
        self.commit()
        stem, space = self.data['file'], self.data['namespace']
        if not NAME.fullmatch(stem):
            raise ValueError('ファイル名は半角英小文字・数字・_ で書いてください。')
        if not NAME.fullmatch(space):
            raise ValueError('名前空間は半角英小文字・数字・_ で書いてください。')
        if not self.data['events']:
            return {}
        blocks, texts, numbers = [f'add_namespace = {space}'], {}, set()
        for event in self.data['events']:
            number = str(event.get('number', '')).strip()
            if not number.isdigit() or number in numbers:
                raise ValueError(f'イベントの番号「{number}」が数字でないか、重なっています。')
            numbers.add(number)
            eid = f'{space}.{number}'
            texts[f'{eid}.t'] = event.get('title', '')
            texts[f'{eid}.d'] = event.get('desc', '')
            lines = ['country_event = {', f'\tid = {eid}', f'\ttitle = {eid}.t', f'\tdesc = {eid}.d', f'\tpicture = {PICTURE}',
                     '\tis_triggered_only = yes']
            options = [line for line in event.get('options', '').splitlines() if line.strip()] or ['OK']
            for index, line in enumerate(options):
                text, _, effect = line.partition('|')
                key = f'{eid}.{chr(ord("a") + index)}'
                texts[key] = text.strip() or 'OK'
                lines += ['\toption = {', f'\t\tname = {key}']
                if effect.strip():
                    lines.append('\t\t' + effect.strip())
                lines.append('\t}')
            lines.append('}')
            block = '\n'.join(lines)
            problems = self.api.check_script(block)
            if problems:
                line, column, message = problems[0]
                raise ValueError(f'イベント {eid} の効果：{line}行目 {message}')
            blocks.append(block)
        return {f'events/{stem}.txt': '\n\n'.join(blocks) + '\n',
                f'localisation/japanese/{stem}_l_japanese.yml': self.api.localisation(texts)}

    def preview(self):
        try:
            files = self.build()
            text = '\n'.join(f'# {path}\n{code}' for path, code in files.items())
            self.message.set('見本のままなので、まだ出力されません。内容を変えると「すべてをModへ出力」に入ります。' if self.untouched()
                             else f'{len(files)}ファイルを作りました。「すべてをModへ出力」で出力されます。')
        except ValueError as exc:
            text = ''
            self.message.set(str(exc))
        self.listbox.delete(0, 'end')
        for event in self.data['events']:
            self.listbox.insert('end', f'{event.get("number")}  {event.get("title")}')
        if self.data['events']:
            self.listbox.selection_set(self.current)
        self.code.configure(state='normal')
        self.code.delete('1.0', 'end')
        self.code.insert('1.0', text)
        self.code.configure(state='disabled')

    # --- アプリとのつながり --------------------------------------------------------------------------
    def untouched(self):
        """最初の見本のままか。見本のイベントは、頼まれていないので Mod に出しません。"""
        self.commit()
        return self.data['events'] == [new_event(1)]

    def export_files(self):
        return {} if self.untouched() else self.build()

    def snapshot(self):
        self.commit()
        return {'file': self.data['file'], 'namespace': self.data['namespace'], 'events': [dict(e) for e in self.data['events']]}

    def restore(self, data):
        if isinstance(data, dict) and isinstance(data.get('events'), list):
            self.data = dict(file=str(data.get('file', 'plugin_events')), namespace=str(data.get('namespace', 'plugin_ev')),
                             events=[dict(e) for e in data['events'] if isinstance(e, dict)])
        else:
            self.data = dict(file='plugin_events', namespace='plugin_ev', events=[new_event(1)])
        self.current = 0
        self.load_form()


def create_page(parent, api):
    return EventsPage(parent, api)
