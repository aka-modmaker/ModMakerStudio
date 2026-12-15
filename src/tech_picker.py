"""Starting technologies of a new country: tick them on the game's own research trees (same layout as
the in-game research screen, Japanese names from the game's localisation), select everything up to a
year, or copy what an existing country starts with."""
from __future__ import annotations
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk,messagebox
import hoi4modstudio as core

CATEGORY_LABELS={
    'infantry':'歩兵・特殊部隊','support':'支援中隊','artillery':'砲兵・対空砲・対戦車砲','armor':'装甲（旧形式）','nsb_armor':'装甲（No Step Back）',
    'air_techs':'航空機（旧形式）','bba_air_techs':'航空機（By Blood Alone）','naval':'艦艇（旧形式）','mtg_naval':'艦艇（Man the Guns）',
    'mtg_naval_support':'海軍の支援技術（Man the Guns）','industry':'産業','electronic_mechanical_engineering':'電子工学','special_projects_tech':'特別プロジェクト',
    'land_doctrine':'陸軍ドクトリン','air_doctrine':'空軍ドクトリン','naval_doctrine':'海軍ドクトリン','special_forces_doctrine':'特殊部隊ドクトリン',
}
# Research screen tabs in the game's order. The DLC version of a tree comes before the old one it replaces.
FOLDERS=(('infantry_folder','歩兵'),('support_folder','支援中隊'),('artillery_folder','砲兵'),('nsb_armour_folder','装甲'),
         ('bba_air_techs_folder','空軍'),('mtgnavalfolder','海軍'),('mtgnavalsupportfolder','海軍支援'),('electronics_folder','工学'),
         ('industry_folder','産業'),('armour_folder','装甲（DLCなし）'),('air_techs_folder','空軍（DLCなし）'),('naval_folder','海軍（DLCなし）'))
FOLDER_LABELS=dict(FOLDERS)
NO_FOLDER='ツリーにない技術'
LIST_VIEW='一覧・検索'
OTHER='その他（ゲームのファイルにない技術）'
DATE_RE=re.compile(r'\d{1,4}\.\d{1,2}\.\d{1,2}')
LINE_RE=re.compile(r'([A-Za-z0-9_]+)\s*=\s*1')
LOC_RE=re.compile(r'\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*(?:#.*)?$')
REF_RE=re.compile(r'\$([A-Za-z0-9_.\-]+)\$')
CARD_W,CARD_H,GUTTER=148,44,70
SLOT=70  # the game's tech tree grid: one position unit is 70 pixels
_CACHE={};_LOC_CACHE={};_YEAR_ROWS={};_GUI_CACHE={}


def category_label(stem):
    return CATEGORY_LABELS.get(stem.lower(),stem)


def _number(text,variables):
    text=str(text or '').strip()
    text=variables.get(text,text)
    try:return float(text)
    except ValueError:return 0.0


def load_technologies(game):
    """[{id, file, year, equipment, doctrine, folders: [(folder, x, y)], leads: [ids]}] in file order,
    from `<game>/common/technologies/*.txt` (cached). Tree positions use the file's `@name = value` constants."""
    key=str(game)
    if key in _CACHE:return _CACHE[key]
    rows=[];seen=set()
    folder=Path(game)/'common'/'technologies'
    for path in sorted(folder.glob('*.txt')) if folder.is_dir() else []:
        try:nodes=core.parse_script(path.read_text(encoding='utf-8-sig',errors='replace'))
        except (OSError,ValueError):continue
        variables={node.key:core.node_value(node) for node in nodes if node.key and node.key.startswith('@') and node.value is not None}
        for top in nodes:
            if top.key!='technologies' or top.value is not None:continue
            variables.update({node.key:core.node_value(node) for node in top.children if node.key and node.key.startswith('@') and node.value is not None})
            year_rows={_number(value,{}):int(name[1:]) for name,value in variables.items() if re.fullmatch(r'@(1[89]|20)\d\d',name)}
            for node in top.children:
                if not node.key or node.value is not None or node.key.startswith('@') or node.key in seen:continue
                values={child.key:core.node_value(child) for child in node.children if child.key and child.value is not None}
                try:year=int(float(values.get('start_year','0')))
                except ValueError:year=0
                seen.add(node.key)
                equipment=core.find_node(node.children,'enable_equipments')
                unlocked=[core.node_value(child) for child in equipment.children if child.key is None and child.value is not None] if equipment is not None and equipment.value is None else []
                places=[]
                for child in node.children:
                    if child.key!='folder' or child.value is not None:continue
                    name=core.find_node(child.children,'name');position=core.find_node(child.children,'position')
                    if name is None or position is None or position.value is not None:continue
                    places.append((core.node_value(name),_number(core.node_value(core.find_node(position.children,'x')) if core.find_node(position.children,'x') is not None else 0,variables),
                                   _number(core.node_value(core.find_node(position.children,'y')) if core.find_node(position.children,'y') is not None else 0,variables)))
                leads=[core.node_value(target) for child in node.children if child.key=='path' and child.value is None
                       for target in [core.find_node(child.children,'leads_to_tech')] if target is not None]
                for name,_,_ in places:_YEAR_ROWS.setdefault((key,name),year_rows)
                rows.append(dict(id=node.key,file=path.stem,year=year,equipment=unlocked[0] if unlocked else '',folders=places,leads=leads,
                                 doctrine=values.get('doctrine')=='yes' or 'doctrine' in path.stem.lower()))
    _CACHE[key]=rows
    return rows


def read_language(game,language):
    """Every `key: "text"` of the game's localisation in one language (cached)."""
    key=(str(game),language)
    if key in _LOC_CACHE:return _LOC_CACHE[key]
    texts={}
    folder=Path(game)/'localisation'/language
    for path in sorted(folder.rglob('*.yml')) if folder.is_dir() else []:
        try:lines=path.read_text(encoding='utf-8-sig',errors='replace').splitlines()
        except OSError:continue
        for line in lines[1:]:
            match=LOC_RE.match(line)
            if match:texts[match[1]]=match[2]
    _LOC_CACHE[key]=texts
    return texts


def clean_text(text,texts,depth=0):
    """Resolve `$key$` references and drop colour codes (§Y … §!)."""
    if depth<4:text=REF_RE.sub(lambda m:clean_text(texts.get(m[1],m[1]),texts,depth+1),text)
    return re.sub(r'§.','',text).replace('\\n',' ').strip()


def localised(game,keys):
    """First of `keys` that the game names, Japanese first, then English ('' when none)."""
    for language in ('japanese','english'):
        texts=read_language(game,language)
        for key in keys:
            if key and texts.get(key,'').strip():return clean_text(texts[key],texts)
    return ''


def technology_names(game,technologies):
    """Display names from the game's localisation (Japanese when the game has it, else English).
    A technology without a name of its own is shown as the equipment it unlocks."""
    return {row['id']:localised(game,(row['id'],row.get('equipment',''))) for row in technologies}


def folder_label(game,folder):
    if folder in FOLDER_LABELS:return FOLDER_LABELS[folder]
    return (localised(game,(folder,)) if game else '') or folder


def game_countries(game):
    """[(tag, name)] from `<game>/history/countries`, named in Japanese when the game has it."""
    rows=[]
    folder=Path(game)/'history'/'countries'
    for path in sorted(folder.glob('*.txt')) if folder.is_dir() else []:
        match=re.fullmatch(r'([A-Z][A-Z0-9]{2})\s*-\s*(.+)',path.stem)
        if match:rows.append((match[1],localised(game,(match[1],)) or match[2].strip()))
    return rows


def _legacy_only(limit):
    """`limit = { NOT = { has_dlc = ... } }`: the branch for players without that DLC."""
    pending=[child for child in limit.children if (child.key or '').upper()=='NOT']
    while pending:
        node=pending.pop()
        if node.key=='has_dlc':return True
        pending.extend(node.children)
    return False


def technologies_in_history(source,legacy=False):
    """Technology IDs a country history file sets at game start, in file order."""
    found=[]
    def walk(nodes):
        for node in nodes:
            if node.value is not None or not node.key:continue
            if node.key=='set_technology':
                found.extend(child.key for child in node.children if child.key and child.key!='popup' and child.value is not None and core.node_value(child)!='0')
            elif node.key=='if':
                limit=core.find_node(node.children,'limit')
                if limit is not None and limit.value is None and _legacy_only(limit) and not legacy:continue
                walk(node.children)
            elif node.key in ('else','else_if','hidden_effect'):
                walk(node.children)
    walk(core.parse_script(source))
    return list(dict.fromkeys(found))


def country_technologies(game,tag,legacy=False):
    folder=Path(game)/'history'/'countries'
    path=next((p for p in sorted(folder.glob(tag+'*.txt')) if re.fullmatch(re.escape(tag)+r'\s*-.*',p.stem)),None) if folder.is_dir() else None
    if path is None:raise ValueError(f'{tag} の国家ファイルが見つかりません。')
    return technologies_in_history(path.read_text(encoding='utf-8-sig',errors='replace'),legacy)


def parse_lines(text):
    """IDs of the `tech = 1` lines of the country form (comments and `= 0` lines are ignored)."""
    ids=[]
    for line in text.splitlines():
        match=LINE_RE.fullmatch(line.split('#',1)[0].strip())
        if match:ids.append(match[1])
    return list(dict.fromkeys(ids))


def format_lines(ids,technologies,names=None):
    """`# category` headings followed by `tech = 1` lines (with `# 日本語名` when names are given), in the game's order."""
    order={row['id']:index for index,row in enumerate(technologies)};files={row['id']:row['file'] for row in technologies}
    names=names or {}
    groups={}
    for tech in sorted(dict.fromkeys(ids),key=lambda item:order.get(item,len(order))):
        groups.setdefault(category_label(files[tech]) if tech in files else OTHER,[]).append(tech)
    return '\n'.join(line for label,rows in groups.items()
                     for line in ['# '+label,*[f'{tech} = 1'+(f'  # {names[tech]}' if names.get(tech) else '') for tech in rows]])


def up_to_year(technologies,year,doctrines=False):
    return [row['id'] for row in technologies if row['year'] and row['year']<=year and (doctrines or not row['doctrine'])]


def prerequisites(technologies):
    """tech -> the techs whose `path` leads to it."""
    parents={}
    for row in technologies:
        for child in row['leads']:parents.setdefault(child,[]).append(row['id'])
    return parents


def _xy(node):
    position=core.find_node(node.children,'position') if node is not None else None
    if position is None or position.value is not None:return 0.0,0.0
    return tuple(_number(core.node_value(core.find_node(position.children,axis)) if core.find_node(position.children,axis) is not None else 0,{}) for axis in ('x','y'))


def load_gui_layout(game):
    """{folder: {'boxes': {root tech: (x, y, sideways)}, 'years': [(x, y, year)], 'sideways': bool}} in game
    pixels, from `interface/countrytechtreeview.gui` (cached). Each `<tech>_tree` grid box holds the tree that
    starts at <tech>; technology positions are counted in 70 px slots from that box. A box with
    `format = "LEFT"` runs sideways: the years go left to right (infantry, support, the old navy)."""
    key=str(game)
    if key in _GUI_CACHE:return _GUI_CACHE[key]
    layout={}
    path=Path(game)/'interface'/'countrytechtreeview.gui'
    try:nodes=core.parse_script(path.read_text(encoding='utf-8-sig',errors='replace'))
    except (OSError,ValueError):nodes=[]
    def text_of(node,key):
        found=core.find_node(node.children,key)
        return core.node_value(found).strip('"') if found is not None else ''
    def walk(children,folder,ox,oy):
        for node in children:
            if node.value is not None or not node.key:continue
            name=text_of(node,'name');kind=node.key.lower()
            if kind=='containerwindowtype' and name.endswith('folder') and folder is None and name!='folder':
                layout.setdefault(name,dict(boxes={},years={}))
                walk(node.children,name,0.0,0.0);continue
            if folder is None:
                walk(node.children,None,0.0,0.0);continue
            x,y=_xy(node)
            if kind=='containerwindowtype':
                walk(node.children,folder,ox+x,oy+y)
            elif kind=='gridboxtype' and name.endswith('_tree'):
                layout[folder]['boxes'].setdefault(name[:-5],(ox+x,oy+y,text_of(node,'format').upper()=='LEFT'))
            elif kind=='instanttextboxtype' and 'year' in name.lower():
                text=text_of(node,'text')
                if re.fullmatch(r'(1[89]|20)\d\d',text):layout[folder]['years'].setdefault((round(ox+x),round(oy+y)),int(text))
    walk(nodes,None,0.0,0.0)
    for data in layout.values():
        data['sideways']=sum(1 for *_,side in data['boxes'].values() if side)*2>len(data['boxes'])
        data['years']=sorted((x,y,year) for (x,y),year in data['years'].items())
    _GUI_CACHE[key]=layout
    return layout


def _game_positions(technologies,folder,gui):
    """{tech: (x, y)} in game pixels: grid box of the tree the tech grows from + its slot position."""
    rows={row['id']:row for row in technologies if any(name==folder for name,_,_ in row['folders'])}
    slot={tech:next((x,y) for name,x,y in row['folders'] if name==folder) for tech,row in rows.items()}
    placed={}
    for root,(bx,by,sideways) in gui.get('boxes',{}).items():
        pending=[root] if root in rows else []
        while pending:
            tech=pending.pop(0)
            if tech in placed:continue
            x,y=slot[tech]
            placed[tech]=(bx+y*SLOT,by+x*SLOT) if sideways else (bx+x*SLOT,by+y*SLOT)
            pending.extend(child for child in rows[tech]['leads'] if child in rows and child not in placed)
    return placed,[tech for tech in rows if tech not in placed]


def tree_layout(technologies,folder,year_rows=None,gui=None):
    """({tech: (left, top)} in canvas pixels, [(position, year)] labels, axis) for one research tree.
    With the game's screen layout (`gui`, see load_gui_layout) the trees sit where the research screen shows
    them and `axis` is 'x' when the years run left to right; otherwise the slot positions alone are used and
    `year_rows` ({slot y: year}, the file's `@1936 = 2` constants) names the rows. Distances are scaled so
    that no two cards overlap."""
    sideways=bool(gui and gui.get('boxes') and gui.get('sideways'))
    if gui and gui.get('boxes'):
        pixels,loose=_game_positions(technologies,folder,gui)
        marks=[(x if sideways else y,year) for x,y,year in gui.get('years',[])]
    else:
        pixels={row['id']:(x*SLOT,y*SLOT) for row in technologies for name,x,y in row['folders'] if name==folder};loose=[]
        marks=[(y*SLOT,year) for y,year in sorted((year_rows or {}).items())]
    if loose:
        # techs that no grid box reaches: a row under the tree
        bottom=max((y for _,y in pixels.values()),default=0)+2*SLOT
        pixels.update({tech:(i*3*SLOT,bottom) for i,tech in enumerate(loose)})
    if not pixels:return {},[],'y'
    points=list(pixels.values())
    scale_x=scale_y=1.0
    for i,(x1,y1) in enumerate(points):
        for x2,y2 in points[i+1:]:
            dx,dy=abs(x1-x2),abs(y1-y2)
            if dy<SLOT*0.6 and dx>0:scale_x=max(scale_x,(CARD_W+10)/dx)
            if dx<SLOT*0.6 and dy>0:scale_y=max(scale_y,(CARD_H+14)/dy)
    scale_x=min(scale_x,3.0);scale_y=min(scale_y,3.0)
    left=min(x for x,_ in points);top=min(y for _,y in points)
    margin_x=16 if sideways else GUTTER+16
    spots={tech:(margin_x+(x-left)*scale_x,40+(y-top)*scale_y) for tech,(x,y) in pixels.items()}
    labels=[];last=None
    if sideways:
        right=max(x for x,_ in points)
        for x,year in sorted(marks):
            if left-SLOT<=x<=right+SLOT and (last is None or year>last):labels.append((margin_x+(x-left)*scale_x,year));last=year
        return spots,labels,'x'
    bottom=max(y for _,y in points)
    for y,year in sorted(marks):
        row_top=y-SLOT*0.4  # a year label sits at the middle of its row
        if top-SLOT<=row_top<=bottom+SLOT and (last is None or year>last):labels.append((40+(row_top-top)*scale_y,year));last=year
    if not labels:
        years={}
        for tech,(x,y) in spots.items():
            year=next((row['year'] for row in technologies if row['id']==tech),0)
            if year:years.setdefault(y,[]).append(year)
        for y in sorted(years):
            if min(years[y])!=last:labels.append((y,min(years[y])));last=min(years[y])
    return spots,labels,'y'

class TechPicker(tk.Toplevel):
    def __init__(self,app,game=None,target=None):
        super().__init__(app)
        self.app=app;self.game=game or core.find_hoi4_install()
        # `target` is the text field to fill; the country form's starting technologies by default.
        self.target=target if target is not None else app.country_technologies
        self.title('初期技術を選ぶ');self.geometry('1180x800');self.minsize(900,600);self.transient(app)
        self.technologies=load_technologies(self.game) if self.game else []
        self.by_id={row['id']:row for row in self.technologies}
        self.names=technology_names(self.game,self.technologies) if self.game else {}
        self.parents=prerequisites(self.technologies)
        self.selected=set(parse_lines(self.target.get('1.0','end-1c')))
        present={name for row in self.technologies for name,_,_ in row['folders']}
        extra=sorted(present-set(FOLDER_LABELS))
        self.folder_keys=[key for key,_ in FOLDERS if key in present]+extra
        if any(not row['folders'] for row in self.technologies):self.folder_keys.append(NO_FOLDER)
        self.folder_keys.append(LIST_VIEW)
        self.view=self.folder_keys[0]
        c=getattr(app,'colors',None) or {}
        self.c=dict(root=c.get('root','#F6F7F4'),panel=c.get('panel','#FFFFFF'),text=c.get('text','#15171C'),muted=c.get('muted','#4A4F5C'),
                    border=c.get('border','#15171C'),soft=c.get('soft','#C5CAD6'),accent=c.get('accent','#1E46E0'),on_accent=c.get('on_accent','#FFFFFF'),
                    select=c.get('select','#E3E9FF'),field=c.get('field','#FFFFFF'))
        self.configure(bg=self.c['root'])
        self._build_controls();self._build_body()
        foot=ttk.Frame(self,padding=(12,8,12,12));foot.pack(fill='x',side='bottom')
        self.status=tk.StringVar();ttk.Label(foot,textvariable=self.status,wraplength=700).pack(side='left')
        ttk.Button(foot,text='この内容で設定',command=self.apply,style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(foot,text='キャンセル',command=self.destroy).pack(side='right',padx=8)
        self.bind('<Escape>',lambda _:self.destroy())
        self.collapsed=set()
        self.show_folder(self.view)
        if hasattr(app,'_style_plain_widgets'):app._style_plain_widgets(self)
        self.canvas.configure(bg=self.c['field'],highlightbackground=self.c['border'])
        self.folders.configure(bg=self.c['panel'],fg=self.c['text'],selectbackground=self.c['accent'],selectforeground=self.c['on_accent'],
                               highlightthickness=1,highlightbackground=self.c['border'],highlightcolor=self.c['border'],bd=0,activestyle='none')
        if not self.game:
            self.status.set('HOI4本体が見つからないため、一覧を表示できません。国家作成の入力欄に「技術ID = 1」を直接入力してください。')

    # --- layout ---------------------------------------------------------------------------------

    def _build_controls(self):
        top=ttk.Frame(self,padding=(12,10,12,4));top.pack(fill='x')
        ttk.Label(top,text='既存国家の初期技術:').pack(side='left')
        self.countries=game_countries(self.game) if self.game else []
        self.country=ttk.Combobox(top,state='readonly',width=26,values=[f'{tag}  {name}' for tag,name in self.countries]);self.country.pack(side='left',padx=6)
        default=next((i for i,(tag,_) in enumerate(self.countries) if tag=='GER'),0)
        if self.countries:self.country.current(default)
        ttk.Button(top,text='この国と同じにする',command=lambda:self.copy_country(True)).pack(side='left')
        ttk.Button(top,text='追加する',command=lambda:self.copy_country(False)).pack(side='left',padx=6)
        self.legacy=tk.BooleanVar(value=False)
        ttk.Checkbutton(top,text='DLCなし用の旧技術も含める',variable=self.legacy).pack(side='left')
        ttk.Button(top,text='すべて解除',command=self.clear).pack(side='right')
        ttk.Button(top,text='ゲームにない技術を外す',command=self.drop_unknown).pack(side='right',padx=6)
        row=ttk.Frame(self,padding=(12,4));row.pack(fill='x')
        ttk.Label(row,text='開始年が').pack(side='left')
        self.year=tk.StringVar(value='1936');ttk.Spinbox(row,from_=1900,to=1960,textvariable=self.year,width=6).pack(side='left',padx=4)
        ttk.Label(row,text='年以前の技術を').pack(side='left')
        ttk.Button(row,text='まとめて選択',command=self.select_year).pack(side='left',padx=6)
        self.doctrines=tk.BooleanVar(value=False)
        ttk.Checkbutton(row,text='ドクトリンも含める',variable=self.doctrines).pack(side='left')
        self.query=tk.StringVar()
        self.search_entry=ttk.Entry(row,textvariable=self.query,width=30);self.search_entry.pack(side='right')
        ttk.Label(row,text='検索（名前・ID）').pack(side='right',padx=(16,6))
        self.query.trace_add('write',lambda *_:self.render())

    def _build_body(self):
        body=ttk.Frame(self,padding=(12,4));body.pack(fill='both',expand=True)
        side=ttk.Frame(body);side.pack(side='left',fill='y',padx=(0,10))
        ttk.Label(side,text='研究ツリー',style='RemakeCardTitle.TLabel').pack(anchor='w',pady=(0,4))
        self.folders=tk.Listbox(side,exportselection=False,width=24,font=('Yu Gothic UI',10));self.folders.pack(fill='y',expand=True)
        self.folders.bind('<<ListboxSelect>>',lambda _:self._folder_clicked())
        self.stage=ttk.Frame(body);self.stage.pack(side='left',fill='both',expand=True)
        # tree view: the research screen of one folder
        self.tree_page=ttk.Frame(self.stage)
        head=ttk.Frame(self.tree_page);head.pack(fill='x',pady=(0,6))
        self.tree_title=tk.StringVar();ttk.Label(head,textvariable=self.tree_title,style='RemakeCardTitle.TLabel').pack(side='left')
        ttk.Button(head,text='このツリーをすべて解除',command=lambda:self.set_folder(False)).pack(side='right')
        ttk.Button(head,text='このツリーをすべて選択',command=lambda:self.set_folder(True)).pack(side='right',padx=6)
        frame=ttk.Frame(self.tree_page);frame.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(frame,bg=self.c['field'],highlightthickness=1,highlightbackground=self.c['border'],bd=0)
        ys=ttk.Scrollbar(frame,command=self.canvas.yview);xs=ttk.Scrollbar(frame,orient='horizontal',command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
        ys.pack(side='right',fill='y');xs.pack(side='bottom',fill='x');self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Button-1>',self.canvas_click);self.canvas.bind('<Shift-Button-1>',self.canvas_click_with_parents)
        self.canvas.bind('<Button-3>',self.canvas_unselect_after);self.canvas.bind('<Motion>',self.canvas_hover)
        self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
        self.canvas.bind('<Shift-MouseWheel>',lambda e:self.canvas.xview_scroll(-1 if e.delta>0 else 1,'units'))
        ttk.Label(self.tree_page,style='RemakeMuted.TLabel',
                  text='クリック：選択／解除　　Shift+クリック：前提の技術もまとめて選択　　右クリック：この技術から先をまとめて解除').pack(anchor='w',pady=(6,0))
        # list view: every technology, for searching
        self.list_page=ttk.Frame(self.stage)
        top=ttk.Frame(self.list_page);top.pack(fill='x',pady=(0,6))
        self.only_selected=tk.BooleanVar(value=False)
        ttk.Checkbutton(top,text='選択中だけ表示',variable=self.only_selected,command=self.render).pack(side='left')
        ttk.Label(top,text='技術をダブルクリックすると、ツリーで場所を表示します',style='RemakeMuted.TLabel').pack(side='right')
        frame=ttk.Frame(self.list_page);frame.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(frame,columns=('id','year'),show='tree headings',selectmode='browse')
        self.tree.heading('#0',text='技術（クリックで選択／解除。分類をダブルクリックで分類ごと切り替え）');self.tree.column('#0',width=430)
        self.tree.heading('id',text='ID');self.tree.column('id',width=260)
        self.tree.heading('year',text='開始年');self.tree.column('year',width=70,anchor='center',stretch=False)
        scroll=ttk.Scrollbar(frame,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.tree.bind('<Button-1>',self.click);self.tree.bind('<Double-1>',self.double_click);self.tree.bind('<space>',lambda _:self.toggle(self.tree.focus()))

    # --- folders ----------------------------------------------------------------------------------

    def folder_ids(self,folder):
        if folder==NO_FOLDER:return [row['id'] for row in self.technologies if not row['folders']]
        return [row['id'] for row in self.technologies if any(name==folder for name,_,_ in row['folders'])]

    def folder_title(self,folder):
        return folder if folder in (NO_FOLDER,LIST_VIEW) else folder_label(self.game,folder)

    def show_folder(self,folder):
        self.view=folder
        if folder==LIST_VIEW:self.tree_page.pack_forget();self.list_page.pack(fill='both',expand=True)
        else:self.list_page.pack_forget();self.tree_page.pack(fill='both',expand=True)
        self.render()
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)

    def _folder_clicked(self):
        chosen=self.folders.curselection()
        if chosen and self.folder_keys[chosen[0]]!=self.view:self.show_folder(self.folder_keys[chosen[0]])

    def refresh_folders(self):
        words=self.words()
        self.folders.delete(0,'end')
        for key in self.folder_keys:
            if key==LIST_VIEW:
                hits=sum(1 for row in self.technologies if self.matches(row['id'],words)) if words else 0
                self.folders.insert('end',f'  {LIST_VIEW}'+(f'  {hits}件' if words else ''));continue
            ids=self.folder_ids(key)
            chosen=sum(1 for tech in ids if tech in self.selected)
            hit=words and any(self.matches(tech,words) for tech in ids)
            self.folders.insert('end',f'{"● " if hit else "  "}{self.folder_title(key)}  {chosen}/{len(ids)}')
        index=self.folder_keys.index(self.view)
        self.folders.selection_clear(0,'end');self.folders.selection_set(index);self.folders.see(index)

    def set_folder(self,on):
        ids=self.folder_ids(self.view)
        if on:self.selected.update(ids)
        else:self.selected.difference_update(ids)
        self.render()

    # --- search -----------------------------------------------------------------------------------

    def words(self):return self.query.get().strip().casefold().split()

    def matches(self,tech,words):
        return all(word in (tech+' '+self.names.get(tech,'')).casefold() for word in words)

    # --- drawing ----------------------------------------------------------------------------------

    def label(self,tech):
        name=self.names.get(tech,'')
        return ('■ ' if tech in self.selected else '□ ')+(name or tech)

    def short_name(self,tech):
        name=self.names.get(tech) or tech
        return name if len(name)<=20 else name[:19]+'…'

    def draw_tree(self):
        canvas=self.canvas;canvas.delete('all');c=self.c
        if self.view==NO_FOLDER:
            ids=self.folder_ids(NO_FOLDER);columns=5
            spots={tech:(GUTTER+16+(i%columns)*(CARD_W+14),40+(i//columns)*(CARD_H+18)) for i,tech in enumerate(ids)};labels=[];axis='y'
        else:
            spots,labels,axis=tree_layout(self.technologies,self.view,_YEAR_ROWS.get((str(self.game),self.view)),load_gui_layout(self.game).get(self.view) if self.game else None)
        ids=list(spots)
        chosen=sum(1 for tech in ids if tech in self.selected)
        self.tree_title.set(f'{self.folder_title(self.view)}　選択 {chosen}/{len(ids)}')
        if not spots:
            canvas.create_text(24,24,anchor='nw',text='このツリーには技術がありません。',fill=c['muted'],font=('Yu Gothic UI',10));return
        width=max(x for x,_ in spots.values())+CARD_W+40;height=max(y for _,y in spots.values())+CARD_H+40
        if axis=='x':
            # years run left to right along the top
            for x,year in labels:
                canvas.create_line(x+CARD_W/2,26,x+CARD_W/2,height,fill=c['soft'],dash=(2,4))
                canvas.create_text(x+CARD_W/2,14,anchor='center',text=str(year),fill=c['muted'],font=('Consolas',11,'bold'))
            canvas.create_line(0,28,width,28,fill=c['soft'])
        else:
            for y,year in labels:
                canvas.create_line(GUTTER-6,y+CARD_H/2,width,y+CARD_H/2,fill=c['soft'],dash=(2,4))
                canvas.create_text(12,y+CARD_H/2,anchor='w',text=str(year),fill=c['muted'],font=('Consolas',11,'bold'))
            canvas.create_line(GUTTER-6,0,GUTTER-6,height,fill=c['soft'])
        for tech in ids:
            row=self.by_id.get(tech)
            for child in row['leads'] if row else []:
                if child not in spots:continue
                x1,y1=spots[tech];x2,y2=spots[child]
                both=tech in self.selected and child in self.selected
                colour=c['accent'] if both else c['soft'];width_=3 if both else 2
                if abs(y1-y2)<1:
                    a,b=(x1+CARD_W,x2) if x1<x2 else (x2+CARD_W,x1)
                    canvas.create_line(a,y1+CARD_H/2,b,y2+CARD_H/2,fill=colour,width=width_)
                elif axis=='x' and x2>x1+CARD_W:
                    sx,sy=x1+CARD_W,y1+CARD_H/2;ex,ey=x2,y2+CARD_H/2;mid=ex-12
                    canvas.create_line(sx,sy,mid,sy,mid,ey,ex,ey,fill=colour,width=width_,arrow='last',arrowshape=(7,8,3))
                else:
                    sx,sy=x1+CARD_W/2,y1+CARD_H;ex,ey=x2+CARD_W/2,y2;mid=ey-12
                    canvas.create_line(sx,sy,sx,mid,ex,mid,ex,ey,fill=colour,width=width_,arrow='last',arrowshape=(7,8,3))
        words=self.words()
        for tech,(x,y) in spots.items():
            on=tech in self.selected;hit=bool(words) and self.matches(tech,words)
            tag=('tech','t:'+tech)
            canvas.create_rectangle(x,y,x+CARD_W,y+CARD_H,fill=c['accent'] if on else c['panel'],
                                    outline='#F2C84B' if hit else c['border'],width=3 if hit else 1,tags=tag)
            canvas.create_text(x+8,y+7,anchor='nw',text=self.short_name(tech),width=CARD_W-16,fill=c['on_accent'] if on else c['text'],
                               font=('Yu Gothic UI',9,'bold'),tags=tag)
            year=self.by_id[tech]['year'] if tech in self.by_id else 0
            canvas.create_text(x+CARD_W-6,y+CARD_H-5,anchor='se',text=str(year or ''),fill=c['select'] if on else c['muted'],font=('Consolas',8),tags=tag)
            canvas.create_text(x+8,y+CARD_H-5,anchor='sw',text='✓' if on else '',fill=c['on_accent'],font=('Segoe UI',9,'bold'),tags=tag)
        canvas.configure(scrollregion=(0,0,width,height))

    def tech_at(self,event):
        x,y=self.canvas.canvasx(event.x),self.canvas.canvasy(event.y)
        for item in reversed(self.canvas.find_overlapping(x,y,x,y)):
            tag=next((t for t in self.canvas.gettags(item) if t.startswith('t:')),None)
            if tag:return tag[2:]
        return None

    def canvas_click(self,event):
        tech=self.tech_at(event)
        if tech:self.toggle('t:'+tech)

    def canvas_click_with_parents(self,event):
        tech=self.tech_at(event)
        if tech:self.select_with_parents(tech)
        return 'break'

    def canvas_unselect_after(self,event):
        tech=self.tech_at(event)
        if tech:self.unselect_after(tech)

    def canvas_hover(self,event):
        tech=self.tech_at(event)
        if not tech:return
        row=self.by_id.get(tech,{})
        needs=[self.names.get(p) or p for p in self.parents.get(tech,[])]
        self.status.set(f'{self.names.get(tech) or tech}　ID: {tech}'+(f'　{row.get("year")}年' if row.get('year') else '')
                        +(f'　前提: {" / ".join(needs)}' if needs else '')+('　（選択中）' if tech in self.selected else ''))

    def select_with_parents(self,tech):
        pending=[tech]
        while pending:
            item=pending.pop()
            if item in self.selected and item!=tech:continue
            self.selected.add(item);pending.extend(self.parents.get(item,[]))
        self.render()

    def unselect_after(self,tech):
        pending=[tech]
        while pending:
            item=pending.pop()
            if item not in self.selected:continue
            self.selected.discard(item);pending.extend(self.by_id.get(item,{}).get('leads',[]))
        self.render()

    # --- list -------------------------------------------------------------------------------------

    def groups(self):
        """category label -> technology IDs (the unknown ones the form already lists come last)."""
        groups={}
        for row in self.technologies:groups.setdefault(category_label(row['file']),[]).append(row['id'])
        unknown=sorted(self.selected-set(self.by_id))
        if unknown:groups[OTHER]=unknown
        return groups

    def render_list(self):
        words=self.words()
        for item in self.tree.get_children():
            if not self.tree.item(item,'open'):self.collapsed.add(item)
            else:self.collapsed.discard(item)
        position=self.tree.yview()[0] if self.tree.get_children() else 0
        self.tree.delete(*self.tree.get_children())
        for label,ids in self.groups().items():
            shown=[tech for tech in ids if (not self.only_selected.get() or tech in self.selected) and self.matches(tech,words)]
            if not shown:continue
            chosen=sum(1 for tech in ids if tech in self.selected)
            parent='c:'+label
            self.tree.insert('','end',iid=parent,text=f'{label}（{chosen}/{len(ids)}）',open=bool(words) or parent not in self.collapsed)
            for tech in shown:
                year=self.by_id[tech]['year'] if tech in self.by_id else 0
                self.tree.insert(parent,'end',iid='t:'+tech,text=self.label(tech),values=(tech,year or ''))
        self.tree.yview_moveto(position)

    def render(self):
        if self.view==LIST_VIEW:self.render_list()
        else:self.draw_tree()
        self.refresh_folders()
        unknown=len(self.selected-set(self.by_id)) if self.technologies else 0
        self.status.set(f'選択中 {len(self.selected)}件'+(f' ・ うち {unknown}件はゲームのファイルに見つかりません（古いID・Mod独自の技術）' if unknown else ''))

    def toggle(self,item):
        if not item:return
        if item.startswith('t:'):
            self.selected.symmetric_difference_update({item[2:]})
        elif item.startswith('c:'):
            ids=self.groups().get(item[2:],[])
            if all(tech in self.selected for tech in ids):self.selected.difference_update(ids)
            else:self.selected.update(ids)
        self.render()
        if self.view==LIST_VIEW and self.tree.exists(item):self.tree.focus(item);self.tree.selection_set(item)

    def click(self,event):
        item=self.tree.identify_row(event.y)
        if item.startswith('t:') and self.tree.identify_element(event.x,event.y)!='Treeitem.indicator':
            self.toggle(item);return 'break'

    def double_click(self,event):
        item=self.tree.identify_row(event.y)
        if item.startswith('c:'):self.toggle(item);return 'break'
        if item.startswith('t:'):
            self.toggle(item);self.reveal(item[2:]);return 'break'

    def reveal(self,tech):
        """Open the tree that holds `tech` and scroll it into view."""
        row=self.by_id.get(tech)
        if row is None:return
        folder=next((name for name,_,_ in row['folders'] if name in self.folder_keys),NO_FOLDER)
        self.show_folder(folder);self.update_idletasks()
        box=self.canvas.bbox('t:'+tech);region=self.canvas.cget('scrollregion').split()
        if box and len(region)==4:
            self.canvas.xview_moveto(max(0,(box[0]-200)/float(region[2])));self.canvas.yview_moveto(max(0,(box[1]-150)/float(region[3])))

    # --- actions ----------------------------------------------------------------------------------

    def select_year(self):
        try:year=int(self.year.get())
        except ValueError:messagebox.showerror('初期技術','開始年は数字で入力してください。',parent=self);return
        self.selected.update(up_to_year(self.technologies,year,self.doctrines.get()));self.render()

    def clear(self):
        self.selected.clear();self.render()

    def drop_unknown(self):
        if self.technologies:self.selected&=set(self.by_id)
        self.render()

    def copy_country(self,replace):
        if not self.countries or self.country.current()<0:return False
        tag=self.countries[self.country.current()][0]
        try:ids=country_technologies(self.game,tag,self.legacy.get())
        except (OSError,ValueError) as exc:messagebox.showerror('初期技術',str(exc),parent=self);return False
        if not ids:messagebox.showinfo('初期技術',f'{tag} の国家ファイルに初期技術の設定が見つかりませんでした。',parent=self);return False
        if replace:self.selected=set(ids)
        else:self.selected.update(ids)
        self.render();return True

    def apply(self):
        text=format_lines(self.selected,self.technologies,self.names)
        widget=self.target
        widget.delete('1.0','end');widget.insert('1.0',text)
        if widget is self.app.country_technologies:self.app.schedule_country_preview()
        self.app.set_status(f'技術を {len(self.selected)}件 設定しました')
        self.destroy()
