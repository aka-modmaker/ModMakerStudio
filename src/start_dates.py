"""Additional start dates of a country (e.g. the 1939 scenario): dated blocks in its history file
that change politics, technologies, ideas and the order of battle from that date on."""
from __future__ import annotations
import copy
from datetime import date
import json
import re
import tkinter as tk
from tkinter import ttk
import hoi4modstudio as core

PARTIES=('fascism','neutrality','democratic','communism')
PARTY_LABELS={'':'変更しない','fascism':'ファシズム','neutrality':'非同盟','democratic':'民主主義','communism':'共産主義'}
ELECTION_LABELS={'':'変更しない','yes':'選挙あり','no':'選挙なし'}
DEFAULTS=dict(date='1939.8.14',ruling_party='',elections_allowed='',fascism='',neutrality='',democratic='',communism='',stability='',war_support='',
              research_slots='',technologies='',add_ideas='',remove_ideas='',oob='',extra='')
ID_RE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def parse(text):
    """The stored JSON text -> list of entries (every value a string)."""
    if not str(text or '').strip():return []
    try:rows=json.loads(text)
    except ValueError:raise ValueError('追加の開始日のデータを読み取れません。') from None
    if not isinstance(rows,list) or any(not isinstance(row,dict) or any(not isinstance(value,str) for value in row.values()) for row in rows):
        raise ValueError('追加の開始日のデータ形式が不正です。')
    return [dict(DEFAULTS,**{key:value for key,value in row.items() if key in DEFAULTS}) for row in rows]


def dump(entries):
    return json.dumps(entries,ensure_ascii=False) if entries else ''


def date_key(text):
    if not re.fullmatch(r'\d{1,4}\.\d{1,2}\.\d{1,2}',text):raise ValueError()
    year,month,day=(int(part) for part in text.split('.'))
    date(year,month,day)
    return year,month,day


def _ratio(text,label):
    match=re.fullmatch(r'(\d+(?:\.\d*)?|\.\d+)\s*(%?)',text)
    value=float(match[1])/(100 if match[2] else 1) if match else -1
    if not 0<=value<=1:raise ValueError(f'{label}は0～1、または0～100%で指定してください。')
    return format(value,'.12g')


def _ids(text,label):
    values=[part for part in re.split(r'[,\s]+',text.strip()) if part]
    if any(not ID_RE.fullmatch(value) for value in values):raise ValueError(f'{label}はIDを空白・カンマ区切りで指定してください。')
    return list(dict.fromkeys(values))


def entry_lines(row):
    """Statements of one dated block; raises ValueError naming the field that is wrong."""
    try:date_key(row['date'].strip())
    except ValueError:raise ValueError('日付は有効な年月日を 1939.8.14 の形式で指定してください。') from None
    lines=[]
    if row['ruling_party'] not in PARTY_LABELS or row['elections_allowed'] not in ELECTION_LABELS:raise ValueError('与党・選挙の設定を選び直してください。')
    if row['elections_allowed'] and not row['ruling_party']:raise ValueError('選挙の有無を変えるときは、与党も選択してください。')
    if row['ruling_party']:
        lines+=['set_politics = {','\truling_party = '+row['ruling_party']]+(['\telections_allowed = '+row['elections_allowed']] if row['elections_allowed'] else [])+['}']
    support=[row[party].strip() for party in PARTIES]
    if any(support):
        if any(not re.fullmatch(r'\d+',value) for value in support) or sum(int(value) for value in support)!=100:
            raise ValueError('支持率を変える場合は、4つすべてに0～100の整数を入れ、合計を100にしてください。')
        lines+=['set_popularities = {']+[f'\t{party} = {int(value)}' for party,value in zip(PARTIES,support)]+['}']
    for key,command,label in (('stability','set_stability','安定度'),('war_support','set_war_support','戦争協力度')):
        if row[key].strip():lines.append(f'{command} = {_ratio(row[key].strip(),label)}')
    if row['research_slots'].strip():
        if not re.fullmatch(r'\d+',row['research_slots'].strip()) or int(row['research_slots'])<1:raise ValueError('研究スロット数は1以上の整数で指定してください。')
        lines.append('set_research_slots = '+str(int(row['research_slots'])))
    technologies=[]
    for line in row['technologies'].splitlines():
        content=line.split('#',1)[0].strip()
        if not content:continue
        match=re.fullmatch(r'([A-Za-z0-9_]+)\s*=\s*([01])',content)
        if not match:raise ValueError(f'追加する技術は「技術ID = 1」を1行ずつ入力してください（{content}）。')
        technologies.append(f'\t{match[1]} = {match[2]}')
    if technologies:lines+=['set_technology = {',*technologies,'}']
    for key,command,label in (('add_ideas','add_ideas','追加する国民精神'),('remove_ideas','remove_ideas','外す国民精神')):
        values=_ids(row[key],label)
        if values:lines.append(f'{command} = {{ '+' '.join(values)+' }')
    oob=row['oob'].strip()
    if oob:
        if not re.fullmatch(r'[A-Za-z0-9_\- ]+',oob):raise ValueError('初期師団ファイル名は英数字・_・- で指定してください（拡張子なし）。')
        lines.append(f'set_oob = "{oob}"')
    if row['extra'].strip():
        try:core.parse_script(row['extra'])
        except ValueError as exc:raise ValueError(f'追加のスクリプト：{exc}') from None
        lines+=[line.rstrip() for line in row['extra'].strip('\n').splitlines() if line.strip()]
    if not lines:raise ValueError('この開始日で変更する内容を1つ以上入力してください。')
    return lines


def build_blocks(text):
    """Script appended to the country history file ('' when there are no extra start dates)."""
    entries=parse(text);blocks=[];seen=set()
    for row in entries:
        label=row['date'].strip()
        try:lines=entry_lines(row)
        except ValueError as exc:raise ValueError(f'開始日 {label}：{exc}') from None
        if date_key(label) in seen:raise ValueError(f'開始日 {label} が重複しています。')
        seen.add(date_key(label))
        blocks.append((date_key(label),f'# 開始日 {label} からの設定\n{label} = {{\n'+'\n'.join('\t'+line for line in lines)+'\n}\n'))
    return ''.join('\n'+block for _,block in sorted(blocks))


def summary(text):
    try:entries=parse(text)
    except ValueError:return 'データを読み取れません'
    return '設定なし' if not entries else '、'.join(row['date'] for row in entries)+f'（{len(entries)}件）'


class StartDateEditor(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app)
        self.app=app;self.title('追加の開始日');self.geometry('900x720');self.minsize(780,560);self.transient(app)
        try:self.entries=parse(getattr(app,'country_start_dates',''))
        except ValueError:self.entries=[]
        self.selected=0 if self.entries else -1;self.loading=False
        ttk.Label(self,padding=(12,10,12,4),wraplength=860,justify='left',
                  text='1939年開始など、2つ目以降の開始日でこの国の設定を変えます。入力した項目だけを、その日付から上書きします（空欄の項目は1936年の設定のままです）。'
                       'ゲームで選べるようにするには、「国家選択画面」で同じ日付のシナリオも作成してください。').pack(fill='x')
        body=ttk.PanedWindow(self,orient='horizontal');body.pack(fill='both',expand=True,padx=12,pady=6)
        left=ttk.Frame(body);body.add(left,weight=1)
        self.listing=tk.Listbox(left,exportselection=False,width=18);self.listing.pack(fill='both',expand=True)
        self.listing.bind('<<ListboxSelect>>',self.select)
        for label,command in (('＋ 開始日を追加',self.add),('複製',self.duplicate),('削除',self.remove)):
            ttk.Button(left,text=label,command=command).pack(fill='x',pady=(6,0))
        right=ttk.Frame(body,padding=(12,0,0,0));body.add(right,weight=4)
        canvas=self.canvas=tk.Canvas(right,highlightthickness=0);scroll=ttk.Scrollbar(right,command=canvas.yview);canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
        form=ttk.Frame(canvas,padding=4);window=canvas.create_window(0,0,window=form,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width));form.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        self.vars={};self.texts={};self.widgets=[]
        def field(row,column,key,label,choices=None,width=14):
            ttk.Label(form,text=label).grid(row=row*2,column=column,sticky='w',padx=4,pady=(8,2))
            var=self.vars[key]=tk.StringVar()
            widget=ttk.Combobox(form,textvariable=var,values=list(choices.values()),state='readonly',width=width) if choices else ttk.Entry(form,textvariable=var,width=width)
            widget.grid(row=row*2+1,column=column,sticky='ew',padx=4);self.widgets.append(widget)
            if key=='date':widget.bind('<FocusOut>',lambda _:self.touch())
        field(0,0,'date','開始日（例 1939.8.14）');field(0,1,'ruling_party','与党',PARTY_LABELS);field(0,2,'elections_allowed','選挙',ELECTION_LABELS)
        for column,party in enumerate(PARTIES):field(1,column,party,PARTY_LABELS[party]+'の支持率')
        field(2,0,'stability','安定度（0～1 / %）');field(2,1,'war_support','戦争協力度（0～1 / %）');field(2,2,'research_slots','研究スロット数')
        field(2,3,'oob','初期師団ファイル名（任意）')
        for column in range(4):form.columnconfigure(column,weight=1,uniform='dates')
        def text(row,key,label,height,button=None):
            head=ttk.Frame(form);head.grid(row=row,column=0,columnspan=4,sticky='ew',padx=4,pady=(12,2))
            ttk.Label(head,text=label).pack(side='left')
            if button:ttk.Button(head,text=button[0],command=button[1]).pack(side='right')
            widget=tk.Text(form,height=height,width=40,wrap='none',font=('Consolas',10),undo=True)
            widget.grid(row=row+1,column=0,columnspan=4,sticky='ew',padx=4);self.texts[key]=widget;self.widgets.append(widget)
        text(6,'technologies','この日付で追加する技術（技術ID = 1 を1行ずつ）',7,('技術を一覧から選ぶ…',self.pick_technologies))
        text(8,'add_ideas','追加する国民精神・法律のID（空白区切り）',2)
        text(10,'remove_ideas','外す国民精神・法律のID（空白区切り）',2)
        text(12,'extra','追加のスクリプト（任意。この日付から実行する効果）',5,('効果プリセット…',lambda:core.ScriptPresetDialog(app,self.texts['extra'],'effects')))
        foot=ttk.Frame(self,padding=12);foot.pack(fill='x')
        self.status=tk.StringVar();ttk.Label(foot,textvariable=self.status,wraplength=560,foreground='#cc5555').pack(side='left')
        ttk.Button(foot,text='この内容で設定',command=self.apply,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(foot,text='キャンセル',command=self.destroy).pack(side='right',padx=8)
        self.bind('<Escape>',lambda _:self.destroy())
        self.load();self.refresh()
        if hasattr(app,'_style_plain_widgets'):app._style_plain_widgets(self)
        canvas.configure(bg=getattr(app,'colors',{}).get('panel','#ffffff'))

    def current(self):
        return self.entries[self.selected] if 0<=self.selected<len(self.entries) else None

    def commit(self):
        row=self.current()
        if row is None or self.loading:return
        row.update({key:var.get().strip() for key,var in self.vars.items()})
        for key,labels in (('ruling_party',PARTY_LABELS),('elections_allowed',ELECTION_LABELS)):
            row[key]=next((value for value,label in labels.items() if label==row[key]),row[key])
        row.update({key:widget.get('1.0','end-1c') for key,widget in self.texts.items()})

    def load(self):
        self.loading=True
        row=self.current() or dict(DEFAULTS,date='')
        for widget in self.widgets:widget.configure(state='readonly' if isinstance(widget,ttk.Combobox) else 'normal')
        for key,var in self.vars.items():
            var.set(PARTY_LABELS.get(row[key],row[key]) if key=='ruling_party' else ELECTION_LABELS.get(row[key],row[key]) if key=='elections_allowed' else row[key])
        for key,widget in self.texts.items():widget.delete('1.0','end');widget.insert('1.0',row[key]);widget.edit_reset()
        if self.current() is None:
            for widget in self.widgets:widget.configure(state='disabled')
        self.loading=False

    def refresh(self):
        self.listing.delete(0,'end')
        for row in self.entries:self.listing.insert('end',row['date'] or '（日付なし）')
        if self.current() is not None:self.listing.selection_set(self.selected)

    def touch(self):
        if self.current() is not None:self.commit();self.refresh()

    def select(self,_=None):
        chosen=self.listing.curselection()
        if not chosen or chosen[0]==self.selected:return
        self.commit();self.selected=chosen[0];self.load()

    def add(self,row=None):
        self.commit()
        used={entry['date'] for entry in self.entries}
        if row is None:
            row=dict(DEFAULTS,date=next((value for value in ('1939.8.14','1940.5.10','1941.6.22','1942.1.1','1943.1.1','1944.1.1','1945.1.1') if value not in used),''))
        self.entries.append(row);self.selected=len(self.entries)-1;self.load();self.refresh()

    def duplicate(self):
        self.commit();row=self.current()
        if row is not None:self.add(dict(copy.deepcopy(row),date=''))

    def remove(self):
        if self.current() is None:return
        self.entries.pop(self.selected);self.selected=min(self.selected,len(self.entries)-1);self.load();self.refresh()

    def pick_technologies(self):
        if self.current() is None:return None
        from tech_picker import TechPicker
        self.picker=TechPicker(self.app,target=self.texts['technologies'])
        return self.picker

    def apply(self):
        self.commit()
        text=dump(self.entries)
        try:build_blocks(text)
        except ValueError as exc:self.status.set(str(exc));return False
        self.app.country_start_dates=text
        if hasattr(self.app,'refresh_start_dates_label'):self.app.refresh_start_dates_label()
        self.app.schedule_country_preview()
        self.app.set_status('追加の開始日を設定しました: '+summary(text))
        self.destroy()
        return True
