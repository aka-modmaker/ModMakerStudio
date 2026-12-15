"""Political advisor traits (`common/country_leader`, `leader_traits = { ... }`), edited like the national
spirit screen: a searchable list on the left, an ID / name / description form and grouped modifier
fields on the right, a game-style tooltip preview and the generated code.

Traits made here are offered on the character screen for advisors (`traits = { <id> }`)."""
from __future__ import annotations
import copy
import math
from pathlib import Path
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk,filedialog,messagebox
import hoi4modstudio as core

TITLE='政治顧問の特性'
ID_RE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
FILE_RE=re.compile(r'[A-Za-z0-9_-]+')
COLOURS={'Y':'#f2c84b','G':'#56c26a','R':'#e0584f','!':'#e6e6e6'}
# (group, [(key, label, example, a higher value is good)])
GROUPS=(
    ('政治・国家補正',[('political_power_factor','政治力獲得','0.15',True),('political_power_gain','日次政治力','0.25',True),
                ('stability_factor','安定度','0.05',True),('stability_weekly','週次安定度','0.001',True),
                ('war_support_factor','戦争協力度','0.05',True),('war_support_weekly','週次戦争協力度','0.001',True),
                ('drift_defence_factor','イデオロギー動揺対処力','0.25',True),('surrender_limit','降伏限界','0.1',True),
                ('political_advisor_cost_factor','政治顧問の登用コスト','-0.1',False),('command_power_gain','日次指揮力','0.1',True)]),
    ('イデオロギー',[('democratic_drift','民主主義の日次支持率','0.03',True),('fascism_drift','ファシズムの日次支持率','0.03',True),
                ('communism_drift','共産主義の日次支持率','0.03',True),('neutrality_drift','中道の日次支持率','0.03',True),
                ('democratic_acceptance','民主主義国からの受容','25',True),('fascism_acceptance','ファシズム国からの受容','25',True),
                ('communism_acceptance','共産主義国からの受容','25',True),('neutrality_acceptance','中道国からの受容','25',True)]),
    ('経済・生産補正',[('consumer_goods_factor','消費財工場','-0.05',False),('industrial_capacity_factory','工場出力','0.1',True),
                ('industrial_capacity_dockyard','造船所出力','0.1',True),('production_speed_buildings_factor','建造速度','0.1',True),
                ('production_speed_industrial_complex_factor','民需工場建設速度','0.1',True),('production_speed_arms_factory_factor','軍需工場建設速度','0.1',True),
                ('production_speed_infrastructure_factor','インフラ建設速度','0.1',True),('production_speed_synthetic_refinery_factor','合成精製所建設速度','0.1',True),
                ('production_factory_max_efficiency_factor','生産効率上限','0.1',True),('production_factory_efficiency_gain_factor','生産効率成長率','0.1',True),
                ('local_resources_factor','資源採掘効率','0.1',True),('trade_opinion_factor','貿易取引意欲','0.25',True),
                ('monthly_population','月間人口増加','0.1',True),('conscription','徴兵可能人口','0.01',True)]),
    ('研究補正',[('research_speed_factor','研究速度','0.05',True),('experience_gain_army','日次陸軍経験値','0.1',True),
             ('experience_gain_navy','日次海軍経験値','0.1',True),('experience_gain_air','日次空軍経験値','0.1',True)]),
    ('外交・戦争目標',[('justify_war_goal_time','戦争目標の正当化時間','-0.25',False),('generate_wargoal_tension','戦争目標に必要な世界緊張度','-0.25',False),
                ('enemy_justify_war_goal_time','他国からの戦争目標の正当化時間','0.25',True),('opinion_gain_monthly_factor','毎月の友好度上昇','0.25',True),
                ('improve_relations_maintain_cost_factor','関係改善の維持コスト','-0.25',False),('send_volunteer_size','義勇軍の派遣数','1',True),
                ('lend_lease_tension','レンドリースに必要な世界緊張度','-0.25',False),('guarantee_tension','独立保障に必要な世界緊張度','-0.25',False)]),
    ('諜報・占領',[('encryption_factor','暗号強度','0.25',True),('decryption_factor','暗号解読','0.25',True),
               ('civilian_intel_factor','民間情報','0.25',True),('army_intel_factor','陸軍情報','0.25',True),
               ('foreign_subversive_activites','他国の破壊活動の効果','-0.25',False),('resistance_damage_to_garrison','駐屯兵へのレジスタンス被害','-0.25',False),
               ('compliance_growth','服従度の上昇','0.25',True),('resistance_growth','レジスタンスの増加','-0.25',False)]),
    ('陸軍補正',[('army_attack_factor','師団攻撃','0.05',True),('army_defence_factor','師団防御','0.05',True),
              ('army_core_attack_factor','中核州での師団攻撃','0.1',True),('army_core_defence_factor','中核州での師団防御','0.1',True),
              ('army_org_factor','師団指揮統制率','0.05',True),('army_morale_factor','師団回復率','0.05',True),
              ('army_speed_factor','師団速度','0.05',True),('breakthrough_factor','突破','0.1',True),
              ('planning_speed','計画立案速度','0.1',True),('max_planning','最大立案','0.05',True),
              ('dig_in_speed_factor','塹壕構築速度','0.25',True),('max_dig_in','最大塹壕陣地強度','5',True),
              ('recon_factor','偵察','0.1',True),('land_reinforce_rate','増援確率','0.02',True),
              ('land_night_attack','陸上夜戦','0.1',True),('training_time_army_factor','師団訓練時間','-0.1',False),
              ('supply_consumption_factor','物資消費量','-0.1',False),('attrition','師団消耗','-0.1',False),
              ('winter_attrition_factor','冬季消耗','-0.25',False),('org_loss_when_moving','移動による指揮統制率の減少','-0.1',False),
              ('army_infantry_attack_factor','歩兵師団による攻撃','0.05',True),('army_armor_attack_factor','機甲師団による攻撃','0.05',True),
              ('army_artillery_attack_factor','砲兵攻撃','0.05',True),('special_forces_cap','特殊部隊キャパシティ倍率','0.1',True),
              ('experience_gain_army_factor','陸軍経験値獲得','0.1',True)]),
    ('海軍補正',[('naval_damage_factor','海軍損害','0.05',True),('naval_defense_factor','海軍防御','0.05',True),
              ('naval_speed_factor','海軍の速度','0.05',True),('naval_hit_chance','海軍の命中率','0.05',True),
              ('naval_detection','海軍探知','0.1',True),('naval_morale_factor','艦船回復率','0.1',True),
              ('navy_org_factor','海軍指揮統制率','0.05',True),('positioning','ポジション値','0.05',True),
              ('naval_coordination','艦隊協調性','0.1',True),('naval_strike_attack_factor','対艦攻撃','0.1',True),
              ('navy_submarine_attack_factor','潜水艦攻撃','0.1',True),('navy_capital_ship_attack_factor','主力艦攻撃','0.05',True),
              ('convoy_raiding_efficiency_factor','輸送船団襲撃効率','0.1',True),('convoy_escort_efficiency','輸送船団護衛効率','0.1',True),
              ('naval_invasion_prep_speed','強襲上陸準備速度','0.25',True),('refit_speed','艦船改装速度','0.1',True),
              ('repair_speed_factor','艦船修理速度','0.1',True),('experience_gain_navy_factor','海軍経験値獲得','0.1',True)]),
    ('空軍補正',[('air_attack_factor','対空攻撃','0.05',True),('air_defence_factor','対空防御','0.05',True),
              ('air_agility_factor','機動性','0.05',True),('air_superiority_efficiency','航空優勢作戦効率','0.1',True),
              ('air_cas_efficiency','航空支援作戦効率','0.1',True),('air_strategic_bomber_bombing_factor','戦略爆撃','0.1',True),
              ('air_bombing_targetting','戦術爆撃照準','0.1',True),('air_mission_efficiency','航空作戦効率','0.05',True),
              ('air_range_factor','航続距離','0.1',True),('air_interception_detect_factor','迎撃時の発見率','0.1',True),
              ('air_ace_generation_chance_factor','エース発生確率','0.25',True),('air_accidents_factor','航空事故の確率','-0.25',False),
              ('air_weather_penalty','悪天候ペナルティ','-0.25',False),('air_night_penalty','夜間作戦ペナルティ','-0.25',False),
              ('air_training_xp_gain_factor','航空隊の訓練による経験値獲得','0.1',True),('experience_gain_air_factor','空軍経験値獲得','0.1',True),
              ('air_doctrine_cost_factor','空軍ドクトリンコスト','-0.1',False)]),
)
FIELDS={key:(label,example,good) for _,rows in GROUPS for key,label,example,good in rows}
# Shown as a plain number in the game; every other modifier is shown as a percentage.
FLAT={'political_power_gain','command_power_gain','democratic_acceptance','fascism_acceptance','communism_acceptance','neutrality_acceptance',
      'experience_gain_army','experience_gain_navy','experience_gain_air','send_volunteer_size','max_dig_in'}


def default_state():
    return dict(file='studio_advisor_traits',items=[])


def new_item(trait_id):
    return dict(id=trait_id,name='新しい特性',desc='',random='no',modifiers={},extra='')


def validate_state(data):
    """Shape only: an unfinished trait must still save and reopen."""
    problem=ValueError('政治顧問の特性のデータ形式が不正です。')
    if not isinstance(data,dict) or not isinstance(data.get('file',''),str) or not isinstance(data.get('items',[]),list):raise problem
    for item in data.get('items',[]):
        if not isinstance(item,dict) or any(not isinstance(item.get(key),str) for key in ('id','name','desc','random','extra')):raise problem
        if not isinstance(item.get('modifiers'),dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in item['modifiers'].items()):raise problem


LEVEL_SUFFIX = re.compile(r'^(.*)_(\d+)$')


def trait_family(trait_id):
    """The game reads a trailing _<number> as the level of one trait (navy_submarine_1, _2, _3): advisors whose
    traits are levels of one family can never be appointed together."""
    match = LEVEL_SUFFIX.match(trait_id)
    return match[1] if match else trait_id


def number(text):
    try:value=float(str(text).strip())
    except ValueError:return None
    return value if math.isfinite(value) else None


def modifier_lines(item):
    """[(key, value)] of the filled modifier fields, in the screen's order."""
    order={key:i for i,key in enumerate(FIELDS)}
    rows=[(key,number(value)) for key,value in item['modifiers'].items() if str(value).strip()]
    return sorted(((k,v) for k,v in rows if v is not None),key=lambda row:order.get(row[0],len(order)))


def format_value(key,value):
    """`+15%` / `+0.25`, coloured like the game: green when the change is good for the country."""
    percent=key not in FLAT
    shown=value*100 if percent else value
    text=format(round(shown,3),'+g')+('%' if percent else '')
    good=FIELDS.get(key,('','',True))[2]
    colour='Y' if value==0 else 'G' if (value>0)==good else 'R'
    return f'§{colour}{text}§!'


def tooltip_text(item):
    lines=[f'§Y{item["name"] or item["id"]}§!']
    lines+=[f'  {FIELDS[key][0] if key in FIELDS else key}: {format_value(key,value)}' for key,value in modifier_lines(item)]
    extra=[line.strip() for line in item['extra'].splitlines() if line.strip()]
    if extra:lines.append(f'  §!（その他のコード {len(extra)}行）')
    if item['desc'].strip():lines.append(item['desc'].strip())
    return '\n'.join(lines)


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


def problems(data):
    try:validate_state(data)
    except ValueError as exc:return [str(exc)]
    rows=[];seen=set()
    if data.get('items') and not FILE_RE.fullmatch(data.get('file','')):rows.append('出力ファイル名は英字・数字・_・- で指定してください。')
    for item in data.get('items',[]):
        label=f'「{item["name"] or item["id"] or "IDなし"}」'
        if not ID_RE.fullmatch(item['id']):rows.append(label+'：特性IDは英字または_で始め、英字・数字・_で指定してください。');continue
        if item['id'] in seen:rows.append(label+'：同じ特性IDが重複しています。')
        seen.add(item['id'])
        family=[other['id'] for other in data.get('items',[]) if other is not item and other['id']!=item['id'] and trait_family(other['id'])==trait_family(item['id'])]
        if family:
            rows.append(f'{label}：特性ID {item["id"]} と {"、".join(family)} は、ゲームでは同じ特性「{trait_family(item["id"])}」の段階として扱われ、'
                        'これらを持つ顧問は同時に登用できません（「この特徴を持った顧問がすでに任命されている」）。IDの末尾を「_数字」以外にしてください（例 AKS_advisor1_trait）。')
        elif LEVEL_SUFFIX.match(item['id']):
            rows.append(f'{label}：特性IDの末尾が「_数字」です。ゲームは末尾の数字を特性の段階とみなすため、同じ名前で番号違いの特性と衝突します。末尾を数字以外にすることをおすすめします。')
        if not item['name'].strip() or any(ch in item['name'] for ch in '\r\n'):rows.append(label+'：表示名を1行で入力してください。')
        for key,value in item['modifiers'].items():
            if str(value).strip() and number(value) is None:rows.append(f'{label}：{FIELDS.get(key,(key,))[0]} は数値で入力してください（0.15＝15%）。')
        try:core.parse_script(item['extra'])
        except ValueError as exc:rows.append(f'{label}：その他のコード：{exc}')
        if not modifier_lines(item) and not item['extra'].strip():rows.append(label+'：補正を1つ以上入力してください。')
    return list(dict.fromkeys(rows))


def fmt(value):return format(value,'.6g')


def trait_block(item):
    lines=[f'\t{item["id"]} = {{',f'\t\trandom = {"yes" if item["random"]=="yes" else "no"}']
    lines+=[f'\t\t{key} = {fmt(value)}' for key,value in modifier_lines(item)]
    lines+=['\t\t'+line.rstrip() for line in item['extra'].strip().splitlines() if line.strip()]
    return '\n'.join(lines+['\t}'])


def build_files(data):
    found=problems(data)
    if found:raise ValueError('\n'.join(found[:8])+(f'\nほか {len(found)-8}件' if len(found)>8 else ''))
    if not data['items']:return {}
    source='leader_traits = {\n'+'\n\n'.join(trait_block(item) for item in data['items'])+'\n}\n'
    core.parse_script(source)
    texts={}
    for item in data['items']:
        texts[item['id']]=item['name']
        if item['desc'].strip():texts[item['id']+'_desc']=item['desc'].strip()
    return {f'common/country_leader/{data["file"]}.txt':source,
            f'localisation/japanese/{data["file"]}_l_japanese.yml':'l_japanese:\n'+''.join(f' {key}:0 "{core.localisation_text(value)}"\n' for key,value in texts.items())}


def advisor_code(item):
    """A political advisor that has this trait, for the character file."""
    return ('advisor = {\n\tslot = political_advisor\n\tidea_token = '+item['id']+'_advisor\n\tcost = 150\n'
            '\tallowed = { original_tag = TAG }\n\ttraits = { '+item['id']+' }\n}')


# --- reading existing traits ------------------------------------------------------------------------

def read_traits(folder,source_label=''):
    """[{id, modifiers, extra, random, source}] from `<root>/common/country_leader/*.txt`."""
    rows=[]
    for path in sorted((Path(folder)/'common'/'country_leader').glob('*.txt')):
        try:text=path.read_text(encoding='utf-8-sig',errors='replace');nodes=core.parse_script(text)
        except (OSError,ValueError):continue
        for top in nodes:
            if top.key!='leader_traits' or top.value is not None:continue
            for node in top.children:
                if not node.key or node.value is not None:continue
                modifiers={};extra=[];random='no'
                for child in node.children:
                    if not child.key:continue
                    if child.key=='random':random='yes' if core.node_value(child)=='yes' else 'no'
                    elif child.key=='sprite':continue
                    elif child.value is not None and child.key in FIELDS and number(core.node_value(child)) is not None:modifiers[child.key]=core.node_value(child)
                    else:extra.append(text[child.start:child.end])
                rows.append(dict(id=node.key,modifiers=modifiers,extra='\n'.join(extra),random=random,source=source_label or path.name))
    return rows


def trait_names(root,ids):
    """Japanese names of trait IDs from `<root>/localisation` (English when there is no Japanese)."""
    names={}
    for language in ('english','japanese'):
        folder=Path(root)/'localisation'
        paths=[p for p in folder.rglob('*.yml') if language in p.name.lower() or language in str(p.parent).lower()] if folder.is_dir() else []
        for path in paths:
            try:lines=path.read_text(encoding='utf-8-sig',errors='replace').splitlines()
            except OSError:continue
            for line in lines:
                match=re.match(r'\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"',line)
                if match and match[1] in ids:names[match[1]]=re.sub(r'§.','',match[2])
    return names


class TraitImportDialog(tk.Toplevel):
    """Pick a trait of the game or of a Mod and add a copy of it to the project."""
    def __init__(self,builder):
        super().__init__(builder);self.builder=builder
        self.title('既存の特性から読み込み');self.geometry('820x600');self.transient(builder.winfo_toplevel())
        self.rows=[];self.names={}
        bar=ttk.Frame(self,padding=10);bar.pack(fill='x')
        ttk.Button(bar,text='ゲーム本体の特性',command=self.load_game).pack(side='left')
        ttk.Button(bar,text='Modフォルダーから…',command=self.load_mod).pack(side='left',padx=6)
        self.query=tk.StringVar();self.query.trace_add('write',lambda *_:self.render())
        ttk.Entry(bar,textvariable=self.query,width=28).pack(side='right');ttk.Label(bar,text='検索').pack(side='right',padx=6)
        self.only_modifiers=tk.BooleanVar(value=True)
        ttk.Checkbutton(self,text='この画面の補正を持つ特性だけ表示',variable=self.only_modifiers,command=self.render).pack(anchor='w',padx=10)
        frame=ttk.Frame(self,padding=(10,6));frame.pack(fill='both',expand=True)
        self.list=ttk.Treeview(frame,columns=('name','id','summary'),show='headings',selectmode='browse')
        for key,title,width in (('name','名前',170),('id','ID',190),('summary','補正',380)):self.list.heading(key,text=title);self.list.column(key,width=width)
        scroll=ttk.Scrollbar(frame,command=self.list.yview);self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');self.list.pack(fill='both',expand=True)
        self.list.bind('<Double-1>',lambda _:self.apply())
        foot=ttk.Frame(self,padding=10);foot.pack(fill='x')
        self.status=tk.StringVar();ttk.Label(foot,textvariable=self.status).pack(side='left')
        ttk.Button(foot,text='この特性をもとに追加',command=self.apply,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(foot,text='閉じる',command=self.destroy).pack(side='right',padx=8)
        self.bind('<Escape>',lambda _:self.destroy())
        if hasattr(builder.studio,'_style_plain_widgets'):builder.studio._style_plain_widgets(self)
        self.load_game()

    def load_game(self):
        game=core.find_hoi4_install()
        if not game:self.status.set('HOI4本体が見つかりません。「Modフォルダーから…」を使ってください。');return False
        return self.load(game,'ゲーム本体')

    def load_mod(self):
        folder=filedialog.askdirectory(title='特性を読み込むModフォルダー',parent=self)
        return self.load(folder,Path(folder).name) if folder else False

    def load(self,root,label):
        self.rows=read_traits(root,label)
        ids={row['id'] for row in self.rows}
        self.names=trait_names(root,ids)
        game=core.find_hoi4_install()
        if game and Path(root)!=Path(game):
            self.names={**trait_names(game,ids-set(self.names)),**self.names}
        self.render();self.status.set(f'{label}：特性 {len(self.rows)}件')
        return bool(self.rows)

    def summary(self,row):
        return '  '.join(f'{FIELDS[k][0]} {format_value(k,number(v))}' for k,v in row['modifiers'].items()).replace('§G','').replace('§R','').replace('§Y','').replace('§!','')

    def render(self):
        words=self.query.get().strip().casefold().split()
        self.list.delete(*self.list.get_children())
        for index,row in enumerate(self.rows):
            if self.only_modifiers.get() and not row['modifiers']:continue
            name=self.names.get(row['id'],'')
            if all(word in (row['id']+' '+name).casefold() for word in words):
                self.list.insert('','end',iid=str(index),values=(name,row['id'],self.summary(row)))

    def apply(self):
        chosen=self.list.selection()
        if not chosen:messagebox.showinfo(TITLE,'追加する特性を選んでください。',parent=self);return False
        row=self.rows[int(chosen[0])]
        used={item['id'] for item in self.builder.data['items']}
        trait_id=row['id'] if row['id'] not in used else self.builder.unique(row['id'],used)
        self.builder.add(dict(id=trait_id,name=self.names.get(row['id'],row['id']),desc='',random='no',modifiers=dict(row['modifiers']),extra=row['extra']))
        self.builder.studio.set_status(f'特性 {row["id"]} をもとに {trait_id} を追加しました')
        self.destroy();return True


class AdvisorTraitBuilder(ttk.Frame):
    def __init__(self,parent,studio):
        super().__init__(parent);self.studio=studio;self.data=default_state();self.selected=-1;self.loading=False;self._job=None
        split=ttk.PanedWindow(self,orient='horizontal');split.pack(fill='both',expand=True)
        left=ttk.Frame(split,padding=(0,0,8,0));split.add(left,weight=1)
        right=ttk.Frame(split);split.add(right,weight=4)
        self._build_list(left);self._build_form(right)
        self.load();self.refresh()

    # --- layout ---------------------------------------------------------------------------------

    def _build_list(self,parent):
        ttk.Label(parent,text='政治顧問の特性一覧',style='RemakeCardTitle.TLabel',padding=(2,8,2,4)).pack(anchor='w')
        ttk.Label(parent,text='検索（ID・名前・説明）').pack(anchor='w',padx=2)
        self.search=tk.StringVar();ttk.Entry(parent,textvariable=self.search).pack(fill='x',padx=2,pady=(2,6))
        self.search.trace_add('write',lambda *_:self.refresh())
        buttons=ttk.Frame(parent);buttons.pack(side='bottom',fill='x',pady=(6,0))
        ttk.Button(buttons,text='＋ 追加',command=self.add,style='Accent.TButton').grid(row=0,column=0,columnspan=2,sticky='ew',padx=2,pady=2)
        ttk.Button(buttons,text='複製',command=self.duplicate).grid(row=1,column=0,sticky='ew',padx=2,pady=2)
        ttk.Button(buttons,text='削除',command=self.remove).grid(row=1,column=1,sticky='ew',padx=2,pady=2)
        ttk.Button(buttons,text='既存の特性から読み込み…',command=lambda:TraitImportDialog(self)).grid(row=2,column=0,columnspan=2,sticky='ew',padx=2,pady=2)
        buttons.columnconfigure((0,1),weight=1)
        self.count=tk.StringVar();ttk.Label(parent,textvariable=self.count,style='RemakeMuted.TLabel').pack(side='bottom',anchor='w',padx=2)
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True)
        self.list=ttk.Treeview(frame,columns=('id','name'),show='headings',selectmode='browse')
        for key,title,width in (('id','ID',130),('name','名前',120)):self.list.heading(key,text=title);self.list.column(key,width=width,minwidth=60)
        bar=ttk.Scrollbar(frame,command=self.list.yview);self.list.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');self.list.pack(fill='both',expand=True)
        self.list.bind('<<TreeviewSelect>>',self.select)

    def _build_form(self,parent):
        top=ttk.Frame(parent,padding=(10,4,10,6));top.pack(fill='x')
        ttk.Label(top,text='出力ファイル名').pack(side='left')
        self.file_var=tk.StringVar(value=self.data['file']);ttk.Entry(top,textvariable=self.file_var,width=26).pack(side='left',padx=6)
        ttk.Button(top,text='Modへ出力…',command=self.export,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(top,text='コードを確認',command=self.preview).pack(side='right',padx=6)
        holder=ttk.Frame(parent);holder.pack(fill='both',expand=True)
        canvas=tk.Canvas(holder,highlightthickness=0,bd=0);self.form_canvas=canvas
        scroll=ttk.Scrollbar(holder,command=canvas.yview);canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
        form=ttk.Frame(canvas);window=canvas.create_window(0,0,window=form,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        form.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Enter>',lambda _:canvas.bind_all('<MouseWheel>',self._wheel));canvas.bind('<Leave>',lambda _:canvas.unbind_all('<MouseWheel>'))
        self.fields=[]
        base=ttk.LabelFrame(form,text=' 基本設定 ',padding=8);base.pack(fill='x',padx=10,pady=5)
        self.vars={}
        for row,column,key,label in ((0,0,'id','特性ID:'),(1,0,'name','表示名（ゲームに表示）:'),(0,2,'desc','説明文（任意）:')):
            ttk.Label(base,text=label).grid(row=row,column=column,sticky='w',pady=2,padx=(15 if column else 0,0))
            var=self.vars[key]=tk.StringVar()
            entry=ttk.Entry(base,textvariable=var,width=30);entry.grid(row=row,column=column+1,sticky='ew',pady=2,padx=5)
            entry.bind('<KeyRelease>',lambda _:self.changed());self.fields.append(entry)
        self.random_var=tk.BooleanVar(value=False)
        check=ttk.Checkbutton(base,text='ランダムに生成される顧問にも付く（random = yes）',variable=self.random_var,command=self.changed)
        check.grid(row=1,column=2,columnspan=2,sticky='w',padx=(15,0));self.fields.append(check)
        base.columnconfigure((1,3),weight=1)
        self.mods={}
        for group,rows in GROUPS:
            frame=ttk.LabelFrame(form,text=f' {group} ',padding=8);frame.pack(fill='x',padx=10,pady=5)
            for i,(key,label,example,_) in enumerate(rows):
                r,c=divmod(i,2)
                ttk.Label(frame,text=f'{label} ({key}):').grid(row=r,column=c*2,sticky='w',pady=2,padx=2)
                var=self.mods[key]=tk.StringVar()
                entry=ttk.Entry(frame,textvariable=var,width=12);entry.grid(row=r,column=c*2+1,sticky='w',pady=2,padx=(2,15))
                entry.bind('<KeyRelease>',lambda _:self.changed());self.fields.append(entry)
            frame.columnconfigure((0,2),weight=1)
        ttk.Label(form,text='値の例：0.15 ＝ +15%、-0.1 ＝ -10%（日次政治力・受容などはそのままの数値）。空欄の補正は出力しません。',
                  style='RemakeMuted.TLabel').pack(anchor='w',padx=12,pady=(0,4))
        extra=ttk.LabelFrame(form,text=' その他の補正・コード（自由記述。一覧にない補正や ai_will_do など） ',padding=8);extra.pack(fill='x',padx=10,pady=5)
        self.extra=tk.Text(extra,height=4,wrap='none',font=('Consolas',10),undo=True);self.extra.pack(fill='x')
        self.extra.bind('<KeyRelease>',lambda _:self.changed());self.fields.append(self.extra)
        tip=ttk.LabelFrame(form,text=' ゲームでの表示（プレビュー） ',padding=8);tip.pack(fill='x',padx=10,pady=5)
        self.tip=tk.Canvas(tip,height=120,bg='#16191c',highlightthickness=1,highlightbackground='#6b5b2a');self.tip.pack(fill='x')
        self.tip_font=tkfont.Font(family='Yu Gothic UI',size=11,weight='bold')
        use=ttk.LabelFrame(form,text=' 顧問に付ける ',padding=8);use.pack(fill='x',padx=10,pady=5)
        ttk.Label(use,justify='left',
                  text='キャラクター画面で役職を「顧問」にすると、特性の候補にここで作った特性が表示されます。\n'
                       'キャラクターファイルに直接書く場合は、「顧問のコードをコピー」で traits に特性IDを入れた政治顧問のコードを貼り付けてください。').pack(anchor='w')
        row=ttk.Frame(use);row.pack(fill='x',pady=(6,0))
        ttk.Button(row,text='顧問のコードをコピー',command=self.copy_advisor).pack(side='left')
        ttk.Button(row,text='キャラクター画面を開く',command=lambda:self.studio.navigate('characters')).pack(side='left',padx=6)
        out=ttk.LabelFrame(form,text=' 出力コード ',padding=8);out.pack(fill='x',padx=10,pady=(5,12))
        self.output_text=tk.Text(out,height=12,wrap='none',font=('Consolas',10),state='disabled');self.output_text.pack(fill='x')

    def _wheel(self,event):
        if isinstance(event.widget,tk.Text):return
        self.form_canvas.yview_scroll(-1 if event.delta>0 else 1,'units')

    # --- data <-> form --------------------------------------------------------------------------

    def current(self):
        return self.data['items'][self.selected] if 0<=self.selected<len(self.data['items']) else None

    def commit(self):
        self.data['file']=self.file_var.get().strip()
        item=self.current()
        if item is None or self.loading:return
        old=item['id']
        item.update({key:var.get().strip() for key,var in self.vars.items()})
        if old and item['id']!=old and ID_RE.fullmatch(item['id']):self.rename_on_characters(old,item['id'])
        item['random']='yes' if self.random_var.get() else 'no'
        item['modifiers']={key:var.get().strip() for key,var in self.mods.items() if var.get().strip()}
        item['extra']=self.extra.get('1.0','end-1c')

    def rename_on_characters(self,old,new):
        """Characters that carry the trait `old` get `new` instead (the trait ID was changed here)."""
        builder=getattr(self.studio,'character_builder',None)
        if builder is None:return 0
        changed=0
        for row in builder.items:
            traits=row.get('traits','').split()
            if old in traits:
                row['traits']=' '.join(new if t==old else t for t in traits);changed+=1
        if changed:
            if hasattr(builder,'current') and builder.current() is not None and hasattr(builder,'load_draft'):builder.load_draft(builder.current())
            if hasattr(builder,'refresh'):builder.refresh()
            self.studio.set_status(f'特性ID {old} → {new}：キャラクター {changed}人の特性も変更しました')
        return changed

    def snapshot(self):self.commit();return copy.deepcopy(self.data)

    def restore(self,data=None):
        data=copy.deepcopy(data) if data else default_state();validate_state(data)
        self.data=default_state();self.data.update(data)
        self.selected=0 if self.data['items'] else -1
        self.file_var.set(self.data['file']);self.load();self.refresh()

    def load(self):
        self.loading=True
        item=self.current() or dict(new_item(''),name='')
        for widget in self.fields:widget.configure(state='normal')
        for key,var in self.vars.items():var.set(item[key])
        self.random_var.set(item['random']=='yes')
        for key,var in self.mods.items():var.set(item['modifiers'].get(key,''))
        self.extra.delete('1.0','end');self.extra.insert('1.0',item['extra']);self.extra.edit_reset()
        if self.current() is None:
            for widget in self.fields:widget.configure(state='disabled')
        self.loading=False
        self.draw_tip()

    def refresh(self):
        words=self.search.get().strip().casefold().split()
        self.list.delete(*self.list.get_children())
        for index,item in enumerate(self.data['items']):
            if all(word in (item['id']+' '+item['name']+' '+item['desc']).casefold() for word in words):
                self.list.insert('','end',iid=str(index),values=(item['id'] or '（ID未入力）',item['name']))
        if self.current() is not None and self.list.exists(str(self.selected)):
            self.list.selection_set(str(self.selected));self.list.see(str(self.selected))
        self.count.set(f'{len(self.data["items"])}件')

    def changed(self):
        if self.loading or self.current() is None:return
        self.commit();self.draw_tip()
        if self._job:self.after_cancel(self._job)
        self._job=self.after(300,self._after_change)

    def _after_change(self):
        self._job=None;self.refresh()
        if hasattr(self.studio,'_refresh_project_dirty_indicator'):self.studio._refresh_project_dirty_indicator()

    def select(self,_=None):
        chosen=self.list.selection()
        if not chosen or int(chosen[0])==self.selected:return
        self.commit();self.selected=int(chosen[0]);self.load()

    # --- list actions -----------------------------------------------------------------------------

    def unique(self,base,used):
        """A free ID that does not end in _<number> (the game would read that as a trait level)."""
        if base not in used and not LEVEL_SUFFIX.match(base):return base
        letters='abcdefghijklmnopqrstuvwxyz';i=0
        while True:
            suffix=''.join(letters[d] for d in reversed([i//26**k%26 for k in range(1+(i>=26))]))
            if f'{base}_{suffix}' not in used:return f'{base}_{suffix}'
            i+=1

    def new_id(self,tag):
        used={row['id'] for row in self.data['items']};i=1
        while f'{tag}_advisor{i}_trait' in used:i+=1
        return f'{tag}_advisor{i}_trait'

    def add(self,item=None):
        self.commit()
        tag=(self.studio.ent_tag.get().strip().upper() if hasattr(self.studio,'ent_tag') else '') or 'MYC'
        self.data['items'].append(item or new_item(self.new_id(tag)))
        self.selected=len(self.data['items'])-1;self.search.set('');self.load();self.refresh()
        return self.current()

    def duplicate(self):
        self.commit();item=self.current()
        if item is not None:return self.add(dict(copy.deepcopy(item),id=self.unique(item['id']+'_copy',{row['id'] for row in self.data['items']})))

    def remove(self,confirm=True):
        self.commit();item=self.current()
        if item is None or confirm and not messagebox.askyesno('削除',f'「{item["name"] or item["id"]}」を削除しますか？',parent=self):return False
        self.data['items'].pop(self.selected);self.selected=min(self.selected,len(self.data['items'])-1);self.load();self.refresh()
        return True

    # --- preview / output -------------------------------------------------------------------------

    def draw_tip(self):
        """The trait tooltip as the game shows it: yellow name, green / red values on a dark panel."""
        canvas=self.tip;canvas.delete('all')
        item=self.current()
        if item is None:
            canvas.create_text(12,14,anchor='nw',text='左の「＋ 追加」で特性を作成します。',fill='#9a9a9a',font=('Yu Gothic UI',10));return
        live=dict(item,name=self.vars['name'].get().strip(),desc=self.vars['desc'].get().strip(),
                  modifiers={key:var.get().strip() for key,var in self.mods.items() if var.get().strip()},extra=self.extra.get('1.0','end-1c'))
        y=12
        for pieces in tooltip_segments(tooltip_text(live)):
            x=14
            for text,colour in pieces:
                canvas.create_text(x,y,anchor='nw',text=text,fill=colour,font=self.tip_font);x+=self.tip_font.measure(text)
            y+=self.tip_font.metrics('linespace')+3
        canvas.configure(height=max(60,y+10))

    def copy_advisor(self):
        item=self.current()
        if item is None:return
        tag=(self.studio.ent_tag.get().strip().upper() if hasattr(self.studio,'ent_tag') else '') or 'TAG'
        code=advisor_code(item).replace('TAG',tag)
        self.clipboard_clear();self.clipboard_append(code)
        self.studio.set_status('政治顧問のコードをコピーしました')

    def output(self):return build_files(self.snapshot())

    def preview(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return False
        source='\n'.join(f'# ===== {path} =====\n{code}' for path,code in files.items()) or '# まだ特性がありません。「＋ 追加」から作成してください。\n'
        self.output_text.configure(state='normal');self.output_text.delete('1.0','end');self.output_text.insert('1.0',source);self.output_text.configure(state='disabled')
        self.update_idletasks();self.form_canvas.yview_moveto(1.0)
        return True

    def export(self):
        try:files=self.output()
        except ValueError as exc:messagebox.showerror(TITLE,str(exc),parent=self);return
        if not files:messagebox.showinfo(TITLE,'出力する特性がありません。',parent=self);return
        folder=filedialog.askdirectory(title='政治顧問の特性を書き出すModフォルダー',parent=self)
        if not folder:return
        root=Path(folder)
        if (root/'hoi4.exe').exists():messagebox.showerror('出力先','HOI4本体ではなくModフォルダーを選択してください。',parent=self);return
        existing=[path for path in files if (root/path).exists()]
        if existing and not messagebox.askyesno('上書き確認','バックアップして更新します。\n'+'\n'.join(existing),parent=self):return
        try:
            for path,source in files.items():
                target=root/path;target.parent.mkdir(parents=True,exist_ok=True)
                core.atomic_write_text(target,source,encoding='utf-8-sig' if target.suffix=='.yml' else 'utf-8',backup=True)
            messagebox.showinfo('出力完了','特性の定義と日本語翻訳を保存しました。\n'+'\n'.join(files)+'\n\n'+str(root),parent=self)
        except OSError as exc:messagebox.showerror('出力エラー',str(exc),parent=self)
