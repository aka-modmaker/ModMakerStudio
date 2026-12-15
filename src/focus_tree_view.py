"""Interactive NF graph for the remake. View transforms never alter HOI4 coordinates."""
from __future__ import annotations
import json
import math
import queue
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import tkinter.font as tkfont
import hoi4modstudio as core
from focus_layout import compute_layout, movement_updates


from focus_icons import IconGallery, IconLibrary, IconSettings, default_sources, find_definitions


class FocusTreeView:
    # HOI4's focus grid (interface/nationalfocusview.gui: focus_spacing = { x = 96 y = 130 }) at 1.1x, so a tree looks
    # like the game: cards one column apart overlap as they do there, trees normally use steps of 2.
    GX, GY, CARD_W, CARD_H = 96 * 1.1, 130 * 1.1, 180.0, 86.0
    MIN_ZOOM, MAX_ZOOM = .18, 2.4

    def __init__(self, app):
        self.app, self.canvas = app, app.canvas
        self.zoom, self.offset_x, self.offset_y = 1.0, 150.0, 100.0
        self.selected_ids, self.primary = set(), None
        self.layout = compute_layout([])
        self.unrenderable_ids=set()
        self._signature = None
        self._internal = False
        self._render_job = self._pan_job = None
        self._pan_pending = self._pan_point = None
        self._press = self._drag = self._marquee = None
        self._blocked = False
        self._space = False
        self._node_items, self._edge_items = {}, []
        self._text_items={}
        self._label_job=None
        self.undo_stack, self.redo_stack = [], []
        self.matches, self.match_index = [], -1
        self.last_render_ms = 0.0
        settings = getattr(app, 'settings', {}) if isinstance(getattr(app, 'settings', None), dict) else {}
        self.icon_sources = list(settings['nf_icon_gfx']) if isinstance(settings.get('nf_icon_gfx'), list) else default_sources()
        self.icons_enabled = bool(settings.get('nf_icons', True))
        self._game_root = core.find_hoi4_install()
        self._icon_search, self._icon_lookups = None, set()
        self.icon_library = IconLibrary(self.icon_sources, self.icon_roots())
        self._fonts = {name: tkfont.Font(family='Yu Gothic UI' if name=='title' else 'Segoe UI', size=size, weight='bold' if name=='title' else 'normal') for name,size in (('title',10),('id',8),('badge',8))}
        parent = app.tab_canvas
        self.canvas.pack_forget()
        for child in parent.winfo_children():
            if child is not self.canvas: child.destroy()
        tools = self.toolbar = ttk.Frame(parent, padding=(8,7));tools.pack(fill=tk.X)
        self.query = tk.StringVar()
        ttk.Label(tools,text='NF検索').pack(side=tk.LEFT,padx=(0,6))
        self.search_entry = ttk.Entry(tools,textvariable=self.query,width=23)
        self.search_entry.pack(side=tk.LEFT,fill=tk.X,expand=True)
        self.search_entry.bind('<Return>',lambda _:self.find_next())
        ttk.Button(tools,text='前',width=3,command=lambda:self.find_next(-1)).pack(side=tk.LEFT,padx=(5,2))
        ttk.Button(tools,text='次',width=3,command=self.find_next).pack(side=tk.LEFT,padx=(0,7))
        self.search_count=tk.StringVar(value='');ttk.Label(tools,textvariable=self.search_count,width=9).pack(side=tk.LEFT)
        ttk.Button(tools,text='NFを読込',command=app.import_focus_tree).pack(side=tk.RIGHT,padx=(6,0))
        ttk.Button(tools,text='全体を表示',command=self.fit_all).pack(side=tk.RIGHT,padx=(6,0))
        if hasattr(app,'show_nf_balance'):ttk.Button(tools,text='バランス分析',command=app.show_nf_balance).pack(side=tk.RIGHT,padx=(6,0))
        tools2=ttk.Frame(parent,padding=(8,0,8,7));tools2.pack(fill=tk.X)
        ttk.Button(tools2,text='選択へ移動',command=self.fit_selection).pack(side=tk.LEFT)
        ttk.Button(tools2,text='−',width=3,command=lambda:self.zoom_at(.8)).pack(side=tk.LEFT,padx=(8,2))
        self.zoom_text=tk.StringVar(value='100%')
        ttk.Button(tools2,textvariable=self.zoom_text,width=6,command=self.reset_view).pack(side=tk.LEFT,padx=2)
        ttk.Button(tools2,text='＋',width=3,command=lambda:self.zoom_at(1.25)).pack(side=tk.LEFT,padx=(2,8))
        self.undo_button=ttk.Button(tools2,text='移動を戻す',command=self.undo);self.undo_button.pack(side=tk.LEFT,padx=2)
        self.redo_button=ttk.Button(tools2,text='やり直す',command=self.redo);self.redo_button.pack(side=tk.LEFT,padx=2)
        self.snap=tk.BooleanVar(value=True);self.show_relative=tk.BooleanVar(value=False)
        ttk.Checkbutton(tools2,text='吸着',variable=self.snap).pack(side=tk.RIGHT,padx=4)
        ttk.Button(tools2,text='アイコン設定…',command=self.show_icon_settings).pack(side=tk.RIGHT,padx=4)
        ttk.Button(tools2,text='アイコン一覧',command=self.show_icon_gallery).pack(side=tk.RIGHT,padx=4)
        ttk.Checkbutton(tools2,text='配置線',variable=self.show_relative,command=self.request_render).pack(side=tk.RIGHT,padx=4)
        self.show_ai=tk.BooleanVar(value=False)
        ttk.Checkbutton(tools2,text='AIルート',variable=self.show_ai,command=self.request_render).pack(side=tk.RIGHT,padx=4)
        bottom=ttk.Frame(parent,padding=(8,6));bottom.pack(side=tk.BOTTOM,fill=tk.X)
        self.summary=tk.StringVar();self.details=tk.StringVar()
        ttk.Label(bottom,textvariable=self.summary).pack(anchor='w')
        ttk.Label(bottom,text='実線：必須前提　破線：OR候補　赤線：排他　点線：配置基準',font=('Yu Gothic UI',8)).pack(anchor='w',pady=(3,0))
        ttk.Label(bottom,text='ダブルクリック／F2：名前を変更　Ctrl+ドラッグ：前提の線を引く（もう一度で外す）　Alt+ドラッグ：排他　右クリック：子NFの追加・削除',font=('Yu Gothic UI',8)).pack(anchor='w',pady=(2,0))
        self.detail_label=ttk.Label(bottom,textvariable=self.details,wraplength=640)
        self.detail_label.pack(anchor='w',pady=(3,0))
        self.canvas.pack(fill=tk.BOTH,expand=True,padx=6)
        self.canvas.configure(highlightthickness=0,bd=0,scrollregion=())
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
        self.minimap=tk.Canvas(self.canvas,width=154,height=106,highlightthickness=1,bd=0)
        self.minimap.place(relx=1,rely=1,anchor='se',x=-12,y=-12)
        self.minimap.bind('<Button-1>',self.minimap_click)
        self.canvas.bind('<Configure>',self.on_resize)
        self.canvas.bind('<ButtonPress-1>',self.on_press)
        self.canvas.bind('<B1-Motion>',self.on_drag)
        self.canvas.bind('<ButtonRelease-1>',self.on_release)
        self.canvas.bind('<Double-Button-1>',self.on_double)
        for button in (2,3):
            self.canvas.bind(f'<ButtonPress-{button}>',self.pan_start)
            self.canvas.bind(f'<B{button}-Motion>',self.pan_motion)
            self.canvas.bind(f'<ButtonRelease-{button}>',self.pan_end)
        self.canvas.bind('<MouseWheel>',self.on_wheel)
        self.canvas.bind('<Button-4>',lambda e:self.zoom_at(1.12,e.x,e.y))
        self.canvas.bind('<Button-5>',lambda e:self.zoom_at(1/1.12,e.x,e.y))
        self.canvas.bind('<KeyPress-space>',self.space_down)
        self.canvas.bind('<KeyRelease-space>',self.space_up)
        self.canvas.bind('<FocusOut>',lambda _:self.space_up())
        self.canvas.bind('<Escape>',self.cancel_interaction)
        self.canvas.bind('<Control-z>',lambda _:self.undo())
        self.canvas.bind('<Control-y>',lambda _:self.redo())
        self.canvas.bind('<Key-f>',lambda _:self.fit_all())
        self.canvas.bind('<Delete>',lambda _:self.block_delete())
        self.query.trace_add('write',lambda *_:self.search_changed())
        # Rename in place, draw links by dragging, right-click menu (replaces the plain mouse bindings above).
        from focus_tree_edit import TreeDirectEdit
        self.direct=TreeDirectEdit(self)
        self.sync_model()

    def palette(self):
        c=getattr(self.app,'colors',{})
        light=getattr(self.app,'remake_light',False)
        return dict(bg=c.get('root','#0e1518'),card=c.get('panel','#182226'),text=c.get('text','#e7efeb'),muted=c.get('muted','#9caea5'),accent=c.get('accent','#a9e2bf'),selected=c.get('select','#29483d'),border=c.get('border','#2a3a3c'),grid='#dbe4df' if light else '#1d2c30',required='#368768' if light else '#75b99e',alternative='#a77712' if light else '#d7b66b',exclusive='#b4555b' if light else '#d48389',shadow='#dce3df' if light else '#080e11')

    def sync_model(self):
        signature=json.dumps(self.app.focuses,ensure_ascii=False,sort_keys=True)
        if signature != self._signature:
            if self._signature is not None and not self._internal:
                self.undo_stack.clear();self.redo_stack.clear()
            self._signature=signature
            self.layout=compute_layout(self.app.focuses)
            self.unrenderable_ids={nid for nid,(x,y) in self.layout.positions.items() if abs(x)>1000000 or abs(y)>1000000}
            self.layout.errors.extend(f'{nid}: 座標が表示範囲を超えています。入力値を確認してください。' for nid in sorted(self.unrenderable_ids))
            self.selected_ids.intersection_update(self.layout.nodes)
            if self.primary not in self.layout.nodes:self.primary=None
            self.search_changed(render=False)
            self.request_render()
        self.update_info()

    def request_render(self):
        if self._render_job is None:self._render_job=self.app.after(16,self.render)

    def flush_render(self):
        if self._render_job is not None:
            self.app.after_cancel(self._render_job);self._render_job=None
            self.render()

    def world_to_screen(self,x,y):return self.offset_x+x*self.GX*self.zoom,self.offset_y+y*self.GY*self.zoom
    def screen_to_world(self,x,y):return (x-self.offset_x)/(self.GX*self.zoom),(y-self.offset_y)/(self.GY*self.zoom)

    def update_view_state(self):
        self.app.map_zoom,self.app.map_offset_x,self.app.map_offset_y=self.zoom,self.offset_x,self.offset_y
        self.zoom_text.set(f'{self.zoom*100:.0f}%')
        self.update_info()

    def on_resize(self,event):
        self.detail_label.configure(wraplength=max(260,event.width-20))
        self.request_render()

    def render(self):
        self._render_job=None
        start=time.perf_counter();c=self.canvas;p=self.palette()
        c.configure(bg=p['bg'])
        c.delete('scene');c.delete('empty')
        self._node_items={};self._edge_items=[];self._text_items={}
        self.draw_grid()
        if not self.layout.nodes or len(self.unrenderable_ids)==len(self.layout.nodes):
            x,y=max(220,c.winfo_width()/2),max(150,c.winfo_height()/2)
            c.create_text(x,y-25,text='NFツリーを作成しましょう' if not self.layout.nodes else '表示可能な配置がありません',font=('Yu Gothic UI',18,'bold'),fill=p['text'],tags='empty')
            c.create_text(x,y+18,text='左の入力欄でNFを追加するか、「NFを読込」から既存ツリーを開いてください。' if not self.layout.nodes else 'NFの座標を確認してください。配置は変更していません。',width=max(280,c.winfo_width()-80),font=('Yu Gothic UI',10),fill=p['muted'],tags='empty')
            self.minimap.place_forget();self.update_info();return
        self.minimap.place(relx=1,rely=1,anchor='se',x=-12,y=-12)
        positions=self.screen_positions()
        for edge in self.layout.edges:
            if edge.source not in positions or edge.target not in positions:continue
            if edge.kind=='relative' and not self.show_relative.get():continue
            points=self.edge_points(edge,positions)
            color=p[edge.kind] if edge.kind in p else p['border']
            dash=(6,4) if edge.kind in ('alternative','exclusive') else (2,5) if edge.kind=='relative' else ()
            item=c.create_line(*points,fill=color,width=1.5,dash=dash,arrow=tk.LAST if edge.kind in ('required','alternative') else tk.NONE,arrowshape=(7,9,3),joinstyle=tk.ROUND,tags=('scene','edge',f'edge_{edge.kind}'))
            self._edge_items.append((edge,item))
        self.update_fonts()
        ai_scores={}
        if self.show_ai.get():
            # Estimated chance that the AI reaches each focus (see ai_editor.route_scores).
            from ai_editor import app_scores
            ai_scores=app_scores(self.app)
        for nid,nf in self.layout.nodes.items():
            if nid not in positions:continue
            cx,cy=positions[nid];w,h=self.CARD_W*self.zoom,self.CARD_H*self.zoom
            x1,y1,x2,y2=cx-w/2,cy-h/2,cx+w/2,cy+h/2
            tag='node:'+nid;tags=('scene','nf_node',tag)
            c.create_rectangle(x1+3*self.zoom,y1+4*self.zoom,x2+3*self.zoom,y2+4*self.zoom,fill=p['shadow'],outline='',tags=tags)
            border=c.create_rectangle(x1,y1,x2,y2,fill=p['selected'] if nid in self.selected_ids else p['card'],outline=p['accent'] if nid in self.selected_ids else p['alternative'] if nid in self.matches else p['border'],width=2 if nid in self.selected_ids or nid in self.matches else 1,tags=tags)
            c.create_rectangle(x1,y1,x1+3*self.zoom,y2,fill=p['accent'] if nid in self.selected_ids else p['required'],outline='',tags=tags)
            inset=self.text_inset(nf)*self.zoom
            title=self.wrap_title(nf.get('name') or nid, max(30,w-22*self.zoom-inset))
            title_item=c.create_text(x1+12*self.zoom+inset,y1+10*self.zoom,text=title,font=self._fonts['title'],fill=p['text'],anchor='nw',tags=tags+('node_title',))
            label=self.ellipsise(nid,max(30,w-22*self.zoom-inset),self._fonts['id'])
            id_item=c.create_text(x1+12*self.zoom+inset,y2-30*self.zoom,text=label,font=self._fonts['id'],fill=p['muted'],anchor='nw',tags=tags+('node_id',))
            c.create_text(x1+12*self.zoom+inset,y2-12*self.zoom,text='コスト '+str(nf.get('cost','10')),font=self._fonts['badge'],fill=p['accent'],anchor='w',tags=tags+('node_badge',))
            score=ai_scores.get(nid)
            if score:
                badge=f"AI {score['reach']*100:.0f}%"+('＊' if score['conditional'] else '')
                colour='#2e9e5b' if score['reach']>=.6 else '#c98a1b' if score['reach']>=.2 else '#c0504d'
            else:
                weight='AI対象外' if nf.get('ai_never') else 'AI×'+str(nf['ai_factor']) if nf.get('ai_factor') else ''
                badge=' '.join(label for label in (weight,'条件あり' if nf.get('available') or nf.get('independent_only') else '') if label)
                colour=p['muted']
            if badge:
                c.create_text(x2-10*self.zoom,y2-12*self.zoom,text=badge,font=self._fonts['badge'],fill=colour,anchor='e',tags=tags+('node_badge',))
            self._node_items[nid]=border
            self._text_items[nid]=(title_item,id_item)
        self.apply_detail_level();self.draw_icons();self.draw_minimap();self.update_info()
        self.last_render_ms=(time.perf_counter()-start)*1000
        self.resolve_missing_icons()

    def ellipsise(self,text,width,font):
        text=str(text).replace('\n',' ')
        if font.measure(text)<=width:return text
        lo,hi=0,len(text)
        while lo<hi:
            mid=(lo+hi+1)//2
            if font.measure(text[:mid]+'…')<=width:lo=mid
            else:hi=mid-1
        return text[:lo]+'…'

    def wrap_title(self,text,width):
        text=str(text).replace('\n',' ');font=self._fonts['title']
        if font.measure(text)<=width:return text
        first='';i=0
        while i<len(text) and font.measure(first+text[i])<=width:first+=text[i];i+=1
        return first+'\n'+self.ellipsise(text[i:],width,font)

    def update_fonts(self):
        for name,base in (('title',10),('id',8),('badge',8)):self._fonts[name].configure(size=max(7,round(base*self.zoom)))

    def apply_detail_level(self):
        for tag,threshold in (('node_title',.35),('node_id',.72),('node_badge',.85)):
            self.canvas.itemconfigure(tag,state='normal' if self.zoom>=threshold else 'hidden')

    def schedule_labels(self):
        if self._label_job is not None:self.app.after_cancel(self._label_job)
        self._label_job=self.app.after(90,self.refresh_labels)

    def refresh_labels(self):
        self._label_job=None
        canvas_w,canvas_h=self.canvas.winfo_width(),self.canvas.winfo_height()
        for nid,(title_item,id_item) in self._text_items.items():
            if nid not in self.layout.nodes:continue
            x,y=self.world_to_screen(*self.layout.positions[nid])
            if x < -self.CARD_W or x > canvas_w+self.CARD_W or y < -self.CARD_H or y > canvas_h+self.CARD_H:continue
            nf=self.layout.nodes[nid]
            width=max(30,(self.CARD_W-22-self.text_inset(nf))*self.zoom)
            self.canvas.itemconfigure(title_item,text=self.wrap_title(nf.get('name') or nid,width))
            self.canvas.itemconfigure(id_item,text=self.ellipsise(nid,width,self._fonts['id']))
        self.draw_icons()

    # --- NF icons -----------------------------------------------------------------------------

    ICON_BOX = 52.0

    def has_icon(self, nf):
        return self.icons_enabled and bool(self.icon_sources) and nf.get('icon', '') in self.icon_library.index()

    def text_inset(self, nf):
        """Unzoomed space the icon takes at the left of the card."""
        return self.ICON_BOX + 4 if self.has_icon(nf) else 0

    def draw_icons(self):
        """Draw icons only for cards on screen; textures are decoded on first use and cached."""
        c = self.canvas
        c.delete('node_icon')
        if not self.icons_enabled or not self.icon_sources or self.zoom < .3 or not self.layout.nodes:
            return
        width, height = c.winfo_width(), c.winfo_height()
        box = self.ICON_BOX * self.zoom
        for nid, (cx, cy) in self.screen_positions().items():
            if cx < -self.CARD_W * self.zoom or cx > width + self.CARD_W * self.zoom or cy < -self.CARD_H * self.zoom or cy > height + self.CARD_H * self.zoom:
                continue
            nf = self.layout.nodes[nid]
            if not self.has_icon(nf):
                continue
            image = self.icon_library.image(nf['icon'], box, c)
            if image is not None:
                x1 = cx - self.CARD_W * self.zoom / 2
                c.create_image(x1 + 9 * self.zoom + box / 2, cy, image=image, tags=('scene', 'node_icon', 'node:' + nid))
        c.tag_raise('node_icon')

    def icon_roots(self):
        """Folders whose `interface/*.gfx` and textures count: the open Mod first, then the game."""
        return [str(root) for root in (getattr(self.app, 'workspace_root', None), self._game_root) if root]

    def add_icon_source(self, gfx):
        """Add one .gfx to the icon files (used by the /icon picker and the automatic lookup)."""
        gfx = str(Path(gfx))
        if gfx in self.icon_sources:
            return False
        self.set_icon_settings(self.icon_sources + [gfx], self.icons_enabled)
        return True

    def resolve_missing_icons(self):
        """Icons the tree uses but the listed files do not define: find their .gfx in the Mod and the
        game once, in the background, and add those files. An empty file list means "no icons"."""
        if not self.icons_enabled or not self.icon_sources or self._icon_search is not None:
            return
        roots = self.icon_roots()
        self.icon_library.configure(self.icon_sources, roots)
        known = self.icon_library.index()
        missing = {(nf.get('icon', ''), tuple(roots)) for nf in self.layout.nodes.values() if nf.get('icon') and nf['icon'] not in known} - self._icon_lookups
        if not missing or not roots:
            return
        self._icon_lookups |= missing
        results = self._icon_search = queue.Queue()
        names = {name for name, _ in missing}
        def work():
            try:
                results.put(find_definitions(reversed(roots), names))
            except Exception:
                results.put({})
        threading.Thread(target=work, daemon=True).start()
        self.app.after(150, self._collect_icon_search)

    def _collect_icon_search(self):
        results = self._icon_search
        if results is None:
            return
        try:
            found = results.get_nowait()
        except queue.Empty:
            self.app.after(150, self._collect_icon_search)
            return
        self._icon_search = None
        new = [path for path in dict.fromkeys(found.values()) if path not in self.icon_sources]
        if new and self.icon_sources:
            self.set_icon_settings(self.icon_sources + new, self.icons_enabled)
            self.app.set_status('NFアイコンの定義を見つけて追加しました: ' + '、'.join(Path(path).name for path in new))
        else:
            self.resolve_missing_icons()

    def set_icon_settings(self, sources, enabled):
        self.icon_sources, self.icons_enabled = list(sources), bool(enabled)
        self.icon_library.configure(self.icon_sources, self.icon_roots())
        gallery = getattr(self, 'icon_gallery', None)
        if gallery is not None and gallery.winfo_exists():
            gallery.filter()
        settings = getattr(self.app, 'settings', None)
        if isinstance(settings, dict):
            settings['nf_icon_gfx'], settings['nf_icons'] = self.icon_sources, self.icons_enabled
            try:
                import remake_support
                remake_support.save_settings(settings)
            except (ImportError, OSError):
                pass
        self.request_render()

    def show_icon_gallery(self):
        previous = getattr(self, 'icon_gallery', None)
        if previous is not None and previous.winfo_exists():
            previous.filter(); previous.lift(); return previous
        self.icon_gallery = IconGallery(self.app, self)
        return self.icon_gallery

    def show_icon_settings(self):
        previous = getattr(self, 'icon_window', None)
        if previous is not None and previous.winfo_exists():
            previous.lift(); return previous
        self.icon_window = IconSettings(self.app, self)
        return self.icon_window

    def draw_grid(self):
        c=self.canvas;c.delete('grid');p=self.palette();w,h=c.winfo_width(),c.winfo_height()
        for step,axis in ((self.GX*self.zoom,'x'),(self.GY*self.zoom,'y')):
            while step<36:step*=2
            offset=(self.offset_x if axis=='x' else self.offset_y)%step
            value=offset
            while value< (w if axis=='x' else h):
                c.create_line(value,0,value,h,fill=p['grid'],tags='grid') if axis=='x' else c.create_line(0,value,w,value,fill=p['grid'],tags='grid')
                value+=step
        c.tag_lower('grid')

    def screen_positions(self,drag_delta=None):
        affected=self._drag['affected'] if self._drag and drag_delta else set()
        dx,dy=drag_delta or (0,0)
        return {nid:self.world_to_screen(x+(dx if nid in affected else 0),y+(dy if nid in affected else 0)) for nid,(x,y) in self.layout.positions.items() if nid not in self.unrenderable_ids}

    def edge_points(self,edge,positions):
        ax,ay=positions[edge.source];bx,by=positions[edge.target]
        half_w,half_h=self.CARD_W*self.zoom/2,self.CARD_H*self.zoom/2
        if edge.kind=='exclusive' or abs(by-ay)<half_h:
            direction=1 if bx>=ax else -1
            x1,y1=ax+direction*half_w,ay;x2,y2=bx-direction*half_w,by
            middle=(x1+x2)/2
            return x1,y1,middle,y1,middle,y2,x2,y2
        direction=1 if by>ay else -1
        y1,y2=ay+direction*half_h,by-direction*half_h
        middle=(y1+y2)/2
        return ax,y1,ax,middle,bx,middle,bx,y2

    def hit_node(self,x,y):
        for item in reversed(self.canvas.find_overlapping(x-2,y-2,x+2,y+2)):
            for tag in self.canvas.gettags(item):
                if tag.startswith('node:'):return tag[5:]
        return None

    def select_node(self,nid,additive=False,toggle=False,edit=True):
        if nid not in self.layout.nodes:return False
        if edit and nid!=self.app.editing_nf_id:
            if self.app.is_code_edited and self.app.nf_form_snapshot()!=getattr(self.app,'_nf_form_baseline',{}):
                messagebox.showinfo('手動編集コードを保護','入力中のNFと手動編集コードがあります。コードを保存してからNFの登録・切替を行ってください。',parent=self.app)
                return False
            if self.app.load_selected_to_form(nid) is not True:return False
            if nid not in self.layout.nodes and self.app.editing_nf_id in self.layout.nodes:nid=self.app.editing_nf_id
        if not additive:self.selected_ids={nid}
        elif toggle and nid in self.selected_ids:self.selected_ids.remove(nid)
        else:self.selected_ids.add(nid)
        self.primary=nid if nid in self.selected_ids else next(iter(sorted(self.selected_ids)),None)
        self.paint_selection();self.update_info();return True

    def paint_selection(self):
        p=self.palette()
        for nid,item in self._node_items.items():
            self.canvas.itemconfigure(item,fill=p['selected'] if nid in self.selected_ids else p['card'],outline=p['accent'] if nid in self.selected_ids else p['alternative'] if nid in self.matches else p['border'],width=2 if nid in self.selected_ids or nid in self.matches else 1)
        self.draw_minimap()

    def on_press(self,event):
        self.canvas.focus_set();self._blocked=False
        self._press=self._drag=self._marquee=None
        if self._space:self.pan_start(event);return 'break'
        self.flush_render();nid=self.hit_node(event.x,event.y)
        shift=bool(event.state & 0x1)
        if nid:
            if shift:
                self.select_node(nid,additive=True,toggle=True,edit=False)
                if nid not in self.selected_ids:return 'break'
            elif nid in self.selected_ids and len(self.selected_ids)>1:
                self.primary=nid
            elif not self.select_node(nid):return 'break'
            self._press=(event.x,event.y,nid)
        elif shift:
            self._marquee=(event.x,event.y)
            self.canvas.create_rectangle(event.x,event.y,event.x,event.y,outline=self.palette()['accent'],dash=(4,3),tags='marquee')
        else:self.pan_start(event)
        return 'break'

    def prepare_drag(self):
        if self.app.is_code_edited:
            messagebox.showinfo('手動編集コードを保護','NFコードが手動編集されています。位置を変更するには、先にそのコードを保存してツリーとして読み込み直すか、生成コード画面で再生成してください。',parent=self.app)
            return False
        if self.app.nf_form_snapshot()!=getattr(self.app,'_nf_form_baseline',{}):
            previous=self.primary
            if self.primary is None or self.app.load_selected_to_form(self.primary) is not True:return False
            if self.app.editing_nf_id!=previous:
                self.selected_ids.discard(previous);self.selected_ids.add(self.app.editing_nf_id);self.primary=self.app.editing_nf_id
        self.sync_model();self.flush_render()
        if not self.selected_ids:return False
        self._drag=dict(affected=self.layout.affected(self.selected_ids),delta=(0,0),before={nid:(str(self.layout.nodes[nid].get('x','0')),str(self.layout.nodes[nid].get('y','0'))) for nid in self.layout.move_roots(self.selected_ids)})
        for nid in self._drag['affected']:self.canvas.addtag_withtag('moving','node:'+nid)
        return True

    def on_drag(self,event):
        if self._pan_point is not None:self.pan_motion(event);return 'break'
        if self._marquee:
            self.canvas.coords('marquee',*self._marquee,event.x,event.y);return 'break'
        if self._press is None or self._blocked:return 'break'
        x,y,nid=self._press
        if self._drag is None:
            if math.hypot(event.x-x,event.y-y)<4:return 'break'
            if not self.prepare_drag():self._blocked=True;self._press=None;return 'break'
        dx,dy=(event.x-x)/(self.GX*self.zoom),(event.y-y)/(self.GY*self.zoom)
        if self.snap.get():dx,dy=round(dx),round(dy)
        oldx,oldy=self._drag['delta'];self._drag['delta']=(dx,dy)
        self.canvas.move('moving',(dx-oldx)*self.GX*self.zoom,(dy-oldy)*self.GY*self.zoom)
        positions=self.screen_positions((dx,dy))
        for edge,item in self._edge_items:
            if edge.source in self._drag['affected'] or edge.target in self._drag['affected']:self.canvas.coords(item,*self.edge_points(edge,positions))
        return 'break'

    def on_release(self,event):
        if self._press is not None and not self._blocked:self.on_drag(event)
        if self._pan_point is not None:self.pan_end(event)
        elif self._marquee:
            x1,y1=self._marquee;x2,y2=event.x,event.y
            for nid,(x,y) in self.screen_positions().items():
                if min(x1,x2)<=x<=max(x1,x2) and min(y1,y2)<=y<=max(y1,y2):self.selected_ids.add(nid)
            self.primary=next(iter(sorted(self.selected_ids)),None)
            self._marquee=None;self.canvas.delete('marquee');self.paint_selection();self.update_info()
        elif self._drag:
            delta=self._drag['delta'];before=self._drag['before']
            updates=movement_updates(self.layout,self.selected_ids,*delta)
            self._drag=None;self.canvas.dtag('moving','moving')
            if updates:
                self.apply_positions(updates)
                after={nid:(self.layout.nodes[nid]['x'],self.layout.nodes[nid]['y']) for nid in updates}
                self.undo_stack.append((before,after));self.undo_stack=self.undo_stack[-60:];self.redo_stack.clear()
                self.app.set_status(f'{len(updates)}件のNFの配置を変更しました。相対指定の子孫も追従します。')
            self.request_render();self.update_info()
        self._press=None;self._blocked=False
        return 'break'

    def on_double(self,event):
        nid=self.hit_node(event.x,event.y)
        if nid:self.select_node(nid,edit=True)
        return 'break'

    def apply_positions(self,values):
        self._internal=True
        try:
            targets={}
            for nf in self.app.focuses:targets.setdefault(nf['id'],nf)
            for nid,(x,y) in values.items():
                if nid in targets:targets[nid]['x'],targets[nid]['y']=x,y
            if self.app.editing_nf_id in values:
                x,y=values[self.app.editing_nf_id]
                self.app._set_entry_value(self.app.spn_x,x);self.app._set_entry_value(self.app.spn_y,y)
                self.app._nf_form_baseline=self.app.nf_form_snapshot()
            self.app.update_outputs(force_rebuild=False)
            self.sync_model()
        finally:self._internal=False

    def history_guard(self):
        if self.app.is_code_edited:
            messagebox.showinfo('手動編集コードを保護','手動編集されたNFコードがあるため、配置の変更を停止しています。',parent=self.app);return False
        if self.app.nf_form_snapshot()!=getattr(self.app,'_nf_form_baseline',{}):
            current=self.app.editing_nf_id
            if current and self.app.load_selected_to_form(current) is True:return True
            if not current and self.app._confirm_nf_form():self.app.clear_nf_form(confirm=False);return True
            return False
        return True

    def undo(self):
        if not self.undo_stack or not self.history_guard():return 'break'
        if not self.undo_stack:return 'break'
        before,after=self.undo_stack.pop();self.apply_positions(before);self.redo_stack.append((before,after));self.request_render();self.update_info();return 'break'

    def redo(self):
        if not self.redo_stack or not self.history_guard():return 'break'
        if not self.redo_stack:return 'break'
        before,after=self.redo_stack.pop();self.apply_positions(after);self.undo_stack.append((before,after));self.request_render();self.update_info();return 'break'

    def cancel_interaction(self,event=None):
        if self._pan_job:self.app.after_cancel(self._pan_job);self._pan_job=None
        self._drag=self._press=self._marquee=self._pan_point=self._pan_pending=None
        self.canvas.delete('marquee');self.canvas.dtag('moving','moving');self.canvas.configure(cursor='')
        self.request_render();return 'break'

    def space_down(self,event=None):self._space=True;self.canvas.configure(cursor='fleur');return 'break'
    def space_up(self,event=None):self._space=False;self.canvas.configure(cursor='');return 'break'
    def block_delete(self):self.app.set_status('削除はNF一覧または左の編集フォームから行ってください。');return 'break'

    def pan_start(self,event):
        if self._drag:self.cancel_interaction()
        self.flush_render();self.canvas.focus_set();self._pan_point=(event.x,event.y);self._pan_pending=None
        self.canvas.configure(cursor='fleur');return 'break'

    def pan_motion(self,event):
        self._pan_pending=(event.x,event.y)
        if self._pan_job is None:self._pan_job=self.app.after(16,self.flush_pan)
        return 'break'

    def flush_pan(self):
        self._pan_job=None
        if self._pan_pending is None or self._pan_point is None:return
        x,y=self._pan_pending;px,py=self._pan_point;dx,dy=x-px,y-py
        self._pan_point=(x,y);self._pan_pending=None
        self.offset_x+=dx;self.offset_y+=dy;self.canvas.move('scene',dx,dy)
        self.draw_grid();self.draw_minimap();self.update_view_state()

    def pan_end(self,event=None):
        if event is not None and self._pan_point is not None:self._pan_pending=(event.x,event.y)
        if self._pan_job:self.app.after_cancel(self._pan_job);self._pan_job=None
        self.flush_pan();self._pan_point=self._pan_pending=None;self.canvas.configure(cursor='');self.schedule_labels();return 'break'

    def on_wheel(self,event):
        if self._drag or self._marquee:return 'break'
        delta=max(-3,min(3,event.delta/120))
        return self.zoom_at(1.14**delta,event.x,event.y)

    def zoom_at(self,factor,x=None,y=None):
        if self._drag or self._marquee:return 'break'
        if not math.isfinite(factor) or factor<=0:return 'break'
        self.pan_end();self.flush_render()
        x=self.canvas.winfo_width()/2 if x is None else x;y=self.canvas.winfo_height()/2 if y is None else y
        new=max(self.MIN_ZOOM,min(self.MAX_ZOOM,self.zoom*factor));ratio=new/self.zoom
        self.offset_x=x+(self.offset_x-x)*ratio;self.offset_y=y+(self.offset_y-y)*ratio;self.zoom=new
        self.canvas.scale('scene',x,y,ratio,ratio)
        self.update_fonts();self.apply_detail_level();self.draw_grid();self.draw_minimap();self.update_view_state();self.schedule_labels()
        return 'break'

    def reset_view(self):
        self.cancel_interaction();self.zoom=1.0;self.offset_x=150.0;self.offset_y=100.0
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
        self.update_view_state();self.request_render();return 'break'

    def fit_nodes(self,ids):
        points=[self.layout.positions[nid] for nid in ids if nid in self.layout.positions and nid not in self.unrenderable_ids]
        if not points:return 'break'
        self.cancel_interaction()
        minx,maxx=min(x for x,y in points),max(x for x,y in points);miny,maxy=min(y for x,y in points),max(y for x,y in points)
        w=max(100,self.canvas.winfo_width()-100);h=max(100,self.canvas.winfo_height()-100)
        self.zoom=max(self.MIN_ZOOM,min(self.MAX_ZOOM,w/((maxx-minx)*self.GX+self.CARD_W),h/((maxy-miny)*self.GY+self.CARD_H),1.15))
        self.offset_x=self.canvas.winfo_width()/2-(minx+maxx)*self.GX*self.zoom/2
        self.offset_y=self.canvas.winfo_height()/2-(miny+maxy)*self.GY*self.zoom/2
        self.update_view_state();self.request_render();return 'break'

    def fit_all(self):self.sync_model();return self.fit_nodes(self.layout.nodes)
    def fit_selection(self):return self.fit_nodes(self.selected_ids or ([self.app.editing_nf_id] if self.app.editing_nf_id else []))

    def search_changed(self,render=True):
        query=self.query.get().casefold().strip()
        self.matches=[nid for nid,nf in self.layout.nodes.items() if query and query in (nid+' '+str(nf.get('name',''))).casefold()]
        self.match_index=-1
        self.search_count.set(f'{len(self.matches)}件' if query else '')
        if render:self.paint_selection()

    def find_next(self,direction=1):
        if not self.matches:return 'break'
        next_index=(self.match_index+direction)%len(self.matches);nid=self.matches[next_index]
        if self.select_node(nid):
            self.match_index=next_index;self.search_count.set(f'{next_index+1}/{len(self.matches)}')
            self.fit_nodes([nid])
        return 'break'

    def update_info(self):
        self.undo_button.configure(state='normal' if self.undo_stack else 'disabled')
        self.redo_button.configure(state='normal' if self.redo_stack else 'disabled')
        note=f' ｜ 参照・配置を要確認 {len(self.layout.errors)}件' if self.layout.errors else ''
        if self.app.is_code_edited:note+=' ｜ 手動コード保護中（配置変更を停止）'
        self.summary.set(f'NF {len(self.layout.nodes)}件 ｜ 選択 {len(self.selected_ids)}件 ｜ {self.zoom*100:.0f}%'+note)
        if self.primary in self.layout.nodes:
            nf=self.layout.nodes[self.primary]
            try:groups=core.focus_prerequisite_groups(nf)
            except (ValueError,TypeError,KeyError,AttributeError):groups=[]
            requires=' ＆ '.join(('('+ ' / '.join(g)+')') if len(g)>1 else g[0] for g in groups) or 'なし'
            self.details.set(self.primary+' ｜ 前提: '+requires)
        else:self.details.set('クリック：選択・編集　Shift+クリック／Shift+範囲：複数選択　空白・右ドラッグ：移動　ホイール：拡大縮小')

    def draw_minimap(self):
        c=self.minimap;p=self.palette()
        key=(self._signature,p['bg'],p['border'],p['accent'],tuple(sorted(self.selected_ids)))
        if key!=getattr(self,'_mini_key',None):
            c.configure(bg=p['bg'],highlightbackground=p['border']);c.delete('all')
            points=[point for nid,point in self.layout.positions.items() if nid not in self.unrenderable_ids]
            if not points:
                self._mini_transform=None
                return
            minx=min(x*self.GX-self.CARD_W/2 for x,y in points);maxx=max(x*self.GX+self.CARD_W/2 for x,y in points)
            miny=min(y*self.GY-self.CARD_H/2 for x,y in points);maxy=max(y*self.GY+self.CARD_H/2 for x,y in points)
            scale=min(138/max(1,maxx-minx),78/max(1,maxy-miny))
            ox=8+(138-(maxx-minx)*scale)/2-minx*scale
            oy=22+(78-(maxy-miny)*scale)/2-miny*scale
            self._mini_transform=(scale,ox,oy)
            c.create_text(8,9,text='NAVIGATOR',fill=p['muted'],font=('Segoe UI',7),anchor='w')
            for nid,(x,y) in self.layout.positions.items():
                if nid in self.unrenderable_ids:continue
                cx,cy=x*self.GX*scale+ox,y*self.GY*scale+oy
                c.create_rectangle(cx-2,cy-1,cx+2,cy+1,outline='',fill=p['accent'] if nid in self.selected_ids else p['required'])
            self._mini_viewport=c.create_rectangle(0,0,0,0,outline=p['accent'],width=1)
            self._mini_key=key
        if not getattr(self,'_mini_transform',None):return
        scale,ox,oy=self._mini_transform
        x1= -self.offset_x/self.zoom*scale+ox;y1= -self.offset_y/self.zoom*scale+oy
        x2=x1+self.canvas.winfo_width()/self.zoom*scale;y2=y1+self.canvas.winfo_height()/self.zoom*scale
        c.coords(self._mini_viewport,x1,y1,x2,y2)

    def minimap_click(self,event):
        if not getattr(self,'_mini_transform',None):return
        self.cancel_interaction();scale,ox,oy=self._mini_transform
        if not math.isfinite(scale) or scale<=0 or not all(math.isfinite(v) for v in (ox,oy)):return
        self.offset_x=self.canvas.winfo_width()/2-(event.x-ox)/scale*self.zoom
        self.offset_y=self.canvas.winfo_height()/2-(event.y-oy)/scale*self.zoom
        self.update_view_state();self.request_render()
