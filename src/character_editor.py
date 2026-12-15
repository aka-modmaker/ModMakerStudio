"""Character workspace with explicit recruitment and leader installation."""
from __future__ import annotations
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import hoi4modstudio as core


def ideology_family(ideology):
    groups={
        'democratic':'conservatism liberalism socialism populism',
        'communism':'marxism leninism stalinism anti_revisionism anarchist_communism buddhist_socialism',
        'fascism':'nazism gen_nazism fascism_ideology falangism rexism emperor_fascism',
        'neutrality':'despotism oligarchism anarchism moderatism centrism japan_militarism_ideology',
    }
    return next((family for family,ids in groups.items() if ideology in ids.split()),None)


PARTY_LABELS={'democratic':'民主主義','fascism':'ファシズム','communism':'共産主義','neutrality':'中道'}


def politics_in_history(source):
    """{'ruling_party': ..., '<party>': popularity} from the top-level set_politics / set_popularities of a history file."""
    found={}
    for node in core.parse_script(source):
        if node.value is not None:continue
        if node.key=='set_politics':
            ruling=core.find_node(node.children,'ruling_party')
            if ruling is not None:found['ruling_party']=core.node_value(ruling)
        elif node.key=='set_popularities':
            found.update({child.key:core.node_value(child) for child in node.children if child.key and child.value is not None})
    return found


def leader_party_warnings(row,country):
    """Why an installed country leader might not lead the country in game. The ruling party is never changed
    automatically: the game shows only the leader of the ruling party, so a mismatch is reported instead."""
    name=row.get('name') or row.get('id','')
    family=ideology_family(row.get('ideology',''))
    if family is None:
        return [f'{name}：イデオロギー {row.get("ideology") or "（未設定）"} の系統（民主主義・ファシズム・共産主義・中道）を判定できません。与党と合っているか確認してください。']
    ruling=str(country.get('ruling_party','')).strip()
    rows=[]
    if ruling and ruling!=family:
        rows.append(f'{name}：与党は{PARTY_LABELS.get(ruling,ruling)}ですが、指導者は{PARTY_LABELS[family]}系です。ゲームでは与党の指導者だけが元首になるため、このままでは元首になりません'
                    f'（国家作成の「与党」を{PARTY_LABELS[family]}にするか、指導者のイデオロギーを変えてください）。')
    elif not ruling:
        rows.append(f'{name}：国家ファイルに与党（set_politics）がありません。')
    try:popularity=float(str(country.get(family,'')).strip() or 'nan')
    except ValueError:popularity=float('nan')
    if popularity==0:
        rows.append(f'{name}：{PARTY_LABELS[family]}の支持率が0%です。')
    return rows


def patch_character_history(source,rows,promote_id=None,change_ruling=False):
    """Recruit the characters and, with `promote_id`, make that country leader the head of state.
    The ruling party is left as it is (`change_ruling` is kept for old callers and ignored);
    use leader_party_warnings to report a leader that does not match it."""
    core.build_character_files(rows)
    updated,added=core.append_character_recruits(source,[r['id'] for r in rows])
    if not promote_id:return updated,added
    row=next((r for r in rows if r['id']==promote_id and r['role']=='国家指導者'),None)
    if row is None:raise ValueError('就任させる国家指導者を一覧から選択してください。')
    suffix=''
    # Replace earlier top-level promotions of this country's characters (one head of state), leaving dates/scopes intact.
    own={r['id'] for r in rows}
    for node in reversed(core.parse_script(updated)):
        if node.key=='promote_character':
            identity=core.node_value(core.find_node(node.children,'character')) if node.value is None else core.node_value(node)
            if identity in own:updated=updated[:node.start].rstrip()+'\n'+updated[node.end:].lstrip('\n')
    suffix+=f'promote_character = {{ character = {row["id"]} ideology = {row["ideology"]} }}\n'
    updated=updated.rstrip()+'\n\n'+suffix
    core.parse_script(updated)
    return updated,added


def stale_characters(root,files,keep):
    """IDs defined in the Mod's copies of these character files that the project no longer has (renamed or deleted)."""
    stale=[]
    for relative in files:
        path=Path(root)/relative
        if relative.startswith('common/characters/') and path.exists():
            try:roots=[n for n in core.parse_script(path.read_text(encoding='utf-8-sig')) if n.key=='characters' and n.value is None]
            except (OSError,ValueError):continue
            stale+=[n.key for outer in roots for n in outer.children if n.key and n.key not in keep]
    # translations of the tool's own character file whose character exists nowhere in the Mod any more
    defined=set(keep)|set(stale)
    for path in (Path(root)/'common'/'characters').glob('*.txt'):
        try:defined|={n.key for outer in core.parse_script(path.read_text(encoding='utf-8-sig')) if outer.key=='characters' and outer.value is None for n in outer.children}
        except (OSError,ValueError):continue
    for relative in files:
        path=Path(root)/relative
        if relative.endswith('studio_characters_l_japanese.yml') and path.exists():
            for line in path.read_text(encoding='utf-8-sig').splitlines()[1:]:
                match=re.match(r'^\s*([^\s:]+):',line)
                if match and match[1] not in defined:stale.append(match[1])
    return list(dict.fromkeys(stale))


def remove_character_references(source,ids):
    """Drop top-level recruit_character / promote_character lines of these characters from a history file."""
    ids=set(ids)
    for node in reversed(core.parse_script(source)):
        if node.key not in ('recruit_character','promote_character'):continue
        identity=core.node_value(core.find_node(node.children,'character')) if node.value is None else core.node_value(node)
        if identity in ids:
            end=node.end+1 if source[node.end:node.end+1]=='\n' else node.end
            source=source[:node.start].rstrip(' \t')+source[end:]
    return source


def merge_character_files(root,files,remove=()):
    """Update generated IDs while retaining unrelated existing characters/translations.
    IDs in `remove` (characters the project no longer has) are deleted together with their translations."""
    result=dict(files);remove=set(remove)
    for relative,new_source in files.items():
        path=Path(root)/relative
        if not path.exists():continue
        source=path.read_text(encoding='utf-8-sig')
        if relative.startswith('common/characters/'):
            roots=[n for n in core.parse_script(source) if n.key=='characters' and n.value is None]
            if len(roots)!=1:raise ValueError(f'{path.name}: charactersブロックを一意に確認できません。')
            outer=roots[0];new=core.find_node(core.parse_script(new_source),'characters')
            definitions={n.key:new_source[n.start:n.end] for n in new.children}
            existing=[n.key for n in outer.children]
            if len(existing)!=len(set(existing)):raise ValueError(f'{path.name}: 既存のキャラクターIDが重複しています。')
            edits=[(n.start,n.end,definitions[n.key]) for n in outer.children if n.key in definitions]
            edits+=[(n.start,n.end,'') for n in outer.children if n.key in remove and n.key not in definitions]
            additions=[text for key,text in definitions.items() if key not in existing]
            if additions:edits.append((outer.end-1,outer.end-1,'\n'+'\n\n'.join(additions)+'\n'))
            for start,end,text in sorted(edits,reverse=True):source=source[:start]+text+source[end:]
            core.parse_script(source);result[relative]=source
        elif path.suffix=='.yml':
            new_lines={re.match(r'^\s*([^\s:]+):',line)[1]:line for line in new_source.splitlines()[1:] if re.match(r'^\s*([^\s:]+):',line)}
            lines=[];written=set()
            for line in source.splitlines():
                match=re.match(r'^\s*([^\s:]+):',line)
                key=match[1] if match else ''
                if key in new_lines:
                    if key not in written:lines.append(new_lines[key]);written.add(key)
                elif key not in remove:lines.append(line)
            lines.extend(line for key,line in new_lines.items() if key not in written)
            result[relative]='\n'.join(lines)+'\n'
    return result


class CharacterEditor(core.CharacterBuilder):
    def __init__(self,parent,studio):
        ttk.Frame.__init__(self,parent);self.studio=studio
        self.items=[];self.editing_id=None;self.variables={};self.field_widgets={};self.visible_indices=[];self.leader_installations={}
        self._loading=False;self._refreshing=False;self._preview_job=None
        self.catalog={'ideologies':[],'traits':{},'names':{},'skipped':[]}
        top=ttk.Frame(self,padding=8);top.pack(fill='x')
        for text,command in [('新規',self.new),('一覧へ追加／更新',self.add),('複製',self.duplicate),('削除',self.remove)]:
            ttk.Button(top,text=text,command=command).pack(side='left',padx=(0,5))
        self.edit_status=tk.StringVar(value='新規キャラクター')
        ttk.Label(top,textvariable=self.edit_status).pack(side='left',padx=8)
        tools=ttk.Frame(self,padding=(8,0,8,6));tools.pack(fill='x')
        ttk.Button(tools,text='既存キャラクターから作成…',command=self.import_template).pack(side='left',padx=(0,5))
        self.catalog_button=ttk.Button(tools,text='本体の候補を読み込む…',command=self.load_catalog);self.catalog_button.pack(side='left')
        split=ttk.PanedWindow(self,orient='horizontal');split.pack(fill='both',expand=True,padx=8)
        left=ttk.Frame(split,width=210);split.add(left,weight=1)
        self.search=tk.StringVar();ttk.Label(left,text='一覧検索（名前・ID・役職）').pack(anchor='w')
        ttk.Entry(left,textvariable=self.search,width=23).pack(fill='x',pady=6)
        lf=ttk.Frame(left);lf.pack(fill='both',expand=True)
        self.listing=tk.Listbox(lf,exportselection=False,width=25);scroll=ttk.Scrollbar(lf,command=self.listing.yview)
        self.listing.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.listing.pack(fill='both',expand=True)
        self.listing.bind('<<ListboxSelect>>',self.select)
        self.list_count=tk.StringVar();ttk.Label(left,textvariable=self.list_count).pack(anchor='w',pady=6)
        right=ttk.Frame(split,padding=(10,0,0,0));split.add(right,weight=3)
        self.summary=tk.StringVar();ttk.Label(right,textvariable=self.summary,style='RemakeCardTitle.TLabel',wraplength=570).pack(anchor='w',pady=(0,8))
        self.pages=ttk.Notebook(right);self.pages.pack(fill='both',expand=True)
        self.page_frames={};self.role_labels={}
        for key,label in [('basic','基本'),('role','役職'),('portrait','肖像・特性'),('deployment','登録・就任・出力')]:
            parent_page=ttk.Frame(self.pages);self.pages.add(parent_page,text=label)
            canvas=tk.Canvas(parent_page,highlightthickness=0);bar=ttk.Scrollbar(parent_page,command=canvas.yview);canvas.configure(yscrollcommand=bar.set)
            bar.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
            form=ttk.Frame(canvas,padding=12);win=canvas.create_window(0,0,window=form,anchor='nw')
            canvas.bind('<Configure>',lambda e,c=canvas,w=win:c.itemconfigure(w,width=e.width));form.bind('<Configure>',lambda _,c=canvas:c.configure(scrollregion=c.bbox('all')))
            self.page_frames[key]=form
            if key=='basic':self.canvas=canvas
        fields=[('basic','name','表示名（日本語）'),('basic','tag','所属国タグ'),('basic','role','役職'),('basic','id','キャラクターID'),('basic','gender','性別'),
                ('role','ideology','指導者イデオロギー（細分類）'),('role','expire','指導者の失効日'),('role','slot','顧問の枠'),('role','cost','顧問の政治力コスト'),
                ('role','skill','軍人の総合スキル（1～10）'),('role','attack_skill','攻撃'),('role','defense_skill','防御'),('role','planning_skill','計画'),('role','logistics_skill','補給'),('role','maneuvering_skill','機動'),('role','coordination_skill','連携'),
                ('portrait','portrait_large','肖像・大（GFX_ID または gfx/…）'),('portrait','portrait_small','肖像・小（任意）'),('portrait','traits','特性ID（空白区切り）')]
        choices={'role':list(core.CHARACTER_ROLES),'gender':['male','female'],'slot':['political_advisor','theorist','army_chief','navy_chief','air_chief','high_command'],
                 'ideology':['conservatism','liberalism','socialism','marxism','leninism','stalinism','nazism','fascism_ideology','despotism','oligarchism']}
        for page,key,label in fields:
            form=self.page_frames[page];head=ttk.Label(form,text=label);head.pack(anchor='w',pady=(9,3));self.role_labels[key]=head
            row=ttk.Frame(form);row.pack(fill='x');var=self.variables[key]=tk.StringVar(value=core.CHARACTER_DEFAULTS[key])
            field=ttk.Combobox(row,textvariable=var,values=choices[key],state='normal' if key=='ideology' else 'readonly') if key in choices else ttk.Entry(row,textvariable=var)
            field.pack(side='left',fill='x',expand=True);self.field_widgets[key]=field
            if key=='id':ttk.Button(row,text='自動作成',command=self.generate_id).pack(side='left',padx=5)
            if key=='traits':ttk.Button(row,text='特性を検索…',command=lambda:core.CharacterTraitDialog(self)).pack(side='left',padx=5)
        form=self.page_frames['portrait'];self.trait_choice=ttk.Combobox(form,values=core.CHARACTER_FALLBACK_TRAITS['国家指導者']);self.trait_choice.pack(fill='x',pady=(10,4))
        ttk.Button(form,text='選んだ特性を追加',command=self.add_trait).pack(anchor='w')
        self.catalog_status=tk.StringVar(value='役職別の候補から特性を選べます。本体を読み込むと日本語名で検索できます。')
        ttk.Label(form,textvariable=self.catalog_status,wraplength=520).pack(anchor='w',pady=10)
        self.validation_status=tk.StringVar();ttk.Label(right,textvariable=self.validation_status,wraplength=580).pack(fill='x',pady=8)
        deploy=self.page_frames['deployment']
        ttk.Label(deploy,text='1. 一覧に登録 → 2. 国家ファイルへ追加',style='RemakeCardTitle.TLabel').pack(anchor='w')
        ttk.Label(deploy,text='「登録のみ」は国家にキャラクターを所属させます。現在の国家指導者を変更するには、一覧の国家指導者を選び「指導者に就任」を使ってください。',wraplength=530).pack(anchor='w',pady=10)
        ttk.Button(deploy,text='国家ファイルへ追加（登録のみ）…',command=self.add_to_country_history,style='RemakePrimary.TButton').pack(fill='x',pady=5)
        ttk.Button(deploy,text='選択した国家指導者を就任させる…',command=lambda:self.install(promote=True)).pack(fill='x',pady=5)
        ttk.Button(deploy,text='定義・翻訳だけをModへ出力…',command=self.export).pack(fill='x',pady=5)
        ttk.Button(deploy,text='出力コードをプレビュー',command=self.preview).pack(fill='x',pady=5)
        self.deployment_status=tk.StringVar(value='まだ国家へ追加していません。所属国タグ・与党・イデオロギーを確認してください。')
        ttk.Label(deploy,textvariable=self.deployment_status,wraplength=530).pack(anchor='w',pady=12)
        ttk.Label(deploy,text='登録先はModの history/countries 内のTXTです。common/countriesの国家色設定とは別のファイルです。新規ゲームで確認してください。',wraplength=530).pack(anchor='w',pady=8)
        bottom=ttk.Frame(self,padding=8);bottom.pack(fill='x')
        ttk.Button(bottom,text='一覧へ追加／更新',command=self.add,style='RemakePrimary.TButton').pack(side='left')
        ttk.Button(bottom,text='登録・就任の操作へ →',command=lambda:self.pages.select(3)).pack(side='right')
        self.search.trace_add('write',lambda *_:self.refresh())
        for var in self.variables.values():var.trace_add('write',lambda *_:self.on_change())
        self.sync_role();self.refresh();self.update_summary()

    def update_summary(self):
        row=self.draft();family=ideology_family(row['ideology']) if row['role']=='国家指導者' else None
        self.summary.set(f'{row["name"] or "新規キャラクター"}  ·  {row["role"]}  ·  {row["tag"]}'+(f'  ·  {family}系' if family else ''))

    def on_change(self):
        super().on_change()
        if hasattr(self,'summary') and self.variables and 'ideology' in self.variables:self.update_summary()

    def sync_role(self):
        super().sync_role()
        if not hasattr(self,'role_labels'):return
        for key in ('ideology','expire','slot','cost','skill','attack_skill','defense_skill','planning_skill','logistics_skill','maneuvering_skill','coordination_skill'):
            widget=self.field_widgets.get(key)
            if widget:
                row=widget.master;label=self.role_labels[key]
                row.pack_forget();label.pack_forget()
        form=self.page_frames['role']
        for key in ('ideology','expire','slot','cost','skill','attack_skill','defense_skill','planning_skill','logistics_skill','maneuvering_skill','coordination_skill'):
            if str(self.field_widgets[key].cget('state'))!='disabled':
                self.role_labels[key].pack(anchor='w',pady=(9,3));self.field_widgets[key].master.pack(fill='x')

    def add_to_country_history(self):return self.install(False)

    def snapshot(self):
        data=super().snapshot();data['leader_installations']=dict(self.leader_installations);return data

    def restore(self,data):
        super().restore(data);self.leader_installations=dict(data.get('leader_installations',{}))

    def add(self):
        result=super().add()
        previous=getattr(self,'replaced_id',None)
        if result and previous:
            for tag,cid in list(self.leader_installations.items()):
                if cid==previous:
                    row=next(r for r in self.items if r['id']==self.editing_id)
                    self.leader_installations.pop(tag)
                    if row['role']=='国家指導者':self.leader_installations[row['tag']]=row['id']
        return result

    def remove(self):
        super().remove()
        ids={r['id'] for r in self.items}
        self.leader_installations={tag:cid for tag,cid in self.leader_installations.items() if cid in ids}

    def install(self,promote=False):
        try:
            if self.is_dirty():
                if not messagebox.askyesno('入力を登録','入力中の内容を一覧に登録して続けますか？',parent=self):return False
                if not self.add():return False
            if not self.items:raise ValueError('キャラクターを一覧へ追加してください。')
            selected=next((r for r in self.items if r['id']==self.editing_id),None)
            if promote and (not selected or selected['role']!='国家指導者'):raise ValueError('一覧から国家指導者を選択してください。')
            tag=(selected or self.items[0])['tag'];roots=core.registered_country_mod_roots(tag)
            initial=roots[0]/'history/countries' if len(roots)==1 else Path.cwd()
            path=filedialog.askopenfilename(title='追加先のModの国家履歴TXTを選択',initialdir=initial,filetypes=[('国家履歴','*.txt')],parent=self)
            if not path:return False
            target=Path(path).resolve();root=target.parent.parent.parent
            if target.parent.name.lower()!='countries' or target.parent.parent.name.lower()!='history':raise ValueError('history/countries 内の国家履歴TXTを選択してください。')
            if (root/'hoi4.exe').exists():raise ValueError('HOI4本体には出力できません。Modを選択してください。')
            match=re.match(r'^([A-Za-z0-9]{3})(?:\s|\.|-)',target.name)
            if not match:raise ValueError('ファイル名から国家タグを確認できません。')
            tag=match[1].upper();rows=[r for r in self.items if r['tag'].upper()==tag]
            if not rows:raise ValueError(f'{tag}に所属するキャラクターがありません。')
            if promote and selected not in rows:raise ValueError('選択した指導者の所属国と保存先が一致しません。')
            doc=next((d for d in self.studio.code_documents.values() if d.get('path') and Path(d['path']).resolve()==target),None)
            if doc and doc.get('dirty'):raise ValueError('国家ファイルはエディターで編集中です。先に保存してください。')
            source=target.read_text(encoding='utf-8-sig')
            updated,added=patch_character_history(source,rows,selected['id'] if promote else None,change_ruling=promote)
            files=core.build_character_files(rows)
            conflicts=core.character_export_conflicts(root,files)
            if conflicts:raise ValueError('別の定義ファイルに同じIDがあります。\n'+'\n'.join(conflicts[:15]))
            files=merge_character_files(root,files)
            explanation=f'国家: {tag}\n保存先: {target}\n登録対象: {len(rows)}人\n'
            if promote:
                explanation+=f'\n現在の国家指導者を {selected["name"]} に設定します。与党は変更しません。\n'
                warnings=leader_party_warnings(selected,politics_in_history(source))
                if warnings:explanation+='\n【確認してください】\n'+'\n'.join('・'+w for w in warnings)+'\n'
            else:explanation+='\n現在の指導者は変更しません。\n'
            if not messagebox.askyesno('国家への反映を確認',explanation+'\n定義・翻訳も保存します。既存ファイルはバックアップします。',parent=self):return False
            for relative,text in files.items():
                p=root/relative;p.parent.mkdir(parents=True,exist_ok=True);core.atomic_write_text(p,text,encoding='utf-8-sig' if p.suffix=='.yml' else 'utf-8',backup=True)
            if updated!=source:core.atomic_write_text(target,updated,backup=True)
            saved=target.read_text(encoding='utf-8-sig')
            if saved!=updated:raise ValueError('保存後の国家履歴を確認できませんでした。')
            if promote:self.leader_installations[tag]=selected['id']
            if doc:
                doc['text'].delete('1.0','end');doc['text'].insert('1.0',saved);doc['text'].edit_modified(False)
                doc.update(disk_bytes=target.read_bytes(),saved_text=saved,dirty=False,encoding='utf-8')
            self.deployment_status.set(f'保存済み: {target}\n登録 {len(rows)}人'+(f' ／ 就任 {selected["name"]}' if promote else ' ／ 指導者の交代なし'))
            self.studio.generate_country_code(show_errors=False)
            self.studio.set_status(self.deployment_status.get())
            messagebox.showinfo('国家への反映完了',self.deployment_status.get()+'\n\nゲームを再起動し、新規ゲームで確認してください。',parent=self)
            return True
        except (ValueError,OSError,UnicodeError) as exc:messagebox.showerror('キャラクターの反映',str(exc),parent=self);return False

    def export(self):
        try:
            if self.is_dirty():
                if not messagebox.askyesno('入力を登録','入力を一覧へ登録して出力しますか？',parent=self):return
                if not self.add():return
            files=self.output();folder=filedialog.askdirectory(title='キャラクターを出力するModフォルダー',parent=self)
            if not folder:return
            root=Path(folder)
            if (root/'hoi4.exe').exists():raise ValueError('HOI4本体ではなくModを選択してください。')
            conflicts=core.character_export_conflicts(root,files)
            if conflicts:raise ValueError('別ファイルに同じキャラクターIDがあります。\n'+'\n'.join(conflicts[:15]))
            files=merge_character_files(root,files)
            if not messagebox.askyesno('定義・翻訳の出力',str(root)+'\n\n定義・翻訳を保存します。国家への登録は「国家ファイルへ追加」から行ってください。既存ファイルはバックアップします。',parent=self):return
            for relative,text in files.items():
                p=root/relative;p.parent.mkdir(parents=True,exist_ok=True);core.atomic_write_text(p,text,encoding='utf-8-sig' if p.suffix=='.yml' else 'utf-8',backup=True)
            self.deployment_status.set('定義・翻訳のみ出力済み。次に国家ファイルへ追加してください。\n'+str(root))
            messagebox.showinfo('出力完了',self.deployment_status.get(),parent=self)
        except (ValueError,OSError,UnicodeError) as exc:messagebox.showerror('出力エラー',str(exc),parent=self)
