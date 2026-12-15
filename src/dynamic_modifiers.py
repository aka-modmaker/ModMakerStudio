"""Dynamic modifiers whose values change during the game, with the in-game style tooltip
「〇〇に以下の修正:」 for every change.

Each modifier line reads its value from a variable. A "change" is written as a scripted effect that
shows a ready-made tooltip and then adds to those variables, so a focus or event only needs
`<id>_<change> = yes`."""
from __future__ import annotations
import copy
import math
from pathlib import Path
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk,filedialog,messagebox
import hoi4modstudio as core
from balance_of_power import EntryValue

# key, label, shown as percent, a higher value is good
KNOWN=(
    ('political_power_factor','政治力獲得',True,True),('political_power_gain','日次政治力',False,True),
    ('stability_factor','安定度',True,True),('stability_weekly','週次安定度',True,True),
    ('war_support_factor','戦争協力度',True,True),('war_support_weekly','週次戦争協力度',True,True),
    ('consumer_goods_factor','消費財工場',True,False),('production_speed_buildings_factor','建設速度',True,True),
    ('industrial_capacity_factory','工場出力',True,True),('industrial_capacity_dockyard','造船所出力',True,True),
    ('production_factory_max_efficiency_factor','生産効率上限',True,True),('production_factory_efficiency_gain_factor','生産効率上昇速度',True,True),
    ('research_speed_factor','研究速度',True,True),('local_resources_factor','資源採掘効率',True,True),('min_export','市場に流出する資源',True,False),
    ('conscription','徴兵可能人口',True,True),('conscription_factor','徴兵可能人口補正',True,True),('monthly_population','月間人口増加',True,True),
    ('army_attack_factor','師団攻撃',True,True),('army_defence_factor','師団防御',True,True),('army_org_factor','師団指揮統制率',True,True),
    ('army_morale_factor','師団回復率',True,True),('training_time_factor','師団訓練時間',True,False),('supply_consumption_factor','補給消費',True,False),
    ('drift_defence_factor','イデオロギー動揺対処力',True,True),('surrender_limit','降伏限界',True,True),('trade_opinion_factor','貿易取引意欲',True,True),
    ('justify_war_goal_time','戦争目標の正当化時間',True,False),('command_power_gain','日次指揮力',False,True),('max_command_power','指揮力上限',False,True),
    ('experience_gain_army','陸軍経験値（日次）',False,True),('experience_gain_navy','海軍経験値（日次）',False,True),('experience_gain_air','空軍経験値（日次）',False,True),
)
KNOWN_BY_KEY={row[0]:row for row in KNOWN}
ID_RE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
ROW_KEYS=('key','label','percent','good','initial')
CATEGORY='ダイナミックモディファイア'
TITLE='ダイナミックモディファイア'
COLOURS={'Y':'#f2c84b','G':'#56c26a','R':'#e0584f','!':'#e6e6e6'}


def default_state():
    return dict(file='studio_dynamic_modifiers',items=[])


def new_row(key,initial='0'):
    known=KNOWN_BY_KEY.get(key)
    return dict(key=key,label=known[1] if known else key,percent='yes' if (known[2] if known else True) else 'no',good='up' if (known[3] if known else True) else 'down',initial=initial)


def new_item(item_id):
    return dict(id=item_id,name='新しい補正',icon='GFX_idea_generic_production_bonus',enable='always = yes',rows=[],changes=[])


def new_change(key):
    return dict(key=key,name='',deltas={})


def validate_state(data):
    """Shape only: an unfinished modifier must still save and reopen."""
    problem=ValueError('ダイナミックモディファイアのデータ形式が不正です。')
    if not isinstance(data,dict) or not isinstance(data.get('file',''),str) or not isinstance(data.get('items',[]),list):raise problem
    for item in data.get('items',[]):
        if not isinstance(item,dict) or any(not isinstance(item.get(key),str) for key in ('id','name','icon','enable')):raise problem
        if not isinstance(item.get('rows'),list) or not isinstance(item.get('changes'),list):raise problem
        if any(not isinstance(row,dict) or any(not isinstance(row.get(key),str) for key in ROW_KEYS) for row in item['rows']):raise problem
        for change in item['changes']:
            if not isinstance(change,dict) or not isinstance(change.get('key'),str) or not isinstance(change.get('name'),str) or not isinstance(change.get('deltas'),dict):raise problem
            if any(not isinstance(key,str) or not isinstance(value,str) for key,value in change['deltas'].items()):raise problem


def number(text):
    try:value=float(str(text).strip())
    except ValueError:return None
    return value if math.isfinite(value) else None


def variable(item_id,key):
    return f'{item_id}_{key}'


def format_value(row,value):
    """`+5%` / `-0.5`, coloured like the game: green when the change is good for the country."""
    shown=value*100 if row['percent']=='yes' else value
    text=format(round(shown,3),'+g')+('%' if row['percent']=='yes' else '')
    colour='Y' if value==0 else 'G' if (value>0)==(row['good']=='up') else 'R'
    return f'§{colour}{text}§!'


def change_values(item,change):
    """[(row, delta)] for the lines of this modifier that the change touches (non-zero)."""
    rows=[]
    for row in item['rows']:
        value=number(change['deltas'].get(row['key'],'') or '0')
        if value:rows.append((row,value))
    return rows


def tooltip_text(item,change):
    return f'§Y{item["name"]}§!に以下の修正:'+''.join(f'\n  {row["label"]}: {format_value(row,value)}' for row,value in change_values(item,change))


def problems(data):
    try:validate_state(data)
    except ValueError as exc:return [str(exc)]
    rows=[];seen=set()
    if data.get('items') and not re.fullmatch(r'[A-Za-z0-9_-]+',data.get('file','')):rows.append('出力ファイル名は英字・数字・_・- で指定してください。')
    for item in data.get('items',[]):
        label=f'「{item["name"] or item["id"] or "IDなし"}」'
        if not ID_RE.fullmatch(item['id']):rows.append(label+'：IDは英字または_で始め、英字・数字・_で指定してください。');continue
        if item['id'] in seen:rows.append(label+'：同じIDが重複しています。')
        seen.add(item['id'])
        if not item['name'].strip() or any(ch in item['name'] for ch in '\r\n'):rows.append(label+'：表示名を1行で入力してください。')
        if item['icon'] and not ID_RE.fullmatch(item['icon']):rows.append(label+'：アイコンはGFXの名前で指定してください（例 GFX_idea_generic_production_bonus）。')
        try:core.parse_script(item['enable'])
        except ValueError as exc:rows.append(f'{label}：有効になる条件：{exc}')
        if not item['rows']:rows.append(label+'：補正を1つ以上追加してください。')
        keys=[row['key'] for row in item['rows']]
        for row in item['rows']:
            if not ID_RE.fullmatch(row['key']):rows.append(f'{label}：補正のID「{row["key"]}」が不正です。')
            elif keys.count(row['key'])>1:rows.append(f'{label}：補正 {row["key"]} が重複しています。')
            if number(row['initial'] or '0') is None:rows.append(f'{label}：{row["label"]} の初期値は数値で入力してください。')
            if not row['label'].strip() or row['percent'] not in ('yes','no') or row['good'] not in ('up','down'):rows.append(f'{label}：{row["key"]} の表示設定が不正です。')
        used=set()
        for change in item['changes']:
            name=f'{label}の変更「{change["name"] or change["key"]}」'
            if not ID_RE.fullmatch(change['key']) or change['key'] in ('add','remove'):rows.append(name+'：キーは英字・数字・_で指定してください（add・remove は使えません）。');continue
            if change['key'] in used:rows.append(name+'：キーが重複しています。')
            used.add(change['key'])
            if any(number(value or '0') is None for value in change['deltas'].values()):rows.append(name+'：変化量は数値で入力してください。')
            elif not change_values(item,change):rows.append(name+'：変化量を1つ以上入力してください。')
    return list(dict.fromkeys(rows))


def build_files(data):
    found=problems(data)
    if found:raise ValueError('\n'.join(found[:8])+(f'\nほか {len(found)-8}件' if len(found)>8 else ''))
    definitions=[];effects=[];texts={}
    def fmt(value):return format(value,'.6g')
    for item in data['items']:
        item_id=item['id']
        lines=[f'{item_id} = {{']+([f'\ticon = {item["icon"]}'] if item['icon'] else [])
        lines+=['\tenable = {',*['\t\t'+line.rstrip() for line in (item['enable'].strip() or 'always = yes').splitlines() if line.strip()],'\t}']
        lines+=[f'\t{row["key"]} = {variable(item_id,row["key"])}' for row in item['rows']]
        definitions.append('\n'.join(lines+['}']))
        texts[item_id]=item['name']
        start=[f'\tset_variable = {{ {variable(item_id,row["key"])} = {fmt(number(row["initial"] or "0"))} }}' for row in item['rows']]
        effects.append(f'# {item["name"]}：付与（初期値を設定）\n{item_id}_add = {{\n'+'\n'.join(start)+f'\n\tadd_dynamic_modifier = {{ modifier = {item_id} }}\n}}')
        effects.append(f'# {item["name"]}：除去\n{item_id}_remove = {{\n\tremove_dynamic_modifier = {{ modifier = {item_id} }}\n}}')
        for change in item['changes']:
            name=f'{item_id}_{change["key"]}'
            adds=[f'\t\tadd_to_variable = {{ {variable(item_id,row["key"])} = {fmt(value)} }}' for row,value in change_values(item,change)]
            effects.append((f'# {item["name"]}：{change["name"]}\n' if change['name'].strip() else '')
                           +f'{name} = {{\n\tcustom_effect_tooltip = {name}_tt\n\thidden_effect = {{\n'+'\n'.join(adds)+'\n\t\tforce_update_dynamic_modifier = yes\n\t}\n}')
            texts[name+'_tt']=tooltip_text(item,change)
    if not definitions:return {}
    files={f'common/dynamic_modifiers/{data["file"]}.txt':'\n\n'.join(definitions)+'\n',
           f'common/scripted_effects/{data["file"]}_effects.txt':'\n\n'.join(effects)+'\n',
           f'localisation/japanese/{data["file"]}_l_japanese.yml':'l_japanese:\n'+''.join(f' {key}:0 "{core.localisation_text(value)}"\n' for key,value in texts.items())}
    for path,source in files.items():
        if path.endswith('.txt'):core.parse_script(source)
    return files


def call_codes(item):
    """Label -> the one-line effect that a focus, event or decision writes."""
    codes={'付与（初期値で開始）':f'{item["id"]}_add = yes'}
    codes.update({f'変更：{change["name"] or change["key"]}':f'{item["id"]}_{change["key"]} = yes' for change in item['changes']})
    codes['除去']=f'{item["id"]}_remove = yes'
    return codes


def preset_rows(widget,kind):
    """Extra rows of the condition / effect preset dialog."""
    builder=getattr(widget.winfo_toplevel(),'dynamic_builder',None)
    if builder is None:return []
    rows=[]
    for item in builder.snapshot()['items']:
        if not ID_RE.fullmatch(item['id']):continue
        if kind=='effects':
            rows+=[dict(category=CATEGORY,label=f'{item["name"]}：{label}',template=code,fields=()) for label,code in call_codes(item).items()]
        else:
            rows.append(dict(category=CATEGORY,label=f'{item["name"]} を持っている',template=f'has_dynamic_modifier = {{ modifier = {item["id"]} }}',fields=()))
    return rows


def tooltip_segments(text):
    """`§Y…§!` text -> lines of (text, colour) pieces for the preview."""
    lines=[]
    for raw in text.split('\n'):
        pieces=[];colour=COLOURS['!']
        for part in re.split(r'(§.)',raw):
            if part.startswith('§') and len(part)==2:colour=COLOURS.get(part[1],COLOURS['!'])
            elif part:pieces.append((part,colour))
        lines.append(pieces)
    return lines


class DynamicModifierBuilder(ttk.Frame):
    def __init__(self,parent,studio):
        super().__init__(parent);self.studio=studio;self.data=default_state();self.selected=-1;self.change_index=-1;self.loading=False
        bar=ttk.Frame(self,padding=8);bar.pack(fill='x')
        ttk.Button(bar,text='＋ 追加',command=self.add).pack(side='left')
        ttk.Button(bar,text='複製',command=self.duplicate).pack(side='left',padx=5)
        ttk.Button(bar,text='削除',command=self.remove).pack(side='left')
        ttk.Button(bar,text='Modへ出力…',command=self.export,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bar,text='コードを確認',command=self.preview).pack(side='right',padx=5)
        self.file_var=tk.StringVar(value=self.data['file']);ttk.Entry(bar,textvariable=self.file_var,width=26).pack(side='right',padx=(6,10))
        ttk.Label(bar,text='出力ファイル名').pack(side='right')
        split=ttk.PanedWindow(self,orient='horizontal');split.pack(fill='both',expand=True,padx=8,pady=(0,8))
        left=ttk.Frame(split);split.add(left,weight=1)
        self.listing=tk.Listbox(left,exportselection=False,width=24);self.listing.pack(fill='both',expand=True)
        self.listing.bind('<<ListboxSelect>>',self.select)
        right=ttk.Frame(split);split.add(right,weight=5)
        self.tabs=ttk.Notebook(right);self.tabs.pack(fill='both',expand=True,padx=(8,0))
        self._build_basic();self._build_changes()
        out=ttk.Frame(self.tabs,padding=8);self.code_tab=out;self.tabs.add(out,text='出力コード')
        self.output_text=tk.Text(out,wrap='none',font=('Consolas',10),state='disabled');self.output_text.pack(fill='both',expand=True)
        self.load();self.refresh()

    # --- layout ---------------------------------------------------------------------------------

    def _build_basic(self):
        page=ttk.Frame(self.tabs,padding=10);self.tabs.add(page,text='基本・補正')
        self.vars={};self.fields=[]
        grid=ttk.Frame(page);grid.pack(fill='x')
        for column,(key,label,ime) in enumerate((('id','ID（例 MYC_economy）',False),('name','表示名（ゲームに表示）',True),('icon','アイコン（GFX）',False))):
            ttk.Label(grid,text=label).grid(row=0,column=column,sticky='w',padx=(0,8))
            widget=ttk.Entry(grid,font=('Yu Gothic UI',11)) if ime else ttk.Entry(grid)
            if ime:self.vars[key]=EntryValue(widget)
            else:
                var=self.vars[key]=tk.StringVar();widget.configure(textvariable=var)
            widget.grid(row=1,column=column,sticky='ew',padx=(0,8));grid.columnconfigure(column,weight=1,uniform='basic')
            widget.bind('<FocusOut>',lambda _:self.touch());self.fields.append(widget)
        ttk.Label(page,text='有効になる条件（満たしている間だけ補正が効きます。常に有効なら always = yes）').pack(anchor='w',pady=(10,2))
        self.enable=tk.Text(page,height=2,width=40,wrap='none',font=('Consolas',10),undo=True);self.enable.pack(fill='x');self.fields.append(self.enable)
        ttk.Label(page,text='補正の一覧（値はゲーム中に「変更」で増減できます）').pack(anchor='w',pady=(12,2))
        self.rows=ttk.Treeview(page,columns=('key','initial','shown'),show='tree headings',height=7,selectmode='browse')
        self.rows.heading('#0',text='補正');self.rows.column('#0',width=220)
        for key,label,width in (('key','ID',260),('initial','初期値',90),('shown','表示',110)):self.rows.heading(key,text=label);self.rows.column(key,width=width,anchor='w' if key=='key' else 'center')
        self.rows.pack(fill='both',expand=True);self.rows.bind('<<TreeviewSelect>>',lambda _:self.load_row())
        form=ttk.Frame(page);form.pack(fill='x',pady=(8,0))
        ttk.Label(form,text='補正').grid(row=0,column=0,sticky='w');ttk.Label(form,text='表示名').grid(row=0,column=1,sticky='w',padx=(8,0))
        ttk.Label(form,text='初期値（0.05＝5%）').grid(row=0,column=2,sticky='w',padx=(8,0))
        self.row_key=tk.StringVar();self.row_initial=tk.StringVar(value='0');self.row_percent=tk.BooleanVar(value=True);self.row_good=tk.StringVar(value='増えると良い')
        self.row_box=ttk.Combobox(form,textvariable=self.row_key,values=[f'{label}（{key}）' for key,label,_,_ in KNOWN],width=34);self.row_box.grid(row=1,column=0,sticky='ew')
        self.row_box.bind('<<ComboboxSelected>>',lambda _:self.known_row_chosen())
        self.row_label_entry=ttk.Entry(form,font=('Yu Gothic UI',10),width=18);self.row_label=EntryValue(self.row_label_entry);self.row_label_entry.grid(row=1,column=1,sticky='ew',padx=(8,0))
        ttk.Entry(form,textvariable=self.row_initial,width=10).grid(row=1,column=2,sticky='w',padx=(8,0))
        ttk.Checkbutton(form,text='%で表示',variable=self.row_percent).grid(row=1,column=3,padx=(8,0))
        ttk.Combobox(form,textvariable=self.row_good,values=('増えると良い','増えると悪い'),state='readonly',width=12).grid(row=1,column=4,padx=(8,0))
        ttk.Button(form,text='追加／更新',command=self.put_row).grid(row=1,column=5,padx=(8,0))
        ttk.Button(form,text='外す',command=self.drop_row).grid(row=1,column=6,padx=(4,0))
        form.columnconfigure(0,weight=2);form.columnconfigure(1,weight=1)
        ttk.Label(page,text='一覧にない補正は、「補正」の欄にIDを直接入力してください（例 army_speed_factor）。',style='RemakeMuted.TLabel').pack(anchor='w',pady=(6,0))

    def _build_changes(self):
        page=ttk.Frame(self.tabs,padding=10);self.change_tab=page;self.tabs.add(page,text='変更（〇〇に以下の修正）')
        ttk.Label(page,wraplength=820,justify='left',style='RemakeMuted.TLabel',
                  text='NFやイベントで補正の値を増減するための「変更」を登録します。出力すると、ゲームでは下のプレビューのとおり表示されます。'
                       'NF・イベントの効果欄には呼び出しコードを書くか、効果プリセットの「ダイナミックモディファイア」から選んでください。').pack(anchor='w',pady=(0,6))
        split=ttk.Frame(page);split.pack(fill='both',expand=True)
        left=ttk.Frame(split);left.pack(side='left',fill='y')
        self.change_list=tk.Listbox(left,exportselection=False,width=26,height=10);self.change_list.pack(fill='y',expand=True)
        self.change_list.bind('<<ListboxSelect>>',self.select_change)
        ttk.Button(left,text='＋ 変更を追加',command=self.add_change).pack(fill='x',pady=(6,0))
        ttk.Button(left,text='削除',command=self.remove_change).pack(fill='x',pady=(4,0))
        right=ttk.Frame(split,padding=(12,0,0,0));right.pack(side='left',fill='both',expand=True)
        head=ttk.Frame(right);head.pack(fill='x')
        ttk.Label(head,text='キー（IDの後ろに付きます）').grid(row=0,column=0,sticky='w');ttk.Label(head,text='メモ（一覧・プリセット用）').grid(row=0,column=1,sticky='w',padx=(8,0))
        self.change_key=tk.StringVar();self.change_key_entry=ttk.Entry(head,textvariable=self.change_key,width=22);self.change_key_entry.grid(row=1,column=0,sticky='ew')
        self.change_name_entry=ttk.Entry(head,font=('Yu Gothic UI',10));self.change_name=EntryValue(self.change_name_entry);self.change_name_entry.grid(row=1,column=1,sticky='ew',padx=(8,0))
        head.columnconfigure(1,weight=1)
        for widget in (self.change_key_entry,self.change_name_entry):widget.bind('<FocusOut>',lambda _:self.touch())
        ttk.Label(right,text='変化量（0.05＝+5%、-0.05＝-5%。変えない補正は空欄）').pack(anchor='w',pady=(10,2))
        self.delta_frame=ttk.Frame(right);self.delta_frame.pack(fill='x');self.delta_vars={}
        ttk.Label(right,text='ゲームでの表示（プレビュー）').pack(anchor='w',pady=(12,2))
        self.tip=tk.Canvas(right,height=130,bg='#16191c',highlightthickness=1,highlightbackground='#6b5b2a');self.tip.pack(fill='x')
        self.tip_font=tkfont.Font(family='Yu Gothic UI',size=11,weight='bold')
        call=ttk.Frame(right);call.pack(fill='x',pady=(10,0))
        ttk.Label(call,text='呼び出しコード').pack(side='left')
        self.call_var=tk.StringVar();ttk.Entry(call,textvariable=self.call_var,state='readonly',font=('Consolas',10)).pack(side='left',fill='x',expand=True,padx=8)
        ttk.Button(call,text='コピー',command=self.copy_call).pack(side='right')
        self.add_call=tk.StringVar();ttk.Label(right,textvariable=self.add_call,style='RemakeMuted.TLabel',wraplength=620,justify='left').pack(anchor='w',pady=(8,0))

    # --- data <-> form --------------------------------------------------------------------------

    def current(self):
        return self.data['items'][self.selected] if 0<=self.selected<len(self.data['items']) else None

    def current_change(self):
        item=self.current()
        return item['changes'][self.change_index] if item and 0<=self.change_index<len(item['changes']) else None

    def commit(self):
        self.data['file']=self.file_var.get().strip()
        item=self.current()
        if item is None or self.loading:return
        item.update({key:var.get().strip() for key,var in self.vars.items()})
        item['enable']=self.enable.get('1.0','end-1c')
        change=self.current_change()
        if change is not None:
            change.update(key=self.change_key.get().strip(),name=self.change_name.get().strip())
            change['deltas']={key:var.get().strip() for key,var in self.delta_vars.items() if var.get().strip()}

    def snapshot(self):self.commit();return copy.deepcopy(self.data)

    def restore(self,data=None):
        data=copy.deepcopy(data) if data else default_state();validate_state(data)
        self.data=default_state();self.data.update(data)
        self.selected=0 if self.data['items'] else -1
        self.file_var.set(self.data['file']);self.load();self.refresh()

    def load(self):
        self.loading=True
        item=self.current() or dict(new_item(''),name='',icon='',enable='')
        for widget in self.fields:widget.configure(state='normal')
        for key,var in self.vars.items():var.set(item[key])
        self.enable.delete('1.0','end');self.enable.insert('1.0',item['enable']);self.enable.edit_reset()
        if self.current() is None:
            for widget in self.fields:widget.configure(state='disabled')
        self.change_index=0 if item['changes'] else -1
        self.loading=False
        self.refresh_rows();self.load_change()

    def refresh(self):
        self.listing.delete(0,'end')
        for item in self.data['items']:self.listing.insert('end',f'{item["name"] or "（名前なし）"}  [{item["id"]}]')
        if self.current() is not None:self.listing.selection_set(self.selected)

    def touch(self):
        if self.current() is None:return
        self.commit();self.refresh();self.refresh_changes();self.draw_tip()

    def select(self,_=None):
        chosen=self.listing.curselection()
        if not chosen or chosen[0]==self.selected:return
        self.commit();self.selected=chosen[0];self.load()

    # --- modifiers ------------------------------------------------------------------------------

    def unique(self,base,used):
        i=1
        while f'{base}_{i}' in used:i+=1
        return f'{base}_{i}'

    def add(self,item=None):
        self.commit()
        tag=(self.studio.ent_tag.get().strip().upper() if hasattr(self.studio,'ent_tag') else '') or 'MYC'
        self.data['items'].append(item or new_item(self.unique(tag+'_modifier',{row['id'] for row in self.data['items']})))
        self.selected=len(self.data['items'])-1;self.load();self.refresh();self.tabs.select(0)

    def duplicate(self):
        self.commit();item=self.current()
        if item is not None:self.add(dict(copy.deepcopy(item),id=self.unique(item['id']+'_copy',{row['id'] for row in self.data['items']})))

    def remove(self):
        self.commit();item=self.current()
        if item is None or not messagebox.askyesno('削除',f'「{item["name"] or item["id"]}」を削除しますか？',parent=self):return
        self.data['items'].pop(self.selected);self.selected=min(self.selected,len(self.data['items'])-1);self.load();self.refresh()

    # --- modifier lines ---------------------------------------------------------------------------

    def refresh_rows(self):
        self.rows.delete(*self.rows.get_children())
        item=self.current()
        for row in item['rows'] if item else []:
            self.rows.insert('','end',iid=row['key'],text=row['label'],values=(row['key'],row['initial'] or '0',('%' if row['percent']=='yes' else '数値')+'・'+('増で良' if row['good']=='up' else '増で悪')))

    def row_key_value(self):
        text=self.row_key.get().strip()
        match=re.fullmatch(r'.*（([A-Za-z_][A-Za-z0-9_]*)）',text)
        return match[1] if match else text

    def known_row_chosen(self):
        row=new_row(self.row_key_value())
        self.row_label.set(row['label']);self.row_percent.set(row['percent']=='yes');self.row_good.set('増えると良い' if row['good']=='up' else '増えると悪い')

    def load_row(self):
        item=self.current();chosen=self.rows.selection()
        row=next((r for r in item['rows'] if r['key']==chosen[0]),None) if item and chosen else None
        if row is None:return
        known=KNOWN_BY_KEY.get(row['key'])
        self.row_key.set(f'{known[1]}（{row["key"]}）' if known else row['key'])
        self.row_label.set(row['label']);self.row_initial.set(row['initial'] or '0')
        self.row_percent.set(row['percent']=='yes');self.row_good.set('増えると良い' if row['good']=='up' else '増えると悪い')

    def put_row(self):
        item=self.current()
        if item is None:return False
        self.commit();key=self.row_key_value()
        if not ID_RE.fullmatch(key):messagebox.showerror(TITLE,'補正を一覧から選ぶか、IDを英字・数字・_で入力してください。',parent=self);return False
        if number(self.row_initial.get() or '0') is None:messagebox.showerror(TITLE,'初期値は数値で入力してください（0.05＝5%）。',parent=self);return False
        row=dict(key=key,label=self.row_label.get().strip() or new_row(key)['label'],percent='yes' if self.row_percent.get() else 'no',
                 good='up' if self.row_good.get()=='増えると良い' else 'down',initial=self.row_initial.get().strip() or '0')
        index=next((i for i,r in enumerate(item['rows']) if r['key']==key),None)
        if index is None:item['rows'].append(row)
        else:item['rows'][index]=row
        self.refresh_rows();self.rows.selection_set(key);self.load_change()
        return True

    def drop_row(self):
        item=self.current();chosen=self.rows.selection()
        if item is None or not chosen:return
        self.commit()
        item['rows']=[row for row in item['rows'] if row['key']!=chosen[0]]
        for change in item['changes']:change['deltas'].pop(chosen[0],None)
        self.refresh_rows();self.load_change()

    # --- changes ----------------------------------------------------------------------------------

    def refresh_changes(self):
        self.change_list.delete(0,'end')
        item=self.current()
        for change in item['changes'] if item else []:self.change_list.insert('end',change['name'] or change['key'] or '（キーなし）')
        if self.current_change() is not None:self.change_list.selection_set(self.change_index)

    def load_change(self):
        self.loading=True
        item=self.current();change=self.current_change()
        for widget in (self.change_key_entry,self.change_name_entry):widget.configure(state='normal')
        self.change_key.set(change['key'] if change else '');self.change_name.set(change['name'] if change else '')
        for child in self.delta_frame.winfo_children():child.destroy()
        self.delta_vars={}
        for index,row in enumerate(item['rows'] if item and change else []):
            ttk.Label(self.delta_frame,text=row['label']).grid(row=index//2,column=(index%2)*2,sticky='w',padx=(0,6),pady=2)
            var=self.delta_vars[row['key']]=tk.StringVar(value=change['deltas'].get(row['key'],''))
            entry=ttk.Entry(self.delta_frame,textvariable=var,width=10);entry.grid(row=index//2,column=(index%2)*2+1,sticky='w',padx=(0,20),pady=2)
            entry.bind('<KeyRelease>',lambda _:self.draw_tip());entry.bind('<FocusOut>',lambda _:self.touch())
        if change is None:
            for widget in (self.change_key_entry,self.change_name_entry):widget.configure(state='disabled')
        self.loading=False
        self.refresh_changes();self.draw_tip()

    def select_change(self,_=None):
        chosen=self.change_list.curselection()
        if not chosen or chosen[0]==self.change_index:return
        self.commit();self.change_index=chosen[0];self.load_change()

    def add_change(self):
        item=self.current()
        if item is None:return False
        if not item['rows']:messagebox.showinfo(TITLE,'先に「基本・補正」で補正を追加してください。',parent=self);return False
        self.commit()
        item['changes'].append(new_change(self.unique('change',{change['key'] for change in item['changes']})))
        self.change_index=len(item['changes'])-1;self.load_change();self.tabs.select(self.change_tab)
        return True

    def remove_change(self):
        item=self.current()
        if item is None or self.current_change() is None:return
        self.commit();item['changes'].pop(self.change_index)
        self.change_index=min(self.change_index,len(item['changes'])-1);self.load_change()

    def draw_tip(self):
        """The tooltip as the game shows it: yellow name, green / red values on a dark panel."""
        canvas=self.tip;canvas.delete('all')
        item=self.current();change=self.current_change()
        if item is None:self.call_var.set('');self.add_call.set('');return
        self.add_call.set(f'最初に補正を付けるとき：{item["id"]}_add = yes　／　外すとき：{item["id"]}_remove = yes'+'' if ID_RE.fullmatch(item['id']) else '')
        if change is None:
            self.call_var.set('');canvas.create_text(12,14,anchor='nw',text='「＋ 変更を追加」で、補正を増減する変更を作成します。',fill='#9a9a9a',font=('Yu Gothic UI',10));return
        live=dict(change,deltas={key:var.get().strip() for key,var in self.delta_vars.items() if var.get().strip() and number(var.get()) is not None})
        named=dict(item,name=self.vars['name'].get().strip() or item['name'])
        self.call_var.set(f'{item["id"]}_{self.change_key.get().strip()} = yes')
        y=12
        for pieces in tooltip_segments(tooltip_text(named,live)):
            x=14
            for text,colour in pieces:
                canvas.create_text(x,y,anchor='nw',text=text,fill=colour,font=self.tip_font);x+=self.tip_font.measure(text)
            y+=self.tip_font.metrics('linespace')+3
        canvas.configure(height=max(70,y+10))

    def copy_call(self):
        if not self.call_var.get():return
        self.clipboard_clear();self.clipboard_append(self.call_var.get())
        self.studio.set_status('呼び出しコードをコピーしました: '+self.call_var.get())

    # --- output -----------------------------------------------------------------------------------

    def output(self):return build_files(self.snapshot())

    def preview(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return False
        source='\n'.join(f'# ===== {path} =====\n{code}' for path,code in files.items()) or '# まだ項目がありません。「＋ 追加」から作成してください。\n'
        self.output_text.configure(state='normal');self.output_text.delete('1.0','end');self.output_text.insert('1.0',source);self.output_text.configure(state='disabled')
        self.tabs.select(self.code_tab);return True

    def export(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return
        if not files:messagebox.showinfo(TITLE,'出力する項目がありません。',parent=self);return
        folder=filedialog.askdirectory(title='ダイナミックモディファイアを書き出すModフォルダー',parent=self)
        if not folder:return
        root=Path(folder)
        if (root/'hoi4.exe').exists():messagebox.showerror('出力先','HOI4本体ではなくModフォルダーを選択してください。',parent=self);return
        existing=[path for path in files if (root/path).exists()]
        if existing and not messagebox.askyesno('上書き確認','バックアップして更新します。\n'+'\n'.join(existing),parent=self):return
        try:
            for path,source in files.items():
                target=root/path;target.parent.mkdir(parents=True,exist_ok=True)
                core.atomic_write_text(target,source,encoding='utf-8-sig' if target.suffix=='.yml' else 'utf-8',backup=True)
            messagebox.showinfo('出力完了','定義・効果・日本語翻訳を保存しました。\n'+'\n'.join(files)+'\n\n'+str(root),parent=self)
        except OSError as exc:messagebox.showerror('出力エラー',str(exc),parent=self)
