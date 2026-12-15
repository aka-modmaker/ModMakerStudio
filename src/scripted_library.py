"""Scripted effects / scripted triggers: reusable effect and condition blocks that other script calls by name."""
from __future__ import annotations
import copy
from pathlib import Path
import re
import textwrap
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import hoi4modstudio as core
from balance_of_power import EntryValue

KINDS={'effect':'Scripted effect（効果）','trigger':'Scripted trigger（条件）'}
SHORT={'effect':'効果','trigger':'条件'}
FOLDERS={'effect':'common/scripted_effects','trigger':'common/scripted_triggers'}
PRESET_KIND={'effect':'effects','trigger':'available'}
ITEM_KEYS=('kind','id','name','body')
CATEGORY='自作（Scripted）'
ID_RE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
TITLE='Scripted effects / triggers'


def default_state():
    return dict(file='my_scripted',items=[])


def new_item(kind,item_id,name='',body=''):
    return dict(kind=kind,id=item_id,name=name,body=body)


def validate_state(data):
    """Shape check only, so a half-written library can still be saved and reopened."""
    if not isinstance(data,dict) or not isinstance(data.get('file',''),str) or not isinstance(data.get('items',[]),list):
        raise ValueError('Scripted effects / triggers のデータ形式が不正です。')
    for row in data.get('items',[]):
        if not isinstance(row,dict) or any(not isinstance(row.get(key),str) for key in ITEM_KEYS) or row['kind'] not in KINDS:
            raise ValueError('Scripted effects / triggers の項目が不正です。')


def _keys(nodes):
    for node in nodes:
        if node.key:yield node.key
        yield from _keys(node.children)


def _calls(data):
    """(kind, id) -> the same-kind items its body calls. Items with problems are reported and left out."""
    problems=[];calls={}
    for row in data.get('items',[]):
        kind,item_id=row['kind'],row['id'].strip()
        label=f'{SHORT[kind]}「{item_id or row["name"] or "IDなし"}」'
        if not ID_RE.fullmatch(item_id):problems.append(label+'：IDは英字または_で始め、英字・数字・_で指定してください。');continue
        if (kind,item_id) in calls:problems.append(label+'：同じIDが重複しています。');continue
        calls[kind,item_id]=set()
        if not row['body'].strip():problems.append(label+'：内容が空です。');continue
        try:nodes=core.parse_script(row['body'])
        except ValueError as exc:problems.append(f'{label}：{exc}');continue
        calls[kind,item_id]={(kind,key) for key in _keys(nodes)}
    for key in calls:calls[key]&=calls.keys()
    return calls,problems


def library_problems(data):
    try:validate_state(data)
    except ValueError as exc:return [str(exc)]
    calls,problems=_calls(data)
    if data.get('items') and not re.fullmatch(r'[A-Za-z0-9_-]+',data.get('file','')):
        problems.insert(0,'出力ファイル名は英字・数字・_・- で指定してください。')
    for start in calls:
        pending=list(calls[start]);seen=set()
        while pending:
            key=pending.pop()
            if key==start:
                problems.append(f'{SHORT[start[0]]}「{start[1]}」：自分自身を呼び出しています（他の項目を経由する場合も含みます）。ゲームでは動作しません。');break
            if key not in seen:seen.add(key);pending.extend(calls[key])
    return problems


def build_files(data):
    problems=library_problems(data)
    if problems:raise ValueError('\n'.join(problems[:8])+(f'\nほか {len(problems)-8}件' if len(problems)>8 else ''))
    calls,_=_calls(data);rows={(row['kind'],row['id'].strip()):row for row in data['items']};files={}
    for kind in KINDS:
        # The game reads a file top to bottom: an item must come after the items it calls.
        ordered=[]
        def visit(key):
            if key in ordered:return
            for called in sorted(calls[key],key=list(rows).index):visit(called)
            ordered.append(key)
        for key in rows:
            if key[0]==kind:visit(key)
        blocks=[]
        for key in ordered:
            row=rows[key];name=' '.join(row['name'].split())
            body='\n'.join('\t'+line if line.strip() else '' for line in row['body'].strip('\n').splitlines())
            blocks.append((f'# {name}\n' if name else '')+f'{key[1]} = {{\n{body}\n}}')
        if blocks:
            code='\n\n'.join(blocks)+'\n';core.parse_script(code)
            files[f'{FOLDERS[kind]}/{data["file"]}.txt']=code
    return files


def import_items(text,kind):
    """Read the top-level blocks of an existing scripted_effects / scripted_triggers file."""
    items=[]
    for node in core.parse_script(text):
        if not node.key or node.value is not None or not ID_RE.fullmatch(node.key):continue
        before=text[:node.start].rstrip(' \t').split('\n')
        comment=before[-2].strip() if len(before)>1 and not before[-1].strip() else ''
        body=textwrap.dedent(text[node.value_start+1:node.end-1].replace('\r\n','\n').strip('\n')).rstrip()
        items.append(new_item(kind,node.key,comment[1:].strip() if comment.startswith('#') else '',body))
    return items


def count_uses(project,item_id):
    """How many times the project's own script calls item_id (`item_id = yes`)."""
    pattern=re.compile(r'(?<![\w.:@])'+re.escape(item_id)+r'\s*=\s*yes\b');total=0;pending=[project]
    while pending:
        value=pending.pop()
        if isinstance(value,str):total+=len(pattern.findall(value))
        elif isinstance(value,dict):pending.extend(value.values())
        elif isinstance(value,list):pending.extend(value)
    return total


def preset_rows(widget,kind):
    """The library's items as an extra category of the condition / effect preset dialog."""
    builder=getattr(widget.winfo_toplevel(),'scripted_builder',None)
    if builder is None:return []
    return [dict(category=CATEGORY,label=f'{row["name"]}（{row["id"]}）' if row['name'] else row['id'],template=row['id']+' = yes',fields=())
            for row in builder.snapshot()['items'] if PRESET_KIND[row['kind']]==kind and ID_RE.fullmatch(row['id'])]


class ScriptedLibraryBuilder(ttk.Frame):
    def __init__(self,parent,studio):
        super().__init__(parent);self.studio=studio;self.data=default_state();self.selected=-1;self.loading=False
        bar=ttk.Frame(self,padding=8);bar.pack(fill='x')
        ttk.Button(bar,text='＋ 効果を追加',command=lambda:self.add('effect')).pack(side='left')
        ttk.Button(bar,text='＋ 条件を追加',command=lambda:self.add('trigger')).pack(side='left',padx=5)
        ttk.Button(bar,text='複製',command=self.duplicate).pack(side='left')
        ttk.Button(bar,text='削除',command=self.remove).pack(side='left',padx=5)
        ttk.Button(bar,text='Modへ出力…',command=self.export,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bar,text='コードを確認',command=self.preview).pack(side='right',padx=5)
        ttk.Button(bar,text='ファイルから読み込む…',command=self.import_file).pack(side='right')
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True,padx=8,pady=(0,8))
        edit=ttk.Frame(self.tabs,padding=8);self.tabs.add(edit,text='編集')
        split=ttk.PanedWindow(edit,orient='horizontal');split.pack(fill='both',expand=True)
        left=ttk.Frame(split);split.add(left,weight=2)
        self.listing=ttk.Treeview(left,columns=('kind','uses'),show='tree headings',selectmode='browse')
        self.listing.heading('#0',text='名前 / ID');self.listing.column('#0',width=230)
        for col,label,width in [('kind','種類',60),('uses','使用',60)]:self.listing.heading(col,text=label);self.listing.column(col,width=width,anchor='center',stretch=False)
        scroll=ttk.Scrollbar(left,command=self.listing.yview);self.listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');self.listing.pack(fill='both',expand=True)
        self.listing.bind('<<TreeviewSelect>>',self.select_item)
        right=ttk.Frame(split,padding=(12,0,0,0));split.add(right,weight=3)
        self.empty_note=ttk.Label(right,text='「＋ 効果を追加」「＋ 条件を追加」で、繰り返し使う効果・条件を部品として登録します。',wraplength=520,style='RemakeMuted.TLabel')
        self.empty_note.pack(anchor='w',pady=(0,6))
        ttk.Label(right,text='種類').pack(anchor='w',pady=(2,2))
        self.kind_var=tk.StringVar()
        self.kind_box=ttk.Combobox(right,values=list(KINDS.values()),textvariable=self.kind_var,state='readonly');self.kind_box.pack(fill='x')
        self.kind_box.bind('<<ComboboxSelected>>',lambda _:self.touch())
        ttk.Label(right,text='ID（呼び出すときの名前。国タグなどを頭に付けると他のModと重なりません）').pack(anchor='w',pady=(8,2))
        self.id_var=tk.StringVar();self.id_entry=ttk.Entry(right,textvariable=self.id_var);self.id_entry.pack(fill='x')
        self.id_var.trace_add('write',lambda *_:self.call_var.set(self.id_var.get().strip()+' = yes' if self.id_var.get().strip() else ''))
        ttk.Label(right,text='表示名（一覧・プリセット用のメモ。ゲームには表示されません）').pack(anchor='w',pady=(8,2))
        self.name_entry=ttk.Entry(right,font=('Yu Gothic UI',11));self.name=EntryValue(self.name_entry);self.name_entry.pack(fill='x')
        for entry in (self.id_entry,self.name_entry):entry.bind('<FocusOut>',lambda _:self.touch())
        row=ttk.Frame(right);row.pack(fill='x',pady=(10,3))
        self.body_label=ttk.Label(row,text='内容');self.body_label.pack(side='left')
        ttk.Button(row,text='プリセットから選ぶ…',command=self.open_presets).pack(side='right')
        self.body=tk.Text(right,height=12,width=40,wrap='none',font=('Consolas',10),undo=True);self.body.pack(fill='both',expand=True)
        self.body.bind('<FocusOut>',lambda _:self.touch())
        call=ttk.Frame(right);call.pack(fill='x',pady=(10,0))
        ttk.Label(call,text='呼び出しコード').pack(side='left')
        self.call_var=tk.StringVar()
        ttk.Entry(call,textvariable=self.call_var,state='readonly',font=('Consolas',10)).pack(side='left',fill='x',expand=True,padx=8)
        ttk.Button(call,text='コピー',command=self.copy_call).pack(side='right')
        ttk.Label(right,text='NF・イベント・ディシジョンなどの効果／条件欄に呼び出しコードを書くと、ここの内容がその場で実行（判定）されます。'
                             '各画面のプリセット選択にも「自作（Scripted）」として並びます。使う前に「Modへ出力」で定義を保存してください。',
                  wraplength=520,style='RemakeMuted.TLabel').pack(anchor='w',pady=(8,0))
        out=ttk.Frame(self.tabs,padding=8);self.code_tab=out;self.tabs.add(out,text='出力コード')
        top=ttk.Frame(out);top.pack(fill='x',pady=(0,8))
        ttk.Label(top,text='出力ファイル名（.txt は不要）').pack(side='left')
        self.file_var=tk.StringVar(value=self.data['file']);ttk.Entry(top,textvariable=self.file_var,width=32).pack(side='left',padx=8)
        ttk.Button(top,text='コピー',command=lambda:self.studio.copy_to_clipboard(self.output_text,'Scriptedコード')).pack(side='right')
        self.output_text=tk.Text(out,wrap='none',font=('Consolas',10),state='disabled');self.output_text.pack(fill='both',expand=True)
        self.bind('<Map>',lambda _:self.refresh_list())
        self.load_item();self.refresh_list()

    # --- data <-> form -----------------------------------------------------------------------

    def current(self):
        return self.data['items'][self.selected] if 0<=self.selected<len(self.data['items']) else None

    def commit(self):
        self.data['file']=self.file_var.get().strip()
        row=self.current()
        if row is None or self.loading:return
        kind=next((key for key,label in KINDS.items() if label==self.kind_var.get()),row['kind'])
        row.update(kind=kind,id=self.id_var.get().strip(),name=self.name.get().strip(),body=self.body.get('1.0','end-1c'))

    def snapshot(self):self.commit();return copy.deepcopy(self.data)

    def restore(self,data=None):
        data=copy.deepcopy(data) if data else default_state();validate_state(data)
        self.data=default_state();self.data.update(data)
        self.selected=0 if self.data['items'] else -1
        self.file_var.set(self.data['file']);self.load_item();self.refresh_list()

    def load_item(self):
        self.loading=True
        row=self.current() or new_item('effect','')
        for widget in (self.id_entry,self.name_entry,self.body):widget.configure(state='normal')
        self.kind_var.set(KINDS[row['kind']]);self.id_var.set(row['id']);self.name.set(row['name'])
        self.body.delete('1.0','end');self.body.insert('1.0',row['body']);self.body.edit_reset()
        self.body_label.configure(text='内容（実行する効果）' if row['kind']=='effect' else '内容（すべて満たすと「はい」になる条件）')
        if self.current() is None:
            for widget in (self.id_entry,self.name_entry,self.body):widget.configure(state='disabled')
        self.kind_box.configure(state='readonly' if self.current() else 'disabled')
        self.loading=False

    def touch(self):
        """A field lost focus: store it and bring the list and labels up to date."""
        if self.current() is None:return
        self.commit()
        self.body_label.configure(text='内容（実行する効果）' if self.current()['kind']=='effect' else '内容（すべて満たすと「はい」になる条件）')
        self.refresh_list()

    def refresh_list(self):
        self.commit()
        project=self.studio._project_data() if getattr(self.studio,'remake_ready',False) and self.data['items'] else {}
        self.listing.delete(*self.listing.get_children())
        for i,row in enumerate(self.data['items']):
            uses=count_uses(project,row['id']) if project and ID_RE.fullmatch(row['id']) else 0
            self.listing.insert('','end',iid=str(i),text=row['name'] or row['id'] or '（IDなし）',values=(SHORT[row['kind']],uses or '－'))
        if self.current() is not None:self.listing.selection_set(str(self.selected));self.listing.see(str(self.selected))

    def select_item(self,_=None):
        selected=self.listing.selection()
        if not selected or int(selected[0])==self.selected:return
        self.commit();self.selected=int(selected[0]);self.load_item()

    # --- list actions ------------------------------------------------------------------------

    def unique_id(self,base):
        used={row['id'] for row in self.data['items']};i=1
        while f'{base}_{i}' in used:i+=1
        return f'{base}_{i}'

    def add(self,kind,row=None):
        self.commit()
        self.data['items'].append(row or new_item(kind,self.unique_id('my_'+kind)))
        self.selected=len(self.data['items'])-1;self.load_item();self.refresh_list()
        self.tabs.select(0);self.id_entry.focus_set();self.id_entry.selection_range(0,'end')

    def duplicate(self):
        self.commit();row=self.current()
        if row is None:return
        self.add(row['kind'],dict(row,id=self.unique_id((row['id'] or 'my_'+row['kind'])+'_copy')))

    def remove(self):
        self.commit();row=self.current()
        if row is None:return
        uses=count_uses(self.studio._project_data(),row['id']) if ID_RE.fullmatch(row['id']) else 0
        warning=f'\n\nプロジェクト内の {uses} か所で呼び出されています。削除するとそこでエラーになります。' if uses else ''
        if not messagebox.askyesno('削除',f'「{row["name"] or row["id"]}」を削除しますか？'+warning,parent=self):return
        self.data['items'].pop(self.selected);self.selected=min(self.selected,len(self.data['items'])-1);self.load_item();self.refresh_list()

    def open_presets(self):
        row=self.current()
        if row is None:return
        self.commit();core.ScriptPresetDialog(self.studio,self.body,PRESET_KIND[row['kind']],on_insert=self.touch)

    def copy_call(self):
        if not self.call_var.get():return
        self.clipboard_clear();self.clipboard_append(self.call_var.get())
        self.studio.set_status('呼び出しコードをコピーしました: '+self.call_var.get())

    def import_file(self):
        path=filedialog.askopenfilename(title='scripted_effects / scripted_triggers のファイルを選択',filetypes=[('HOI4 スクリプト','*.txt'),('All Files','*.*')],parent=self)
        if not path:return
        folder=Path(path).parent.name.lower()
        if folder in ('scripted_effects','scripted_triggers'):kind='effect' if folder=='scripted_effects' else 'trigger'
        else:
            answer=messagebox.askyesnocancel('種類','このファイルを Scripted effect（効果）として読み込みますか？\n「いいえ」を選ぶと Scripted trigger（条件）として読み込みます。',parent=self)
            if answer is None:return
            kind='effect' if answer else 'trigger'
        try:items=import_items(Path(path).read_text(encoding='utf-8-sig',errors='replace'),kind)
        except (OSError,ValueError) as exc:messagebox.showerror('読み込みエラー',str(exc),parent=self);return
        self.commit();used={(row['kind'],row['id']) for row in self.data['items']}
        fresh=[row for row in items if (row['kind'],row['id']) not in used]
        if not fresh:
            messagebox.showinfo('読み込み','追加できる項目はありませんでした。'+('（すべて登録済みです）' if items else ''),parent=self);return
        self.data['items'].extend(fresh);self.selected=len(self.data['items'])-len(fresh);self.load_item();self.refresh_list()
        skipped=len(items)-len(fresh)
        messagebox.showinfo('読み込み',f'{SHORT[kind]}を {len(fresh)}件 追加しました。'+(f'\n登録済みの {skipped}件 は読み込みませんでした。' if skipped else ''),parent=self)

    # --- output ------------------------------------------------------------------------------

    def output(self):return build_files(self.snapshot())

    def preview(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return False
        source='\n'.join(f'# ===== {path} =====\n{code}' for path,code in files.items()) or '# まだ項目がありません。「＋ 効果を追加」「＋ 条件を追加」から作成してください。\n'
        self.output_text.configure(state='normal');self.output_text.delete('1.0','end');self.output_text.insert('1.0',source);self.output_text.configure(state='disabled')
        self.refresh_list();self.tabs.select(self.code_tab);return True

    def export(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return
        if not files:messagebox.showinfo(TITLE,'出力する項目がありません。',parent=self);return
        folder=filedialog.askdirectory(title='Scripted effects / triggers を書き出すModフォルダー',parent=self)
        if not folder:return
        root=Path(folder)
        if (root/'hoi4.exe').exists():messagebox.showerror('出力先','HOI4本体ではなくModフォルダーを選択してください。',parent=self);return
        existing=[path for path in files if (root/path).exists()]
        if existing and not messagebox.askyesno('上書き確認','バックアップして更新します。\n'+'\n'.join(existing),parent=self):return
        try:
            for path,source in files.items():
                target=root/path;target.parent.mkdir(parents=True,exist_ok=True);core.atomic_write_text(target,source,backup=True)
            messagebox.showinfo('出力完了','定義を保存しました。\n'+'\n'.join(files)+'\n\n'+str(root),parent=self)
        except OSError as exc:messagebox.showerror('出力エラー',str(exc),parent=self)
