"""Balance of power definition builder using the game's common/bop format."""
from __future__ import annotations
import copy
from decimal import Decimal,InvalidOperation
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import hoi4modstudio as core


class EntryValue:
    """Read free-text entries directly so IME composition never triggers Tcl variable traces."""
    def __init__(self,widget,value=''):
        self.widget=widget;self.set(value)
    def get(self):return self.widget.get()
    def set(self,value):
        self.widget.delete(0,'end');self.widget.insert(0,value)


def default_balance():
    return dict(id='MY_power_balance',name='勢力均衡',tag='MYC',initial='0',category='',
                left_name='改革派',right_name='保守派',left_icon='GFX_idea_generic_agrarian_society',right_icon='GFX_idea_generic_degauss_ship_hulls',
                ranges=[new_range(0,'左','-1','-0.1','改革派優勢'),new_range(1,'中立','-0.1','0.1','均衡'),new_range(2,'右','0.1','1','保守派優勢')])


def new_range(index,side='中立',minimum='-0.1',maximum='0.1',name='新しい段階'):
    return dict(key=f'range_{index+1}',name=name,side=side,min=minimum,max=maximum,modifier='',on_activate='',on_deactivate='')


def validate_state(data):
    if not isinstance(data,dict):raise ValueError('勢力均衡のデータ形式が不正です。')
    for key,value in data.items():
        if key=='ranges':
            if not isinstance(value,list) or any(not isinstance(row,dict) or any(not isinstance(v,str) for v in row.values()) for row in value):raise ValueError('勢力均衡の段階データが不正です。')
            if any(not {'key','name','side','min','max','modifier','on_activate','on_deactivate'}<=row.keys() for row in value):raise ValueError('勢力均衡の段階に必要な項目がありません。')
        elif not isinstance(value,str):raise ValueError('勢力均衡の入力は文字列で保存してください。')


def number(value,label):
    try:
        n=Decimal(value)
        if not n.is_finite() or not -1<=n<=1:raise InvalidOperation
        return n
    except (InvalidOperation,TypeError,ValueError):raise ValueError(label+'は-1～1の数値で指定してください。') from None


def identifier(value,label):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',value):raise ValueError(label+'は英字・数字・_で指定してください。')
    return value


def validate_balance(data):
    validate_state(data)
    identifier(data.get('id',''),'勢力均衡ID')
    if not re.fullmatch(r'[A-Z][A-Z0-9]{2}',data.get('tag','')):raise ValueError('所属国タグは大文字3文字で指定してください。')
    number(data.get('initial',''),'初期値')
    for field in ('category','left_icon','right_icon'):
        if data.get(field):identifier(data[field],field)
    rows=data.get('ranges',[])
    if not rows:raise ValueError('段階を1つ以上作成してください。')
    seen=set();intervals=[]
    for row in rows:
        key=identifier(row.get('key',''),'段階ID')
        if key in seen:raise ValueError('段階IDが重複しています。')
        seen.add(key)
        if row.get('side') not in ('左','中立','右'):raise ValueError('段階の勢力を選択してください。')
        lo=number(row.get('min',''),'最小値');hi=number(row.get('max',''),'最大値')
        if lo>=hi:raise ValueError('段階の最小値は最大値より小さくしてください。')
        if row['side']=='左' and hi>0:raise ValueError('左勢力の段階は0以下にしてください。')
        if row['side']=='右' and lo<0:raise ValueError('右勢力の段階は0以上にしてください。')
        intervals.append((lo,hi))
        for field in ('modifier','on_activate','on_deactivate'):core.parse_script(row.get(field,''))
    intervals.sort()
    if intervals[0][0]!=-1 or intervals[-1][1]!=1:raise ValueError('段階は-1から1まで全体を覆うように設定してください。')
    for previous,current in zip(intervals,intervals[1:]):
        if previous[1]!=current[0]:raise ValueError('段階の範囲に重なり、または隙間があります。')


def build_balance_files(data):
    validate_balance(data)
    bid=data['id'];left=bid+'_left';right=bid+'_right'
    def indent(source):return '\n'.join('\t'+line for line in source.splitlines())
    def range_code(row):
        lines=[f'range = {{',f'\tid = {bid}_{row["key"]}',f'\tmin = {row["min"]}',f'\tmax = {row["max"]}']
        for field in ('modifier','on_activate','on_deactivate'):
            if row.get(field):lines.append(f'\t{field} = {{\n'+indent(indent(row[field]))+'\n\t}')
        return '\n'.join(lines+['}'])
    parts=[f'initial_value = {data["initial"]}',f'left_side = {left}',f'right_side = {right}']
    if data.get('category'):parts.append('decision_category = '+data['category'])
    parts += [range_code(row) for row in data['ranges'] if row['side']=='中立']
    for side,sid,icon in [('左',left,data['left_icon']),('右',right,data['right_icon'])]:
        body=[f'id = {sid}']
        if icon:body.append('icon = '+icon)
        body += [range_code(row) for row in data['ranges'] if row['side']==side]
        parts.append('side = {\n'+indent('\n\n'.join(body))+'\n}')
    code=bid+' = {\n'+indent('\n\n'.join(parts))+'\n}\n'
    translations={bid:data['name'],left:data['left_name'],right:data['right_name']}
    translations.update({bid+'_'+row['key']:row['name'] for row in data['ranges']})
    loc='l_japanese:\n'+'\n'.join(f' {key}:0 "{core.localisation_text(value)}"' for key,value in translations.items())+'\n'
    activation=f'set_power_balance = {{\n\tid = {bid}\n\tleft_side = {left}\n\tright_side = {right}\n\tset_value = {data["initial"]}\n}}'
    note=f'# {data["tag"]} の国家履歴、NF報酬、イベント効果などへ追記\n{activation}\n\n# 右へ10%移動（負数で左へ移動）\nadd_power_balance_value = {{ id = {bid} value = 0.1 }}\n'
    core.parse_script(code);core.parse_script(activation)
    return {f'common/bop/{bid}.txt':code,f'localisation/japanese/{bid}_l_japanese.yml':loc,f'studio_notes/{bid}_activation.txt':note}


class BalanceOfPowerBuilder(ttk.Frame):
    def __init__(self,parent,studio):
        super().__init__(parent);self.studio=studio;self.data=default_balance();self.selected=0;self.loading=False
        self.variables={};self.range_vars={};self.range_texts={}
        bar=ttk.Frame(self,padding=8);bar.pack(fill='x')
        ttk.Button(bar,text='コードを確認',command=self.preview).pack(side='left')
        ttk.Button(bar,text='Modへ出力…',command=self.export,style='RemakePrimary.TButton').pack(side='right')
        self.gauge=tk.Canvas(self,height=65,highlightthickness=0);self.gauge.pack(fill='x',padx=12,pady=8)
        self.gauge.bind('<Configure>',lambda _:self.draw_gauge())
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True,padx=8,pady=(0,8))
        basic=self.page('基本・左右の勢力')
        fields=[('id','勢力均衡ID'),('name','表示名'),('tag','所属国タグ'),('initial','初期値（-1＝左、0＝均衡、1＝右）'),('category','ディシジョンカテゴリーID（任意）'),('left_name','左勢力の名前'),('left_icon','左勢力のGFXアイコン'),('right_name','右勢力の名前'),('right_icon','右勢力のGFXアイコン')]
        for key,label in fields:
            ttk.Label(basic,text=label).pack(anchor='w',pady=(8,3))
            if key in ('name','left_name','right_name'):
                entry=ttk.Entry(basic,font=('Yu Gothic UI',11))
                self.variables[key]=EntryValue(entry,self.data[key]);entry.pack(fill='x')
                entry.bind('<FocusOut>',lambda _:self.draw_gauge())
            else:
                var=self.variables[key]=tk.StringVar(value=self.data[key])
                ttk.Entry(basic,textvariable=var).pack(fill='x')
                if key=='initial':var.trace_add('write',lambda *_:self.draw_gauge())
        ttk.Label(basic,text='所属国タグは導入用コードの案内に使用します。ゲームに表示するには「有効化コード」を国家履歴やNF・イベント効果へ追加してください。',wraplength=650).pack(anchor='w',pady=12)
        ranges=self.page('段階・補正・効果')
        actions=ttk.Frame(ranges);actions.pack(fill='x')
        ttk.Button(actions,text='＋ 段階を追加',command=self.add_range).pack(side='left')
        ttk.Button(actions,text='選択段階を削除',command=self.remove_range).pack(side='left',padx=5)
        self.listing=ttk.Treeview(ranges,columns=('side','range'),show='tree headings',height=5,selectmode='browse')
        self.listing.heading('#0',text='段階');self.listing.column('#0',width=250)
        for col,label in [('side','勢力'),('range','範囲')]:self.listing.heading(col,text=label);self.listing.column(col,width=110)
        self.listing.pack(fill='x',pady=8);self.listing.bind('<<TreeviewSelect>>',self.select_range)
        for key,label in [('key','段階ID（勢力均衡IDの後ろに付与）'),('name','段階の表示名'),('side','所属する勢力'),('min','最小値'),('max','最大値')]:
            ttk.Label(ranges,text=label).pack(anchor='w',pady=(6,2))
            if key=='name':
                field=ttk.Entry(ranges,font=('Yu Gothic UI',11));self.range_vars[key]=EntryValue(field)
            else:
                var=self.range_vars[key]=tk.StringVar()
                field=ttk.Combobox(ranges,values=('左','中立','右'),textvariable=var,state='readonly') if key=='side' else ttk.Entry(ranges,textvariable=var)
            field.pack(fill='x')
        for key,label in [('modifier','この段階の補正'),('on_activate','段階へ入ったときの効果'),('on_deactivate','段階を離れたときの効果')]:
            row=ttk.Frame(ranges);row.pack(fill='x',pady=(10,3));ttk.Label(row,text=label).pack(side='left')
            text=tk.Text(ranges,height=5,width=35,wrap='word',font=('Consolas',10),undo=True);text.pack(fill='x');self.range_texts[key]=text
            if key!='modifier':ttk.Button(row,text='効果プリセット…',command=lambda t=text:core.ScriptPresetDialog(self.studio,t,'effects')).pack(side='right')
            else:ttk.Label(ranges,text='例：political_power_gain = 0.1\n安定度：stability_factor = 0.05',style='RemakeMuted.TLabel').pack(anchor='w')
        self.code_tab=ttk.Frame(self.tabs);self.tabs.add(self.code_tab,text='出力・有効化コード')
        self.output_tabs=ttk.Notebook(self.code_tab);self.output_tabs.pack(fill='both',expand=True)
        self.outputs={}
        for key,label in [('definition','定義'),('localisation','日本語翻訳'),('activation','有効化コード')]:
            frame=ttk.Frame(self.output_tabs);self.output_tabs.add(frame,text=label)
            text=tk.Text(frame,wrap='none',font=('Consolas',10));text.pack(fill='both',expand=True);self.outputs[key]=text
            ttk.Button(frame,text='コピー',command=lambda t=text:self.studio.copy_to_clipboard(t,'勢力均衡コード')).pack(anchor='e',padx=8,pady=6)
        self.load_range();self.refresh_list()

    def page(self,title):
        parent=ttk.Frame(self.tabs);self.tabs.add(parent,text=title)
        canvas=tk.Canvas(parent,highlightthickness=0);bar=ttk.Scrollbar(parent,command=canvas.yview);canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
        frame=ttk.Frame(canvas,padding=12);win=canvas.create_window(0,0,window=frame,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width));frame.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        return frame

    def commit(self):
        self.data.update({key:var.get() for key,var in self.variables.items()})
        if not self.loading and 0<=self.selected<len(self.data['ranges']):
            self.data['ranges'][self.selected].update({key:var.get() for key,var in self.range_vars.items()})
            self.data['ranges'][self.selected].update({key:text.get('1.0','end-1c') for key,text in self.range_texts.items()})

    def snapshot(self):self.commit();return copy.deepcopy(self.data)

    def restore(self,data=None):
        data=copy.deepcopy(data) if data else default_balance();validate_state(data)
        self.data=default_balance();self.data.update(data);self.selected=0
        for key,var in self.variables.items():var.set(self.data[key])
        self.load_range();self.refresh_list();self.draw_gauge()

    def load_range(self):
        self.loading=True
        row=self.data['ranges'][self.selected] if self.data['ranges'] else new_range(0)
        for key,var in self.range_vars.items():var.set(row.get(key,''))
        for key,text in self.range_texts.items():text.delete('1.0','end');text.insert('1.0',row.get(key,''));text.edit_reset()
        self.loading=False

    def refresh_list(self):
        self.listing.delete(*self.listing.get_children())
        for i,row in enumerate(self.data['ranges']):self.listing.insert('','end',iid=str(i),text=row['name'],values=(row['side'],row['min']+' ～ '+row['max']))
        if self.data['ranges']:self.listing.selection_set(str(self.selected))

    def select_range(self,_=None):
        selected=self.listing.selection()
        if not selected or int(selected[0])==self.selected:return
        self.commit();self.selected=int(selected[0]);self.load_range()

    def add_range(self):
        self.commit();used={row['key'] for row in self.data['ranges']};i=len(used)
        while new_range(i)['key'] in used:i+=1
        self.data['ranges'].append(new_range(i));self.selected=len(self.data['ranges'])-1;self.load_range();self.refresh_list()

    def remove_range(self):
        if not self.data['ranges']:return
        if not messagebox.askyesno('段階を削除','選択した段階を削除しますか？',parent=self):return
        self.data['ranges'].pop(self.selected);self.selected=max(0,min(self.selected,len(self.data['ranges'])-1));self.load_range();self.refresh_list()

    def draw_gauge(self):
        c=getattr(self.studio,'colors',{'panel':'#182226','text':'#e7efeb'})
        self.gauge.configure(bg=c['panel']);self.gauge.delete('all');w=max(self.gauge.winfo_width(),300)
        self.gauge.create_rectangle(12,28,w/2,47,fill='#679ec7',outline='');self.gauge.create_rectangle(w/2,28,w-12,47,fill='#ce946d',outline='')
        try:value=float(number(self.variables['initial'].get(),'初期値'))
        except (ValueError,KeyError):value=0
        x=12+(w-24)*(value+1)/2
        self.gauge.create_line(x,22,x,53,fill=c['text'],width=3)
        self.gauge.create_text(12,12,anchor='w',text=self.variables['left_name'].get() if 'left_name' in self.variables else '',fill=c['text'])
        self.gauge.create_text(w-12,12,anchor='e',text=self.variables['right_name'].get() if 'right_name' in self.variables else '',fill=c['text'])

    def output(self):return build_balance_files(self.snapshot())

    def preview(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror('勢力均衡',str(exc),parent=self);return False
        for text,source in zip(self.outputs.values(),files.values()):
            text.configure(state='normal');text.delete('1.0','end');text.insert('1.0',source);text.configure(state='disabled')
        self.refresh_list();self.tabs.select(self.code_tab);return True

    def export(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror('勢力均衡',str(exc),parent=self);return
        folder=filedialog.askdirectory(title='勢力均衡を書き出すModフォルダー',parent=self)
        if not folder:return
        root=Path(folder)
        if (root/'hoi4.exe').exists():messagebox.showerror('出力先','HOI4本体ではなくModフォルダーを選択してください。',parent=self);return
        existing=[path for path in files if (root/path).exists()]
        if existing and not messagebox.askyesno('上書き確認','バックアップして更新します。\n'+'\n'.join(existing),parent=self):return
        try:
            for path,source in files.items():
                p=root/path;p.parent.mkdir(parents=True,exist_ok=True);core.atomic_write_text(p,source,encoding='utf-8-sig' if p.suffix=='.yml' else 'utf-8',backup=True)
            messagebox.showinfo('出力完了','定義と日本語翻訳を保存しました。\n有効化コードを対象国の履歴、NFまたはイベントへ追記してください。\n\n'+str(root),parent=self)
        except OSError as exc:messagebox.showerror('出力エラー',str(exc),parent=self)
