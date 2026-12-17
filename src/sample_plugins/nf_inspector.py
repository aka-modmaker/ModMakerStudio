"""テスト用プラグイン：NF点検。プロジェクトの国家方針（NF）を読んで、集計と注意点を一覧にします。
プロジェクトの中身は変えません（読むだけ）。NF画面への移動と、設定のプロジェクト保存の見本も兼ねています。"""
import tkinter as tk
from tkinter import ttk

PLUGIN = {
    'id': 'nf_inspector',
    'name': 'NF点検（テスト用）',
    'version': '1.0',
    'author': 'Mod Maker Studio',
    'description': 'プロジェクトのNFを一覧にして、NF数・合計日数・最短の完了日数と、名前なし・報酬なし・参照切れなどの注意を表示します（読むだけ）。',
}

UNKNOWN_ICON = 'GFX_goal_unknown'


def days_of(nf):
    try:
        return max(0.0, float(nf.get('cost') or 0)) * 7
    except (TypeError, ValueError):
        return 0.0


def finish_days(focuses):
    """{NF id: 最短で取り終える日数}。前提はすべて取る前提で数え、循環しているNFは None。"""
    by_id = {nf.get('id'): nf for nf in focuses}
    done, cycle = {}, set()

    def visit(nid, path):
        if nid in done:
            return done[nid]
        if nid in path:
            cycle.update(path[path.index(nid):])
            return None
        nf = by_id[nid]
        before = 0.0
        for ref in nf.get('prereqs') or []:
            if ref in by_id:
                value = visit(ref, path + [nid])
                if value is None:
                    done[nid] = None
                    return None
                before = max(before, value)
        done[nid] = before + days_of(nf)
        return done[nid]

    for nid in by_id:
        visit(nid, [])
    for nid in cycle:
        done[nid] = None
    return done


def notes_of(nf, known, finish):
    notes = []
    nid = nf.get('id', '')
    if not str(nf.get('name') or '').strip() or nf.get('name') == nid:
        notes.append('名前なし')
    if not nf.get('rewards'):
        notes.append('報酬なし')
    if (nf.get('icon') or UNKNOWN_ICON) == UNKNOWN_ICON:
        notes.append('アイコン未設定')
    missing = [ref for ref in (nf.get('prereqs') or []) + (nf.get('mutualExclusives') or []) if ref not in known]
    if missing:
        notes.append('参照切れ: ' + ', '.join(missing))
    if finish.get(nid, 0) is None:
        notes.append('前提が循環')
    return notes


class InspectorPage(ttk.Frame):
    def __init__(self, parent, api):
        super().__init__(parent)
        self.api = api
        self.only_issues = tk.BooleanVar(value=False)
        top = ttk.Frame(self)
        top.pack(fill='x', pady=(0, 6))
        self.summary = tk.StringVar()
        ttk.Label(top, textvariable=self.summary, font=('Yu Gothic UI', 11, 'bold')).pack(side='left')
        ttk.Button(top, text='更新', command=self.refresh).pack(side='right')
        ttk.Button(top, text='NF画面で開く', command=self.open_selected).pack(side='right', padx=6)
        ttk.Checkbutton(top, text='注意があるものだけ', variable=self.only_issues, command=self.refresh).pack(side='right', padx=6)
        columns = ('name', 'days', 'finish', 'prereqs', 'rewards', 'notes')
        self.table = ttk.Treeview(self, columns=columns, selectmode='browse')
        self.table.heading('#0', text='ID')
        self.table.column('#0', width=200)
        for key, title, width in (('name', '名前', 180), ('days', '日数', 60), ('finish', '最短完了', 80), ('prereqs', '前提', 200),
                                  ('rewards', '報酬', 50), ('notes', '注意', 340)):
            self.table.heading(key, text=title, command=lambda k=key: self.sort_by(k))
            self.table.column(key, width=width, stretch=key in ('notes', 'prereqs'))
        scroll = ttk.Scrollbar(self, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.tag_configure('issue', foreground='#b5651d')
        self.table.bind('<Double-1>', lambda _e: self.open_selected())
        self.sort_key = None
        self.bind('<Map>', lambda _e: self.refresh())  # 画面を開くたびに最新にする
        self.refresh()

    def focuses(self):
        return [nf for nf in getattr(self.api.studio, 'focuses', None) or [] if isinstance(nf, dict) and nf.get('id')]

    def refresh(self):
        focuses = self.focuses()
        known = {nf['id'] for nf in focuses}
        finish = finish_days(focuses)
        rows = []
        for nf in focuses:
            notes = notes_of(nf, known, finish)
            if self.only_issues.get() and not notes:
                continue
            end = finish.get(nf['id'])
            rows.append((nf['id'], dict(name=nf.get('name', ''), days=f'{days_of(nf):g}', finish='循環' if end is None else f'{end:g}',
                                        prereqs=' '.join(nf.get('prereqs') or []), rewards=str(len(nf.get('rewards') or [])),
                                        notes=' / '.join(notes)), bool(notes)))
        if self.sort_key:
            def key(row):
                value = row[1][self.sort_key]
                try:
                    return (0, float(value), '')
                except ValueError:
                    return (1, 0.0, value)
            rows.sort(key=key, reverse=self.sort_key in ('days', 'finish', 'rewards'))
        self.table.delete(*self.table.get_children())
        for nid, values, issue in rows:
            self.table.insert('', 'end', iid=nid, text=nid, values=[values[c] for c in self.table['columns']], tags=('issue',) if issue else ())
        total = sum(days_of(nf) for nf in focuses)
        longest = max((v for v in finish.values() if v is not None), default=0)
        issues = sum(1 for nf in focuses if notes_of(nf, known, finish))
        self.summary.set(f'NF {len(focuses)}件　合計 {total:g}日　最短で全部取り終える日数 {longest:g}日　注意 {issues}件')

    def sort_by(self, key):
        self.sort_key = None if self.sort_key == key else key
        self.refresh()

    def open_selected(self):
        choice = self.table.selection()
        if not choice:
            self.api.status('NFを選んでください')
            return False
        studio = self.api.studio
        studio.navigate('focus')
        tree = getattr(studio, 'focus_tree', None)
        if tree is not None:
            tree.select_node(choice[0])
        self.api.status(f'{choice[0]} を開きました')
        return True

    # プロジェクトに保存する設定（見本として「注意があるものだけ」を保存）
    def snapshot(self):
        return {'only_issues': bool(self.only_issues.get())}

    def restore(self, data):
        self.only_issues.set(bool((data or {}).get('only_issues')))
        self.refresh()


def create_page(parent, api):
    return InspectorPage(parent, api)
