"""Japanese names for game IDs shown in choice boxes: the box shows 「日本語名（id）」 while the program
still reads and writes the plain ID, so project files and generated code do not change."""
from __future__ import annotations
import re
import tkinter as tk

STATE_CATEGORIES = {'wasteland':'荒地','enclave':'飛び地','small_island':'小島','tiny_island':'極小の島','pastoral':'牧草地','rural':'農村',
                    'town':'町','large_town':'大きな町','city':'都市','large_city':'大都市','metropolis':'巨大都市','megalopolis':'メガロポリス'}
BUILDINGS = {'infrastructure':'インフラ','arms_factory':'軍需工場','industrial_complex':'民需工場','dockyard':'造船所','air_base':'航空基地',
             'naval_base':'海軍基地','bunker':'陸上要塞','coastal_bunker':'沿岸要塞','anti_air_building':'対空砲','rocket_site':'ロケット発射場',
             'nuclear_reactor':'原子炉','fuel_silo':'燃料庫'}
RESOURCES = {'aluminium':'アルミニウム','chromium':'クロム','oil':'石油','rubber':'ゴム','steel':'鉄鋼','tungsten':'タングステン'}
PARTIES = {'democratic':'民主主義','fascism':'ファシズム','communism':'共産主義','neutrality':'中道'}
SUB_IDEOLOGIES = {'conservatism':'保守主義','liberalism':'自由主義','socialism':'社会主義','marxism':'マルクス主義','leninism':'レーニン主義',
                  'stalinism':'スターリン主義','anti_revisionism':'反修正主義','anarchist_communism':'無政府共産主義','nazism':'ナチズム',
                  'gen_nazism':'ナチズム','fascism_ideology':'ファシズム','falangism':'ファランヘ主義','rexism':'レクシズム',
                  'despotism':'専制主義','oligarchism':'寡頭制','anarchism':'無政府主義','moderatism':'穏健主義','centrism':'中道主義'}
WAR_TYPES = {'annex_everything':'全土併合','puppet':'傀儡化','take_state':'州の奪取','topple_government':'政府打倒'}
YES_NO = {'yes':'はい','no':'いいえ'}
GENDERS = {'male':'男性','female':'女性'}
ID_IN_TEXT = re.compile(r'.*（([^（）]+)）\s*')


def shown(value,labels):
    return f'{labels[value]}（{value}）' if value in labels else value


def plain(text):
    """「日本語名（id）」 -> id; anything else is returned as typed."""
    match=ID_IN_TEXT.fullmatch(str(text))
    return match[1] if match else str(text).strip()


def localise_combobox(widget,labels,values=None):
    """Show `labels` (id -> Japanese) in a ttk.Combobox. `get()`/`set()` and a bound textvariable keep the ID.
    Call again with new `values` (IDs) when the choices change."""
    state=getattr(widget,'_jp_labels',None)
    if state is None:
        state=widget._jp_labels={'labels':{}}
        variable_name=str(widget.cget('textvariable'))
        raw_get,raw_set=widget.get,widget.set
        if variable_name:
            # the variable keeps the ID; the box shows its own copy with the Japanese name
            variable=tk.StringVar(widget,name=variable_name);display=tk.StringVar(widget)
            widget.configure(textvariable=display)
            def from_id(*_):
                text=shown(variable.get(),state['labels'])
                if display.get()!=text:display.set(text)
            def to_id(*_):
                value=plain(display.get())
                if variable.get()!=value:variable.set(value)
            variable.trace_add('write',from_id);display.trace_add('write',to_id)
            state['refresh']=from_id
            widget.get=lambda:plain(raw_get())
            widget.set=lambda value:display.set(shown(str(value),state['labels']))
        else:
            current=raw_get()
            widget.get=lambda:plain(raw_get())
            widget.set=lambda value:raw_set(shown(str(value),state['labels']))
            state['refresh']=lambda:raw_set(shown(plain(raw_get()),state['labels']))
            if current:raw_set(shown(current,labels))
    state['labels'].update(labels)
    ids=[plain(v) for v in (values if values is not None else widget.cget('values'))]
    widget.configure(values=[shown(value,state['labels']) for value in ids])
    state['refresh']()
    return widget
