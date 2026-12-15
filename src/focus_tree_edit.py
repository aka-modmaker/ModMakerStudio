"""Editing the focus tree directly on its canvas: rename a card in place, draw prerequisite and
exclusive links by dragging, and add / delete focuses from a right-click menu."""
from __future__ import annotations
import math
import tkinter as tk
from tkinter import messagebox

CONTROL,ALT=0x4,0x20000


def depends_on(focuses,focus_id,other):
    """True when `focus_id` (directly or through its prerequisites) needs `other`."""
    rows={nf['id']:nf for nf in focuses};pending=[focus_id];seen=set()
    while pending:
        key=pending.pop()
        if key==other:return True
        if key in seen or key not in rows:continue
        seen.add(key);pending.extend(rows[key].get('prereqs',[]))
    return False


def free_child_x(focuses,parent):
    """First free column (0, 1, -1, 2, -2 ...) one row below `parent`."""
    used=set()
    for nf in focuses:
        if nf.get('relativeId')==parent:
            try:
                if float(nf.get('y',0))==1:used.add(float(nf.get('x',0)))
            except ValueError:pass
    for step in range(0,200):
        for x in ((step,-step) if step else (0,)):
            if x not in used:return x
    return 0


class TreeDirectEdit:
    def __init__(self,view):
        self.view,self.app,self.canvas=view,view.app,view.canvas
        self.link=self.editor=self.right=None
        c=self.canvas
        c.bind('<ButtonPress-1>',self.on_press);c.bind('<B1-Motion>',self.on_drag);c.bind('<ButtonRelease-1>',self.on_release)
        c.bind('<Double-Button-1>',self.on_double)
        c.bind('<ButtonPress-3>',self.right_press);c.bind('<ButtonRelease-3>',self.right_release)
        c.bind('<F2>',lambda _:self.rename(view.primary) and 'break')
        c.bind('<Delete>',lambda _:self.delete(view.primary) and 'break')

    # --- helpers --------------------------------------------------------------------------------

    def focus(self,focus_id):
        return next((nf for nf in self.app.focuses if nf['id']==focus_id),None)

    def guard(self):
        """Direct edits change the model: registered form input first, and never over hand-edited code."""
        self.finish_rename(True)
        return self.view.history_guard()

    def commit(self,ids,message):
        app=self.app
        app.update_outputs(force_rebuild=False)
        if app.editing_nf_id in ids:app.load_selected_to_form(app.editing_nf_id,confirm=False)
        self.view.sync_model();self.view.request_render();app.set_status(message)

    # --- mouse ----------------------------------------------------------------------------------

    def on_press(self,event):
        self.finish_rename(True)
        kind='prereq' if event.state & CONTROL else 'exclusive' if event.state & ALT else None
        if kind:
            self.canvas.focus_set();self.view.flush_render()
            source=self.view.hit_node(event.x,event.y)
            if source:
                p=self.view.palette()
                line=self.canvas.create_line(event.x,event.y,event.x,event.y,width=2,dash=(6,4) if kind=='exclusive' else (),
                                             fill=p['exclusive'] if kind=='exclusive' else p['required'],arrow=tk.NONE if kind=='exclusive' else tk.LAST,tags='link_draft')
                self.link=dict(source=source,kind=kind,line=line,start=(event.x,event.y))
            return 'break'
        return self.view.on_press(event)

    def on_drag(self,event):
        if self.link:
            self.canvas.coords(self.link['line'],*self.link['start'],event.x,event.y);return 'break'
        return self.view.on_drag(event)

    def on_release(self,event):
        if self.link:
            link,self.link=self.link,None
            self.canvas.delete('link_draft')
            target=self.view.hit_node(event.x,event.y)
            if target and target!=link['source']:self.connect(link['source'],target,link['kind'])
            return 'break'
        return self.view.on_release(event)

    def on_double(self,event):
        focus_id=self.view.hit_node(event.x,event.y)
        if focus_id and self.view.select_node(focus_id,edit=True):self.rename(focus_id)
        return 'break'

    def right_press(self,event):
        self.finish_rename(True);self.right=(event.x,event.y)
        return self.view.pan_start(event)

    def right_release(self,event):
        start,self.right=self.right,None
        result=self.view.pan_end(event)
        if start and math.hypot(event.x-start[0],event.y-start[1])<4:
            self.menu(event.x,event.y).tk_popup(event.x_root,event.y_root)
        return result

    def menu(self,x,y):
        """Menu for the card at (x, y), or for the empty spot there."""
        menu=tk.Menu(self.canvas,tearoff=0)
        focus_id=self.view.hit_node(x,y)
        if focus_id:
            nf=self.focus(focus_id) or {}
            menu.add_command(label='名前を変更（F2・ダブルクリック）',command=lambda:self.rename(focus_id))
            menu.add_command(label='子NFを追加',command=lambda:self.add_child(focus_id))
            menu.add_separator()
            menu.add_command(label='前提をすべて外す',command=lambda:self.clear_links(focus_id,'prereqs'),state='normal' if nf.get('prereqs') else 'disabled')
            menu.add_command(label='排他をすべて外す',command=lambda:self.clear_links(focus_id,'mutualExclusives'),state='normal' if nf.get('mutualExclusives') else 'disabled')
            menu.add_separator()
            menu.add_command(label='削除（Delete）',command=lambda:self.delete(focus_id))
        else:
            wx,wy=self.view.screen_to_world(x,y)
            menu.add_command(label='ここにNFを追加',command=lambda:self.add_root(round(wx),round(wy)))
        return menu

    # --- edits ----------------------------------------------------------------------------------

    def rename(self,focus_id):
        nf=self.focus(focus_id)
        if nf is None or not self.guard():return False
        view=self.view
        view.sync_model();view.flush_render()
        positions=view.screen_positions()
        if focus_id not in positions:return False
        cx,cy=positions[focus_id];w,h=view.CARD_W*view.zoom,view.CARD_H*view.zoom
        inset=view.text_inset(nf)*view.zoom
        entry=tk.Entry(self.canvas,font=('Yu Gothic UI',max(8,round(10*view.zoom))),relief='solid',bd=1)
        entry.insert(0,nf.get('name') or focus_id);entry.selection_range(0,'end')
        window=self.canvas.create_window(cx-w/2+8*view.zoom+inset,cy-h/2+6*view.zoom,window=entry,anchor='nw',width=max(60,w-16*view.zoom-inset),tags='rename_editor')
        self.editor=dict(id=focus_id,entry=entry,window=window,old=nf.get('name') or focus_id)
        entry.bind('<Return>',lambda _:self.finish_rename(True) or 'break')
        entry.bind('<Escape>',lambda _:self.finish_rename(False) or 'break')
        entry.bind('<FocusOut>',lambda _:self.finish_rename(True))
        entry.focus_set()
        return True

    def finish_rename(self,save):
        editor,self.editor=self.editor,None
        if editor is None:return False
        value=editor['entry'].get().strip()
        self.canvas.delete(editor['window']);editor['entry'].destroy()
        nf=self.focus(editor['id'])
        if not save or nf is None or not value or value==editor['old'] or any(ch in value for ch in '\r\n'):return False
        nf['name']=value
        self.commit({editor['id']},f'{editor["id"]} の名前を「{value}」に変更しました')
        return True

    def connect(self,source,target,kind):
        """Toggle a link: `target` requires `source` (prereq), or the two exclude each other."""
        if not self.guard():return False
        first,second=self.focus(source),self.focus(target)
        if first is None or second is None:return False
        if kind=='prereq':
            current=list(second.get('prereqs',[]))
            if source in current:
                current.remove(source);message=f'{target} の前提から {source} を外しました'
            else:
                if depends_on(self.app.focuses,source,target):
                    self.app.set_status(f'{source} はすでに {target} を前提にしているため、線を引けません（前提が循環します）。');return False
                current.append(source)
                message=f'{target} の前提に {source} を追加しました'+('（前提が複数あるときは、どれか1つを完了すればよい扱いです）' if len(current)>1 and not second.get('rawBlock') else '')
            second['prereqs']=current
        else:
            linked=target in first.get('mutualExclusives',[]) or source in second.get('mutualExclusives',[])
            for row,other in ((first,target),(second,source)):
                rest=[value for value in row.get('mutualExclusives',[]) if value!=other]
                row['mutualExclusives']=rest if linked else rest+[other]
            message=f'{source} と {target} の排他を'+('外しました' if linked else '設定しました')
        self.commit({source,target},message)
        return True

    def clear_links(self,focus_id,key):
        nf=self.focus(focus_id)
        if nf is None or not nf.get(key) or not self.guard():return False
        changed={focus_id}
        if key=='mutualExclusives':
            for other in self.app.focuses:
                if focus_id in other.get(key,[]):
                    other[key]=[value for value in other[key] if value!=focus_id];changed.add(other['id'])
        nf[key]=[]
        self.commit(changed,f'{focus_id} の{"前提" if key=="prereqs" else "排他"}をすべて外しました')
        return True

    def _new_focus(self,**values):
        from nf_id_feature import next_focus_id
        feature=getattr(self.app,'nf_id_feature',None)
        pattern=feature.pattern.get() if feature is not None else 'MY_focus_001'
        focus_id=next_focus_id(pattern,{nf['id'] for nf in self.app.focuses})
        nf=dict(id=focus_id,name='新しいNF',desc='',icon='GFX_goal_unknown',x='0',y='0',relativeId='',cost='10',prereqs=[],mutualExclusives=[],
                rewards=[],independent_only=False,ai_never=False,available='')
        nf.update(values)
        self.app.focuses.append(nf)
        self.commit({focus_id},f'{focus_id} を追加しました。名前を入力して Enter で確定します。')
        self.view.flush_render()
        self.view.selected_ids={focus_id};self.view.primary=focus_id;self.view.paint_selection()
        self.rename(focus_id)
        return focus_id

    def add_child(self,parent):
        if self.focus(parent) is None or not self.guard():return None
        x=free_child_x(self.app.focuses,parent)
        return self._new_focus(x=format(x,'g'),y='1',relativeId=parent,prereqs=[parent])

    def add_root(self,x,y):
        if not self.guard():return None
        return self._new_focus(x=str(x),y=str(y))

    def delete(self,focus_id):
        nf=self.focus(focus_id)
        if nf is None or not self.guard():return False
        children=[other['id'] for other in self.app.focuses if focus_id in other.get('prereqs',[])]
        note=f'\n\n{len(children)}件のNFがこのNFを前提にしています。前提から外します。' if children else ''
        if not messagebox.askyesno('NFを削除',f'「{nf.get("name") or focus_id}」［{focus_id}］を削除しますか？'+note,parent=self.app):return False
        from claude_bridge import tool_delete_focus
        tool_delete_focus(self.app,focus_id)
        self.view.sync_model();self.view.request_render();self.app.set_status(f'{focus_id} を削除しました')
        return True
