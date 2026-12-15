"""Shared focus branches (like Belgium / Congo): focuses written once as `shared_focus = { ... }` in their own file
and pulled into several countries' focus trees with one line, `shared_focus = <first focus of the branch>`.

The focuses of a branch are ordinary focus records (the same as the project's tree) and are edited on the
national focus screen: its "編集中のツリー" switch puts a branch there. This screen manages the branches: file,
per-tree position offsets, whether the project's own tree takes the branch in, and the output. The game adds the
named focus and every shared focus that follows from it; `offset = { x y trigger = { has_focus_tree = <tree> } }`
on the first focuses moves the branch per tree."""
from __future__ import annotations
import copy
import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core
from focus_layout import compute_layout

TITLE = '共有NF'
ID_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_.\-]*')
FILE_RE = re.compile(r'[A-Za-z0-9_\-]+')


def default_state():
    return dict(branches=[])


def new_branch(file):
    return dict(file=file, label='新しい共有ツリー', include='yes', focuses=[], offsets=[])


def words(text):
    return [w for w in re.split(r'[\s,、]+', text or '') if w]


def migrate_focus(focus):
    """A focus of the first version of this screen (prerequisites / reward as text) -> a focus record of the NF screen."""
    if 'relative_to' not in focus and 'reward' not in focus:
        return focus
    rewards = [dict(type='custom', params={}, custom=focus.get('reward', ''))] if str(focus.get('reward', '')).strip() else []
    return dict(id=focus.get('id', ''), name=focus.get('name', '') or focus.get('id', ''), desc=focus.get('desc', ''),
                icon=focus.get('icon', '') or 'GFX_goal_unknown', x=focus.get('x', '0'), y=focus.get('y', '0'),
                relativeId=focus.get('relative_to', ''), cost=focus.get('cost', '10'), prereqs=words(focus.get('prerequisites', '')),
                mutualExclusives=words(focus.get('mutually_exclusive', '')), rewards=rewards, available=focus.get('available', ''))


def migrate(data):
    data = copy.deepcopy(data) if data else default_state()
    for branch in data.get('branches', []) if isinstance(data, dict) else []:
        if isinstance(branch, dict) and isinstance(branch.get('focuses'), list):
            branch['focuses'] = [migrate_focus(f) if isinstance(f, dict) else f for f in branch['focuses']]
    return data


def validate_state(data):
    """Shape only: an unfinished branch must still save and reopen."""
    problem = ValueError('共有NFのデータ形式が不正です。')
    if not isinstance(data, dict) or not isinstance(data.get('branches', []), list):
        raise problem
    for branch in data.get('branches', []):
        if not isinstance(branch, dict) or any(not isinstance(branch.get(k), str) for k in ('file', 'label', 'include')):
            raise problem
        if not isinstance(branch.get('focuses'), list) or not isinstance(branch.get('offsets'), list):
            raise problem
        if any(not isinstance(f, dict) or not isinstance(f.get('id', ''), str) for f in branch['focuses']):
            raise problem
        for offset in branch['offsets']:
            if not isinstance(offset, dict) or any(not isinstance(offset.get(k), str) for k in ('tree', 'x', 'y')):
                raise problem


def number(text, default=None):
    try:
        return float(str(text).strip())
    except ValueError:
        return default


def prerequisites(focus):
    try:
        return [source for group in core.focus_prerequisite_groups(focus) for source in group]
    except (ValueError, TypeError, KeyError, AttributeError):
        return list(focus.get('prereqs', []) or [])


def roots(branch):
    """Focuses of the branch that no other focus of the branch leads to: the ones a tree names with shared_focus = ."""
    own = {f.get('id') for f in branch['focuses']}
    return [f['id'] for f in branch['focuses'] if f.get('id') and not (set(prerequisites(f)) & own) and f.get('relativeId', '') not in own]


def problems(data, tree_focus_ids=()):
    try:
        validate_state(data)
    except ValueError as exc:
        return [str(exc)]
    rows, seen, files = [], set(tree_focus_ids), set()
    for branch in data.get('branches', []):
        label = f'共有ツリー「{branch["label"] or branch["file"]}」'
        if not FILE_RE.fullmatch(branch['file']):
            rows.append(label + '：ファイル名は英字・数字・_・- で指定してください。')
        elif branch['file'] in files:
            rows.append(label + '：ファイル名が別の共有ツリーと重複しています。')
        files.add(branch['file'])
        own = {f.get('id') for f in branch['focuses']}
        if not branch['focuses']:
            rows.append(label + '：NFがありません。NF作成画面の「編集中のツリー」でこの共有ツリーを選んで追加してください。')
        for focus in branch['focuses']:
            name = f'{label}の {focus.get("id") or "（IDなし）"}'
            if not ID_RE.fullmatch(focus.get('id', '')):
                rows.append(name + '：IDは英字または_で始め、英字・数字・_で指定してください。'); continue
            if focus['id'] in seen:
                rows.append(name + '：同じIDのNFがほかにあります（このプロジェクトのツリーか別の共有ツリー）。')
            seen.add(focus['id'])
            if focus.get('relativeId') and focus['relativeId'] not in own:
                rows.append(f'{name}：配置基準 {focus["relativeId"]} はこの共有ツリーにありません（共有NFの配置基準は同じ共有ツリーのNFにしてください）。')
        if branch['focuses'] and not roots(branch):
            rows.append(label + '：起点のNF（前提も配置基準も同じ共有ツリーにないNF）がありません。前提が循環していないか確認してください。')
        for offset in branch['offsets']:
            if not ID_RE.fullmatch(offset['tree']) or number(offset['x']) is None or number(offset['y']) is None:
                rows.append(f'{label}：国ごとの位置の「{offset["tree"]}」は、ツリーIDと数値のずれで指定してください。')
    return list(dict.fromkeys(rows))


def fmt(text):
    value = number(text, 0.0)
    return str(int(value)) if value == int(value) else format(value, 'g')


def shared_block(tree_block, offsets):
    """A focus block of the tree code (`\\tfocus = { ... }`) as a top-level `shared_focus = { ... }`, with offsets."""
    lines = [line[1:] if line.startswith('\t') else line for line in tree_block.rstrip('\n').split('\n')]
    lines[0] = re.sub(r'^focus\s*=\s*\{', 'shared_focus = {', lines[0])
    if offsets:
        at = next((i for i, line in enumerate(lines) if re.match(r'\tcost\s*=', line)), len(lines) - 1)
        lines[at:at] = [f'\toffset = {{ x = {fmt(o["x"])} y = {fmt(o["y"])} trigger = {{ has_focus_tree = {o["tree"]} }} }}' for o in offsets]
    return '\n'.join(lines)


def branch_source(branch, focus_block):
    """The common/national_focus file of one branch: every focus as `shared_focus = { ... }`."""
    root_ids = set(roots(branch))
    blocks = [shared_block(focus_block(focus), branch['offsets'] if focus.get('id') in root_ids else []) for focus in branch['focuses']]
    return (f'# 共有NF：{branch["label"]}\n# ツリー側には shared_focus = 起点ID を書きます（{", ".join(roots(branch))}）\n\n'
            + '\n\n'.join(blocks) + '\n')


def branch_localisation(branch):
    texts = {}
    for focus in branch['focuses']:
        texts[focus['id']] = focus.get('name') or focus['id']
        if str(focus.get('desc', '')).strip():
            texts[focus['id'] + '_desc'] = str(focus['desc']).strip()
        for index, reward in enumerate(focus.get('rewards', []) or []):
            if isinstance(reward, dict) and reward.get('type') == 'country_name':
                texts.update(core.nf_country_rename(focus['id'], index, reward.get('params', {}))[1])
    return 'l_japanese:\n' + ''.join(f' {key}:0 "{core.localisation_text(value)}"\n' for key, value in texts.items())


def build_files(data, focus_block, tree_focus_ids=()):
    """{path: text} for every branch. `focus_block(focus)` writes one focus the way the NF screen does."""
    found = problems(data, tree_focus_ids)
    if found:
        raise ValueError('\n'.join(found[:8]) + (f'\nほか {len(found) - 8}件' if len(found) > 8 else ''))
    files = {}
    for branch in data['branches']:
        source = branch_source(branch, focus_block)
        core.parse_script(source)
        files[f'common/national_focus/{branch["file"]}.txt'] = source
        files[f'localisation/japanese/{branch["file"]}_l_japanese.yml'] = branch_localisation(branch)
    return files


def tree_lines(data):
    """`shared_focus = <root>` lines for the branches the project's own focus tree takes in."""
    return [f'shared_focus = {root}' for branch in data.get('branches', []) if branch.get('include') == 'yes' for root in roots(branch)]


def add_to_tree_code(code, data):
    """Put the shared_focus lines of included branches into a generated focus_tree, after `default = no`."""
    lines = [line for line in tree_lines(data) if line not in code]
    if not lines or 'focus_tree' not in code:
        return code
    insert = ''.join(f'\t{line}\n' for line in lines)
    match = re.search(r'^\s*default\s*=\s*\w+\s*\n', code, re.M)
    if match:
        return code[:match.end()] + insert + code[match.end():]
    start = code.index('{', code.index('focus_tree')) + 1
    return code[:start] + '\n' + insert + code[start:]


class SharedFocusBuilder(ttk.Frame):
    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio = studio
        self.data = default_state()
        self.selected, self.loading = -1, False
        bar = ttk.Frame(self, padding=8); bar.pack(fill='x')
        ttk.Button(bar, text='＋ 共有ツリーを追加', command=self.add).pack(side='left')
        ttk.Button(bar, text='複製', command=self.duplicate).pack(side='left', padx=5)
        ttk.Button(bar, text='削除', command=self.remove).pack(side='left')
        ttk.Button(bar, text='Modへ出力…', command=self.export, style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bar, text='コードを確認', command=self.preview).pack(side='right', padx=5)
        split = ttk.PanedWindow(self, orient='horizontal'); split.pack(fill='both', expand=True, padx=8, pady=(0, 8))
        left = ttk.Frame(split); split.add(left, weight=1)
        ttk.Label(left, text='共有ツリー', style='RemakeCardTitle.TLabel').pack(anchor='w', pady=(0, 4))
        self.listing = tk.Listbox(left, exportselection=False, width=28); self.listing.pack(fill='both', expand=True)
        self.listing.bind('<<ListboxSelect>>', self.select)
        self.listing.bind('<Double-1>', lambda _e: self.edit_on_focus_screen())
        right = ttk.Frame(split); split.add(right, weight=5)
        head = ttk.Frame(right, padding=(8, 0)); head.pack(fill='x')
        ttk.Label(head, text='表示名（一覧用）').grid(row=0, column=0, sticky='w')
        ttk.Label(head, text='ファイル名（common/national_focus/○○.txt）').grid(row=0, column=1, sticky='w', padx=(8, 0))
        self.label_var, self.file_var = tk.StringVar(), tk.StringVar()
        self.label_entry = ttk.Entry(head, textvariable=self.label_var); self.label_entry.grid(row=1, column=0, sticky='ew')
        self.file_entry = ttk.Entry(head, textvariable=self.file_var); self.file_entry.grid(row=1, column=1, sticky='ew', padx=(8, 0))
        head.columnconfigure((0, 1), weight=1)
        for widget in (self.label_entry, self.file_entry):
            widget.bind('<FocusOut>', lambda _e: self.touch())
        self.tabs = ttk.Notebook(right); self.tabs.pack(fill='both', expand=True, padx=(8, 0), pady=(8, 0))
        self._build_focus_tab(); self._build_offset_tab(); self._build_include_tab()
        out = ttk.Frame(self.tabs, padding=8); self.code_tab = out; self.tabs.add(out, text='出力コード')
        self.output_text = tk.Text(out, wrap='none', font=('Consolas', 10), state='disabled'); self.output_text.pack(fill='both', expand=True)
        self.bind('<Map>', lambda _e: self.on_show(), add='+')
        self.load(); self.refresh()

    # --- layout ---------------------------------------------------------------------------------

    def _build_focus_tab(self):
        page = ttk.Frame(self.tabs, padding=10); self.focus_tab = page; self.tabs.add(page, text='NF')
        row = ttk.Frame(page); row.pack(fill='x')
        ttk.Button(row, text='NF作成画面でこの共有ツリーを編集', command=self.edit_on_focus_screen, style='RemakePrimary.TButton').pack(side='left')
        self.edit_hint = tk.StringVar()
        ttk.Label(row, textvariable=self.edit_hint, style='RemakeMuted.TLabel').pack(side='left', padx=10)
        ttk.Label(page, wraplength=900, justify='left', style='RemakeMuted.TLabel',
                  text='共有NFは、国家方針（NF作成）画面と同じ画面で作ります。上のボタンを押すと、NF作成画面の「編集中のツリー」がこの共有ツリーに切り替わります。'
                       '登録・報酬プリセット・ツリーでのドラッグ移動などは、いつものNFと同じです。編集が終わったら「編集中のツリー」を「このプロジェクトのツリー」に戻してください。').pack(anchor='w', pady=(8, 8))
        body = ttk.Frame(page); body.pack(fill='both', expand=True)
        self.focus_list = ttk.Treeview(body, columns=('id', 'name', 'cost'), show='headings', height=10, selectmode='browse')
        for key, title, width in (('id', 'ID', 200), ('name', '名前', 160), ('cost', 'コスト', 60)):
            self.focus_list.heading(key, text=title); self.focus_list.column(key, width=width)
        self.focus_list.pack(side='left', fill='y')
        self.preview_canvas = tk.Canvas(body, highlightthickness=1, highlightbackground='#c5cad6', bd=0)
        self.preview_canvas.pack(side='left', fill='both', expand=True, padx=(10, 0))
        self.preview_canvas.bind('<Configure>', lambda _e: self.draw_preview())

    def _build_offset_tab(self):
        page = ttk.Frame(self.tabs, padding=10); self.tabs.add(page, text='国ごとの位置')
        ttk.Label(page, wraplength=820, justify='left', style='RemakeMuted.TLabel',
                  text='取り込む国のツリーごとに、共有ツリーの位置をずらせます（ツリーIDは focus_tree の id。例 belgium_focus）。'
                       '起点のNFに offset = { x y trigger = { has_focus_tree = ツリーID } } として出力します。続きのNFは起点に合わせて動きます。').pack(anchor='w')
        self.offsets = ttk.Treeview(page, columns=('tree', 'x', 'y'), show='headings', height=8, selectmode='browse')
        for key, title, width in (('tree', 'ツリーID', 260), ('x', 'Xのずれ', 90), ('y', 'Yのずれ', 90)):
            self.offsets.heading(key, text=title); self.offsets.column(key, width=width)
        self.offsets.pack(fill='x', pady=8)
        self.offsets.bind('<<TreeviewSelect>>', lambda _e: self.load_offset())
        row = ttk.Frame(page); row.pack(fill='x')
        self.off_tree, self.off_x, self.off_y = tk.StringVar(), tk.StringVar(value='0'), tk.StringVar(value='0')
        ttk.Label(row, text='ツリーID').pack(side='left'); ttk.Entry(row, textvariable=self.off_tree, width=28).pack(side='left', padx=(4, 12))
        ttk.Label(row, text='X').pack(side='left'); ttk.Entry(row, textvariable=self.off_x, width=6).pack(side='left', padx=(4, 12))
        ttk.Label(row, text='Y').pack(side='left'); ttk.Entry(row, textvariable=self.off_y, width=6).pack(side='left', padx=(4, 12))
        ttk.Button(row, text='このプロジェクトのツリー', command=lambda: self.off_tree.set(self.studio.ent_tree_id.get().strip() or 'my_focus_tree')).pack(side='left')
        ttk.Button(row, text='追加／更新', command=self.put_offset).pack(side='left', padx=6)
        ttk.Button(row, text='外す', command=self.drop_offset).pack(side='left')

    def _build_include_tab(self):
        page = ttk.Frame(self.tabs, padding=10); self.tabs.add(page, text='取り込み')
        self.include_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(page, text='このプロジェクトの国家方針ツリーに取り込む（NFツリーの出力に shared_focus = … を自動で入れます）',
                        variable=self.include_var, command=self.touch).pack(anchor='w')
        ttk.Label(page, text='ほかの国のツリーに取り込むときは、その focus_tree の中に次の行を書きます：').pack(anchor='w', pady=(14, 4))
        self.include_text = tk.Text(page, height=5, wrap='none', font=('Consolas', 10), state='disabled'); self.include_text.pack(fill='x')
        row = ttk.Frame(page); row.pack(fill='x', pady=(6, 0))
        ttk.Button(row, text='コピー', command=self.copy_lines).pack(side='left')
        ttk.Label(page, wraplength=820, justify='left', style='RemakeMuted.TLabel',
                  text='起点のNFを書くと、その続きの共有NF（前提や配置基準でつながるもの）もゲームが自動で取り込みます。'
                       '別の共有ツリーとファイルを分けておけば、複数の国で同じ枝を使えます。').pack(anchor='w', pady=(10, 0))

    # --- data <-> form --------------------------------------------------------------------------

    def current(self):
        return self.data['branches'][self.selected] if 0 <= self.selected < len(self.data['branches']) else None

    def commit(self):
        sync = getattr(self.studio, 'sync_focus_context', None)
        if sync:
            sync()
        branch = self.current()
        if branch is None or self.loading:
            return
        branch.update(label=self.label_var.get().strip(), file=self.file_var.get().strip(), include='yes' if self.include_var.get() else 'no')

    def snapshot(self):
        self.commit(); return copy.deepcopy(self.data)

    def restore(self, data=None):
        # Opening / resetting a project puts its own focuses on the NF screen; just forget the edited branch.
        if hasattr(self.studio, 'drop_focus_context'):
            self.studio.drop_focus_context()
        data = migrate(data); validate_state(data)
        self.data = default_state(); self.data.update(data)
        self.selected = 0 if self.data['branches'] else -1
        self.load(); self.refresh()

    def load(self):
        self.loading = True
        branch = self.current()
        self.label_var.set(branch['label'] if branch else ''); self.file_var.set(branch['file'] if branch else '')
        self.include_var.set(bool(branch) and branch['include'] == 'yes')
        self.loading = False
        self.refresh_focuses(); self.refresh_offsets(); self.refresh_include()

    def refresh(self):
        self.listing.delete(0, 'end')
        editing = getattr(self.studio, 'focus_context', None)
        for index, branch in enumerate(self.data['branches']):
            mark = '✎ ' if editing == index else ''
            self.listing.insert('end', f'{mark}{branch["label"] or "（名前なし）"}  [{branch["file"]}]  {len(branch["focuses"])}件')
        if self.current() is not None:
            self.listing.selection_set(self.selected)
        if hasattr(self.studio, 'refresh_focus_contexts'):
            self.studio.refresh_focus_contexts()

    def touch(self):
        if self.current() is None:
            return
        self.commit(); self.refresh(); self.refresh_include()
        if hasattr(self.studio, '_refresh_project_dirty_indicator'):
            self.studio._refresh_project_dirty_indicator()

    def select(self, _event=None):
        chosen = self.listing.curselection()
        if chosen and chosen[0] != self.selected:
            self.commit(); self.selected = chosen[0]; self.load()

    def on_show(self):
        """The national focus screen may have changed the focuses: show them again."""
        self.commit(); self.refresh(); self.refresh_focuses(); self.refresh_include()

    # --- branches -------------------------------------------------------------------------------

    def unique(self, base, used):
        if base not in used:
            return base
        i = 2
        while f'{base}{i}' in used:
            i += 1
        return f'{base}{i}'

    def add(self, branch=None):
        self.commit()
        tag = (self.studio.ent_tag.get().strip().upper() if hasattr(self.studio, 'ent_tag') else '') or 'MYC'
        self.data['branches'].append(branch or new_branch(self.unique(f'{tag.lower()}_shared', {b['file'] for b in self.data['branches']})))
        self.selected = len(self.data['branches']) - 1; self.load(); self.refresh(); self.tabs.select(0)
        return self.current()

    def main_focus_ids(self):
        main = self.studio.main_focuses() if hasattr(self.studio, 'main_focuses') else getattr(self.studio, 'focuses', [])
        return [nf.get('id') for nf in main]

    def all_focus_ids(self):
        return {f.get('id') for b in self.data['branches'] for f in b['focuses']} | set(self.main_focus_ids())

    def duplicate(self):
        self.commit(); branch = self.current()
        if branch is None:
            return None
        clone = copy.deepcopy(branch)
        clone['file'] = self.unique(branch['file'] + '_copy', {b['file'] for b in self.data['branches']})
        used = self.all_focus_ids(); renamed = {}
        for focus in clone['focuses']:
            renamed[focus['id']] = self.unique(focus['id'] + '_copy', used); used.add(renamed[focus['id']])
        for focus in clone['focuses']:
            focus['id'] = renamed[focus['id']]
            focus['relativeId'] = renamed.get(focus.get('relativeId', ''), focus.get('relativeId', ''))
            focus['prereqs'] = [renamed.get(p, p) for p in focus.get('prereqs', [])]
            focus['mutualExclusives'] = [renamed.get(m, m) for m in focus.get('mutualExclusives', [])]
            focus.pop('rawBlock', None)
        return self.add(clone)

    def remove(self, confirm=True):
        self.commit(); branch = self.current()
        if branch is None or confirm and not messagebox.askyesno('削除', f'共有ツリー「{branch["label"] or branch["file"]}」を削除しますか？', parent=self):
            return False
        if getattr(self.studio, 'focus_context', None) is not None and hasattr(self.studio, 'switch_focus_context'):
            if not self.studio.switch_focus_context(None, confirm=confirm):
                return False
        self.data['branches'].pop(self.selected); self.selected = min(self.selected, len(self.data['branches']) - 1); self.load(); self.refresh()
        return True

    def edit_on_focus_screen(self):
        """Put the selected branch on the national focus screen (its "編集中のツリー")."""
        if self.current() is None:
            self.add()
        self.commit()
        if hasattr(self.studio, 'switch_focus_context') and self.studio.switch_focus_context(self.selected):
            self.studio.navigate('focus')
            return True
        return False

    # --- focus list / preview -------------------------------------------------------------------

    def refresh_focuses(self):
        self.focus_list.delete(*self.focus_list.get_children())
        branch = self.current()
        for index, focus in enumerate(branch['focuses'] if branch else []):
            self.focus_list.insert('', 'end', iid=str(index), values=(focus.get('id', ''), focus.get('name', ''), focus.get('cost', '')))
        editing = getattr(self.studio, 'focus_context', None)
        self.edit_hint.set('NF作成画面で編集中です' if branch is not None and editing == self.selected else
                           f'{len(branch["focuses"])}件のNF' if branch else '共有ツリーを追加してください')
        self.draw_preview()

    def draw_preview(self):
        canvas = self.preview_canvas; canvas.delete('all')
        branch = self.current()
        if branch is None or not branch['focuses']:
            canvas.create_text(12, 12, anchor='nw', text='「NF作成画面でこの共有ツリーを編集」でNFを追加します。', fill='#888888', font=('Yu Gothic UI', 10)); return
        rows = [dict(id=f['id'], x=number(f.get('x'), 0), y=number(f.get('y'), 0), relativeId=f.get('relativeId', ''),
                     prereqs=prerequisites(f), mutualExclusives=list(f.get('mutualExclusives', []))) for f in branch['focuses'] if f.get('id')]
        layout = compute_layout(rows)
        if not layout.positions:
            return
        xs = [x for x, _ in layout.positions.values()]; ys = [y for _, y in layout.positions.values()]
        width, height = max(canvas.winfo_width(), 200), max(canvas.winfo_height(), 150)
        gx = min(96 * 0.6, (width - 120) / max(1, max(xs) - min(xs))) if max(xs) > min(xs) else 96 * 0.6
        gy = min(130 * 0.6, (height - 60) / max(1, max(ys) - min(ys))) if max(ys) > min(ys) else 130 * 0.6
        place = {k: (60 + (x - min(xs)) * gx, 25 + (y - min(ys)) * gy) for k, (x, y) in layout.positions.items()}
        for edge in layout.edges:
            if edge.source in place and edge.target in place and edge.kind != 'relative':
                (x1, y1), (x2, y2) = place[edge.source], place[edge.target]
                canvas.create_line(x1, y1 + 12, x2, y2 - 12, fill='#d9534f' if edge.kind == 'exclusive' else '#5d6b8a', dash=(4, 3) if edge.kind != 'required' else ())
        names = {f.get('id'): f.get('name') or f.get('id') for f in branch['focuses']}
        root_ids = set(roots(branch))
        for key, (x, y) in place.items():
            root = key in root_ids
            canvas.create_rectangle(x - 46, y - 12, x + 46, y + 12, fill='#1e46e0' if root else '#ffffff', outline='#15171c')
            canvas.create_text(x, y, text=str(names.get(key, key))[:10], fill='#ffffff' if root else '#15171c', font=('Yu Gothic UI', 8))

    # --- offsets / include ----------------------------------------------------------------------

    def refresh_offsets(self):
        self.offsets.delete(*self.offsets.get_children())
        branch = self.current()
        for index, offset in enumerate(branch['offsets'] if branch else []):
            self.offsets.insert('', 'end', iid=str(index), values=(offset['tree'], offset['x'], offset['y']))

    def load_offset(self):
        branch = self.current(); chosen = self.offsets.selection()
        if branch and chosen:
            offset = branch['offsets'][int(chosen[0])]
            self.off_tree.set(offset['tree']); self.off_x.set(offset['x']); self.off_y.set(offset['y'])

    def put_offset(self):
        branch = self.current()
        if branch is None:
            return False
        tree, x, y = self.off_tree.get().strip(), self.off_x.get().strip() or '0', self.off_y.get().strip() or '0'
        if not ID_RE.fullmatch(tree) or number(x) is None or number(y) is None:
            messagebox.showerror(TITLE, 'ツリーIDと、数値のずれ（X・Y）を入力してください。', parent=self); return False
        self.commit()
        row = dict(tree=tree, x=x, y=y)
        index = next((i for i, o in enumerate(branch['offsets']) if o['tree'] == tree), None)
        if index is None:
            branch['offsets'].append(row)
        else:
            branch['offsets'][index] = row
        self.refresh_offsets(); return True

    def drop_offset(self):
        branch = self.current(); chosen = self.offsets.selection()
        if branch and chosen:
            branch['offsets'].pop(int(chosen[0])); self.refresh_offsets()

    def refresh_include(self):
        branch = self.current()
        text = '\n'.join(f'shared_focus = {root}' for root in roots(branch)) if branch else ''
        self.include_text.configure(state='normal'); self.include_text.delete('1.0', 'end'); self.include_text.insert('1.0', text)
        self.include_text.configure(state='disabled')

    def copy_lines(self):
        text = self.include_text.get('1.0', 'end-1c')
        if text:
            self.clipboard_clear(); self.clipboard_append(text); self.studio.set_status('shared_focus の行をコピーしました')

    # --- output ---------------------------------------------------------------------------------

    def output(self):
        data = self.snapshot()
        return build_files(data, self.studio._focus_block_code, self.main_focus_ids())

    def preview(self):
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showerror(TITLE, str(exc), parent=self); return False
        source = '\n'.join(f'# ===== {path} =====\n{code}' for path, code in files.items()) or '# まだ共有ツリーがありません。\n'
        lines = tree_lines(self.data)
        if lines:
            source += '\n# ===== このプロジェクトのNFツリーに入る行 =====\n' + '\n'.join(lines) + '\n'
        self.output_text.configure(state='normal'); self.output_text.delete('1.0', 'end'); self.output_text.insert('1.0', source)
        self.output_text.configure(state='disabled'); self.tabs.select(self.code_tab)
        return True

    def export(self, folder=None):
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showerror(TITLE, str(exc), parent=self); return False
        if not files:
            messagebox.showinfo(TITLE, '出力する共有ツリーがありません。', parent=self); return False
        folder = folder or filedialog.askdirectory(title='共有NFを書き出すModフォルダー', parent=self)
        if not folder:
            return False
        root = Path(folder)
        if (root / 'hoi4.exe').exists():
            messagebox.showerror('出力先', 'HOI4本体ではなくModフォルダーを選択してください。', parent=self); return False
        existing = [path for path in files if (root / path).exists()]
        if existing and not messagebox.askyesno('上書き確認', 'バックアップして更新します。\n' + '\n'.join(existing), parent=self):
            return False
        try:
            for path, source in files.items():
                target = root / path; target.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_write_text(target, source, encoding='utf-8-sig' if target.suffix == '.yml' else 'utf-8', backup=True)
        except OSError as exc:
            messagebox.showerror('出力エラー', str(exc), parent=self); return False
        included = tree_lines(self.data)
        messagebox.showinfo('出力完了', '共有NFの定義と日本語翻訳を保存しました。\n' + '\n'.join(files) + f'\n\n{root}'
                            + ('\n\nこのプロジェクトのNFツリーには、NF画面から出力するときに shared_focus の行が入ります。' if included else ''), parent=self)
        return True
