"""AI behaviour: focus weights (ai_will_do), event option weights (ai_chance), ai_strategy_plans,
and an estimate of the route the AI tends to take through the focus tree."""
from __future__ import annotations
import copy
import math
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import hoi4modstudio as core
from balance_of_power import EntryValue

AI_KEYS=('ai_never','ai_factor','ai_modifiers')
ID_RE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
FOCUS_ID_RE=re.compile(r'[A-Za-z0-9_.\-]+')
PLAN_DEFAULTS=dict(id='',name='',desc='',tag='MYC',historical='yes',enable='',abort='',focuses='',focus_factors='',research='',ideas='',
                   weight='1',weight_modifiers='',extra='')
TITLE='AI設定'
_RAW_AI={}


def number(text,default=1.0):
    try:value=float(str(text).strip())
    except ValueError:return default
    return value if math.isfinite(value) else default


def fmt(value):
    return format(float(value),'.6g')


def bar(share):
    filled=max(0,min(10,round(share*10)))
    return f'{share*100:3.0f}%  '+'■'*filled+'□'*(10-filled)


# --- Focus weights and the route estimate --------------------------------------------------------

def focus_ai(app,nf):
    """(never, factor text, modifiers) of a focus. Imported focuses fall back to what their block says."""
    base={}
    raw=nf.get('rawBlock')
    if raw and any(key not in nf for key in AI_KEYS):
        if raw not in _RAW_AI:
            if len(_RAW_AI)>5000:_RAW_AI.clear()
            try:parsed=app._parse_imported_focus(raw)
            except ValueError:parsed={}
            _RAW_AI[raw]={key:parsed.get(key) for key in AI_KEYS if key in parsed}
        base=_RAW_AI[raw]
    return (bool(nf.get('ai_never',base.get('ai_never',False))),str(nf.get('ai_factor',base.get('ai_factor','')) or '').strip(),
            str(nf.get('ai_modifiers',base.get('ai_modifiers','')) or '').strip())


def focus_weight(app,nf):
    never,factor,_=focus_ai(app,nf)
    return 0.0 if never else max(0.0,number(factor))


def route_scores(focuses,weights):
    """id -> (share, reach). `share` is the focus's part of the weight among the focuses it excludes;
    `reach` multiplies the shares along its prerequisites. Conditional modifiers are not evaluated."""
    rows={nf['id']:nf for nf in focuses}
    links={key:set() for key in rows}
    for key,nf in rows.items():
        for other in nf.get('mutualExclusives',[]):
            if other in rows and other!=key:links[key].add(other);links[other].add(key)
    share={};seen=set()
    for start in rows:
        if start in seen:continue
        group=[];pending=[start]
        while pending:
            key=pending.pop()
            if key in seen:continue
            seen.add(key);group.append(key);pending.extend(links[key])
        total=sum(weights.get(key,1.0) for key in group)
        for key in group:
            weight=weights.get(key,1.0)
            share[key]=(weight/total if total>0 else 0.0) if len(group)>1 else (1.0 if weight>0 else 0.0)
    reach={};active=set()
    def visit(key):
        if key in reach:return reach[key]
        if key in active:return 0.0
        active.add(key);value=share[key]
        for group in core.focus_prerequisite_groups(rows[key]):
            known=[item for item in group if item in rows]
            if known:value*=max(visit(item) for item in known)
        active.discard(key);reach[key]=value
        return value
    return {key:(share[key],visit(key)) for key in rows}


def app_scores(app):
    """id -> dict(weight, share, reach, conditional) for the open focus tree."""
    weights={nf['id']:focus_weight(app,nf) for nf in app.focuses}
    scores=route_scores(app.focuses,weights)
    return {nf['id']:dict(weight=weights[nf['id']],share=scores[nf['id']][0],reach=scores[nf['id']][1],conditional=bool(focus_ai(app,nf)[2])) for nf in app.focuses}


def plan_order(focuses,weights):
    """A focus order for an AI plan: the heaviest focus of every exclusive group, prerequisites first."""
    rows={nf['id']:nf for nf in focuses}
    scores=route_scores(focuses,weights)
    allowed=set()
    for key,nf in rows.items():
        if weights.get(key,1.0)<=0:continue
        rivals=[other for other in rows if other!=key and (other in nf.get('mutualExclusives',[]) or key in rows[other].get('mutualExclusives',[]))]
        if all(scores[key][0]>scores[other][0] or (scores[key][0]==scores[other][0] and list(rows).index(key)<list(rows).index(other)) for other in rivals):
            allowed.add(key)
    order=[];done=set();progress=True
    while progress:
        progress=False
        for key,nf in rows.items():
            if key in done or key not in allowed:continue
            groups=[[item for item in group if item in rows] for group in core.focus_prerequisite_groups(nf)]
            if all(not group or any(item in done for item in group) for group in groups):
                order.append(key);done.add(key);progress=True
    return order


# --- ai_chance of event options -------------------------------------------------------------------

def chance_factor(text):
    """(base factor, has conditional modifiers) of an ai_chance / ai_will_do body."""
    try:nodes=core.parse_script(text or '')
    except ValueError:return 1.0,False
    node=next((n for n in nodes if n.key in ('factor','base') and n.value is not None),None)
    return (max(0.0,number(core.node_value(node))) if node else 1.0),any(n.key=='modifier' for n in nodes)


def with_factor(text,value):
    """The same body with its base factor replaced (or added)."""
    text=text or ''
    try:nodes=core.parse_script(text)
    except ValueError:nodes=[]
    node=next((n for n in nodes if n.key in ('factor','base') and n.value is not None),None)
    if node:return text[:node.value_start]+value+text[node.value_end:]
    return 'factor = '+value+('\n'+text.strip() if text.strip() else '')


# --- ai_strategy_plans ----------------------------------------------------------------------------

def default_state():
    return dict(file='studio_ai_plans',plans=[])


def validate_state(data):
    if not isinstance(data,dict) or not isinstance(data.get('file',''),str) or not isinstance(data.get('plans',[]),list):
        raise ValueError('AI戦略プランのデータ形式が不正です。')
    for row in data.get('plans',[]):
        if not isinstance(row,dict) or any(not isinstance(row.get(key),str) for key in PLAN_DEFAULTS):
            raise ValueError('AI戦略プランの項目が不正です。')
    from ai_military import validate_rows
    validate_rows(data)


def _lines(text):
    return [line.split('#',1)[0].strip() for line in text.splitlines() if line.split('#',1)[0].strip()]


def _pairs(text,label):
    rows=[]
    for line in _lines(text):
        match=re.fullmatch(r'([A-Za-z0-9_.\-]+)\s*=\s*(-?\d+(?:\.\d+)?)',line)
        if not match:raise ValueError(f'{label}は「ID = 数値」を1行ずつ入力してください（{line}）。')
        rows.append((match[1],match[2]))
    return rows


def _plan_parts(row):
    """Validated pieces of one plan; raises ValueError with a readable message."""
    if not ID_RE.fullmatch(row['id'].strip()):raise ValueError('プランIDは英字または_で始め、英字・数字・_で指定してください。')
    if not re.fullmatch(r'[A-Z][A-Z0-9]{2}',row['tag'].strip().upper()):raise ValueError('対象国は3文字の国家タグで指定してください。')
    for key,label in (('name','表示名'),('desc','説明')):
        if any(ch in row[key] for ch in '"\\\r\n'):raise ValueError(label+'には引用符・改行・バックスラッシュを使用できません。')
    focuses=[item for line in _lines(row['focuses']) for item in line.split()]
    bad=next((item for item in focuses if not FOCUS_ID_RE.fullmatch(item)),None)
    if bad:raise ValueError(f'NFの順番にIDとして使えない文字があります（{bad}）。')
    if len(set(focuses))!=len(focuses):raise ValueError('NFの順番に同じNFが2回あります。')
    tables={key:_pairs(row[key],label) for key,label in (('focus_factors','NFごとの倍率'),('research','研究の重み'),('ideas','国民精神・法律の重み'))}
    if number(row['weight'],-1)<0:raise ValueError('プランの重みは0以上の数値で指定してください。')
    for key,label in (('enable','有効になる条件'),('abort','中止する条件'),('weight_modifiers','重みの補正'),('extra','追加のスクリプト')):
        try:core.parse_script(row[key])
        except ValueError as exc:raise ValueError(f'{label}：{exc}') from None
    return focuses,tables


def plan_problems(data,known_focuses=None):
    """(level, message) rows. Unknown focus IDs are warnings: a plan may target a tree outside the project."""
    try:validate_state(data)
    except ValueError as exc:return [('エラー',str(exc))]
    rows=[];seen=set()
    if data.get('plans') and not re.fullmatch(r'[A-Za-z0-9_-]+',data.get('file','')):rows.append(('エラー','出力ファイル名は英字・数字・_・- で指定してください。'))
    for row in data.get('plans',[]):
        label=f'プラン「{row["id"] or row["name"] or "IDなし"}」'
        try:focuses,_=_plan_parts(row)
        except ValueError as exc:rows.append(('エラー',f'{label}：{exc}'));continue
        if row['id'].strip() in seen:rows.append(('エラー',label+'：同じIDが重複しています。'))
        seen.add(row['id'].strip())
        if not focuses and not any(_lines(row[key]) for key in ('focus_factors','research','ideas','extra')):rows.append(('警告',label+'：内容が空です（NFの順番などを入力してください）。'))
        if known_focuses:
            missing=[item for item in focuses if item not in known_focuses]
            if missing:rows.append(('警告',f'{label}：このプロジェクトのNFにないIDがあります（{"、".join(missing[:4])}{" ほか" if len(missing)>4 else ""}）。'))
    return rows


def build_plan_files(data):
    errors=[message for level,message in plan_problems(data) if level=='エラー']
    if errors:raise ValueError('\n'.join(errors[:8]))
    def block(key,lines):
        return [f'\t{key} = {{',*['\t\t'+line for line in lines],'\t}'] if lines else []
    def script(text):
        return [line.rstrip() for line in text.strip('\n').splitlines() if line.strip()]
    plans=[]
    for row in data.get('plans',[]):
        focuses,tables=_plan_parts(row)
        lines=[f'{row["id"].strip()} = {{']
        if row['name'].strip():lines.append(f'\tname = "{row["name"].strip()}"')
        if row['desc'].strip():lines.append(f'\tdesc = "{row["desc"].strip()}"')
        lines+=['',f'\tallowed = {{ original_tag = {row["tag"].strip().upper()} }}']
        enable=(['is_historical_focus_on = yes'] if row['historical']=='yes' else [])+script(row['enable'])
        lines+=block('enable',enable or ['always = yes'])+block('abort',script(row['abort']))
        if focuses:lines+=['']+block('ai_national_focuses',focuses)
        for key in ('focus_factors','research','ideas'):
            lines+=block(key,[f'{name} = {value}' for name,value in tables[key]])
        weight=['factor = '+fmt(number(row['weight']))]+script(row['weight_modifiers'])
        lines+=['']+block('weight',weight)
        if row['extra'].strip():lines+=['']+['\t'+line for line in script(row['extra'])]
        plans.append('\n'.join(lines+['}']))
    if not plans:return {}
    code='\n\n'.join(plans)+'\n';core.parse_script(code)
    return {f'common/ai_strategy_plans/{data["file"]}.txt':code}


# --- Screen ----------------------------------------------------------------------------------------

class AIEditor(ttk.Frame):
    QUICK=(('選ばない','0'),('控えめ ×0.5','0.5'),('標準 ×1','1'),('優先 ×2','2'),('強く優先 ×5','5'),('最優先 ×10','10'))

    def __init__(self,parent,studio):
        super().__init__(parent);self.studio=studio;self.data=default_state();self.selected=-1;self.loading=False
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True,padx=8,pady=8)
        self._build_focus_tab();self._build_event_tab();self._build_plan_tab()
        from ai_military import MilitaryTabs
        self.military=MilitaryTabs(self)
        self.bind('<Map>',lambda _:self.refresh())
        self.tabs.bind('<<NotebookTabChanged>>',lambda _:self.refresh())
        self.load_plan();self.refresh_plans()

    def refresh(self):
        if not getattr(self.studio,'remake_ready',False):return
        self.refresh_focuses();self.refresh_events()

    # --- Focus weights ---------------------------------------------------------------------------

    def _build_focus_tab(self):
        page=ttk.Frame(self.tabs,padding=8);self.tabs.add(page,text='NFの優先度とAIルート')
        ttk.Label(page,wraplength=900,style='RemakeMuted.TLabel',
                  text='AIは、選べるNFの中から倍率（ai_will_do）に比例した確率で次のNFを選びます。「分岐内の割合」は排他的なNFどうしでの比率、'
                       '「到達見込み」は前提をさかのぼって掛け合わせた目安です（条件付きの補正は計算に含めません）。').pack(anchor='w',pady=(0,6))
        split=ttk.PanedWindow(page,orient='horizontal');split.pack(fill='both',expand=True)
        left=ttk.Frame(split);split.add(left,weight=3)
        columns=(('factor','AI倍率',90),('cond','条件付き',70),('share','分岐内の割合',190),('reach','到達見込み',190))
        self.focus_list=ttk.Treeview(left,columns=[c[0] for c in columns],show='tree headings',selectmode='extended')
        self.focus_list.heading('#0',text='国家方針（NF）');self.focus_list.column('#0',width=260)
        for key,label,width in columns:self.focus_list.heading(key,text=label);self.focus_list.column(key,width=width,stretch=False)
        scroll=ttk.Scrollbar(left,command=self.focus_list.yview);self.focus_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');self.focus_list.pack(fill='both',expand=True)
        self.focus_list.bind('<<TreeviewSelect>>',lambda _:self.load_focus())
        self.focus_list.bind('<Double-1>',lambda _:self.open_focus())
        right=ttk.Frame(split,padding=(12,0,0,0));split.add(right,weight=2)
        self.focus_title=tk.StringVar(value='NFを選んでください（Ctrl・Shiftで複数選択）')
        ttk.Label(right,textvariable=self.focus_title,wraplength=380,font=('Yu Gothic UI',10,'bold')).pack(anchor='w')
        ttk.Label(right,text='AI倍率（0＝選ばない、1＝標準、大きいほど選ばれやすい）').pack(anchor='w',pady=(10,2))
        self.focus_factor=tk.StringVar();ttk.Entry(right,textvariable=self.focus_factor,width=12).pack(anchor='w')
        quick=ttk.Frame(right);quick.pack(fill='x',pady=6)
        for index,(label,value) in enumerate(self.QUICK):
            ttk.Button(quick,text=label,command=lambda v=value:self.apply_focus(v)).grid(row=index//3,column=index%3,sticky='ew',padx=(0,4),pady=2)
        for column in range(3):quick.columnconfigure(column,weight=1)
        ttk.Label(right,text='条件付きの補正（任意・1件選択時のみ）').pack(anchor='w',pady=(8,2))
        self.focus_modifiers=tk.Text(right,height=8,width=38,wrap='none',font=('Consolas',10),undo=True);self.focus_modifiers.pack(fill='both',expand=True)
        ttk.Label(right,text='例：戦争中は3倍\nmodifier = {\n\tfactor = 3\n\thas_war = yes\n}',style='RemakeMuted.TLabel',justify='left').pack(anchor='w',pady=(4,0))
        buttons=ttk.Frame(right);buttons.pack(fill='x',pady=(8,0))
        ttk.Button(buttons,text='適用',command=self.apply_focus,style='RemakePrimary.TButton').pack(side='left')
        ttk.Button(buttons,text='NF編集で開く',command=self.open_focus).pack(side='left',padx=6)
        self.focus_summary=tk.StringVar();ttk.Label(page,textvariable=self.focus_summary,style='RemakeMuted.TLabel').pack(anchor='w',pady=(6,0))

    def refresh_focuses(self):
        app=self.studio;chosen=set(self.focus_list.selection())
        scores=app_scores(app)
        self.focus_list.delete(*self.focus_list.get_children())
        for nf in app.focuses:
            row=scores[nf['id']];never,_,mods=focus_ai(app,nf)
            factor='選ばない' if never or row['weight']==0 else '標準' if row['weight']==1 else '×'+fmt(row['weight'])
            exclusive=bool(nf.get('mutualExclusives'))
            self.focus_list.insert('','end',iid=nf['id'],text=f'{nf.get("name") or nf["id"]}  [{nf["id"]}]',
                                   values=(factor,'あり' if mods else '',bar(row['share']) if exclusive else '－',bar(row['reach'])))
        kept=[key for key in chosen if self.focus_list.exists(key)]
        if kept:self.focus_list.selection_set(kept)
        blocked=sum(1 for row in scores.values() if row['reach']==0)
        self.focus_summary.set(f'NF {len(scores)}件 ・ AIが到達しないNF {blocked}件 ・ 倍率を変えたNF {sum(1 for row in scores.values() if row["weight"]!=1)}件' if scores else 'NFがありません。「国家方針（NF）」で作成してください。')

    def selected_focuses(self):
        chosen=set(self.focus_list.selection())
        return [nf for nf in self.studio.focuses if nf['id'] in chosen]

    def load_focus(self):
        rows=self.selected_focuses()
        self.focus_modifiers.configure(state='normal');self.focus_modifiers.delete('1.0','end')
        if not rows:
            self.focus_title.set('NFを選んでください（Ctrl・Shiftで複数選択）');self.focus_factor.set('');return
        never,factor,mods=focus_ai(self.studio,rows[0])
        self.focus_factor.set('0' if never else factor or '1')
        if len(rows)==1:
            self.focus_title.set(f'{rows[0].get("name") or rows[0]["id"]}  [{rows[0]["id"]}]')
            self.focus_modifiers.insert('1.0',mods);self.focus_modifiers.edit_reset()
        else:
            self.focus_title.set(f'{len(rows)}件のNFを選択中（倍率をまとめて変更します）')
            self.focus_modifiers.configure(state='disabled')

    def apply_focus(self,value=None):
        app=self.studio;rows=self.selected_focuses()
        if not rows:messagebox.showinfo(TITLE,'一覧からNFを選んでください。',parent=self);return False
        if app.is_code_edited:
            messagebox.showinfo('生成コードを編集中','先に編集したコードを保存して読み込み直してください。',parent=self);return False
        text=(value if value is not None else self.focus_factor.get()).strip() or '1'
        factor=number(text,-1)
        if factor<0:messagebox.showerror(TITLE,'AI倍率は0以上の数値で入力してください。',parent=self);return False
        modifiers=self.focus_modifiers.get('1.0','end-1c').strip() if len(rows)==1 else None
        if modifiers:
            try:core.parse_script(modifiers)
            except ValueError as exc:messagebox.showerror(TITLE,f'条件付きの補正：{exc}',parent=self);return False
        for nf in rows:
            kept=focus_ai(app,nf)[2] if modifiers is None else modifiers
            never=factor==0 and not kept
            nf.update(ai_never=never,ai_factor='' if never or factor==1 else fmt(factor),ai_modifiers=kept)
            if app.editing_nf_id==nf['id']:
                # Keep the NF form in step, without turning it into an "unregistered edit".
                app.nf_var_ai_never.set(never)
                baseline=getattr(app,'_nf_form_baseline',None)
                if isinstance(baseline,dict):baseline['ai_never']=never
        self.focus_factor.set(fmt(factor))
        app.update_outputs();self.refresh_focuses()
        app.set_status(f'AI倍率を {len(rows)}件のNFに設定しました（×{fmt(factor)}）')
        return True

    def open_focus(self):
        rows=self.selected_focuses()
        if len(rows)!=1:return
        self.studio.navigate('focus');self.studio.load_selected_to_form(rows[0]['id'])

    # --- Event options ---------------------------------------------------------------------------

    def _build_event_tab(self):
        page=ttk.Frame(self.tabs,padding=8);self.tabs.add(page,text='イベントの選択肢')
        ttk.Label(page,wraplength=900,style='RemakeMuted.TLabel',
                  text='AIは選択肢の倍率（ai_chance の factor）に比例した確率で選びます。倍率0の選択肢は選びません。').pack(anchor='w',pady=(0,6))
        split=ttk.PanedWindow(page,orient='horizontal');split.pack(fill='both',expand=True)
        left=ttk.Frame(split);split.add(left,weight=3)
        columns=(('factor','倍率',80),('cond','条件付き',70),('share','AIが選ぶ確率',200))
        self.event_list=ttk.Treeview(left,columns=[c[0] for c in columns],show='tree headings',selectmode='browse')
        self.event_list.heading('#0',text='イベント / 選択肢');self.event_list.column('#0',width=340)
        for key,label,width in columns:self.event_list.heading(key,text=label);self.event_list.column(key,width=width,stretch=False)
        scroll=ttk.Scrollbar(left,command=self.event_list.yview);self.event_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');self.event_list.pack(fill='both',expand=True)
        self.event_list.bind('<<TreeviewSelect>>',lambda _:self.load_option())
        right=ttk.Frame(split,padding=(12,0,0,0));split.add(right,weight=2)
        self.option_title=tk.StringVar(value='選択肢を選んでください')
        ttk.Label(right,textvariable=self.option_title,wraplength=380,font=('Yu Gothic UI',10,'bold')).pack(anchor='w')
        ttk.Label(right,text='倍率（0＝選ばない）').pack(anchor='w',pady=(10,2))
        self.option_factor=tk.StringVar();ttk.Entry(right,textvariable=self.option_factor,width=12).pack(anchor='w')
        quick=ttk.Frame(right);quick.pack(fill='x',pady=6)
        for index,value in enumerate(('0','1','10','50','100')):
            ttk.Button(quick,text=value,width=5,command=lambda v=value:self.apply_option(v)).grid(row=0,column=index,padx=(0,4))
        ttk.Label(right,text='ai_chance の中身（条件付きの補正もここに書けます）').pack(anchor='w',pady=(8,2))
        self.option_text=tk.Text(right,height=8,width=38,wrap='none',font=('Consolas',10),undo=True);self.option_text.pack(fill='both',expand=True)
        buttons=ttk.Frame(right);buttons.pack(fill='x',pady=(8,0))
        ttk.Button(buttons,text='適用',command=self.apply_option,style='RemakePrimary.TButton').pack(side='left')
        ttk.Button(buttons,text='イベント編集で開く',command=self.open_event).pack(side='left',padx=6)

    def _event_editor(self):
        editor=getattr(self.studio,'event_editor',None)
        if editor is not None:editor.commit()
        return editor

    def refresh_events(self):
        editor=self._event_editor();chosen=self.event_list.selection()
        self.event_list.delete(*self.event_list.get_children())
        if editor is None:return
        for i,event in enumerate(editor.events):
            options=event.get('options',[])
            factors=[chance_factor(option.get('ai_chance','')) for option in options]
            total=sum(factor for factor,_ in factors)
            self.event_list.insert('','end',iid=f'e{i}',text=f'{event.get("title") or "（タイトルなし）"}  [{event.get("id","")}]',open=True,values=('','',f'選択肢 {len(options)}個'))
            for j,(option,(factor,conditional)) in enumerate(zip(options,factors)):
                self.event_list.insert(f'e{i}','end',iid=f'o{i}.{j}',text=option.get('name') or f'選択肢 {j+1}',
                                       values=(fmt(factor),'あり' if conditional else '',bar(factor/total) if total>0 else '－'))
        if chosen and self.event_list.exists(chosen[0]):self.event_list.selection_set(chosen[0])

    def selected_option(self):
        chosen=self.event_list.selection()
        if not chosen or not chosen[0].startswith('o'):return None
        i,j=(int(part) for part in chosen[0][1:].split('.'))
        editor=self._event_editor()
        if editor is None or i>=len(editor.events) or j>=len(editor.events[i].get('options',[])):return None
        return editor,i,j

    def load_option(self):
        found=self.selected_option()
        self.option_text.delete('1.0','end')
        if not found:self.option_title.set('選択肢を選んでください');self.option_factor.set('');return
        editor,i,j=found;option=editor.events[i]['options'][j]
        self.option_title.set(f'{editor.events[i].get("id","")}  /  {option.get("name") or f"選択肢 {j+1}"}')
        self.option_factor.set(fmt(chance_factor(option.get('ai_chance',''))[0]))
        self.option_text.insert('1.0',option.get('ai_chance',''));self.option_text.edit_reset()

    def apply_option(self,value=None):
        found=self.selected_option()
        if not found:messagebox.showinfo(TITLE,'一覧から選択肢を選んでください。',parent=self);return False
        editor,i,j=found
        text=(value if value is not None else self.option_factor.get()).strip() or '1'
        if number(text,-1)<0:messagebox.showerror(TITLE,'倍率は0以上の数値で入力してください。',parent=self);return False
        body=with_factor(self.option_text.get('1.0','end-1c'),fmt(number(text)))
        try:core.parse_script(body)
        except ValueError as exc:messagebox.showerror(TITLE,f'ai_chance：{exc}',parent=self);return False
        editor.events[i]['options'][j]['ai_chance']=body
        editor.load_current();self.refresh_events();self.load_option()
        self.studio.set_status('イベント選択肢のAI倍率を設定しました')
        return True

    def open_event(self):
        found=self.selected_option()
        if not found:return
        editor,i,j=found
        editor.selected,editor.selected_option=i,j;editor.search.set('');editor.load_current()
        self.studio.navigate('events')

    # --- ai_strategy_plans -----------------------------------------------------------------------

    def _build_plan_tab(self):
        page=ttk.Frame(self.tabs,padding=8);self.plan_page=page;self.tabs.add(page,text='AI戦略プラン')
        bar_=ttk.Frame(page);bar_.pack(fill='x',pady=(0,6))
        ttk.Button(bar_,text='＋ プランを追加',command=self.add_plan).pack(side='left')
        ttk.Button(bar_,text='複製',command=self.duplicate_plan).pack(side='left',padx=5)
        ttk.Button(bar_,text='削除',command=self.remove_plan).pack(side='left')
        ttk.Button(bar_,text='Modへ出力…',command=self.export_plans,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bar_,text='コードを確認',command=self.preview_plans).pack(side='right',padx=5)
        self.file_var=tk.StringVar(value=self.data['file'])
        ttk.Entry(bar_,textvariable=self.file_var,width=22).pack(side='right',padx=(6,10))
        ttk.Label(bar_,text='出力ファイル名').pack(side='right')
        split=ttk.PanedWindow(page,orient='horizontal');split.pack(fill='both',expand=True)
        left=ttk.Frame(split);split.add(left,weight=1)
        self.plan_list=tk.Listbox(left,exportselection=False,width=26);self.plan_list.pack(fill='both',expand=True)
        self.plan_list.bind('<<ListboxSelect>>',self.select_plan)
        right=ttk.Frame(split);split.add(right,weight=4)
        canvas=self.canvas=tk.Canvas(right,highlightthickness=0);scroll=ttk.Scrollbar(right,command=canvas.yview);canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
        form=ttk.Frame(canvas,padding=10);window=canvas.create_window(0,0,window=form,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width));form.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        self.plan_vars={};self.plan_texts={};self.plan_widgets=[]
        def entry(key,label,ime=False):
            ttk.Label(form,text=label).pack(anchor='w',pady=(8,2))
            widget=ttk.Entry(form,font=('Yu Gothic UI',11)) if ime else ttk.Entry(form)
            if ime:self.plan_vars[key]=EntryValue(widget)
            else:
                var=self.plan_vars[key]=tk.StringVar();widget.configure(textvariable=var)
            widget.pack(fill='x');self.plan_widgets.append(widget)
            widget.bind('<FocusOut>',lambda _:self.touch_plan())
        def text(key,label,height,hint=''):
            row=ttk.Frame(form);row.pack(fill='x',pady=(10,2));ttk.Label(row,text=label).pack(side='left')
            widget=tk.Text(form,height=height,width=40,wrap='none',font=('Consolas',10),undo=True);widget.pack(fill='x')
            self.plan_texts[key]=widget;self.plan_widgets.append(widget)
            if hint:ttk.Label(form,text=hint,style='RemakeMuted.TLabel',justify='left').pack(anchor='w')
            return row
        entry('id','プランID（例 MYC_historical_plan）');entry('name','表示名（任意）',ime=True);entry('desc','説明（任意）',ime=True);entry('tag','対象国タグ')
        self.historical=tk.BooleanVar(value=True)
        self.historical_box=ttk.Checkbutton(form,text='「歴史的AI」がオンのときだけ使う（is_historical_focus_on = yes）',variable=self.historical)
        self.historical_box.pack(anchor='w',pady=(10,0))
        row=text('focuses','NFの順番（上から順に取得。1行に1つ）',10,'ここに書いたNFを、AIは上から順に優先して取得します。')
        ttk.Button(row,text='NFツリーから順番を作成',command=self.fill_order).pack(side='right')
        text('focus_factors','NFごとの倍率（任意。ID = 数値）',3,'例：MYC_war_plan = 0 （このプラン中は選ばない）')
        text('research','研究の重み（任意。カテゴリー = 数値）',3,'例：infantry_weapons = 3.0 ／ armor = 5.0')
        text('ideas','国民精神・法律・顧問の重み（任意。ID = 数値）',3,'例：war_economy = 10')
        row=text('enable','有効になる追加の条件（任意）',3);ttk.Button(row,text='条件プリセット…',command=lambda:core.ScriptPresetDialog(self.studio,self.plan_texts['enable'],'available')).pack(side='right')
        row=text('abort','中止する条件（任意）',3);ttk.Button(row,text='条件プリセット…',command=lambda:core.ScriptPresetDialog(self.studio,self.plan_texts['abort'],'available')).pack(side='right')
        entry('weight','プランの重み（複数のプランが有効なとき、大きいほど選ばれやすい）')
        text('weight_modifiers','重みの補正（任意）',3,'例：modifier = { factor = 0 has_war = yes }')
        text('extra','追加のスクリプト（任意。ai_strategy など）',4,'例：ai_strategy = { type = alliance id = "ENG" value = 100 }')
        out=ttk.Frame(self.tabs,padding=8);self.plan_code_tab=out;self.tabs.add(out,text='プランの出力コード')
        self.plan_output=tk.Text(out,wrap='none',font=('Consolas',10),state='disabled');self.plan_output.pack(fill='both',expand=True)

    def current_plan(self):
        return self.data['plans'][self.selected] if 0<=self.selected<len(self.data['plans']) else None

    def commit(self):
        self.data['file']=self.file_var.get().strip()
        row=self.current_plan()
        if row is None or self.loading:return
        row.update({key:var.get().strip() for key,var in self.plan_vars.items()})
        row.update({key:widget.get('1.0','end-1c') for key,widget in self.plan_texts.items()})
        row['tag']=row['tag'].upper();row['historical']='yes' if self.historical.get() else 'no'

    def snapshot(self):
        self.commit()
        if hasattr(self,'military'):self.military.commit()
        return copy.deepcopy(self.data)

    def restore(self,data=None):
        data=copy.deepcopy(data) if data else default_state();validate_state(data)
        self.data=default_state();self.data.update(data)
        self.selected=0 if self.data['plans'] else -1
        self.file_var.set(self.data['file']);self.load_plan();self.refresh_plans()
        if hasattr(self,'military'):self.military.reset()

    def load_plan(self):
        self.loading=True
        row=self.current_plan() or dict(PLAN_DEFAULTS,tag='')
        for widget in self.plan_widgets:widget.configure(state='normal')
        self.historical_box.configure(state='normal')
        for key,var in self.plan_vars.items():var.set(row[key])
        for key,widget in self.plan_texts.items():widget.delete('1.0','end');widget.insert('1.0',row[key]);widget.edit_reset()
        self.historical.set(row['historical']=='yes')
        if self.current_plan() is None:
            for widget in self.plan_widgets:widget.configure(state='disabled')
            self.historical_box.configure(state='disabled')
        self.loading=False

    def refresh_plans(self):
        self.plan_list.delete(0,'end')
        for row in self.data['plans']:self.plan_list.insert('end',f'{row["name"] or row["id"] or "（IDなし）"}  [{row["tag"]}]')
        if self.current_plan() is not None:self.plan_list.selection_set(self.selected)

    def touch_plan(self):
        if self.current_plan() is None:return
        self.commit();self.refresh_plans()

    def select_plan(self,_=None):
        chosen=self.plan_list.curselection()
        if not chosen or chosen[0]==self.selected:return
        self.commit();self.selected=chosen[0];self.load_plan()

    def _unique_plan_id(self,base):
        used={row['id'] for row in self.data['plans']};i=1
        while f'{base}_{i}' in used:i+=1
        return f'{base}_{i}'

    def add_plan(self,row=None):
        self.commit()
        tag=(self.studio.ent_tag.get().strip().upper() if hasattr(self.studio,'ent_tag') else '') or 'MYC'
        self.data['plans'].append(row or dict(PLAN_DEFAULTS,id=self._unique_plan_id(tag+'_plan'),tag=tag))
        self.selected=len(self.data['plans'])-1;self.load_plan();self.refresh_plans();self.tabs.select(self.plan_page)

    def duplicate_plan(self):
        self.commit();row=self.current_plan()
        if row is not None:self.add_plan(dict(row,id=self._unique_plan_id((row['id'] or 'plan')+'_copy')))

    def remove_plan(self):
        self.commit();row=self.current_plan()
        if row is None or not messagebox.askyesno('削除',f'プラン「{row["name"] or row["id"]}」を削除しますか？',parent=self):return
        self.data['plans'].pop(self.selected);self.selected=min(self.selected,len(self.data['plans'])-1);self.load_plan();self.refresh_plans()

    def fill_order(self):
        if self.current_plan() is None:return False
        app=self.studio
        order=plan_order(app.focuses,{nf['id']:focus_weight(app,nf) for nf in app.focuses})
        if not order:messagebox.showinfo(TITLE,'順番にできるNFがありません。先にNFツリーを作成してください。',parent=self);return False
        widget=self.plan_texts['focuses']
        if widget.get('1.0','end-1c').strip() and not messagebox.askyesno(TITLE,'現在のNFの順番を、ツリーから作った順番で置き換えますか？',parent=self):return False
        widget.delete('1.0','end');widget.insert('1.0','\n'.join(order));self.commit()
        app.set_status(f'NFツリーから {len(order)}件の順番を作成しました（排他的な分岐は倍率の大きいほうを採用）')
        return True

    def output(self):
        from ai_military import build_military_files
        data=self.snapshot();files=build_plan_files(data);files.update(build_military_files(data))
        return files

    def preview_plans(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return False
        warnings=[message for level,message in plan_problems(self.snapshot(),{nf['id'] for nf in self.studio.focuses}) if level=='警告']
        source=''.join(f'# 注意: {message}\n' for message in warnings)+('\n'.join(f'# ===== {path} =====\n{code}' for path,code in files.items()) or '# まだプランがありません。「＋ プランを追加」から作成してください。\n')
        self.plan_output.configure(state='normal');self.plan_output.delete('1.0','end');self.plan_output.insert('1.0',source);self.plan_output.configure(state='disabled')
        self.refresh_plans();self.tabs.select(self.plan_code_tab);return True

    def export_plans(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return
        if not files:messagebox.showinfo(TITLE,'出力するプランがありません。',parent=self);return
        folder=filedialog.askdirectory(title='AI戦略プランを書き出すModフォルダー',parent=self)
        if not folder:return
        root=Path(folder)
        if (root/'hoi4.exe').exists():messagebox.showerror('出力先','HOI4本体ではなくModフォルダーを選択してください。',parent=self);return
        existing=[path for path in files if (root/path).exists()]
        if existing and not messagebox.askyesno('上書き確認','バックアップして更新します。\n'+'\n'.join(existing),parent=self):return
        try:
            for path,source in files.items():
                target=root/path;target.parent.mkdir(parents=True,exist_ok=True);core.atomic_write_text(target,source,backup=True)
            messagebox.showinfo('出力完了','AI戦略プランを保存しました。\n'+'\n'.join(files)+'\n\n'+str(root),parent=self)
        except OSError as exc:messagebox.showerror('出力エラー',str(exc),parent=self)
