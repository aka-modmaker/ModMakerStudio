"""Initial division templates and deployments for country history."""
from __future__ import annotations
import copy
import json
from collections import Counter
from decimal import Decimal,InvalidOperation
import re
import tkinter as tk
from tkinter import ttk,messagebox
from production_lines import ProductionTab, build_production, validate_lines
import hoi4modstudio as core

REGIMENT_CHOICES=[('歩兵','infantry'),('騎兵','cavalry'),('自動車化歩兵','motorized'),('機械化歩兵','mechanized'),('海兵','marine'),('山岳兵','mountaineers'),('空挺兵','paratrooper'),('水陸両用機械化','amphibious_mechanized'),('軽戦車','light_armor'),('中戦車','medium_armor'),('重戦車','heavy_armor'),('超重戦車','super_heavy_armor'),('装甲車','armored_car'),('砲兵','artillery_brigade'),('対空砲','anti_air_brigade'),('対戦車砲','anti_tank_brigade'),('ロケット砲','rocket_artillery_brigade'),('自動車化ロケット砲','motorized_rocket_brigade')]
SUPPORT_CHOICES=[('工兵','engineer'),('騎兵偵察','recon'),('自動車化偵察','mot_recon'),('装甲車偵察','armored_car_recon'),('軽戦車偵察','light_tank_recon'),('支援砲兵','artillery'),('支援対空砲','anti_air'),('支援対戦車砲','anti_tank'),('支援ロケット砲','rocket_artillery'),('兵站','logistics_company'),('整備','maintenance_company'),('通信','signal_company'),('野戦病院','field_hospital')]


def preset_grid(name):
    grid={'regiments':[None]*25,'support':[None]*5}
    if name=='空の編成':return grid
    if name in ('歩兵師団（9大隊）','自動車化師団（9大隊）'):
        unit='infantry' if name.startswith('歩兵') else 'motorized'
        for x in range(3):
            for y in range(3):grid['regiments'][x*5+y]=unit
        grid['support'][:2]=['engineer','recon' if unit=='infantry' else 'mot_recon']
    elif name=='中戦車師団（10大隊）':
        for x in range(2):
            for y in range(3):grid['regiments'][x*5+y]='medium_armor'
        for x in range(2,4):
            for y in range(2):grid['regiments'][x*5+y]='motorized'
        grid['support'][:2]=['engineer','mot_recon']
    else:raise ValueError('プリセットを選択してください。')
    return grid


def grid_from_template(row,allow_empty=False):
    counts=[]
    for line in row.get('regiments','').splitlines():
        line=line.split('#',1)[0].strip()
        if not line:continue
        match=re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([0-9]+)',line)
        if not match:raise ValueError('大隊は「infantry = 9」の形式で1行ずつ指定してください。')
        count=int(match[2])
        if not 1<=count<=25:raise ValueError('各大隊の数は1～25にしてください。')
        counts.extend([match[1]]*count)
    if len(counts)>25 or (not allow_empty and not counts):raise ValueError('戦闘大隊は合計1～25にしてください。')
    support=[part for part in re.split(r'[,\s]+',row.get('support','').strip()) if part]
    if len(support)>5 or len(support)!=len(set(support)) or any(not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',s) for s in support):raise ValueError('支援中隊はIDを重複なく最大5種類で指定してください。')
    if row.get('grid'):
        try:grid=json.loads(row['grid'])
        except (TypeError,ValueError):raise ValueError('師団編成のマス情報が不正です。') from None
        if not isinstance(grid,dict) or set(grid)!={'regiments','support'}:raise ValueError('師団編成のマス情報が不正です。')
        for key,size in (('regiments',25),('support',5)):
            if not isinstance(grid[key],list) or len(grid[key])!=size or any(value is not None and (not isinstance(value,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',value)) for value in grid[key]):raise ValueError('師団編成のマス情報が不正です。')
        if Counter(x for x in grid['regiments'] if x)!=Counter(counts) or Counter(x for x in grid['support'] if x)!=Counter(support):raise ValueError('マスと大隊・支援中隊の内容が一致しません。')
        return grid
    return {'regiments':counts+[None]*(25-len(counts)),'support':support+[None]*(5-len(support))}


def grid_to_fields(grid):
    counts=Counter(unit for unit in grid['regiments'] if unit)
    return ('\n'.join(f'{key} = {count}' for key,count in counts.items()),'\n'.join(unit for unit in grid['support'] if unit))


def same_template(left,right):
    if left.get('name')!=right.get('name'):return False
    try:return grid_from_template(left,allow_empty=True)==grid_from_template(right,allow_empty=True)
    except ValueError:return left==right


def template_draft():return {'name':'歩兵師団','regiments':'infantry = 9','support':'engineer\nrecon'}
def deployment_draft():return {'name':'第1歩兵師団','template':'','province':'','count':'1','experience':'0.3','equipment':'1.0'}
def default_state():return {'templates':[],'deployments':[],'production':[],'ship_designs':[],'ships':[],'template_draft':template_draft(),'deployment_draft':deployment_draft()}


def validate_state(data):
    if not isinstance(data,dict):raise ValueError('師団編成データが不正です。')
    if 'production' in data:validate_lines(data['production'])
    from naval_builder import validate_navy
    validate_navy(data)
    for key,fields in [('templates',set(template_draft())),('deployments',set(deployment_draft()))]:
        rows=data.get(key,[])
        if not isinstance(rows,list) or any(not isinstance(row,dict) or not fields<=row.keys() or any(not isinstance(row[field],str) for field in fields) for row in rows):raise ValueError('師団の一覧が不正です。')
        if key=='templates' and any('grid' in row and not isinstance(row['grid'],str) for row in rows):raise ValueError('師団のマス情報が不正です。')
    for key,fields in [('template_draft',set(template_draft())),('deployment_draft',set(deployment_draft()))]:
        if key not in data:continue
        row=data[key]
        if not isinstance(row,dict) or not fields<=row.keys() or any(not isinstance(row[field],str) for field in fields):raise ValueError('師団の入力途中データが不正です。')
        if key=='template_draft' and row and 'grid' in row and not isinstance(row['grid'],str):raise ValueError('師団のマス情報が不正です。')
    if 'editing' in data:
        editing=data['editing']
        if not isinstance(editing,dict) or set(editing)!={'template','deployment'}:raise ValueError('師団の編集位置が不正です。')
        for section,key in [('template','templates'),('deployment','deployments')]:
            index=editing[section]
            if index is not None and (type(index) is not int or not 0<=index<len(data.get(key,[]))):raise ValueError('師団の編集位置が不正です。')


def quote(value,label):
    value=value.strip()
    if not value or any(ch in value for ch in ('"','\\','\n','\r')):raise ValueError(label+'には空欄・引用符・改行・バックスラッシュを使用できません。')
    return '"'+value+'"'


def parse_template(row):
    quote(row['name'],'師団編成名')
    grid=grid_from_template(row)
    return [v for v in grid['regiments'] if v],[v for v in grid['support'] if v]


def parse_deployment(row,templates):
    quote(row['name'],'師団名')
    if row['template'].strip() not in templates:raise ValueError('配備する師団編成を一覧から選んでください。')
    if not re.fullmatch(r'[0-9]+',row['province']) or int(row['province'])<1:raise ValueError('配置先は1以上のプロビンスIDで指定してください。')
    if not re.fullmatch(r'[0-9]+',row['count']) or not 1<=int(row['count'])<=1000:raise ValueError('師団数は1～1000にしてください。')
    for field,label in [('experience','経験度'),('equipment','装備充足率')]:
        try:
            value=Decimal(row[field])
            if not value.is_finite() or not 0<=value<=1:raise InvalidOperation
        except (ValueError,InvalidOperation):raise ValueError(label+'は0～1の数値で指定してください。') from None


def build_oob(tag,data):
    validate_state(data)
    if not re.fullmatch(r'[A-Z][A-Z0-9]{2}',tag):raise ValueError('国家タグは大文字3文字で指定してください。')
    templates=data.get('templates',[]);deployments=data.get('deployments',[])
    production=build_production(tag,data.get('production',[]))
    if not templates and not deployments and not production:return None
    names=[row['name'].strip() for row in templates]
    if len(set(names))!=len(names):raise ValueError('師団編成名が重複しています。')
    pieces=[]
    for row in templates:
        parse_template(row);grid=grid_from_template(row)
        lines=['division_template = {',f'\tname = {quote(row["name"],"師団編成名")}','\tregiments = {']
        for i,ident in enumerate(grid['regiments']):
            if ident:lines.append(f'\t\t{ident} = {{ x = {i//5} y = {i%5} }}')
        lines.append('\t}')
        if any(grid['support']):
            lines.append('\tsupport = {')
            for i,ident in enumerate(grid['support']):
                if ident:lines.append(f'\t\t{ident} = {{ x = 0 y = {i} }}')
            lines.append('\t}')
        pieces.append('\n'.join(lines+['}']))
    units=[];all_names=set()
    for row in deployments:
        parse_deployment(row,names)
        for i in range(int(row['count'])):
            name=row['name'].strip() if int(row['count'])==1 else f'{row["name"].strip()} {i+1}'
            if name in all_names:raise ValueError('配備する師団名が重複しています。')
            all_names.add(name)
            units.append('\tdivision = {\n'+f'\t\tname = {quote(name,"師団名")}\n\t\tlocation = {row["province"]}\n\t\tdivision_template = {quote(row["template"],"師団編成名")}\n\t\tstart_experience_factor = {row["experience"]}\n\t\tstart_equipment_factor = {row["equipment"]}\n'+'\t}')
    if units:pieces.append('units = {\n'+'\n\n'.join(units)+'\n}')
    if production:pieces.append(production)
    source='\n\n'.join(pieces)+'\n';core.parse_script(source)
    return (f'history/units/{tag}_studio_1936.txt',source,f'{tag}_studio_1936')


class DivisionBuilder:
    def __init__(self,studio):self.studio=studio;self.state=default_state();self.window=None;self.index={'template':None,'deployment':None}

    def snapshot(self):
        self.capture();data=copy.deepcopy(self.state);data['editing']=dict(self.index);return data

    def restore(self,data=None):
        data=copy.deepcopy(data) if data else default_state();validate_state(data)
        self.state=default_state();self.state.update(data)
        self.recover_selection()
        if self.window and self.window.winfo_exists():self.load_fields();self.refresh()

    def capture(self):
        if not self.window or not self.window.winfo_exists():return
        for section in ('template','deployment'):
            row={key:widget.get('1.0','end-1c') if isinstance(widget,tk.Text) else widget.get() for key,widget in self.fields[section].items()}
            if section=='template' and self.grid_json:row['grid']=self.grid_json
            self.state[section+'_draft']=row

    def recover_selection(self):
        if 'editing' in self.state:
            self.index=dict(self.state.pop('editing'));return
        for section,key in [('template','templates'),('deployment','deployments')]:
            name=self.state[section+'_draft']['name'].strip()
            matches=[i for i,row in enumerate(self.state[key]) if row['name'].strip()==name]
            self.index[section]=matches[0] if len(matches)==1 else None

    @property
    def embedded(self):
        return getattr(self,'_embedded',False)

    def embed(self,parent,notebook=None):
        """Build the screen inside the main window instead of a separate window. With notebook, its pages
        (① 師団編成 … ④ 初期海軍) are added to that notebook (the country screen's tabs)."""
        self._embedded=True;self.window=parent;self._host_tabs=notebook;self._build()

    _host_tabs=None

    def show(self):
        if self.embedded:
            if hasattr(self.studio,'navigate'):self.studio.navigate('divisions')
            return
        if self.window and self.window.winfo_exists():self.window.lift();return
        self.window=tk.Toplevel(self.studio);self.window.title('初期師団・生産ライン・初期海軍');self.window.geometry('980x760');self.window.minsize(780,650);self.window.transient(self.studio)
        self._build()

    def _build(self):
        if self._host_tabs is not None:
            tabs=self._host_tabs
        else:
            ttk.Label(self.window,text='①師団編成を登録 → ②師団名と配置先プロビンスIDを登録 → ③開始時の生産ライン → ④初期海軍。国家タグは「国家作成」の国を使い、国家ファイルの保存・「すべてをModへ出力」で書き出します。',wraplength=900,padding=10).pack(anchor='w')
            tabs=ttk.Notebook(self.window);tabs.pack(fill='both',expand=True,padx=8,pady=5)
        self.tabs=tabs
        self.fields={};self.lists={};self.edit_status={}
        self.grid_json='';self.template_grid={'regiments':[None]*25,'support':[None]*5};self.grid_error=None
        for section,title,labels in [('template','① 師団編成', [('name','編成名'),('regiments','戦闘大隊（1行に ID = 数）'),('support','支援中隊ID（空白・改行区切り）')]),
                                     ('deployment','② 初期配備', [('name','師団名（複数の場合は番号を付与）'),('template','使用する師団編成'),('province','配置先プロビンスID'),('count','師団数（1～1000）'),('experience','経験度（0～1）'),('equipment','装備充足率（0～1）')])]:
            page=ttk.Frame(tabs,padding=10);tabs.add(page,text=title)
            listing=tk.Listbox(page,height=3 if section=='template' else 5,exportselection=False);listing.pack(fill='x');self.lists[section]=listing
            listing.bind('<<ListboxSelect>>',lambda e,k=section:self.select(k))
            self.fields[section]={}
            for key,label in labels:
                if section=='template' and key in ('regiments','support'):
                    self.fields[section][key]=tk.Text(page,height=2,wrap='none')
                    continue
                ttk.Label(page,text=label).pack(anchor='w',pady=(5,2))
                if key in ('regiments','support'):widget=tk.Text(page,height=4 if key=='regiments' else 2,wrap='none',font=('Consolas',10))
                elif key=='template':widget=ttk.Combobox(page,state='readonly')
                else:widget=ttk.Entry(page)
                widget.pack(fill='x');self.fields[section][key]=widget
            if section=='template':self.build_grid_ui(page)
            else:
                ttk.Button(page,text='地図から配備先を選ぶ',command=self.pick_deployment_location).pack(anchor='w',pady=(6,0))
            self.edit_status[section]=tk.StringVar()
            ttk.Label(page,textvariable=self.edit_status[section]).pack(anchor='w',pady=(4,0))
            controls=ttk.Frame(page);controls.pack(fill='x',pady=8)
            ttk.Button(controls,text='一覧へ追加／更新',command=lambda k=section:self.add(k)).pack(side='left')
            ttk.Button(controls,text='新規入力',command=lambda k=section:self.new(k)).pack(side='left',padx=6)
            ttk.Button(controls,text='選択を削除',command=lambda k=section:self.remove(k)).pack(side='left')
            ttk.Button(controls,text='複製して編集',command=lambda k=section:self.duplicate(k)).pack(side='left',padx=6)
        self.production_tab=ProductionTab(self,tabs)
        from naval_builder import NavalTab
        self.naval_tab=NavalTab(self,tabs)
        if self._host_tabs is None:
            footer=ttk.Frame(self.window,padding=8);footer.pack(fill='x')
            ttk.Label(footer,text='編成・配備先・生産ライン・初期海軍はプロジェクト保存の対象です。',wraplength=500).pack(side='left')
        if not self.embedded:
            ttk.Button(footer,text='閉じる',command=self.close).pack(side='right')
            self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.load_fields();self.refresh()
        if hasattr(self.studio,'_style_plain_widgets') and hasattr(self.studio,'colors'):
            if not self.embedded:self.window.configure(bg=self.studio.colors['root'])
            self.studio._style_plain_widgets(self.window)

    def load_fields(self):
        for section in ('template','deployment'):
            for key,widget in self.fields[section].items():
                value=self.state[section+'_draft'].get(key,'')
                if isinstance(widget,tk.Text):widget.delete('1.0','end');widget.insert('1.0',value)
                elif isinstance(widget,ttk.Combobox):widget.set(value)
                else:widget.delete(0,'end');widget.insert(0,value)
        self.load_grid(self.state['template_draft'])

    def build_grid_ui(self,parent):
        style=ttk.Style(self.window)
        style.configure('DivisionEmpty.TButton',padding=(2,4),font=('Yu Gothic UI',9))
        style.configure('DivisionFilled.TButton',padding=(2,4),font=('Yu Gothic UI',9,'bold'))
        self.grid_summary=tk.StringVar(value='')
        header=ttk.Frame(parent);header.pack(fill='x',pady=(8,4))
        ttk.Label(header,text='師団編成',style='RemakeCardTitle.TLabel').pack(side='left')
        ttk.Label(header,textvariable=self.grid_summary).pack(side='left',padx=10)
        ttk.Button(header,text='IDを直接編集…',command=self.edit_raw).pack(side='right')
        preset=ttk.Frame(parent);preset.pack(fill='x',pady=(0,5))
        ttk.Label(preset,text='プリセット:').pack(side='left')
        self.preset_choice=ttk.Combobox(preset,values=('歩兵師団（9大隊）','自動車化師団（9大隊）','中戦車師団（10大隊）','空の編成'),state='readonly',width=24)
        self.preset_choice.pack(side='left',padx=5);self.preset_choice.current(0)
        ttk.Button(preset,text='マスへ適用',command=self.apply_preset).pack(side='left')
        ttk.Label(preset,text='編成名は上で入力').pack(side='left',padx=8)
        board=ttk.Frame(parent);board.pack(fill='both',expand=True)
        ttk.Label(board,text='支援中隊').grid(row=0,column=0,padx=(0,10),pady=(0,4))
        ttk.Label(board,text='戦闘大隊（5列×5行）').grid(row=0,column=1,columnspan=5,pady=(0,4))
        self.grid_buttons={'regiments':[],'support':[]}
        for y in range(5):
            support=ttk.Button(board,text='＋',style='DivisionEmpty.TButton',command=lambda i=y:self.choose_slot('support',i))
            support.bind('<Enter>',lambda _,i=y:self.describe_slot('support',i))
            support.bind('<Leave>',lambda _:self.restore_grid_hint())
            support.grid(row=y+1,column=0,sticky='nsew',padx=(0,10),pady=2);self.grid_buttons['support'].append(support)
        for x in range(5):
            board.columnconfigure(x+1,weight=1,uniform='division_grid')
            for y in range(5):
                index=x*5+y
                button=ttk.Button(board,text='＋',style='DivisionEmpty.TButton',command=lambda i=index:self.choose_slot('regiments',i))
                button.bind('<Enter>',lambda _,i=index:self.describe_slot('regiments',i))
                button.bind('<Leave>',lambda _:self.restore_grid_hint())
                button.grid(row=y+1,column=x+1,sticky='nsew',padx=2,pady=2);self.grid_buttons['regiments'].append(button)
        board.columnconfigure(0,weight=1,uniform='division_grid')
        for y in range(1,6):board.rowconfigure(y,weight=1,uniform='division_rows')
        self.grid_detail=tk.StringVar(value='マスをクリックして大隊・支援中隊を選択します。')
        ttk.Label(parent,textvariable=self.grid_detail,wraplength=820).pack(anchor='w',pady=(5,1))

    def load_grid(self,row):
        self.grid_json=row.get('grid','')
        try:self.template_grid=grid_from_template(row,allow_empty=True);self.grid_error=None
        except ValueError as exc:self.template_grid={'regiments':[None]*25,'support':[None]*5};self.grid_error=str(exc)
        self.paint_grid()

    def paint_grid(self):
        colors=getattr(self.studio,'colors',{})
        if colors:
            style=ttk.Style(self.window)
            style.configure('DivisionEmpty.TButton',background=colors['field'],foreground=colors['muted'],bordercolor=colors['border'])
            style.configure('DivisionFilled.TButton',background=colors['select'],foreground=colors['text'],bordercolor=colors['accent'])
            for name in ('DivisionEmpty.TButton','DivisionFilled.TButton'):
                style.map(name,background=[('active',colors['button'])],foreground=[('disabled',colors['muted'])])
        labels={ident:label for label,ident in REGIMENT_CHOICES+SUPPORT_CHOICES}
        short={'自動車化歩兵':'自動車化','機械化歩兵':'機械化','水陸両用機械化':'水陸両用','自動車化ロケット砲':'自走ロケット','装甲車偵察':'装甲偵察','軽戦車偵察':'戦車偵察','自動車化偵察':'車両偵察','支援ロケット砲':'支援ロケット'}
        for section in ('support','regiments'):
            for i,button in enumerate(self.grid_buttons[section]):
                ident=self.template_grid[section][i]
                title=labels.get(ident,ident or '＋')
                title=short.get(title,title)
                if len(title)>8:title=title[:7]+'…'
                button.configure(text=title,style='DivisionFilled.TButton' if ident else 'DivisionEmpty.TButton',state='disabled' if self.grid_error else 'normal')
        self.grid_summary.set(f'戦闘大隊 {sum(bool(x) for x in self.template_grid["regiments"])}/25   支援 {sum(bool(x) for x in self.template_grid["support"])}/5')
        self.grid_detail.set(('マスを編集できません：'+self.grid_error+'　「IDを直接編集」で修正してください。') if self.grid_error else 'マスをクリックして追加・変更・削除できます。')

    def describe_slot(self,section,index):
        ident=self.template_grid[section][index]
        label=dict((ident,label) for label,ident in REGIMENT_CHOICES+SUPPORT_CHOICES).get(ident,ident)
        position=f'{index//5+1}列・{index%5+1}行' if section=='regiments' else f'{index+1}枠'
        self.grid_detail.set(f'{position}：{label}（{ident}）' if ident else f'{position}：空き。クリックして追加できます。')

    def restore_grid_hint(self):
        self.grid_detail.set(('マスを編集できません：'+self.grid_error+'　「IDを直接編集」で修正してください。') if self.grid_error else 'マスをクリックして追加・変更・削除できます。')

    def set_slot(self,section,index,ident):
        if section not in ('regiments','support') or not 0<=index<len(self.template_grid[section]):raise ValueError('マスの位置が不正です。')
        if ident is not None and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',ident):raise ValueError('部隊IDは英数字と_で指定してください。')
        if section=='support' and ident and any(value==ident for i,value in enumerate(self.template_grid[section]) if i!=index):raise ValueError('同じ支援中隊は複数配置できません。')
        if self.template_grid[section][index]==ident:return
        self.template_grid[section][index]=ident
        self.sync_grid()

    def sync_grid(self):
        regiments,support=grid_to_fields(self.template_grid)
        for key,value in (('regiments',regiments),('support',support)):
            widget=self.fields['template'][key];widget.delete('1.0','end');widget.insert('1.0',value)
        self.grid_json=json.dumps(self.template_grid,ensure_ascii=False,separators=(',',':'))
        self.grid_error=None;self.paint_grid();self.capture()

    def apply_preset(self):
        try:new_grid=preset_grid(self.preset_choice.get())
        except ValueError as exc:messagebox.showerror('師団編成',str(exc),parent=self.window);return
        if self.grid_error:
            messagebox.showerror('師団編成','先に「IDを直接編集」で入力内容を修正してください。',parent=self.window);return
        if new_grid==self.template_grid:return
        if any(self.template_grid['regiments']) or any(self.template_grid['support']):
            if not messagebox.askyesno('プリセットを適用','現在のマス配置をプリセットに置き換えますか？編成名は変わりません。',parent=self.window):return
        self.template_grid=new_grid;self.sync_grid()

    def choose_slot(self,section,index):
        choices=REGIMENT_CHOICES if section=='regiments' else SUPPORT_CHOICES
        dialog=tk.Toplevel(self.window);dialog.title('戦闘大隊を選択' if section=='regiments' else '支援中隊を選択');dialog.geometry('520x520');dialog.transient(self.window.winfo_toplevel())
        ttk.Label(dialog,text='部隊を選んで配置します。Mod独自のIDも入力できます。',padding=10,wraplength=470).pack(anchor='w')
        entry=ttk.Entry(dialog);entry.pack(fill='x',padx=10)
        listing=tk.Listbox(dialog,exportselection=False,height=12);listing.pack(fill='both',expand=True,padx=10,pady=8)
        visible=[]
        def refresh(*_):
            visible[:]=[(label,ident) for label,ident in choices if entry.get().strip().casefold() in (label+' '+ident).casefold()]
            listing.delete(0,'end')
            for label,ident in visible:listing.insert('end',f'{label}  /  {ident}')
            if visible:
                current=self.template_grid[section][index]
                selected=next((i for i,(_,ident) in enumerate(visible) if ident==current),0)
                listing.selection_set(selected);listing.see(selected)
        def choose(_=None):
            selected=listing.curselection()
            if not selected:return
            apply(visible[selected[0]][1])
        def apply(ident):
            try:self.set_slot(section,index,ident)
            except ValueError as exc:messagebox.showerror('師団編成',str(exc),parent=dialog);return
            dialog.destroy()
        row=ttk.Frame(dialog,padding=8);row.pack(fill='x')
        ttk.Label(row,text='独自ID:').pack(side='left');custom=ttk.Entry(row);custom.pack(side='left',fill='x',expand=True,padx=6)
        if self.template_grid[section][index] not in {ident for _,ident in choices}:custom.insert(0,self.template_grid[section][index] or '')
        ttk.Button(row,text='IDを配置',command=lambda:apply(custom.get().strip())).pack(side='left')
        actions=ttk.Frame(dialog,padding=8);actions.pack(fill='x')
        ttk.Button(actions,text='選択した部隊を配置',command=choose,style='RemakePrimary.TButton').pack(side='left')
        ttk.Button(actions,text='このマスを空にする',command=lambda:apply(None)).pack(side='left',padx=8)
        ttk.Button(actions,text='キャンセル',command=dialog.destroy).pack(side='right')
        pending=[None]
        def schedule(_=None):
            if pending[0]:dialog.after_cancel(pending[0])
            pending[0]=dialog.after(200,refresh)
        entry.bind('<KeyRelease>',schedule);listing.bind('<Double-1>',choose);dialog.bind('<Escape>',lambda _:dialog.destroy());refresh()
        if hasattr(self.studio,'_style_plain_widgets') and hasattr(self.studio,'colors'):self.studio._style_plain_widgets(dialog)
        dialog.grab_set();entry.focus_set()

    def edit_raw(self):
        dialog=tk.Toplevel(self.window);dialog.title('大隊・支援中隊のIDを編集');dialog.geometry('650x560');dialog.transient(self.window.winfo_toplevel())
        ttk.Label(dialog,text='戦闘大隊（例：infantry = 9）',padding=8).pack(anchor='w')
        regs=tk.Text(dialog,height=8,wrap='none',font=('Consolas',10));regs.pack(fill='both',expand=True,padx=8)
        regs.insert('1.0',self.fields['template']['regiments'].get('1.0','end-1c'))
        ttk.Label(dialog,text='支援中隊（空白・改行区切り）',padding=8).pack(anchor='w')
        support=tk.Text(dialog,height=5,wrap='none',font=('Consolas',10));support.pack(fill='both',expand=True,padx=8)
        support.insert('1.0',self.fields['template']['support'].get('1.0','end-1c'))
        def apply():
            values={'regiments':regs.get('1.0','end-1c'),'support':support.get('1.0','end-1c')}
            try:new_grid=grid_from_template(values,allow_empty=True)
            except ValueError as exc:messagebox.showerror('師団編成',str(exc),parent=dialog);return
            if not self.grid_error and new_grid!=self.template_grid and not messagebox.askyesno('マスの並びを更新','手動編集した内容に合わせて、戦闘大隊を左上から詰め直します。よろしいですか？',parent=dialog):return
            for key,value in values.items():
                widget=self.fields['template'][key];widget.delete('1.0','end');widget.insert('1.0',value)
            self.template_grid=new_grid;self.grid_json=json.dumps(new_grid,ensure_ascii=False,separators=(',',':'));self.grid_error=None
            self.paint_grid();self.capture();dialog.destroy()
        ttk.Button(dialog,text='編集を反映',command=apply).pack(pady=10)
        if hasattr(self.studio,'_style_plain_widgets') and hasattr(self.studio,'colors'):self.studio._style_plain_widgets(dialog)
        dialog.grab_set()

    def refresh(self):
        for tab in (getattr(self,'production_tab',None),getattr(self,'naval_tab',None)):
            if tab is not None and hasattr(tab,'refresh'):tab.refresh()
        for section,key in [('template','templates'),('deployment','deployments')]:
            listing=self.lists[section];listing.delete(0,'end')
            for row in self.state[key]:
                listing.insert('end',row['name']+(' / '+row['province']+' / '+row['count']+'個' if section=='deployment' else ''))
            if self.index[section] is not None:listing.selection_set(self.index[section])
            self.edit_status[section].set(f'登録済み {len(self.state[key])}件 ｜ '+('新規入力（追加ボタンで登録）' if self.index[section] is None else '登録済み項目を編集中（更新ボタンで反映）'))
        self.fields['deployment']['template'].configure(values=[r['name'] for r in self.state['templates']])

    def pick_deployment_location(self):
        self.show()
        self.tabs.select(1)
        viewer = self.studio.map_viewer
        notebook = self.studio.notebook
        map_tab = self.studio.tab_map_view
        if not self.embedded:self.window.withdraw()
        self.studio.navigate('map')
        bar = ttk.Frame(map_tab, padding=6)
        bar.pack(fill='x', before=viewer)
        ttk.Label(bar, text='初期師団の配備先にする陸地を選択してください。').pack(side='left')

        def finish(return_to_country=True):
            notebook.unbind('<<NotebookTabChanged>>', binding)
            bar.destroy()
            if return_to_country:
                self.studio.navigate('divisions' if self.embedded else 'country')
            if not self.embedded:
                self.window.deiconify()
                self.window.lift()

        def confirm():
            pid = viewer.selected_province
            if viewer.model is None or viewer.model.province_types.get(pid) != 'land':
                messagebox.showinfo('初期師団の配備先', '地図上の陸地を選択してください。', parent=self.studio)
                return
            self.use_map_province()
            finish()

        def leave_map(event):
            if notebook.select() != str(map_tab):
                finish(False)

        binding = notebook.bind('<<NotebookTabChanged>>', leave_map, add='+')
        ttk.Button(bar, text='この地点を配備先に設定', command=confirm).pack(side='left', padx=6)
        ttk.Button(bar, text='キャンセル', command=finish).pack(side='left')

    def use_map_province(self):
        viewer=getattr(self.studio,'map_viewer',None)
        pid=getattr(viewer,'selected_province',None)
        if not pid:
            messagebox.showinfo('配置先','世界地図で配置したい陸地をクリックしてから、このボタンを押してください。',parent=self.window);return
        widget=self.fields['deployment']['province'];widget.delete(0,'end');widget.insert(0,str(pid));self.capture()

    def duplicate(self,section):
        self.capture()
        if self.pending(section) and not messagebox.askyesno('未登録の入力','現在の入力を元に、別の項目として複製しますか？',parent=self.window):return
        key='templates' if section=='template' else 'deployments'
        row=copy.deepcopy(self.state[section+'_draft']);base=row['name'].strip() or '新規'
        names={item['name'].strip() for item in self.state[key]};number=1
        while f'{base} コピー{number}' in names:number+=1
        row['name']=f'{base} コピー{number}'
        self.index[section]=None;self.state[section+'_draft']=row
        self.load_fields();self.refresh()

    def select(self,section):
        listing=self.lists[section];chosen=listing.curselection()
        if not chosen or self.index[section]==chosen[0]:return
        self.capture()
        if self.pending(section):
            if not messagebox.askyesno('未登録の入力','現在の入力を破棄して切り替えますか？',parent=self.window):self.refresh();return
        self.index[section]=chosen[0];key='templates' if section=='template' else 'deployments'
        self.state[section+'_draft']=copy.deepcopy(self.state[key][chosen[0]]);self.load_fields()

    def add(self,section):
        self.capture();key='templates' if section=='template' else 'deployments';row=copy.deepcopy(self.state[section+'_draft'])
        try:
            if section=='template':
                parse_template(row)
                if any(item['name'].strip()==row['name'].strip() and i!=self.index[section] for i,item in enumerate(self.state[key])):raise ValueError('編成名が重複しています。')
                if self.index[section] is not None:
                    old=self.state[key][self.index[section]]['name']
                    if old.strip()!=row['name'].strip():
                        for deployment in self.state['deployments']:
                            if deployment['template'].strip()==old.strip():deployment['template']=row['name'].strip()
                        draft=self.state['deployment_draft']
                        if draft['template'].strip()==old.strip():
                            draft['template']=row['name'].strip();self.fields['deployment']['template'].set(draft['template'])
            else:
                parse_deployment(row,[t['name'].strip() for t in self.state['templates']])
                candidate=copy.deepcopy(self.state)
                if self.index[section] is None:candidate['deployments'].append(row)
                else:candidate['deployments'][self.index[section]]=row
                build_oob(self.studio.country_entries['tag'].get().strip().upper(),candidate)
                viewer=getattr(self.studio,'map_viewer',None);model=getattr(viewer,'model',None)
                if model is not None:
                    province=int(row['province']);kind=model.province_types.get(province)
                    if kind is None:raise ValueError('入力されたプロビンスIDは、現在読み込んでいる地図にありません。')
                    if kind!='land':raise ValueError('陸軍の配置先には陸地のプロビンスを指定してください。')
                    sid=model.province_states.get(province);owner=model.states.get(sid,{}).get('owner','')
                    tag=self.studio.country_entries['tag'].get().strip().upper()
                    if owner and owner!=tag and not messagebox.askyesno('配置先の所有国',f'現在の地図ではプロビンス {province} は {owner} が所有しています。{tag} の初期師団として登録しますか？\nステートの設定変更後に使用する場合も登録できます。',parent=self.window):return
        except ValueError as exc:messagebox.showerror('師団の入力',str(exc),parent=self.window);return
        if self.index[section] is None:self.state[key].append(row);self.index[section]=len(self.state[key])-1
        else:self.state[key][self.index[section]]=row
        self.refresh();self.studio.schedule_country_preview()
        self.studio.set_status('師団編成・配備を登録しました。プロジェクト保存で編集内容を保存、国家の保存・出力でModへ反映します。')

    def new(self,section):
        self.capture()
        draft=self.state[section+'_draft'];key='templates' if section=='template' else 'deployments'
        if self.pending(section) and not messagebox.askyesno('未登録の入力','現在の入力を破棄して新規入力しますか？',parent=self.window):return
        self.index[section]=None;self.state[section+'_draft']=template_draft() if section=='template' else deployment_draft()
        self.load_fields();self.refresh()

    def remove(self,section):
        index=self.index[section];key='templates' if section=='template' else 'deployments'
        if index is None:return
        if section=='template' and any(d['template'].strip()==self.state[key][index]['name'].strip() for d in self.state['deployments']):
            messagebox.showerror('師団編成','配備で使用中です。先に配備を削除してください。',parent=self.window);return
        if not messagebox.askyesno('削除','選択した項目を削除しますか？',parent=self.window):return
        self.state[key].pop(index);self.index[section]=None;self.state[section+'_draft']=template_draft() if section=='template' else deployment_draft()
        self.load_fields();self.refresh();self.studio.schedule_country_preview()

    def close(self):
        self.capture()
        if self.embedded:return
        self.window.destroy();self.window=None

    def pending(self,section):
        row=self.state[section+'_draft'];key='templates' if section=='template' else 'deployments';index=self.index.get(section)
        equal=same_template if section=='template' else lambda a,b:a==b
        if index is not None and 0<=index<len(self.state[key]):return not equal(row,self.state[key][index])
        default=template_draft() if section=='template' else deployment_draft()
        return not equal(row,default) and not any(equal(row,registered) for registered in self.state[key])
