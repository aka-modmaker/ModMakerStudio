"""Ship designer in the style of the game's own (Man the Guns): the hull picture with the chosen modules drawn on it,
custom slots above, fixed slots below and the resulting stats beside it.

Everything comes from the installed game at run time (nothing of the game is bundled):
  common/units/equipment/ship_hull_*.txt     hulls, their module slots and base stats
  common/units/equipment/modules/*.txt       ship modules (category and stats)
  localisation/japanese/equip_naval, ship_modules   Japanese names
  interface/equipmentdesigner*.gfx, interface/equipmentdesigner/ships/*.gui   pictures and where they go
"""
from __future__ import annotations

import re
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import ttk

import hoi4modstudio as core

# (stat, label, unit, digits). The stats the game's designer shows, in Japanese.
STATS = (('naval_speed', '速度', 'ノット', 1), ('max_strength', '耐久力', '', 0), ('armor_value', '装甲', '', 1),
         ('lg_attack', '軽攻撃', '', 1), ('lg_armor_piercing', '軽砲の装甲貫通', '', 1), ('hg_attack', '重攻撃', '', 1),
         ('hg_armor_piercing', '重砲の装甲貫通', '', 1), ('torpedo_attack', '魚雷攻撃', '', 1), ('sub_attack', '対潜攻撃', '', 1),
         ('anti_air_attack', '対空攻撃', '', 1), ('surface_detection', '水上探知', '', 1), ('sub_detection', '潜水艦探知', '', 1),
         ('surface_visibility', '水上視認性', '', 1), ('sub_visibility', '潜水艦視認性', '', 1), ('naval_range', '航続距離', 'km', 0),
         ('reliability', '信頼性', '%', 0), ('fuel_consumption', '燃料消費', '', 1), ('carrier_size', '艦載機', '機', 0),
         ('build_cost_ic', '生産コスト', 'IC', 0))
SLOT_NAMES = {'fixed_ship_battery_slot': '主砲', 'fixed_ship_anti_air_slot': '対空砲', 'fixed_ship_fire_control_system_slot': '射撃管制',
              'fixed_ship_radar_slot': 'レーダー', 'fixed_ship_engine_slot': '機関', 'fixed_ship_torpedo_slot': '魚雷',
              'fixed_ship_armor_slot': '装甲', 'fixed_ship_secondaries_slot': '副砲', 'fixed_ship_deck_slot_1': '飛行甲板1',
              'fixed_ship_deck_slot_2': '飛行甲板2'}
VIEW = (512, 260)   # the game's ship picture window
SLOT_BOX = (70, 46)


def _scalar(node):
    return core.node_value(node).strip() if node is not None else ''


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _blocks(nodes):
    return [node for node in nodes if node.key and node.value is None]


def _read(path):
    try:
        return core.parse_script(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return []


class NavalCatalog:
    """Hulls, modules, names and pictures of the installed game (or of nothing when it is missing)."""

    def __init__(self, root):
        self.root = Path(root) if root else None
        self.hulls, self.modules, self.names, self.sprites, self.layouts = {}, {}, {}, {}, {}
        if self.root is None or not (self.root / 'common' / 'units' / 'equipment').is_dir():
            return
        self._load_equipment()
        self._load_modules()
        self._load_names()
        self._load_sprites()
        self._load_layouts()

    @property
    def ready(self):
        return bool(self.hulls and self.modules)

    # --- game data -----------------------------------------------------------------------------------------------
    def _load_equipment(self):
        raw = {}
        for path in sorted((self.root / 'common' / 'units' / 'equipment').glob('ship_hull_*.txt')):
            for top in _read(path):
                if top.key == 'equipments':
                    for block in _blocks(top.children):
                        raw[block.key] = block
        fields = {name: core.node_map(block.children) for name, block in raw.items()}
        slot_cache = {}

        def base_of(name):
            own = fields[name]
            parent = _scalar(own.get('parent'))
            return parent if parent in fields else (_scalar(own.get('archetype')) if _scalar(own.get('archetype')) in fields else None)

        def slots_of(name, depth=0):
            if name in slot_cache or depth > 20:
                return slot_cache.get(name, {})
            node, base = fields[name].get('module_slots'), base_of(name)
            inherited = slots_of(base, depth + 1) if base else {}
            if node is None or node.value is not None:   # missing or "inherit"
                result = dict(inherited)
            else:
                result = {}
                for slot in node.children:
                    if not slot.key:
                        continue
                    if slot.value is not None:   # slot = inherit, or slot = another_slot (same rules as that slot)
                        same = slot.key if slot.value == 'inherit' else slot.value
                        if same in result:
                            result[slot.key] = result[same]
                        elif same in inherited:
                            result[slot.key] = inherited[same]
                        continue
                    own = core.node_map(slot.children)
                    categories = own.get('allowed_module_categories')
                    result[slot.key] = dict(required=_scalar(own.get('required')) == 'yes',
                                            categories=[c.value for c in (categories.children if categories else []) if c.key is None and c.value])
            slot_cache[name] = result
            return result

        def stats_of(name, depth=0):
            base = base_of(name)
            stats = stats_of(base, depth + 1) if base and depth < 20 else {}
            for key, node in fields[name].items():
                value = _number(_scalar(node)) if node.value is not None else None
                if value is not None and key not in ('year', 'priority'):
                    stats[key] = value
            return stats

        for name, own in fields.items():
            if not name.startswith('ship_hull') or _scalar(own.get('is_archetype')) == 'yes':
                continue
            slots = slots_of(name)
            if not slots:
                continue
            archetype = _scalar(own.get('archetype')) or name
            self.hulls[name] = dict(archetype=archetype, year=int(_number(_scalar(own.get('year'))) or 0), slots=slots, stats=stats_of(name))

    def _load_modules(self):
        for path in sorted((self.root / 'common' / 'units' / 'equipment' / 'modules').glob('*.txt')):
            for top in _read(path):
                if top.key != 'equipment_modules':
                    continue
                for block in _blocks(top.children):
                    own = core.node_map(block.children)
                    category = _scalar(own.get('category'))
                    if not category:
                        continue

                    def numbers(key):
                        node = own.get(key)
                        return {c.key: v for c in (node.children if node else []) if c.key and (v := _number(_scalar(c))) is not None}
                    self.modules[block.key] = dict(category=category, add=numbers('add_stats'), multiply=numbers('multiply_stats'),
                                                   average=numbers('add_average_stats'), gfx=_scalar(own.get('gfx')) or '')

    def _load_names(self):
        folder = self.root / 'localisation' / 'japanese'
        line = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*$')
        for path in sorted(folder.glob('*.yml')):
            if not any(part in path.name for part in ('equip_naval', 'ship_modules', 'equipment')):
                continue
            try:
                for text in path.read_text(encoding='utf-8-sig').splitlines():
                    match = line.match(text)
                    if match:
                        self.names.setdefault(match[1], match[2])
            except (OSError, UnicodeError):
                continue

    def _load_sprites(self):
        for path in sorted((self.root / 'interface').glob('equipmentdesigner*.gfx')):
            for top in _read(path):
                for sprite in top.children:
                    if (sprite.key or '').casefold() != 'spritetype' or sprite.value is not None:
                        continue
                    own = {(c.key or '').casefold(): c for c in sprite.children}
                    name, texture = _scalar(own.get('name')), _scalar(own.get('texturefile'))
                    if name and texture:
                        self.sprites[name] = texture

    def _load_layouts(self):
        for path in sorted((self.root / 'interface' / 'equipmentdesigner' / 'ships').glob('*.gui')):
            for top in _read(path):
                for window in top.children:
                    if (window.key or '') != 'containerWindowType':
                        continue
                    own = core.node_map(window.children)
                    name = _scalar(own.get('name')).replace('equipment_designer_', '')
                    layout = self._layout(window)
                    self.layouts[name] = layout
                    self.layouts.setdefault(re.sub(r'_\d+$', '', name), layout)

    def layout_for(self, hull):
        """The picture layout the game uses for a hull: its own, its family's (super_heavy_1 → super_heavy) or its archetype's."""
        info = self.hulls.get(hull)
        for key in (hull, re.sub(r'_\d+$', '', hull), info['archetype'] if info else None):
            if key and key in self.layouts:
                return self.layouts[key]
        return None

    @staticmethod
    def _position(node):
        own = core.node_map(node.children)
        where = own.get('position')
        if where is None:
            return 0, 0
        values = core.node_map(where.children)
        return int(_number(_scalar(values.get('x'))) or 0), int(_number(_scalar(values.get('y'))) or 0)

    def _layout(self, window):
        layout = dict(base=None, overlays={})
        for child in window.children:
            own = core.node_map(child.children) if child.value is None else {}
            if child.key == 'iconType' and _scalar(own.get('name')) == 'equipment_image':
                layout['base'] = (_scalar(own.get('spriteType')), *self._position(child))
            elif child.key == 'containerWindowType' and _scalar(own.get('name')) == 'module_slots':
                ox, oy = self._position(child)
                for slot in child.children:
                    if slot.key != 'containerWindowType':
                        continue
                    slot_name = _scalar(core.node_map(slot.children).get('name'))
                    sx, sy = self._position(slot)
                    for category in slot.children:
                        if category.key != 'containerWindowType':
                            continue
                        category_name = _scalar(core.node_map(category.children).get('name'))
                        if '@' in category_name:
                            continue
                        cx, cy = self._position(category)
                        pictures = []
                        for icon in category.children:
                            if icon.key == 'iconType':
                                icon_map = core.node_map(icon.children)
                                if _scalar(icon_map.get('name')) == 'image':
                                    ix, iy = self._position(icon)
                                    pictures.append((_scalar(icon_map.get('spriteType')), ox + sx + cx + ix, oy + sy + cy + iy))
                        if pictures:
                            layout['overlays'].setdefault(slot_name, {})[category_name] = pictures
        return layout

    # --- lookups -------------------------------------------------------------------------------------------------
    def name(self, key):
        return self.names.get(key) or key

    def slot_name(self, slot):
        return self.names.get(f'EQ_MOD_SLOT_{slot}_TITLE') or SLOT_NAMES.get(slot) or slot

    def hull_label(self, hull):
        info = self.hulls.get(hull)
        if not info:
            return hull
        title = self.names.get(hull, '')
        return f'{hull}（{title}・{info["year"]}年）' if title else f'{hull}（{info["year"]}年）'

    def modules_for(self, hull, slot):
        """[module] allowed in that slot, oldest first within each category."""
        info = self.hulls.get(hull, {}).get('slots', {}).get(slot)
        if not info:
            return []
        allowed = info['categories']
        return sorted((m for m, row in self.modules.items() if row['category'] in allowed),
                      key=lambda m: (allowed.index(self.modules[m]['category']), _natural(m)))

    def slot_order(self, hull):
        """(custom slots front → rear, fixed slots), as the game shows them."""
        slots = list(self.hulls.get(hull, {}).get('slots', {}))
        custom = sorted((s for s in slots if s.endswith('custom_slot')),
                        key=lambda s: ({'front': 0, 'mid': 1, 'rear': 2}.get(s.split('_')[0], 3), _natural(s)))
        return custom, [s for s in slots if s not in custom]

    def stats(self, hull, chosen):
        """{stat: value} for the hull with the chosen modules ({slot: module}); a guide only (no tech or country bonuses)."""
        base = dict(self.hulls.get(hull, {}).get('stats', {}))
        added, multiplied, averaged = {}, {}, {}
        for module in chosen.values():
            row = self.modules.get(module)
            if not row:
                continue
            for key, value in row['add'].items():
                added[key] = added.get(key, 0) + value
            for key, value in row['multiply'].items():
                multiplied[key] = multiplied.get(key, 0) + value
            for key, value in row['average'].items():
                averaged.setdefault(key, []).append(value)
        result = {}
        for key in set(base) | set(added) | set(averaged):
            value = base.get(key, 0) + added.get(key, 0) + (sum(averaged[key]) / len(averaged[key]) if key in averaged else 0)
            result[key] = value * (1 + multiplied.get(key, 0))
        return result

    def problems(self, hull, chosen):
        info = self.hulls.get(hull)
        if not info:
            return [f'船体 {hull} はゲームにありません（Modの船体なら、そのまま出力できます）。']
        rows = []
        for slot, spec in info['slots'].items():
            module = chosen.get(slot, 'empty')
            if module == 'empty':
                if spec['required']:
                    rows.append(f'必須のスロット「{self.slot_name(slot)}」が空です。')
            elif module in self.modules and self.modules[module]['category'] not in spec['categories']:
                rows.append(f'「{self.slot_name(slot)}」に {self.name(module)} は付けられません。')
            elif module not in self.modules:
                rows.append(f'モジュール {module} はゲームにありません。')
        for slot in chosen:
            if slot not in info['slots']:
                rows.append(f'船体 {hull} にスロット {slot} はありません。')
        return rows

    # --- pictures ------------------------------------------------------------------------------------------------
    def texture(self, sprite):
        path = self.sprites.get(sprite)
        return self.root / path if path else None


def _natural(text):
    return [int(part) if part.isdigit() else part for part in re.split(r'(\d+)', text)]


@lru_cache(maxsize=2)
def catalog_for(root):
    return NavalCatalog(root)


@lru_cache(maxsize=512)
def _image(path):
    from PIL import Image
    try:
        with Image.open(path) as source:
            return source.convert('RGBA')
    except (OSError, ValueError):
        return None


def ship_picture(catalog, hull, chosen):
    """PIL image (512×260) of the hull with the chosen modules, or None without the game's pictures."""
    from PIL import Image
    layout = catalog.layout_for(hull) if hull in catalog.hulls else None
    if not layout or not layout['base']:
        return None
    canvas = Image.new('RGBA', VIEW, (24, 36, 44, 255))
    background = catalog.texture('GFX_ship_view_bg')
    if background and (picture := _image(str(background))):
        canvas.alpha_composite(picture, (2, 6))
    sprite, x, y = layout['base']
    path = catalog.texture(sprite)
    if path and (picture := _image(str(path))):
        canvas.alpha_composite(picture, (max(x, 0), max(y, 0)))
    for slot, module in chosen.items():
        row = catalog.modules.get(module)
        for sprite, ox, oy in (layout['overlays'].get(slot, {}).get(row['category'], []) if row else []):
            path = catalog.texture(sprite)
            if path and (picture := _image(str(path))) and 0 <= ox < VIEW[0] and 0 <= oy < VIEW[1]:
                canvas.alpha_composite(picture, (ox, oy))
    return canvas


def module_icon(catalog, module, size=(56, 32)):
    from PIL import Image
    row = catalog.modules.get(module)
    for sprite in (f'GFX_SMI_{module}', f'GFX_SMI_{row["gfx"]}' if row and row.get('gfx') else '', f'GFX_SMI_{row["category"]}' if row else ''):
        path = catalog.texture(sprite)
        if path and (picture := _image(str(path))):
            picture = picture.copy()
            if box := picture.getbbox():
                picture = picture.crop(box)
            picture.thumbnail(size, Image.LANCZOS)
            return picture
    return None


class ShipDesigner(ttk.Frame):
    """The picture with clickable slots and the stats. on_change() is called after the user changes a module."""

    def __init__(self, parent, on_change=None):
        super().__init__(parent)
        self.catalog = None
        self.hull = ''
        self.chosen = {}
        self.on_change = on_change
        self._photos = []
        self._boxes = {}
        body = ttk.Frame(self)
        body.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(body, width=VIEW[0] + 16, height=VIEW[1] + 2 * (SLOT_BOX[1] + 26) + 8, highlightthickness=0, bg='#17232a')
        self.canvas.pack(side='left', anchor='n')
        self.canvas.bind('<Button-1>', self._click)
        self.canvas.bind('<Motion>', self._hover)
        self.bind('<Map>', self._mapped)
        side = ttk.Frame(body, padding=(10, 0, 0, 0))
        side.pack(side='left', fill='both', expand=True)
        ttk.Label(side, text='性能（目安）').pack(anchor='w')
        self.stats_table = ttk.Treeview(side, columns=('value',), show='tree headings', height=14, selectmode='none')
        self.stats_table.heading('#0', text='項目'); self.stats_table.heading('value', text='値')
        self.stats_table.column('#0', width=120); self.stats_table.column('value', width=80, anchor='e')
        self.stats_table.pack(fill='both', expand=True)
        self.note = tk.StringVar()
        ttk.Label(side, textvariable=self.note, wraplength=220, justify='left').pack(anchor='w', pady=(6, 0))
        self.hint = tk.StringVar(value='スロットをクリックしてモジュールを選びます。')
        ttk.Label(self, textvariable=self.hint).pack(anchor='w', pady=(4, 0))

    def ensure_catalog(self):
        if self.catalog is None:
            self.catalog = catalog_for(str(core.find_hoi4_install() or ''))
        return self.catalog

    def set_design(self, hull, chosen):
        """Show a design. While the designer is hidden it is drawn (and the game read) the first time it appears."""
        self.hull = hull
        self.chosen = dict(chosen)
        if self.winfo_ismapped():
            self.draw()
        else:
            self._dirty = True

    _dirty = False

    def _mapped(self, _event=None):
        if self._dirty:
            self._dirty = False
            self.draw()

    # --- drawing -------------------------------------------------------------------------------------------------
    def _slot_rows(self):
        custom, fixed = self.catalog.slot_order(self.hull) if self.catalog else ([], [])
        return custom, fixed

    def draw(self):
        from PIL import ImageTk
        canvas = self.canvas
        canvas.delete('all'); self._photos = []; self._boxes = {}
        catalog = self.ensure_catalog()
        if catalog is None or not catalog.ready:
            canvas.create_text(20, 20, anchor='nw', fill='#d9e4e0', text='HOI4 本体が見つからないため、絵の設計画面は使えません。\n左のテキストでモジュールを入力してください。')
            self._fill_stats({}); self.note.set(''); return
        if self.hull not in catalog.hulls:
            canvas.create_text(20, 20, anchor='nw', fill='#d9e4e0', text=f'船体 {self.hull or "（未選択）"} はゲームにありません。\nModの船体なら、左のテキストでモジュールを入力してください。')
            self._fill_stats({}); self.note.set(''); return
        custom, fixed = self._slot_rows()
        top = 8
        self._draw_row(custom, top + 18, '設計スロット')
        picture_top = top + SLOT_BOX[1] + 26
        picture = ship_picture(catalog, self.hull, {s: m for s, m in self.chosen.items() if m != 'empty'})
        if picture is not None:
            photo = ImageTk.PhotoImage(picture); self._photos.append(photo)
            canvas.create_image(8, picture_top, anchor='nw', image=photo)
        else:
            canvas.create_rectangle(8, picture_top, 8 + VIEW[0], picture_top + VIEW[1], outline='#3c5560')
            canvas.create_text(8 + VIEW[0] // 2, picture_top + VIEW[1] // 2, fill='#9fb4ad', text='（この船体の絵はありません）')
        canvas.create_text(14, picture_top + 6, anchor='nw', fill='#e8efe9', font=('Yu Gothic UI', 10, 'bold'), text=catalog.hull_label(self.hull))
        self._draw_row(fixed, picture_top + VIEW[1] + 18, '固定スロット')
        self._fill_stats(catalog.stats(self.hull, {s: m for s, m in self.chosen.items() if m != 'empty'}))
        problems = catalog.problems(self.hull, self.chosen)
        self.note.set('\n'.join(problems) if problems else '技術・国の補正は入っていないので、ゲームの数字と少しずれることがあります。')

    def _draw_row(self, slots, y, title):
        from PIL import ImageTk
        canvas, catalog = self.canvas, self.catalog
        canvas.create_text(10, y - 16, anchor='nw', fill='#9fb4ad', font=('Yu Gothic UI', 8), text=title)
        width = SLOT_BOX[0] + 3
        for index, slot in enumerate(slots):
            x = 10 + index * width
            module = self.chosen.get(slot, 'empty')
            required = catalog.hulls[self.hull]['slots'][slot]['required']
            outline = '#d38a83' if required and module == 'empty' else '#5f7f86'
            canvas.create_rectangle(x, y, x + SLOT_BOX[0], y + SLOT_BOX[1], fill='#22323a', outline=outline, width=2 if required else 1, tags=('slot', slot))
            icon = module_icon(catalog, module) if module != 'empty' else None
            if icon is not None:
                photo = ImageTk.PhotoImage(icon); self._photos.append(photo)
                canvas.create_image(x + SLOT_BOX[0] // 2, y + 17, image=photo, tags=('slot', slot))
            else:
                canvas.create_text(x + SLOT_BOX[0] // 2, y + 16, fill='#7d9a95', text='＋' if module == 'empty' else module[:10], tags=('slot', slot))
            label = catalog.slot_name(slot).replace(' カスタム', '')
            canvas.create_text(x + SLOT_BOX[0] // 2, y + SLOT_BOX[1] - 8, fill='#cfdcd6', font=('Yu Gothic UI', 7), text=label[:9], tags=('slot', slot))
            self._boxes[slot] = (x, y, x + SLOT_BOX[0], y + SLOT_BOX[1])

    def _fill_stats(self, stats):
        table = self.stats_table
        table.delete(*table.get_children())
        for key, label, unit, digits in STATS:
            if key not in stats or (not stats[key] and key not in ('naval_speed', 'max_strength', 'build_cost_ic')):
                continue
            value = stats[key] * 100 if key == 'reliability' else stats[key]
            table.insert('', 'end', text=label, values=(f'{value:.{digits}f}{(" " + unit) if unit else ""}',))

    # --- choosing modules ----------------------------------------------------------------------------------------
    def _slot_at(self, x, y):
        return next((slot for slot, (x1, y1, x2, y2) in self._boxes.items() if x1 <= x <= x2 and y1 <= y <= y2), None)

    def _hover(self, event):
        slot = self._slot_at(event.x, event.y)
        if slot and self.catalog:
            module = self.chosen.get(slot, 'empty')
            self.hint.set(f'{self.catalog.slot_name(slot)}：' + ('空き' if module == 'empty' else self.catalog.name(module)) + '（クリックで変更）')
        self.canvas.configure(cursor='hand2' if slot else '')

    def _click(self, event):
        slot = self._slot_at(event.x, event.y)
        if slot:
            ModulePicker(self, slot)

    def choose(self, slot, module):
        if module == 'empty':
            self.chosen[slot] = 'empty'
        else:
            self.chosen[slot] = module
        self.draw()
        if self.on_change:
            self.on_change()

    def modules_text(self):
        """The design as 'slot = module' lines, in the hull's slot order."""
        custom, fixed = self._slot_rows()
        order = [s for s in fixed + custom if s in self.chosen] + [s for s in self.chosen if s not in fixed + custom]
        return '\n'.join(f'{slot} = {self.chosen[slot]}' for slot in order)


class ModulePicker(tk.Toplevel):
    """The list of modules that fit one slot, with icons and their main stats."""

    def __init__(self, designer, slot):
        super().__init__(designer)
        self.designer, self.slot = designer, slot
        catalog = designer.catalog
        self.title(f'モジュールを選ぶ：{catalog.slot_name(slot)}')
        self.transient(designer.winfo_toplevel())
        self.geometry(f'+{designer.winfo_rootx() + 40}+{designer.winfo_rooty() + 40}')
        ttk.Label(self, text=f'「{catalog.slot_name(slot)}」に付けるモジュール（ダブルクリックで決定）', padding=8).pack(anchor='w')
        self.table = ttk.Treeview(self, columns=('category', 'stats'), show='tree headings', height=14, selectmode='browse')
        self.table.heading('#0', text='モジュール'); self.table.heading('category', text='種類'); self.table.heading('stats', text='主な性能')
        self.table.column('#0', width=260); self.table.column('category', width=130); self.table.column('stats', width=300)
        ttk.Style(self).configure('ShipModules.Treeview', rowheight=36)
        self.table.configure(style='ShipModules.Treeview')
        self.table.pack(fill='both', expand=True, padx=8)
        self._photos = []
        self.table.insert('', 'end', iid='empty', text='  （空き）', values=('', ''))
        from PIL import ImageTk
        labels = {key: label for key, label, *_ in STATS}
        for module in catalog.modules_for(designer.hull, slot):
            row = catalog.modules[module]
            icon = module_icon(catalog, module)
            photo = ImageTk.PhotoImage(icon) if icon is not None else ''
            if photo:
                self._photos.append(photo)
            parts = [f'{labels[k]} {v:+g}' for k, v in {**row['add'], **row['average']}.items() if k in labels and k != 'build_cost_ic']
            parts += [f'{labels[k]} {v * 100:+g}%' for k, v in row['multiply'].items() if k in labels]
            if 'build_cost_ic' in row['add']:
                parts.append(f'コスト {row["add"]["build_cost_ic"]:+g}')
            self.table.insert('', 'end', iid=module, text='  ' + catalog.name(module), image=photo,
                              values=(catalog.names.get(f'EQ_MOD_CAT_{row["category"]}_TITLE', row['category']), '、'.join(parts[:5])))
        current = designer.chosen.get(slot, 'empty')
        if self.table.exists(current):
            self.table.selection_set(current); self.table.see(current)
        buttons = ttk.Frame(self, padding=8); buttons.pack(fill='x')
        ttk.Button(buttons, text='決定', command=self.accept).pack(side='right')
        ttk.Button(buttons, text='やめる', command=self.destroy).pack(side='right', padx=6)
        self.table.bind('<Double-1>', lambda _e: self.accept())
        self.bind('<Return>', lambda _e: self.accept()); self.bind('<Escape>', lambda _e: self.destroy())
        self.table.focus_set()
        studio = getattr(designer.winfo_toplevel(), '_style_plain_widgets', None)
        if studio:
            studio(self)

    def accept(self):
        chosen = self.table.selection()
        if chosen:
            self.designer.choose(self.slot, chosen[0])
        self.destroy()
