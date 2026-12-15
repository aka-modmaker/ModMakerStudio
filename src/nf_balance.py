"""Balance analysis of the focus tree: days and rewards per focus, a side by side comparison of the
branches that exclude each other, and a list of things worth a second look."""
from __future__ import annotations
import math
import tkinter as tk
from tkinter import ttk
import hoi4modstudio as core

# key, label, points per unit for the rough reward score (0 = listed but not scored)
METRICS=(('civ','民需工場',120),('mil','軍需工場',100),('dock','造船所',80),('slots','建設スロット',30),('research','研究スロット',400),
         ('pp','政治力',1),('stability','安定度%',15),('war_support','戦争協力度%',12),('manpower','人的資源',0.002),
         ('xp','経験値',1),('cp','指揮力',1),('tech','研究ボーナス',60),('ideas','国民精神',0),('events','イベント',0),('wargoals','戦争目標',0))
LABELS={key:label for key,label,_ in METRICS}
WEIGHTS={key:weight for key,_,weight in METRICS}
BUILDINGS={'industrial_complex':'civ','arms_factory':'mil','dockyard':'dock'}
SIMPLE={'add_political_power':('pp',1),'add_stability':('stability',100),'add_war_support':('war_support',100),'add_manpower':('manpower',1),
        'army_experience':('xp',1),'navy_experience':('xp',1),'air_experience':('xp',1),'add_army_experience':('xp',1),'add_navy_experience':('xp',1),
        'add_air_experience':('xp',1),'add_command_power':('cp',1),'add_research_slot':('research',1),'add_extra_state_shared_building_slots':('slots',1)}
SKIPPED={'limit','ai_will_do','ai_chance','custom_effect_tooltip','tooltip','effect_tooltip','modifier','trigger'}
DAYS_RATIO,SCORE_RATIO,LONG_COST=1.5,2.0,20


def number(text,default=0.0):
    try:value=float(str(text).strip())
    except ValueError:return default
    return value if math.isfinite(value) else default


def fmt(value):
    return format(round(value,2),'g')


def reward_totals(nodes,totals=None):
    """Sum what an effect block gives. Effects inside if / scopes are counted once (an approximation)."""
    totals={} if totals is None else totals
    def add(key,amount):
        if amount:totals[key]=totals.get(key,0)+amount
    for node in nodes:
        key=node.key
        if not key or key in SKIPPED:continue
        if key in SIMPLE and node.value is not None:
            metric,scale=SIMPLE[key];add(metric,number(core.node_value(node))*scale)
        elif key in ('add_building_construction','add_offsite_building') and node.value is None:
            values={child.key:core.node_value(child) for child in node.children if child.key and child.value is not None}
            if values.get('type') in BUILDINGS:add(BUILDINGS[values['type']],number(values.get('level','1'),1))
        elif key=='add_tech_bonus':
            uses=core.find_node(node.children,'uses') if node.value is None else None
            add('tech',number(core.node_value(uses),1) if uses is not None else 1)
        elif key=='add_ideas':
            add('ideas',1 if node.value is not None else max(1,sum(1 for child in node.children if child.key is None and child.value is not None)))
        elif key in ('add_timed_idea','swap_ideas'):add('ideas',1)
        elif key in ('country_event','news_event','state_event','unit_leader_event'):add('events',1)
        elif key in ('create_wargoal','declare_war_on'):add('wargoals',1)
        elif node.value is None:reward_totals(node.children,totals)
    return totals


def score(totals):
    return sum(totals.get(key,0)*weight for key,weight in WEIGHTS.items())


def describe(totals):
    return '　'.join(f'{LABELS[key]} {"+" if totals[key]>0 else ""}{fmt(totals[key])}' for key,_,_ in METRICS if totals.get(key))


def _merge(rows):
    totals={}
    for row in rows:
        for key,value in row.items():totals[key]=totals.get(key,0)+value
    return totals


def _obtainable(focuses,groups,blocked=()):
    """IDs that can still be completed when the `blocked` focuses are never taken."""
    done=set();progress=True
    while progress:
        progress=False
        for nf in focuses:
            key=nf['id']
            if key in done or key in blocked:continue
            if all(any(item in done for item in group) for group in groups[key]):
                done.add(key);progress=True
    return done


def analyse(focuses,code,ai_scores=None):
    """focuses: the project's focus list; code: the generated focus tree script (costs and rewards are read from it)."""
    blocks={}
    try:nodes=core.parse_script(code)
    except ValueError:nodes=[]
    pending=list(nodes)
    while pending:
        node=pending.pop()
        if node.key=='focus_tree' and node.value is None:pending.extend(node.children)
        elif node.key in ('focus','shared_focus') and node.value is None:
            focus_id=core.node_value(core.find_node(node.children,'id'))
            if focus_id:blocks[focus_id]=node
    ids={nf['id'] for nf in focuses}
    groups={nf['id']:[[item for item in group if item in ids] for group in core.focus_prerequisite_groups(nf)] for nf in focuses}
    missing={nf['id']:[item for group in core.focus_prerequisite_groups(nf) for item in group if item not in ids] for nf in focuses}
    groups={key:[group for group in rows if group] for key,rows in groups.items()}
    rows={}
    for nf in focuses:
        key=nf['id'];block=blocks.get(key)
        cost=number(core.node_value(core.find_node(block.children,'cost')),10) if block is not None else number(nf.get('cost','10'),10)
        reward=core.find_node(block.children,'completion_reward') if block is not None else None
        totals=reward_totals(reward.children) if reward is not None and reward.value is None else {}
        effects=sum(1 for child in reward.children if child.key) if reward is not None and reward.value is None else 0
        rows[key]=dict(id=key,name=nf.get('name') or key,cost=cost,days=cost*7,totals=totals,score=score(totals),effects=effects,
                       exclusive=[item for item in nf.get('mutualExclusives',[]) if item in ids])
    # Earliest day each focus can be finished: every AND group needs its quickest member first.
    reach={};active=set()
    def earliest(key):
        if key in reach:return reach[key]
        if key in active:return math.inf
        active.add(key)
        start=max((min(earliest(item) for item in group) for group in groups[key]),default=0)
        active.discard(key);reach[key]=start+rows[key]['days']
        return reach[key]
    everything=_obtainable(focuses,groups)
    for key,row in rows.items():
        row['reach_days']=earliest(key) if key in everything else None
    # Exclusive groups: the focuses that are lost when one member is not taken make up its branch.
    links={key:set() for key in rows}
    for key,row in rows.items():
        for other in row['exclusive']:links[key].add(other);links[other].add(key)
    branches=[];seen=set()
    for start in rows:
        if start in seen or not links[start]:continue
        members=[];stack=[start]
        while stack:
            key=stack.pop()
            if key in seen:continue
            seen.add(key);members.append(key);stack.extend(links[key])
        members.sort(key=list(rows).index)
        options=[]
        for key in members:
            own=sorted(everything-_obtainable(focuses,groups,{key}),key=list(rows).index) if key in everything else [key]
            totals=_merge(rows[item]['totals'] for item in own)
            options.append(dict(id=key,name=rows[key]['name'],focuses=own,count=len(own),days=sum(rows[item]['days'] for item in own),totals=totals,
                                score=score(totals),ai_share=(ai_scores or {}).get(key,{}).get('share')))
        branches.append(options)
    warnings=[]
    def warn(level,focus_id,message):warnings.append(dict(level=level,id=focus_id,message=message))
    for key,row in rows.items():
        label=f'{row["name"]}［{key}］'
        if key not in blocks:warn('注意',key,f'{label}：生成コードにこのNFがありません（コードを手動で編集している場合は読み込み直してください）。')
        elif not row['effects']:warn('注意',key,f'{label}：完了時の効果がありません。')
        if row['cost']<=0:warn('注意',key,f'{label}：コストが0以下です。')
        elif row['cost']>=LONG_COST:warn('情報',key,f'{label}：完了まで {fmt(row["days"])}日かかります（コスト {fmt(row["cost"])}）。')
        if missing[key]:warn('エラー',key,f'{label}：前提のNFがツリーにありません（{"、".join(missing[key][:3])}）。')
        elif key not in everything:warn('エラー',key,f'{label}：前提をたどっても取得できません（前提が循環しているか、取得できないNFに依存しています）。')
        for other in row['exclusive']:
            if key not in rows[other]['exclusive']:warn('注意',key,f'{label}：{other} を排他にしていますが、{other} 側には設定がありません。')
        if ai_scores and ai_scores.get(key,{}).get('reach')==0 and key in everything:warn('情報',key,f'{label}：AIは到達しません（AI倍率が0のNFに依存しています）。')
    for options in branches:
        days=[option['days'] for option in options if option['days']>0];scores=[option['score'] for option in options]
        names=' ／ '.join(option['name'] for option in options)
        if len(days)>1 and max(days)/min(days)>=DAYS_RATIO:
            warn('注意',options[0]['id'],f'分岐「{names}」：合計日数に {fmt(max(days)/min(days))}倍の差があります（{fmt(min(days))}日～{fmt(max(days))}日）。')
        if len(scores)>1 and max(scores)>0 and (min(scores)<=0 or max(scores)/min(scores)>=SCORE_RATIO):
            warn('注意',options[0]['id'],f'分岐「{names}」：報酬の目安に大きな差があります（{fmt(min(scores))}～{fmt(max(scores))}点）。')
    order={'エラー':0,'注意':1,'情報':2}
    warnings.sort(key=lambda row:order[row['level']])
    totals=_merge(row['totals'] for row in rows.values())
    longest=max((row['reach_days'] for row in rows.values() if row['reach_days'] not in (None,math.inf)),default=0)
    return dict(focuses=list(rows.values()),branches=branches,warnings=warnings,
                summary=dict(count=len(rows),days=sum(row['days'] for row in rows.values()),longest=longest,totals=totals,score=score(totals)))


def analyse_app(app):
    scores=None
    try:
        from ai_editor import app_scores
        scores=app_scores(app)
    except Exception:
        pass
    return analyse(app.focuses,app.txt_code.get('1.0','end-1c'),scores)


def duration(days):
    return f'{fmt(days)}日（約{days/365:.1f}年）' if days>=365 else f'{fmt(days)}日'


class BalanceWindow(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app)
        self.app=app;self.title('NFツリーのバランス分析');self.geometry('1080x700');self.minsize(820,520);self.transient(app)
        top=ttk.Frame(self,padding=(12,10,12,4));top.pack(fill='x')
        self.summary=tk.StringVar();ttk.Label(top,textvariable=self.summary,wraplength=860,justify='left').pack(side='left')
        ttk.Button(top,text='再計算',command=self.refresh).pack(side='right')
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True,padx=12,pady=6)
        self.branch_list=self._table('分岐の比較',(('count','NF数',60),('days','合計日数',150),('score','報酬の目安',90),('ai','AIの割合',80),('rewards','報酬の合計',520)),'排他的な分岐 / 選択肢',250)
        self.focus_list=self._table('NFごと',(('days','日数',70),('reach','最短の完了日',110),('score','報酬の目安',90),('rewards','完了時の報酬',560)),'国家方針（NF）',260)
        self.warning_list=self._table('注意点',(('level','種類',70),),'内容',900)
        ttk.Label(self,wraplength=1040,justify='left',style='RemakeMuted.TLabel',padding=(12,0,12,10),
                  text='「分岐の比較」は、その選択肢を選ばないと取れないNFをまとめた合計です。「報酬の目安」は 民需工場120・軍需工場100・造船所80・研究スロット400・'
                       '研究ボーナス60・建設スロット30・安定度1%=15・戦争協力度1%=12・政治力/経験値/指揮力1=1・人的資源1000=2 で数えた点数です。'
                       '国民精神やイベントの中身、if の条件、州ごとに繰り返す効果は数えていないので、比較の目安として使ってください。行をダブルクリックするとNF編集で開きます。').pack(fill='x')
        self.bind('<Escape>',lambda _:self.destroy())
        self.refresh()
        if hasattr(app,'_style_plain_widgets'):app._style_plain_widgets(self)

    def _table(self,title,columns,heading,width):
        page=ttk.Frame(self.tabs,padding=6);self.tabs.add(page,text=title)
        table=ttk.Treeview(page,columns=[c[0] for c in columns],show='tree headings',selectmode='browse')
        table.heading('#0',text=heading);table.column('#0',width=width)
        for key,label,size in columns:table.heading(key,text=label);table.column(key,width=size,stretch=key=='rewards',anchor='w' if key=='rewards' else 'center')
        scroll=ttk.Scrollbar(page,command=table.yview);table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');table.pack(fill='both',expand=True)
        table.bind('<Double-1>',lambda _,t=table:self.open(t))
        return table

    def refresh(self):
        result=self.result=analyse_app(self.app);info=result['summary']
        self.targets={}
        self.summary.set(f'NF {info["count"]}件 ・ すべて取ると {duration(info["days"])} ・ 最後のNFを最短で終えるまで {duration(info["longest"])} ・ 排他的な分岐 {len(result["branches"])}組\n'
                         f'報酬の合計：{describe(info["totals"]) or "（数えられる報酬はありません）"}')
        for table in (self.branch_list,self.focus_list,self.warning_list):table.delete(*table.get_children())
        for index,options in enumerate(result['branches']):
            parent=self.branch_list.insert('','end',text=' ／ '.join(option['name'] for option in options),open=True,values=('','','','',f'選択肢 {len(options)}個'))
            best=max(option['score'] for option in options)
            for option in options:
                item=self.branch_list.insert(parent,'end',text=f'{option["name"]}［{option["id"]}］',
                                             values=(option['count'],duration(option['days']),fmt(option['score'])+(' ★' if option['score']==best and best>0 else ''),
                                                     f'{option["ai_share"]*100:.0f}%' if option['ai_share'] is not None else '',describe(option['totals'])))
                self.targets[item]=option['id']
        for row in result['focuses']:
            reach='取得不可' if row['reach_days'] is None else '循環' if row['reach_days']==math.inf else fmt(row['reach_days'])+'日目'
            item=self.focus_list.insert('','end',text=f'{row["name"]}［{row["id"]}］',values=(fmt(row['days']),reach,fmt(row['score']),describe(row['totals'])))
            self.targets[item]=row['id']
        for row in result['warnings']:
            item=self.warning_list.insert('','end',text=row['message'],values=(row['level'],))
            self.targets[item]=row['id']
        self.tabs.tab(2,text=f'注意点（{len(result["warnings"])}）')
        if not result['branches']:self.branch_list.insert('','end',text='排他的な分岐はありません。',values=('','','','',''))

    def open(self,table):
        chosen=table.selection()
        focus_id=self.targets.get(chosen[0]) if chosen else None
        if focus_id and any(nf['id']==focus_id for nf in self.app.focuses):
            self.app.navigate('focus');self.app.load_selected_to_form(focus_id)
