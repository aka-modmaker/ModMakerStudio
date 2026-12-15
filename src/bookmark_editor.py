"""Country selection screen (common/bookmarks) editor with a preview of the game's layout."""
from __future__ import annotations
import copy
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import hoi4modstudio as core

KINDS = {'major': '大国（上段）', 'minor': '小国（旗の一覧）', 'other': 'その他の国家（---）'}
KIND_KEYS = {label: key for key, label in KINDS.items()}
IDEOLOGIES = ('democratic', 'fascism', 'communism', 'neutrality')
IDEOLOGY_LABELS = {'democratic': '民主主義', 'fascism': 'ファシズム', 'communism': '共産主義', 'neutrality': '非同盟'}
TAG_RE = re.compile(r'[A-Z0-9]{3}')
KEY_RE = re.compile(r'[A-Za-z0-9_.\-]+')
LOC_LINE = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*(?:#.*)?$')


def new_country(kind='major', tag='MYC'):
    return dict(tag=tag, kind=kind, history=f'{tag}_STUDIO_BOOKMARK_DESC', ideology='' if kind == 'other' else 'neutrality',
                ideas=[], focuses=[], extra='')


def default_bookmark():
    data = dict(file='studio_bookmark.txt', name_key='STUDIO_BOOKMARK_NAME', desc_key='STUDIO_BOOKMARK_DESC',
                date='1936.1.1.12', picture='GFX_select_date_1936', default_country='MYC', default='yes', extra='',
                countries=[new_country('major', 'MYC'), new_country('other', '---')], texts={}, base_texts={})
    data['countries'][1].update(tag='---', history='OTHER_STUDIO_BOOKMARK_DESC')
    data['texts'].update({'STUDIO_BOOKMARK_NAME': '新しいシナリオ', 'STUDIO_BOOKMARK_DESC': '',
                          'MYC_STUDIO_BOOKMARK_DESC': '', 'OTHER_STUDIO_BOOKMARK_DESC': ''})
    return data


def read_localisation(paths, wanted=None):
    """Read Paradox YAML key/value pairs (only `wanted` keys when given). Later files win."""
    texts = {}
    for path in paths:
        try:
            lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
        except (OSError, UnicodeError):
            continue
        for line in lines:
            match = LOC_LINE.match(line)
            if match and (wanted is None or match[1] in wanted):
                texts[match[1]] = match[2].replace('\\n', '\n').replace('\\"', '"')
    return texts


def _raw(source, node):
    """Source text of a node, re-indented relative to its own line."""
    line_start = source.rfind('\n', 0, node.start) + 1
    indent = source[line_start:node.start]
    lines = source[node.start:node.end].split('\n')
    return '\n'.join([lines[0]] + [line[len(indent):] if line.startswith(indent) else line.lstrip() for line in lines[1:]])


def parse_bookmark(source, file_name='studio_bookmark.txt'):
    """Read the first bookmark of a common/bookmarks file into the editor's data model."""
    nodes = core.parse_script(source)
    container = core.find_node(nodes, 'bookmarks')
    bookmark = core.find_node(container.children if container else nodes, 'bookmark')
    if bookmark is None or bookmark.value is not None:
        raise ValueError('bookmark = { ... } が見つかりません。')
    data = default_bookmark()
    data.update(file=file_name, countries=[], texts={}, base_texts={}, extra='', default='no')
    fields = {'name': 'name_key', 'desc': 'desc_key', 'date': 'date', 'picture': 'picture', 'default_country': 'default_country', 'default': 'default'}
    extras = []
    for node in bookmark.children:
        if node.key in fields and node.value is not None:
            data[fields[node.key]] = core.node_value(node)
        elif node.value is None and node.key and (node.key == '---' or TAG_RE.fullmatch(node.key)):
            row = new_country('other' if node.key == '---' else 'major', node.key)
            row.update(history='', ideology='')
            rest = []
            for child in node.children:
                if child.key == 'minor' and core.node_value(child) == 'yes' and row['kind'] != 'other':
                    row['kind'] = 'minor'
                elif child.key in ('history', 'ideology') and child.value is not None:
                    row[child.key] = core.node_value(child)
                elif child.key in ('ideas', 'focuses') and child.value is None:
                    row[child.key] = [core.node_value(item) for item in child.children if item.key is None and item.value is not None]
                else:
                    rest.append(_raw(source, child))
            row['extra'] = '\n'.join(rest)
            data['countries'].append(row)
        else:
            extras.append(_raw(source, node))
    data['extra'] = '\n'.join(extras)
    return data


def validate_bookmark(data):
    if not isinstance(data, dict) or not isinstance(data.get('countries'), list):
        raise ValueError('国家選択画面のデータ形式が不正です。')
    if not re.fullmatch(r'[A-Za-z0-9_\-]+\.txt', data.get('file', '')):
        raise ValueError('ファイル名は英数字・_・- と .txt で指定してください（例 the_gathering_storm.txt）。')
    for field, label in (('name_key', '名前のキー'), ('desc_key', '説明のキー'), ('picture', '画像（GFX）')):
        if not KEY_RE.fullmatch(data.get(field, '')):
            raise ValueError(f'{label}は英数字・_・. ・- で入力してください。')
    if not re.fullmatch(r'\d{1,4}\.\d{1,2}\.\d{1,2}(\.\d{1,2})?', data.get('date', '')):
        raise ValueError('開始日は 1936.1.1.12 の形式で入力してください。')
    if not TAG_RE.fullmatch(data.get('default_country', '')):
        raise ValueError('最初に選択される国は大文字3文字のタグで入力してください。')
    if not data['countries']:
        raise ValueError('国を1つ以上追加してください。')
    if sum(row['kind'] == 'other' for row in data['countries']) > 1:
        raise ValueError('「その他の国家」は1つだけにしてください。')
    for index, row in enumerate(data['countries'], 1):
        name = f"{index}番目（{row.get('tag', '')}）"
        if row['kind'] != 'other' and not TAG_RE.fullmatch(row.get('tag', '')):
            raise ValueError(f'{name}: タグは大文字・数字3文字で入力してください。')
        if row.get('history') and not KEY_RE.fullmatch(row['history']):
            raise ValueError(f'{name}: 解説のキーは英数字・_・. ・- で入力してください。')
        if row.get('ideology') and not KEY_RE.fullmatch(row['ideology']):
            raise ValueError(f'{name}: イデオロギーはIDで入力してください（例 fascism）。')
        for field in ('ideas', 'focuses'):
            if any(not KEY_RE.fullmatch(value) for value in row.get(field, [])):
                raise ValueError(f'{name}: 国民精神・国家方針はIDを1行に1つずつ入力してください。')
        if row.get('extra'):
            try:
                core.parse_script(row['extra'])
            except ValueError as exc:
                raise ValueError(f'{name}: 詳細設定の書式エラー: {exc}') from None
    if data.get('extra'):
        try:
            core.parse_script(data['extra'])
        except ValueError as exc:
            raise ValueError(f'ブックマークの詳細設定の書式エラー: {exc}') from None


def _indent(text, level):
    return '\n'.join(('\t' * level + line) if line.strip() else '' for line in text.splitlines())


def build_bookmark_files(data):
    validate_bookmark(data)
    lines = ['bookmarks = {', '\tbookmark = {', f'\t\tname = "{data["name_key"]}"', f'\t\tdesc = "{data["desc_key"]}"',
             f'\t\tdate = {data["date"]}', f'\t\tpicture = "{data["picture"]}"', f'\t\tdefault_country = "{data["default_country"]}"']
    if data.get('default') == 'yes':
        lines.append('\t\tdefault = yes')
    if data.get('extra'):
        lines.append(_indent(data['extra'], 2))
    for row in data['countries']:
        body = []
        if row['kind'] == 'minor':
            body.append('minor = yes')
        if row.get('history'):
            body.append(f'history = "{row["history"]}"')
        if row.get('ideology') and row['kind'] != 'other':
            body.append(f'ideology = {row["ideology"]}')
        if row.get('extra'):
            body.append(row['extra'])
        for field in ('ideas', 'focuses'):
            if row.get(field):
                body.append(f'{field} = {{\n' + '\n'.join('\t' + value for value in row[field]) + '\n}')
        tag = '---' if row['kind'] == 'other' else row['tag']
        lines += ['', f'\t\t"{tag}" = {{', _indent('\n'.join(body), 3), '\t\t}']
    lines += ['\t}', '}', '']
    code = '\n'.join(lines)
    core.parse_script(code)
    stem = data['file'][:-4]
    files = {f'common/bookmarks/{data["file"]}': code}
    # Only texts that differ from the game (or are new) are written; `replace` lets them override the game's keys.
    keys = [data['name_key'], data['desc_key'], *[row['history'] for row in data['countries'] if row.get('history')]]
    changed = {key: data['texts'][key] for key in dict.fromkeys(keys) if key in data['texts'] and data['texts'][key] != data['base_texts'].get(key)}
    if changed:
        files[f'localisation/japanese/replace/studio_bookmark_{stem}_l_japanese.yml'] = 'l_japanese:\n' + ''.join(
            f' {key}:0 "{core.localisation_text(value)}"\n' for key, value in changed.items())
    return files


class BookmarkEditor(ttk.Frame):
    PREVIEW_HEIGHT = 300

    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio = studio
        self.data = default_bookmark()
        self.current = None
        self.export_root = None
        self.game = core.find_hoi4_install()
        self._names = None
        self._flags = {}
        self._job = None
        self._build()
        self.refresh_list()
        self.select(0)

    # --- Layout ---------------------------------------------------------------------------------

    def _build(self):
        bar = ttk.Frame(self, padding=(0, 0, 0, 8))
        bar.pack(fill=tk.X)
        ttk.Label(bar, text='ゲームのシナリオ:').pack(side=tk.LEFT)
        self.source_choice = ttk.Combobox(bar, state='readonly', width=24, values=self.game_bookmarks())
        if self.source_choice.cget('values'):
            self.source_choice.current(0)
        self.source_choice.pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text='読み込んで編集', command=self.load_game_bookmark).pack(side=tk.LEFT)
        ttk.Button(bar, text='Modのファイルを開く…', command=self.load_file).pack(side=tk.LEFT, padx=6)
        ttk.Button(bar, text='新規', command=self.reset).pack(side=tk.LEFT)
        ttk.Button(bar, text='Modへ出力', command=self.export, style='Accent.TButton').pack(side=tk.RIGHT)
        ttk.Button(bar, text='コードを確認', command=self.preview_code).pack(side=tk.RIGHT, padx=6)
        self.status = tk.StringVar(value='ゲームのシナリオを読み込むと、今の国家選択画面をそのまま編集できます。')
        ttk.Label(self, textvariable=self.status, wraplength=1000).pack(fill=tk.X, pady=(0, 6))

        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(split, padding=(0, 0, 8, 0))
        split.add(left, weight=1)
        ttk.Label(left, text='表示する国（上から順に表示）').pack(anchor='w')
        self.listing = ttk.Treeview(left, columns=('kind', 'tag', 'name', 'version'), show='headings', selectmode='browse', height=16)
        for key, title, width in (('kind', '種類', 70), ('tag', 'タグ', 50), ('name', '国名', 110), ('version', '版・条件', 120)):
            self.listing.heading(key, text=title)
            self.listing.column(key, width=width, minwidth=40)
        scroll = ttk.Scrollbar(left, command=self.listing.yview)
        self.listing.configure(yscrollcommand=scroll.set)
        buttons = ttk.Frame(left)
        buttons.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        for index, (text, command) in enumerate((('大国を追加', lambda: self.add('major')), ('小国を追加', lambda: self.add('minor')),
                                                 ('複製', self.duplicate), ('削除', self.remove), ('↑ 上へ', lambda: self.move(-1)), ('↓ 下へ', lambda: self.move(1)))):
            ttk.Button(buttons, text=text, command=command).grid(row=index // 2, column=index % 2, sticky='ew', padx=2, pady=2)
        buttons.columnconfigure((0, 1), weight=1)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.listing.pack(fill=tk.BOTH, expand=True)
        self.listing.bind('<<TreeviewSelect>>', self._on_select)

        right = ttk.Frame(split)
        split.add(right, weight=3)
        self.canvas = tk.Canvas(right, height=self.PREVIEW_HEIGHT, highlightthickness=0, background='#1d1f1c')
        self.canvas.pack(fill=tk.X)
        self.canvas.bind('<Configure>', lambda _e: self.schedule_draw())
        self.canvas.bind('<Button-1>', self._click_preview)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self._build_country_tab()
        self._build_bookmark_tab()
        code = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(code, text='生成コード')
        self.code_tab = code
        self.code = tk.Text(code, wrap='none', font=('Consolas', 10), height=12)
        self.code.pack(fill=tk.BOTH, expand=True)

    def _form(self, parent, row, label, widget):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='nw', padx=4, pady=4)
        widget.grid(row=row, column=1, sticky='nsew', padx=4, pady=4)
        widget.bind('<KeyRelease>', self._changed, add='+')
        widget.bind('<FocusOut>', self._changed, add='+')
        return widget

    def _build_country_tab(self):
        page = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(page, text='選択中の国')
        top = ttk.Frame(page)
        top.grid(row=0, column=0, columnspan=4, sticky='ew')
        self.f_tag = ttk.Entry(top, width=8)
        self.f_kind = ttk.Combobox(top, state='readonly', values=list(KINDS.values()), width=20)
        self.f_ideology = ttk.Combobox(top, values=IDEOLOGIES, width=18)
        from jp_labels import localise_combobox, PARTIES
        localise_combobox(self.f_ideology, PARTIES)
        for column, (label, widget) in enumerate((('タグ', self.f_tag), ('種類', self.f_kind), ('イデオロギー', self.f_ideology))):
            ttk.Label(top, text=label).grid(row=0, column=column * 2, padx=(0 if column == 0 else 12, 4))
            widget.grid(row=0, column=column * 2 + 1)
            widget.bind('<KeyRelease>', self._changed, add='+')
            widget.bind('<FocusOut>', self._changed, add='+')
        for widget in (self.f_kind, self.f_ideology):
            widget.bind('<<ComboboxSelected>>', self._changed, add='+')
        self.f_history = self._form(page, 1, '解説のキー', ttk.Entry(page))
        self.f_text = self._form(page, 2, '解説文（右側の歴史の概要）', tk.Text(page, height=5, wrap='word', font=('Yu Gothic UI', 10)))
        self.f_ideas = self._form(page, 3, '国民精神（1行に1つ）', tk.Text(page, height=4, width=28, font=('Consolas', 10)))
        self.f_focuses = tk.Text(page, height=4, width=28, font=('Consolas', 10))
        ttk.Label(page, text='国家方針（1行に1つ）').grid(row=3, column=2, sticky='nw', padx=4, pady=4)
        self.f_focuses.grid(row=3, column=3, sticky='nsew', padx=4, pady=4)
        for event in ('<KeyRelease>', '<FocusOut>'):
            self.f_focuses.bind(event, self._changed, add='+')
        self.f_extra = tk.Text(page, height=4, wrap='none', font=('Consolas', 10))
        ttk.Label(page, text='詳細設定（version・DLC条件・肖像の指定など。そのまま出力）').grid(row=4, column=0, columnspan=4, sticky='w', padx=4, pady=(8, 0))
        self.f_extra.grid(row=5, column=0, columnspan=4, sticky='nsew', padx=4, pady=4)
        for event in ('<KeyRelease>', '<FocusOut>'):
            self.f_extra.bind(event, self._changed, add='+')
        ttk.Label(page, text='上段は大国と「その他の国家」、下段の旗は小国です。画面で見えるのは国民精神・国家方針の最初の3つまでです。', wraplength=760).grid(row=6, column=0, columnspan=4, sticky='w', padx=4)
        page.columnconfigure(1, weight=2)
        page.columnconfigure(3, weight=1)
        page.rowconfigure(2, weight=1)

    def _build_bookmark_tab(self):
        page = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(page, text='シナリオ全体')
        self.b_fields = {}
        for row, (key, label) in enumerate((('file', '出力ファイル名（同じ名前でゲームのシナリオを上書き）'), ('name_key', '名前のキー'), ('name', '名前（日本語）'),
                                            ('desc_key', '説明のキー'), ('date', '開始日（例 1936.1.1.12）'), ('picture', '画像（GFX）'), ('default_country', '最初に選択される国'))):
            self.b_fields[key] = self._form(page, row, label, ttk.Entry(page, width=40))
        self.b_desc = self._form(page, 7, '説明（日本語）', tk.Text(page, height=3, wrap='word', font=('Yu Gothic UI', 10)))
        self.b_default = tk.BooleanVar(value=True)
        ttk.Checkbutton(page, text='既定のシナリオにする（default = yes）', variable=self.b_default, command=self.commit).grid(row=8, column=1, sticky='w', padx=4)
        self.b_extra = self._form(page, 9, '詳細設定（filters など。そのまま出力）', tk.Text(page, height=4, wrap='none', font=('Consolas', 10)))
        page.columnconfigure(1, weight=1)

    # --- Data <-> form ---------------------------------------------------------------------------

    @staticmethod
    def _set(widget, value):
        if isinstance(widget, tk.Text):
            widget.delete('1.0', 'end')
            widget.insert('1.0', value)
        else:
            widget.delete(0, 'end')
            widget.insert(0, value)

    @staticmethod
    def _get(widget):
        return widget.get('1.0', 'end-1c') if isinstance(widget, tk.Text) else widget.get()

    def _changed(self, _event=None):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(400, self.commit)

    def load_form(self):
        data = self.data
        for key, widget in self.b_fields.items():
            self._set(widget, data['texts'].get(data['name_key'], '') if key == 'name' else data.get(key, ''))
        self._set(self.b_desc, data['texts'].get(data['desc_key'], ''))
        self._set(self.b_extra, data.get('extra', ''))
        self.b_default.set(data.get('default') == 'yes')
        row = self.data['countries'][self.current] if self.current is not None and self.current < len(self.data['countries']) else None
        for widget, value in ((self.f_tag, row and row['tag']), (self.f_ideology, row and row['ideology']), (self.f_history, row and row['history']),
                              (self.f_text, row and data['texts'].get(row['history'], '')), (self.f_ideas, row and '\n'.join(row['ideas'])),
                              (self.f_focuses, row and '\n'.join(row['focuses'])), (self.f_extra, row and row['extra'])):
            self._set(widget, value or '')
        self.f_kind.set(KINDS[row['kind']] if row else '')

    def commit(self):
        """Copy the form into the data (no Tcl variable traces, so IME input stays intact)."""
        self._job = None
        data = self.data
        for key, widget in self.b_fields.items():
            value = self._get(widget).strip()
            if key == 'name':
                data['texts'][data['name_key']] = self._get(widget)
            else:
                data[key] = value.upper() if key == 'default_country' else value
        data['texts'][data['desc_key']] = self._get(self.b_desc)
        data['extra'] = self._get(self.b_extra).strip()
        data['default'] = 'yes' if self.b_default.get() else 'no'
        if self.current is not None and self.current < len(data['countries']):
            row = data['countries'][self.current]
            row['kind'] = KIND_KEYS.get(self.f_kind.get(), row['kind'])
            row['tag'] = '---' if row['kind'] == 'other' else self._get(self.f_tag).strip().upper()
            row['ideology'] = self._get(self.f_ideology).strip()
            row['history'] = self._get(self.f_history).strip()
            if row['history']:
                data['texts'][row['history']] = self._get(self.f_text)
            row['ideas'] = self._get(self.f_ideas).split()
            row['focuses'] = self._get(self.f_focuses).split()
            row['extra'] = self._get(self.f_extra).strip()
            self._update_row(self.current)
        self.schedule_draw()

    def snapshot(self):
        self.commit()
        return copy.deepcopy(self.data)

    def restore(self, data=None):
        if data:
            try:
                validate_bookmark(data)
                self.data = copy.deepcopy(data)
                self.data.setdefault('texts', {})
                self.data.setdefault('base_texts', {})
            except (ValueError, KeyError, TypeError):
                self.data = default_bookmark()
        else:
            self.data = default_bookmark()
        self.refresh_list()
        self.select(0)

    def output(self):
        return build_bookmark_files(self.snapshot())

    # --- Country list --------------------------------------------------------------------------

    def _row_values(self, row):
        kind = {'major': '大国', 'minor': '小国', 'other': 'その他'}[row['kind']]
        version = ' '.join(m[1] for m in re.finditer(r'version\s*=\s*(\S+)', row.get('extra', '')))
        if 'required_dlc' in row.get('extra', ''):
            version += '（DLCあり）'
        elif 'NOT' in row.get('extra', '') and 'has_dlc' in row.get('extra', ''):
            version += '（DLCなし）'
        return kind, row['tag'], self.country_name(row) if row['kind'] != 'other' else 'その他の国家', version

    def _update_row(self, index):
        iid = str(index)
        if self.listing.exists(iid):
            self.listing.item(iid, values=self._row_values(self.data['countries'][index]))

    def refresh_list(self):
        self.listing.delete(*self.listing.get_children())
        for index, row in enumerate(self.data['countries']):
            self.listing.insert('', 'end', iid=str(index), values=self._row_values(row))
        majors = sum(row['kind'] != 'minor' for row in self.data['countries'])
        if majors > 8:
            self.status.set(f'上段（大国とその他の国家）が{majors}件あります。ゲームの上段に収まるのは8件程度です。')
        self.schedule_draw()

    def select(self, index):
        if not self.data['countries']:
            self.current = None
            self.load_form()
            return
        index = max(0, min(index, len(self.data['countries']) - 1))
        self.current = index
        self.listing.selection_set(str(index))
        self.listing.see(str(index))
        self.load_form()
        self.schedule_draw()

    def _on_select(self, _event=None):
        selected = self.listing.selection()
        if not selected or int(selected[0]) == self.current:
            return
        self.commit()
        self.current = int(selected[0])
        self.load_form()
        self.tabs.select(0)
        self.schedule_draw()

    def add(self, kind):
        self.commit()
        used = {row['tag'] for row in self.data['countries']}
        number = 1
        while f'M{number:02d}' in used:
            number += 1
        row = new_country(kind, f'M{number:02d}')
        self.data['texts'].setdefault(row['history'], '')
        position = len(self.data['countries']) if kind == 'minor' else next((i for i, r in enumerate(self.data['countries']) if r['kind'] != 'major'), len(self.data['countries']))
        self.data['countries'].insert(position, row)
        self.refresh_list()
        self.select(position)
        self.f_tag.focus_set()
        self.f_tag.selection_range(0, 'end')
        self.status.set('タグ・解説文・国民精神・国家方針を入力してください。')

    def duplicate(self):
        if self.current is None:
            return
        self.commit()
        row = copy.deepcopy(self.data['countries'][self.current])
        self.data['countries'].insert(self.current + 1, row)
        self.refresh_list()
        self.select(self.current + 1)

    def remove(self):
        if self.current is None:
            return
        row = self.data['countries'][self.current]
        if not messagebox.askyesno('国の削除', f"{row['tag']} を国家選択画面から外しますか？", parent=self):
            return
        del self.data['countries'][self.current]
        self.refresh_list()
        self.select(self.current)

    def move(self, step):
        if self.current is None:
            return
        self.commit()
        target = self.current + step
        rows = self.data['countries']
        if not 0 <= target < len(rows):
            return
        rows[self.current], rows[target] = rows[target], rows[self.current]
        self.refresh_list()
        self.select(target)

    # --- Loading -------------------------------------------------------------------------------

    def game_bookmarks(self):
        folder = Path(self.game) / 'common/bookmarks' if self.game else None
        return sorted(path.name for path in folder.glob('*.txt')) if folder and folder.is_dir() else []

    def _localisation_files(self, roots, pattern):
        files = []
        for root in roots:
            folder = Path(root) / 'localisation/japanese'
            if folder.is_dir():
                files += sorted(folder.rglob(pattern))
        return files

    def load_source(self, source, file_name, roots):
        data = parse_bookmark(source, file_name)
        keys = {data['name_key'], data['desc_key'], *[row['history'] for row in data['countries'] if row['history']]}
        game_texts = read_localisation(self._localisation_files([self.game] if self.game else [], '*bookmark*.yml'), keys)
        texts = dict(game_texts)
        texts.update(read_localisation(self._localisation_files([r for r in roots if r != self.game], '*.yml'), keys))
        data['base_texts'] = game_texts
        data['texts'] = {key: texts.get(key, '') for key in keys}
        self.data = data
        self.refresh_list()
        self.select(0)
        return data

    def load_game_bookmark(self):
        name = self.source_choice.get()
        if not name or not self.game:
            messagebox.showinfo('国家選択画面', 'HOI4本体が見つかりません。Modのブックマークファイルを開いてください。', parent=self)
            return False
        try:
            self.load_source((Path(self.game) / 'common/bookmarks' / name).read_text(encoding='utf-8-sig'), name, [self.game])
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror('国家選択画面', str(exc), parent=self)
            return False
        self.status.set(f'{name} を読み込みました。同じファイル名で出力すると、ゲームの国家選択画面を置き換えます。')
        return True

    def load_file(self):
        path = filedialog.askopenfilename(title='ブックマークファイル（common/bookmarks）を開く', filetypes=[('ブックマーク', '*.txt')], parent=self)
        if not path:
            return False
        path = Path(path)
        mod_root = path.parent.parent.parent if path.parent.name == 'bookmarks' else None
        try:
            self.load_source(path.read_text(encoding='utf-8-sig'), path.name, [self.game, mod_root] if mod_root else [self.game])
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror('国家選択画面', str(exc), parent=self)
            return False
        if mod_root:
            self.export_root = mod_root
        self.status.set(f'{path.name} を読み込みました。')
        return True

    def reset(self):
        if not messagebox.askyesno('新規', '編集中の国家選択画面を空のシナリオにしますか？', parent=self):
            return
        self.restore(None)

    # --- Output --------------------------------------------------------------------------------

    def preview_code(self):
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showerror('国家選択画面', str(exc), parent=self)
            return False
        self.code.delete('1.0', 'end')
        self.code.insert('1.0', '\n\n'.join(f'# ===== {path} =====\n{source}' for path, source in files.items()))
        self.tabs.select(self.code_tab)
        return True

    def export(self, folder=None):
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showerror('国家選択画面', str(exc), parent=self)
            return False
        folder = folder or filedialog.askdirectory(title='国家選択画面を書き出すModフォルダー', initialdir=str(self.export_root or '') or None, parent=self)
        if not folder:
            return False
        root = Path(folder)
        if (root / 'hoi4.exe').exists() or (self.game and root.resolve() == Path(self.game).resolve()):
            messagebox.showerror('出力先', 'HOI4本体ではなくModフォルダーを選択してください。', parent=self)
            return False
        try:
            for path, source in files.items():
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_write_text(target, source, encoding='utf-8-sig' if target.suffix == '.yml' else 'utf-8', backup=True)
        except OSError as exc:
            messagebox.showerror('出力エラー', str(exc), parent=self)
            return False
        self.export_root = root
        self.status.set(f'国家選択画面を出力しました（{len(files)}ファイル・既存はバックアップ）: {root}')
        return True

    # --- Preview -------------------------------------------------------------------------------

    def country_name(self, row):
        if self._names is None:
            roots = [r for r in (self.game, getattr(self.studio, 'workspace_root', None)) if r]
            self._names = read_localisation(self._localisation_files(roots, '*countries*.yml'))
        tag = row['tag']
        return self._names.get(f"{tag}_{row.get('ideology', '')}") or self._names.get(tag) or tag

    def flag(self, row, size):
        key = (row['tag'], row.get('ideology', ''), size)
        if key in self._flags:
            return self._flags[key]
        image = None
        roots = [r for r in (getattr(self.studio, 'workspace_root', None), self.export_root, self.game) if r]
        names = [f"{row['tag']}_{row.get('ideology')}.tga", f"{row['tag']}.tga"] if row.get('ideology') else [f"{row['tag']}.tga"]
        for root in roots:
            path = next((Path(root) / 'gfx/flags' / name for name in names if (Path(root) / 'gfx/flags' / name).is_file()), None)
            if path:
                try:
                    from PIL import Image, ImageTk
                    image = ImageTk.PhotoImage(Image.open(path).convert('RGB').resize(size), master=self)
                except (OSError, ImportError, ValueError):
                    image = None
                break
        self._flags[key] = image
        return image

    def schedule_draw(self):
        if not getattr(self, '_draw_pending', False):
            self._draw_pending = True
            self.after_idle(self.draw_preview)

    def draw_preview(self):
        """Approximate the in-game layout: major portraits row, minor flag grid, selected country details."""
        self._draw_pending = False
        canvas = self.canvas
        canvas.delete('all')
        self._hit = []
        width = max(canvas.winfo_width(), 600)
        rows = self.data['countries']
        majors = [(i, r) for i, r in enumerate(rows) if r['kind'] != 'minor']
        minors = [(i, r) for i, r in enumerate(rows) if r['kind'] == 'minor']
        gold, paper, ink = '#b8a46a', '#e9dcc0', '#3b3326'
        canvas.create_text(width / 2, 14, text=self.data['texts'].get(self.data['name_key'], '') or '国家を選択', fill='#f0ead8', font=('Yu Gothic UI', 11, 'bold'))
        slot = min(118, (width - 20) / max(8, len(majors)))
        for n, (index, row) in enumerate(majors):
            x = 10 + n * slot
            selected = index == self.current
            canvas.create_rectangle(x + 3, 30, x + slot - 3, 150, fill='#2d2f2a', outline=gold if selected else '#55554c', width=3 if selected else 1)
            flag = self.flag(row, (int(slot - 26), int((slot - 26) * 0.62))) if row['kind'] != 'other' else None
            if flag:
                canvas.create_image(x + slot / 2, 82, image=flag)
            else:
                canvas.create_text(x + slot / 2, 82, text='？' if row['kind'] == 'other' else row['tag'], fill='#c9c4b0', font=('Segoe UI', 18, 'bold'))
            label = 'その他の国家' if row['kind'] == 'other' else self.country_name(row)
            canvas.create_text(x + slot / 2, 136, text=label, fill='#f0ead8', font=('Yu Gothic UI', 9), width=slot - 8)
            self._hit.append((x, 30, x + slot, 150, index))
        size = (34, 21)
        per_row = max(1, int((width - 20) // (size[0] + 6)))
        for n, (index, row) in enumerate(minors[:per_row * 2]):
            x = 10 + (n % per_row) * (size[0] + 6)
            y = 160 + (n // per_row) * (size[1] + 8)
            flag = self.flag(row, size)
            outline = gold if index == self.current else '#55554c'
            if flag:
                canvas.create_image(x + size[0] / 2, y + size[1] / 2, image=flag)
                canvas.create_rectangle(x, y, x + size[0], y + size[1], outline=outline, width=2 if index == self.current else 1)
            else:
                canvas.create_rectangle(x, y, x + size[0], y + size[1], fill='#3a3c35', outline=outline)
                canvas.create_text(x + size[0] / 2, y + size[1] / 2, text=row['tag'], fill='#e0dccb', font=('Segoe UI', 7))
            self._hit.append((x, y, x + size[0], y + size[1], index))
        if len(minors) > per_row * 2:
            canvas.create_text(width - 12, 160, anchor='ne', text=f'ほか{len(minors) - per_row * 2}か国', fill='#c9c4b0', font=('Yu Gothic UI', 8))
        row = rows[self.current] if self.current is not None and self.current < len(rows) else None
        top = 222
        canvas.create_rectangle(10, top, width * 0.36, self.PREVIEW_HEIGHT - 6, fill=paper, outline=gold)
        canvas.create_rectangle(width * 0.64, top, width - 10, self.PREVIEW_HEIGHT - 6, fill=paper, outline=gold)
        if row is None:
            return
        name = 'その他の国家' if row['kind'] == 'other' else self.country_name(row)
        info = [f'国: {name}（{row["tag"]}）']
        if row.get('ideology'):
            info.append('イデオロギー: ' + IDEOLOGY_LABELS.get(row['ideology'], row['ideology']))
        canvas.create_text(18, top + 6, anchor='nw', text='\n'.join(info), fill=ink, font=('Yu Gothic UI', 9), width=width * 0.36 - 20)
        center = width / 2
        canvas.create_text(center, top + 4, anchor='n', text=name, fill='#f0ead8', font=('Yu Gothic UI', 11, 'bold'))
        for line_no, (label, values) in enumerate((('国民精神', row['ideas'][:3]), ('国家方針', row['focuses'][:3]))):
            canvas.create_text(center, top + 26 + line_no * 24, anchor='n', text=f"{label}: {' / '.join(values) or '（なし）'}", fill='#d8d2bd', font=('Consolas', 8), width=width * 0.27)
        canvas.create_text(width * 0.64 + 8, top + 6, anchor='nw', text=self.data['texts'].get(row.get('history', ''), '') or '（解説文なし）',
                           fill=ink, font=('Yu Gothic UI', 8), width=width * 0.36 - 24)

    def _click_preview(self, event):
        for x1, y1, x2, y2, index in getattr(self, '_hit', []):
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self.commit()
                self.select(index)
                return
