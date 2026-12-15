"""Paged NF sprite browser; game assets remain on the user's computer."""
from pathlib import Path
import threading
import queue
import tkinter as tk
from tkinter import ttk, filedialog
from PIL import Image, ImageTk
import hoi4modstudio as core


def catalog(roots,origins=None):
    """name -> (image, frames). `origins`, when given, receives name -> the .gfx file that defines it."""
    roots=[Path(p).resolve() for p in roots if p]
    sprites={}
    for root in roots:
        for path in sorted((root/'interface').rglob('*.gfx')):
            try:nodes=core.parse_script(path.read_text(encoding='utf-8-sig'))
            except (OSError,UnicodeError,ValueError):continue
            pending=list(nodes)
            while pending:
                node=pending.pop();pending.extend(node.children)
                if (node.key or '').lower()!='spritetype':continue
                values={child.key.lower():core.node_value(child) for child in node.children if child.key and child.value is not None}
                name=values.get('name','');texture=values.get('texturefile','').replace('\\','/')
                if not name or not texture or not ('goal' in name.lower() or '/goals/' in texture.lower()):continue
                relative=Path(texture)
                if relative.is_absolute() or '..' in relative.parts:continue
                image=next((base/relative for base in reversed(roots) if (base/relative).is_file()),None)
                try:frames=max(1,int(values.get('noofframes','1')))
                except ValueError:frames=1
                sprites[name]=(image,frames)
                if origins is not None:origins[name]=str(path)
    return dict(sorted(sprites.items()))


def thumbnail(path,frames=1):
    with Image.open(path) as source:
        picture=source.convert('RGBA')
        if frames>1:picture=picture.crop((0,0,max(1,picture.width//frames),picture.height))
        picture.thumbnail((76,76),Image.Resampling.LANCZOS)
        return picture


class NFIconPicker:
    PAGE_SIZE=24
    def __init__(self,app):
        self.app=app;self.window=tk.Toplevel(app);self.window.title('NFアイコンを選択');self.window.geometry('850x700');self.window.minsize(680,620)
        self.window.transient(app);self.rows={};self.origins={};self.matches=[];self.page=0;self.images=[];self.generation=0
        self.results=queue.Queue();self.game=core.find_hoi4_install();self.mod=str(app.workspace_root or '')
        self.selected=tk.StringVar(value=app.ent_icon.get());self.query=tk.StringVar();self.status=tk.StringVar(value='アイコンを読み込み中…')
        top=ttk.Frame(self.window,padding=10);top.pack(fill='x')
        ttk.Label(top,text='アイコン名で検索:').pack(side='left')
        entry=ttk.Entry(top,textvariable=self.query);entry.pack(side='left',fill='x',expand=True,padx=8)
        entry.bind('<Return>',lambda _:self.search())
        ttk.Button(top,text='検索',command=self.search).pack(side='left')
        source=ttk.Frame(self.window,padding=(10,0));source.pack(fill='x')
        ttk.Button(source,text='ゲームフォルダーを選択',command=lambda:self.choose_root(False)).pack(side='left')
        ttk.Button(source,text='Modフォルダーを追加',command=lambda:self.choose_root(True)).pack(side='left',padx=8)
        if hasattr(app,'focus_tree'):ttk.Button(source,text='アイコン一覧を開く',command=app.focus_tree.show_icon_gallery).pack(side='right')
        self.grid=ttk.Frame(self.window,padding=10);self.grid.pack(fill='both',expand=True)
        for i in range(6):self.grid.columnconfigure(i,weight=1,uniform='icons')
        for i in range(4):self.grid.rowconfigure(i,weight=1)
        foot=ttk.Frame(self.window,padding=10);foot.pack(fill='x')
        ttk.Label(foot,textvariable=self.status,wraplength=640).pack(anchor='w')
        ttk.Label(foot,textvariable=self.selected,wraplength=640).pack(anchor='w',pady=5)
        self.prev=ttk.Button(foot,text='前のページ',command=lambda:self.change_page(-1));self.prev.pack(side='left')
        self.next=ttk.Button(foot,text='次のページ',command=lambda:self.change_page(1));self.next.pack(side='left',padx=8)
        self.apply_button=ttk.Button(foot,text='選択したアイコンを使う',command=self.apply);self.apply_button.pack(side='right')
        ttk.Button(foot,text='キャンセル',command=self.window.destroy).pack(side='right',padx=8)
        self.window.bind('<Escape>',lambda _:self.window.destroy())
        self.poll_job=None
        self.window.bind('<Destroy>',self.on_destroy,add='+')
        self.reload();self.poll_job=self.window.after(100,self.poll)

    def on_destroy(self,event):
        if event.widget==self.window and self.poll_job:
            self.window.after_cancel(self.poll_job);self.poll_job=None

    def choose_root(self,mod):
        value=filedialog.askdirectory(parent=self.window,title='Modフォルダーを選択' if mod else 'Hearts of Iron IVフォルダーを選択')
        if not value:return
        if mod:self.mod=value
        else:self.game=value
        self.reload()

    def reload(self):
        self.generation+=1;generation=self.generation;roots=[self.game,self.mod]
        self.rows={};self.matches=[];self.render();self.status.set('アイコン定義を読み込み中…')
        def work():
            origins={}
            try:self.results.put((generation,catalog(roots,origins),origins,None))
            except Exception as exc:self.results.put((generation,{},{},str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def poll(self):
        if not self.window.winfo_exists():return
        try:
            while True:
                generation,rows,origins,error=self.results.get_nowait()
                if generation==self.generation:
                    self.rows=rows;self.origins=origins;self.search()
                    if error:self.status.set('読み込めませんでした: '+error)
        except queue.Empty:pass
        self.poll_job=self.window.after(100,self.poll)

    def search(self):
        words=self.query.get().strip().casefold().split()
        self.matches=[name for name in self.rows if all(word in name.casefold() for word in words)]
        self.page=0;self.render()

    def change_page(self,delta):
        self.page=max(0,min(self.page+delta,max(0,(len(self.matches)-1)//self.PAGE_SIZE)));self.render()

    def render(self):
        for child in self.grid.winfo_children():child.destroy()
        self.images=[]
        for i,name in enumerate(self.matches[self.page*self.PAGE_SIZE:(self.page+1)*self.PAGE_SIZE]):
            path,frames=self.rows[name];photo=None
            try:
                if path:photo=ImageTk.PhotoImage(thumbnail(path,frames),master=self.window);self.images.append(photo)
            except (OSError,ValueError,NotImplementedError):pass
            cell=ttk.Frame(self.grid);cell.grid(row=i//6,column=i%6,sticky='nsew',padx=3,pady=3)
            button=ttk.Button(cell,text='' if photo else '画像なし',image=photo or '',command=lambda n=name:self.select(n));button.pack(fill='both',expand=True)
            ttk.Label(cell,text=name.removeprefix('GFX_goal_'),wraplength=105,anchor='center').pack(fill='x')
        pages=max(1,(len(self.matches)+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        self.status.set(f'{len(self.matches)}件 ｜ {self.page+1}/{pages}ページ' if self.matches else '該当するアイコンがありません。検索語やゲーム・Modフォルダーを確認してください。')
        self.prev.configure(state='normal' if self.page else 'disabled');self.next.configure(state='normal' if self.page+1<pages else 'disabled')
        self.apply_button.configure(state='normal' if self.selected.get() in self.rows else 'disabled')

    def select(self,name):self.selected.set(name);self.apply_button.configure(state='normal')

    def apply(self):
        name=self.selected.get()
        if name not in self.rows:return
        self.app._set_entry_value(self.app.ent_icon,name)
        # Hand the defining .gfx to the icon list, so the list and the focus tree can show this icon too.
        view=getattr(self.app,'focus_tree',None);origin=self.origins.get(name)
        added=bool(view and origin and view.add_icon_source(origin))
        self.app.set_status('NFアイコンを設定しました: '+name+(f'（{Path(origin).name} をアイコン一覧とツリー表示に追加しました）' if added else ''))
        self.window.destroy()

