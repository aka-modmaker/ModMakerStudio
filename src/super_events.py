"""Super events: a big full-screen style window with a picture, a headline, a quote and music or a sound,
shown with one scripted effect ({id}_show = yes) from a focus, an event or a decision.

The window is a scripted GUI (player_context) visible while the player country has the flag {id}_open; its
close button clears the flag. The frame, quote box and button pictures are bundled in super_event_assets/
(made by the user) and written into the Mod as DDS together with each event's picture and sound."""
from __future__ import annotations

import copy
import functools
import io
import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core

TITLE = 'スーパーイベント'
ASSETS = Path(__file__).resolve().with_name('super_event_assets')
CANVAS = (1034, 882)                 # size of the bundled frame
PICTURE_BOX = (19, 98, 1016, 774)    # where the event's own picture goes (inside the frame)
TITLE_BOX = (24, 11, 1010, 87)       # black bar at the top
QUOTE_PAD = (30, 18)                 # text inset inside the quote box
ID_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
FILE_RE = re.compile(r'[A-Za-z0-9_]+\Z')
AUDIENCES = (('all', '全プレイヤーに表示'), ('self', 'この効果を実行した国のプレイヤーだけ'))
SOUND_TYPES = ('.wav', '.ogg')
SIZE_RANGE = (50, 120)               # window size in % of the bundled frame (100% = 1034x882)
SCREEN = (1920, 1080)                # the screen drawn around the preview
# Game fonts cannot be scaled freely: each text uses the nearest size the game has.
FONT_STEPS = {
    'title': ((0.9, 'hoi_36header', 36), (0.75, 'hoi_30header', 30), (0, 'hoi_24header', 24)),
    'quote': ((0.9, 'hoi_20b', 20), (0.75, 'hoi_18mbs', 18), (0, 'hoi_16mbs', 16)),
    'author': ((0.9, 'hoi_18mbs', 18), (0, 'hoi_16mbs', 16)),
    'button': ((0.9, 'hoi_24header', 24), (0.75, 'hoi_20b', 20), (0, 'hoi_18mbs', 18)),
}


def default_state():
    return dict(file='studio_super_events', items=[])


def new_item(item_id):
    return dict(id=item_id, title='歴史が動いた', quote='ここに引用文や説明を書きます。\n改行もできます。', author='― 発言者の名前',
                button='閉じる', picture='', sound='', volume='0.8', audience='all', size='100')


def validate_state(data):
    if not isinstance(data, dict) or not isinstance(data.get('items', []), list) or not isinstance(data.get('file', ''), str):
        raise ValueError('スーパーイベントのデータ形式が正しくありません。')
    for item in data.get('items', []):
        if not isinstance(item, dict) or not all(isinstance(item.get(key, ''), str) for key in new_item('x')):
            raise ValueError('スーパーイベントの項目の形式が正しくありません。')


def problems(data, check_files=True):
    """Messages that stop the export (empty when it can be written)."""
    found, seen = [], set()
    if not FILE_RE.fullmatch(data.get('file', '')):
        found.append('出力ファイル名は英数字と _ で入力してください。')
    for index, item in enumerate(data.get('items', []), 1):
        ident = item.get('id', '').strip()
        label = ident or f'{index}件目'
        if not ID_RE.fullmatch(ident):
            found.append(f'{label}：IDは英字または _ で始め、英数字と _ で入力してください。')
        elif ident in seen:
            found.append(f'{label}：IDが重複しています。')
        seen.add(ident)
        if not item.get('title', '').strip():
            found.append(f'{label}：見出しを入力してください。')
        picture, sound = item.get('picture', '').strip(), item.get('sound', '').strip()
        if picture and check_files and not Path(picture).is_file():
            found.append(f'{label}：画像ファイルが見つかりません（{picture}）。')
        if sound:
            if Path(sound).suffix.lower() not in SOUND_TYPES:
                found.append(f'{label}：音は .wav（効果音）か .ogg（音楽）を選んでください。')
            elif check_files and not Path(sound).is_file():
                found.append(f'{label}：音のファイルが見つかりません（{sound}）。')
        try:
            volume = float(item.get('volume', '0.8') or '0.8')
            if not 0 <= volume <= 2:
                raise ValueError
        except ValueError:
            found.append(f'{label}：音量は 0〜2 の数で入力してください（ふつうは 0.8）。')
        size = (item.get('size', '100') or '100').strip().rstrip('%')
        if not size.isdigit() or not SIZE_RANGE[0] <= int(size) <= SIZE_RANGE[1]:
            found.append(f'{label}：大きさは {SIZE_RANGE[0]}〜{SIZE_RANGE[1]}（%）の整数で入力してください（ふつうは 100）。')
    return found


def item_size(item):
    """The window size in % (50-120); 100 when the box is empty or unreadable."""
    text = (item.get('size', '100') or '100').strip().rstrip('%')
    return min(max(int(text), SIZE_RANGE[0]), SIZE_RANGE[1]) if text.isdigit() else 100


def part_name(name, size):
    """Sprite / file name of a frame part at this size (the 100% ones keep their plain names)."""
    return name if size == 100 else f'{name}_{size}'


# --- pictures --------------------------------------------------------------------------------------

def _asset(name):
    from PIL import Image
    return Image.open(ASSETS / f'{name}.png').convert('RGBA')


@functools.lru_cache(maxsize=16)
def asset_parts(size=100):
    """{name: (cropped RGBA image, (x, y))} for the bundled frame parts at this size (%), placed where they sit
    on the frame. Cached: callers must not change the images."""
    from PIL import Image
    scale, parts = size / 100, {}
    for name in ('quote_box', 'frame', 'button'):
        image = _asset(name)
        box = image.getchannel('A').getbbox() or (0, 0) + image.size
        part = image.crop(box)
        if size != 100:
            part = part.resize((max(1, round(part.width * scale)), max(1, round(part.height * scale))), Image.Resampling.LANCZOS)
        parts[name] = (part, (round(box[0] * scale), round(box[1] * scale)))
    return parts


def layout(size=100):
    """Positions and sizes of everything in the window at this size (%), and the game font of each text."""
    scale = size / 100
    def r(value):
        return round(value * scale)
    parts = asset_parts(size)
    (qx, qy), (qw, qh) = parts['quote_box'][1], parts['quote_box'][0].size
    (bx, by), (bw, bh) = parts['button'][1], parts['button'][0].size
    fonts = {key: next((font, points) for minimum, font, points in steps if scale >= minimum) for key, steps in FONT_STEPS.items()}
    return dict(size=size, scale=scale, canvas=(r(CANVAS[0]), r(CANVAS[1])), picture=tuple(r(v) for v in PICTURE_BOX),
                title=tuple(r(v) for v in TITLE_BOX), title_offset=r(20), pad=(r(QUOTE_PAD[0]), r(QUOTE_PAD[1])),
                quote=(qx, qy, qw, qh), button=(bx, by, bw, bh), frame=parts['frame'][1], author_height=max(18, r(26)),
                author_room=r(30), fonts=fonts)


def event_picture(path, size=100):
    """The event's picture cut to fill the picture area (like 'cover'); a plain dark picture when none is chosen."""
    from PIL import Image, ImageOps
    box = layout(size)['picture']
    size = (box[2] - box[0], box[3] - box[1])
    if not path:
        return Image.new('RGBA', size, (46, 50, 56, 255))
    with Image.open(path) as source:
        return ImageOps.fit(source.convert('RGBA'), size, Image.Resampling.LANCZOS)


def dds_bytes(image):
    buffer = io.BytesIO()
    # DXT5 (compressed, with transparency) like the game's own pictures: about a quarter of plain RGBA
    image.convert('RGBA').save(buffer, format='DDS', pixel_format='DXT5')
    return buffer.getvalue()


def composite(item):
    """The whole window as one picture (for the preview), without the text."""
    from PIL import Image
    size = item_size(item)
    place = layout(size)
    canvas = Image.new('RGBA', place['canvas'], (0, 0, 0, 0))
    try:
        canvas.alpha_composite(event_picture(item.get('picture', '').strip(), size), place['picture'][:2])
    except OSError:
        pass
    for image, position in asset_parts(size).values():
        canvas.alpha_composite(image, position)
    return canvas


# --- output ----------------------------------------------------------------------------------------

def _loc(text):
    return core.localisation_text(text)


def _sound_kind(item):
    suffix = Path(item.get('sound', '').strip()).suffix.lower()
    return 'sfx' if suffix == '.wav' else 'song' if suffix == '.ogg' else ''


def build_files(data, check_files=True):
    """{relative path: text} for everything except pictures and sounds (see binary_files)."""
    errors = problems(data, check_files)
    if errors:
        raise ValueError('\n'.join(errors))
    items = data.get('items', [])
    if not items:
        return {}
    stem = data['file']
    sizes = sorted({item_size(item) for item in items}, key=lambda value: (value != 100, value))
    sprites = [f'\tspriteType = {{\n\t\tname = "GFX_{stem}_{part_name(name, size)}"\n\t\ttexturefile = "gfx/interface/{stem}/{part_name(name, size)}.dds"\n\t}}'
               for size in sizes for name in ('quote_box', 'frame', 'button')]
    windows, guis, effects, loc = [], [], [], ['l_japanese:']
    sounds, songs, song_list = [], [], []
    for item in items:
        ident = item['id'].strip()
        sprites.append(f'\tspriteType = {{\n\t\tname = "GFX_{ident}_picture"\n\t\ttexturefile = "gfx/interface/{stem}/{ident}.dds"\n\t}}')
        size = item_size(item)
        place = layout(size)
        tx, ty, tx2, ty2 = place['title']
        qx, qy, qw, qh = place['quote']
        bx, by, _bw, _bh = place['button']
        px, py = place['pad']
        width, height = place['canvas']
        fonts = place['fonts']
        windows.append(f'''\tcontainerWindowType = {{
\t\tname = "{ident}_window"
\t\tposition = {{ x = -{width // 2} y = -{height // 2} }}
\t\tsize = {{ width = {width} height = {height} }}
\t\torientation = center
\t\tmoveable = yes
\t\tclipping = no

\t\ticonType = {{
\t\t\tname = "{ident}_picture"
\t\t\tspriteType = "GFX_{ident}_picture"
\t\t\tposition = {{ x = {place['picture'][0]} y = {place['picture'][1]} }}
\t\t}}
\t\ticonType = {{
\t\t\tname = "{ident}_quote_box"
\t\t\tspriteType = "GFX_{stem}_{part_name('quote_box', size)}"
\t\t\tposition = {{ x = {qx} y = {qy} }}
\t\t}}
\t\ticonType = {{
\t\t\tname = "{ident}_frame"
\t\t\tspriteType = "GFX_{stem}_{part_name('frame', size)}"
\t\t\tposition = {{ x = {place['frame'][0]} y = {place['frame'][1]} }}
\t\t}}
\t\tinstantTextBoxType = {{
\t\t\tname = "{ident}_title"
\t\t\tposition = {{ x = {tx} y = {ty + place['title_offset']} }}
\t\t\tfont = "{fonts['title'][0]}"
\t\t\ttext = "{ident}_title"
\t\t\tmaxWidth = {tx2 - tx}
\t\t\tmaxHeight = {ty2 - ty - place['title_offset']}
\t\t\tformat = centre
\t\t}}
\t\tinstantTextBoxType = {{
\t\t\tname = "{ident}_quote"
\t\t\tposition = {{ x = {qx + px} y = {qy + py} }}
\t\t\tfont = "{fonts['quote'][0]}"
\t\t\ttext = "{ident}_quote"
\t\t\tmaxWidth = {qw - px * 2}
\t\t\tmaxHeight = {qh - py * 2 - place['author_room']}
\t\t\tformat = left
\t\t}}
\t\tinstantTextBoxType = {{
\t\t\tname = "{ident}_author"
\t\t\tposition = {{ x = {qx + px} y = {qy + qh - py - place['author_height']} }}
\t\t\tfont = "{fonts['author'][0]}"
\t\t\ttext = "{ident}_author"
\t\t\tmaxWidth = {qw - px * 2}
\t\t\tmaxHeight = {place['author_height']}
\t\t\tformat = right
\t\t}}
\t\tbuttonType = {{
\t\t\tname = "{ident}_close"
\t\t\tspriteType = "GFX_{stem}_{part_name('button', size)}"
\t\t\tposition = {{ x = {bx} y = {by} }}
\t\t\tbuttonText = "{ident}_button"
\t\t\tbuttonFont = "{fonts['button'][0]}"
\t\t\tclicksound = click_close
\t\t}}
\t}}''')
        guis.append(f'''\t{ident}_gui = {{
\t\tcontext_type = player_context
\t\twindow_name = "{ident}_window"
\t\tvisible = {{ has_country_flag = {ident}_open }}
\t\teffects = {{
\t\t\t{ident}_close_click = {{ clr_country_flag = {ident}_open }}
\t\t}}
\t}}''')
        kind = _sound_kind(item)
        volume = format(float(item.get('volume', '0.8') or '0.8'), 'g')
        play = ''
        if kind == 'sfx':
            sounds.append(f'sound = {{\n\tname = "{ident}_sound"\n\tfile = "{stem}/{ident}.wav"\n}}\n'
                          f'soundeffect = {{\n\tname = {ident}_sfx\n\tsounds = {{\n\t\tsound = {ident}_sound\n\t}}\n\tvolume = {volume}\n\tmax_audible = 1\n}}')
            play = f'\t\tscoped_sound_effect = {ident}_sfx\n'
        elif kind == 'song':
            songs.append(f'music = {{\n\tname = "{ident}_song"\n\tfile = "{ident}.ogg"\n\tvolume = {volume}\n}}')
            song_list.append(f'music = {{\n\tsong = "{ident}_song"\n\tchance = {{\n\t\tfactor = 0\n\t}}\n}}')
            play = f'\t\tscoped_play_song = "{ident}_song"\n'
        show = f'\t\tset_country_flag = {ident}_open\n{play}'
        if item.get('audience', 'all') == 'self':
            body = f'\tif = {{\n\t\tlimit = {{ is_ai = no }}\n{show}\t}}\n'
        else:
            body = f'\tevery_country = {{\n\t\tlimit = {{ is_ai = no }}\n{show}\t}}\n'
        effects.append(f'# スーパーイベント「{item["title"].strip()}」を表示します（NF・イベント・ディシジョンの効果に {ident}_show = yes と書きます）\n'
                       f'{ident}_show = {{\n{body}}}\n{ident}_hide = {{\n\tevery_country = {{ clr_country_flag = {ident}_open }}\n}}')
        loc += [f' {ident}_title:0 "{_loc(item["title"].strip())}"', f' {ident}_quote:0 "{_loc(item.get("quote", "").strip())}"',
                f' {ident}_author:0 "{_loc(item.get("author", "").strip())}"', f' {ident}_button:0 "{_loc(item.get("button", "").strip() or "閉じる")}"']
    files = {
        f'interface/{stem}.gfx': 'spriteTypes = {\n' + '\n'.join(sprites) + '\n}\n',
        f'interface/{stem}.gui': 'guiTypes = {\n' + '\n\n'.join(windows) + '\n}\n',
        f'common/scripted_guis/{stem}.txt': 'scripted_gui = {\n' + '\n'.join(guis) + '\n}\n',
        f'common/scripted_effects/{stem}.txt': '\n\n'.join(effects) + '\n',
        f'localisation/japanese/{stem}_l_japanese.yml': '\n'.join(loc) + '\n',
    }
    if sounds:
        files[f'sound/{stem}.asset'] = '\n\n'.join(sounds) + '\n'
    if songs:
        files[f'music/{stem}.asset'] = '\n\n'.join(songs) + '\n'
        files[f'music/{stem}_songs.txt'] = 'music_station = "base_music"\n\n' + '\n\n'.join(song_list) + '\n'
    return files


def binary_files(data):
    """{relative path: bytes}: the frame parts and every event's picture as DDS, and the sounds as they are."""
    if problems(data) or not data.get('items'):
        return {}
    stem = data['file']
    files = {}
    for size in sorted({item_size(item) for item in data['items']}):
        for name, (image, _) in asset_parts(size).items():
            files[f'gfx/interface/{stem}/{part_name(name, size)}.dds'] = dds_bytes(image)
    for item in data['items']:
        ident = item['id'].strip()
        files[f'gfx/interface/{stem}/{ident}.dds'] = dds_bytes(event_picture(item.get('picture', '').strip(), item_size(item)))
        kind = _sound_kind(item)
        if kind:
            source = Path(item['sound'].strip()).read_bytes()
            files[f'sound/{stem}/{ident}.wav' if kind == 'sfx' else f'music/{ident}.ogg'] = source
    return files


def write_binary(target, payload, backup=True):
    import os
    import tempfile
    import shutil
    from datetime import datetime
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if backup and target.exists():
        if target.read_bytes() == payload:
            return
        folder = target.parent / '.studio_backups'
        folder.mkdir(exist_ok=True)
        shutil.copy2(target, folder / f'{target.name}.{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.bak')
    fd, temporary = tempfile.mkstemp(prefix='.studio_', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


# --- screen ----------------------------------------------------------------------------------------

class SuperEventBuilder(ttk.Frame):
    FIELDS = (('id', 'ID（英数字。例 GER_super_victory）'), ('title', '見出し（上の黒い帯に大きく出ます）'), ('author', '発言者・出典（引用文の右下）'),
              ('button', '閉じるボタンの文字'), ('volume', '音量（0〜2。ふつうは 0.8）'),
              ('size', '大きさ（%。50〜120、ふつうは 100＝1034×882。小さい画面のPCには 80 前後）'))

    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio, self.data, self.selected, self.loading = studio, default_state(), -1, False
        self._preview_image = None
        bar = ttk.Frame(self, padding=8); bar.pack(fill='x')
        ttk.Button(bar, text='＋ 追加', command=self.add).pack(side='left')
        ttk.Button(bar, text='複製', command=self.duplicate).pack(side='left', padx=5)
        ttk.Button(bar, text='削除', command=self.remove).pack(side='left')
        ttk.Button(bar, text='呼び出しコードをコピー', command=self.copy_call).pack(side='left', padx=(12, 0))
        ttk.Button(bar, text='Modへ出力…', command=self.export, style='RemakePrimary.TButton').pack(side='right')
        ttk.Button(bar, text='コードを確認', command=self.preview_code).pack(side='right', padx=5)
        self.file_var = tk.StringVar(value=self.data['file']); ttk.Entry(bar, textvariable=self.file_var, width=24).pack(side='right', padx=(6, 10))
        ttk.Label(bar, text='出力ファイル名').pack(side='right')
        ttk.Label(self, padding=(10, 0), wraplength=1100, justify='left', style='RemakeMuted.TLabel',
                  text='大きな画像・見出し・引用文と音で演出する特別なイベントです。NFの報酬「スーパーイベントを表示」、またはイベント・ディシジョンの効果に'
                       '「ID_show = yes」と書くと表示されます。画像は枠の中（997×676）に合わせて切り取ります。音は .wav なら効果音、.ogg なら音楽として流れます。').pack(fill='x')
        split = ttk.PanedWindow(self, orient='horizontal'); split.pack(fill='both', expand=True, padx=8, pady=8)
        left = ttk.Frame(split); split.add(left, weight=1)
        self.listing = tk.Listbox(left, exportselection=False, width=24); self.listing.pack(fill='both', expand=True)
        self.listing.bind('<<ListboxSelect>>', self.select)
        middle = ttk.Frame(split, padding=(10, 0)); split.add(middle, weight=3)
        self.vars = {}
        for key, label in self.FIELDS[:3]:
            self._entry(middle, key, label)
        ttk.Label(middle, text='引用文・本文（灰色の欄に出ます。改行できます）').pack(anchor='w', pady=(6, 0))
        self.quote = tk.Text(middle, highlightthickness=1, height=5, wrap='word', font=('Yu Gothic UI', 10), undo=True); self.quote.pack(fill='x')
        self.quote.bind('<KeyRelease>', lambda _e: self.changed())
        for key, label in self.FIELDS[3:4]:
            self._entry(middle, key, label)
        ttk.Label(middle, text='画像（PNG・JPG など。空欄なら暗い背景）').pack(anchor='w', pady=(6, 0))
        row = ttk.Frame(middle); row.pack(fill='x')
        self.vars['picture'] = tk.StringVar(); ttk.Entry(row, textvariable=self.vars['picture']).pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='選ぶ…', command=self.choose_picture).pack(side='left', padx=4)
        ttk.Button(row, text='外す', command=lambda: self.vars['picture'].set('')).pack(side='left')
        ttk.Label(middle, text='音（.wav＝効果音、.ogg＝音楽。空欄なら音なし）').pack(anchor='w', pady=(6, 0))
        row = ttk.Frame(middle); row.pack(fill='x')
        self.vars['sound'] = tk.StringVar(); ttk.Entry(row, textvariable=self.vars['sound']).pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='選ぶ…', command=self.choose_sound).pack(side='left', padx=4)
        ttk.Button(row, text='外す', command=lambda: self.vars['sound'].set('')).pack(side='left')
        for key, label in self.FIELDS[4:]:
            self._entry(middle, key, label)
        ttk.Label(middle, text='表示する相手').pack(anchor='w', pady=(6, 0))
        self.audience = ttk.Combobox(middle, state='readonly', values=[label for _, label in AUDIENCES]); self.audience.pack(fill='x')
        self.audience.bind('<<ComboboxSelected>>', lambda _e: self.changed())
        self.call_var = tk.StringVar(); ttk.Label(middle, textvariable=self.call_var, style='RemakeMuted.TLabel').pack(anchor='w', pady=(8, 0))
        for name in ('picture', 'sound'):
            self.vars[name].trace_add('write', lambda *_: self.changed())
        right = ttk.Frame(split); split.add(right, weight=4)
        self.tabs = ttk.Notebook(right); self.tabs.pack(fill='both', expand=True)
        look = ttk.Frame(self.tabs, padding=6); self.tabs.add(look, text='ゲーム内の見た目（プレビュー）')
        self.canvas = tk.Canvas(look, bg='#20242a', highlightthickness=0); self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda _e: self.draw())
        out = ttk.Frame(self.tabs, padding=6); self.code_tab = out; self.tabs.add(out, text='出力コード')
        self.output_text = tk.Text(out, highlightthickness=1, wrap='none', font=('Consolas', 10), state='disabled'); self.output_text.pack(fill='both', expand=True)
        self.file_var.trace_add('write', lambda *_: self.touch())
        self.load()

    def _entry(self, parent, key, label):
        ttk.Label(parent, text=label).pack(anchor='w', pady=(6, 0))
        self.vars[key] = tk.StringVar(); ttk.Entry(parent, textvariable=self.vars[key]).pack(fill='x')
        self.vars[key].trace_add('write', lambda *_: self.changed())

    # --- data ----------------------------------------------------------------------------------

    def current(self):
        items = self.data['items']
        return items[self.selected] if 0 <= self.selected < len(items) else None

    def commit(self):
        item = self.current()
        if item is not None and not self.loading:
            for key in ('id', 'title', 'author', 'button', 'volume', 'size', 'picture', 'sound'):
                item[key] = self.vars[key].get()
            item['quote'] = self.quote.get('1.0', 'end-1c')
            chosen = self.audience.get()
            item['audience'] = next((key for key, label in AUDIENCES if label == chosen), 'all')
        self.data['file'] = self.file_var.get().strip()

    def snapshot(self):
        self.commit()
        return copy.deepcopy(self.data)

    def restore(self, data=None):
        data = copy.deepcopy(data) if data else default_state()
        validate_state(data)
        merged = default_state(); merged.update(data)
        merged['items'] = [dict(new_item(''), **item) for item in merged['items']]
        self.data, self.selected = merged, (0 if merged['items'] else -1)
        self.loading = True
        try:
            self.file_var.set(self.data['file'])
        finally:
            self.loading = False
        self.load()

    def load(self):
        self.loading = True
        try:
            self.listing.delete(0, 'end')
            for item in self.data['items']:
                self.listing.insert('end', f'{item.get("id") or "（ID未入力）"}　{item.get("title", "")}')
            item = self.current()
            if item is not None:
                self.listing.selection_clear(0, 'end'); self.listing.selection_set(self.selected); self.listing.see(self.selected)
            for key in ('id', 'title', 'author', 'button', 'volume', 'size', 'picture', 'sound'):
                self.vars[key].set(item.get(key, '') if item else '')
            self.quote.configure(state='normal'); self.quote.delete('1.0', 'end')
            if item:
                self.quote.insert('1.0', item.get('quote', ''))
            else:
                self.quote.configure(state='disabled')
            self.audience.set(dict(AUDIENCES).get(item.get('audience', 'all'), AUDIENCES[0][1]) if item else '')
        finally:
            self.loading = False
        self.update_call(); self.draw()

    def touch(self):
        if not self.loading and hasattr(self.studio, 'mark_project_changed'):
            try:
                self.studio.mark_project_changed()
            except Exception:
                pass

    def changed(self):
        if self.loading:
            return
        self.commit()
        item = self.current()
        if item is not None:
            self.listing.delete(self.selected); self.listing.insert(self.selected, f'{item.get("id") or "（ID未入力）"}　{item.get("title", "")}')
            self.listing.selection_set(self.selected)
        self.touch(); self.update_call(); self.draw()

    def update_call(self):
        item = self.current()
        self.call_var.set(f'表示するコード： {item["id"].strip()}_show = yes' if item and item.get('id', '').strip() else '')

    def select(self, _=None):
        chosen = self.listing.curselection()
        if not chosen or chosen[0] == self.selected:
            return
        self.commit(); self.selected = chosen[0]; self.load()

    def unique(self, base):
        used = {item.get('id') for item in self.data['items']}
        number = 1
        while f'{base}_{number}' in used:
            number += 1
        return f'{base}_{number}'

    def add(self, item=None):
        self.commit()
        self.data['items'].append(item or new_item(self.unique('super_event')))
        self.selected = len(self.data['items']) - 1
        self.load(); self.touch()
        return self.current()

    def duplicate(self):
        item = self.current()
        if item is None:
            return None
        self.commit()
        copied = copy.deepcopy(item); copied['id'] = self.unique(item.get('id') or 'super_event')
        return self.add(copied)

    def remove(self):
        item = self.current()
        if item is None or not messagebox.askyesno(TITLE, f'「{item.get("title") or item.get("id")}」を削除しますか？', parent=self):
            return False
        del self.data['items'][self.selected]
        self.selected = min(self.selected, len(self.data['items']) - 1)
        self.load(); self.touch()
        return True

    def ids(self):
        return [item['id'].strip() for item in self.snapshot()['items'] if item.get('id', '').strip()]

    # --- files ---------------------------------------------------------------------------------

    def choose_picture(self):
        path = filedialog.askopenfilename(parent=self, title='スーパーイベントの画像', filetypes=[('画像', '*.png *.jpg *.jpeg *.bmp *.tga *.dds *.webp'), ('すべて', '*.*')])
        if path:
            self.vars['picture'].set(path)

    def choose_sound(self):
        path = filedialog.askopenfilename(parent=self, title='スーパーイベントの音', filetypes=[('音（.wav 効果音・.ogg 音楽）', '*.wav *.ogg')])
        if path:
            self.vars['sound'].set(path)

    def copy_call(self):
        item = self.current()
        if not item or not item.get('id', '').strip():
            return None
        code = f'{item["id"].strip()}_show = yes'
        self.clipboard_clear(); self.clipboard_append(code)
        if hasattr(self.studio, 'set_status'):
            self.studio.set_status(f'「{code}」をコピーしました。イベントやディシジョンの効果に貼り付けてください。')
        return code

    # --- preview -------------------------------------------------------------------------------

    def draw(self):
        """The window on a 1920x1080 screen, so its size against the screen can be seen."""
        canvas = self.canvas
        canvas.delete('all')
        item = self.current()
        width, height = max(canvas.winfo_width(), 200), max(canvas.winfo_height(), 200)
        if item is None:
            canvas.create_text(width / 2, height / 2, text='「＋ 追加」でスーパーイベントを作りましょう。', fill='#c8ccd2', font=('Yu Gothic UI', 12))
            return
        try:
            from PIL import ImageTk
            picture = composite(item)
            place = layout(item_size(item))
        except Exception as exc:
            canvas.create_text(width / 2, height / 2, text=f'プレビューを作れません：{exc}', fill='#ff9a9a', width=width - 40)
            return
        scale = min((width - 20) / SCREEN[0], (height - 40) / SCREEN[1])
        screen_left, screen_top = (width - SCREEN[0] * scale) / 2, (height - 20 - SCREEN[1] * scale) / 2
        canvas.create_rectangle(screen_left, screen_top, screen_left + SCREEN[0] * scale, screen_top + SCREEN[1] * scale, fill='#3a4048', outline='#6b7380')
        canvas.create_text(screen_left + 6, screen_top + 4, text=f'画面 {SCREEN[0]}×{SCREEN[1]}', fill='#9aa2ad', anchor='nw', font=('Yu Gothic UI', 8))
        window = place['canvas']
        size = (max(1, int(window[0] * scale)), max(1, int(window[1] * scale)))
        self._preview_image = ImageTk.PhotoImage(picture.resize(size), master=canvas)
        left = screen_left + (SCREEN[0] - window[0]) / 2 * scale
        top = screen_top + (SCREEN[1] - window[1]) / 2 * scale
        canvas.create_image(left, top, image=self._preview_image, anchor='nw')
        tx, ty, tx2, ty2 = place['title']
        qx, qy, qw, qh = place['quote']
        bx, by, bw, bh = place['button']
        px, py = place['pad']
        fonts = place['fonts']
        def at(x, y):
            return left + x * scale, top + y * scale
        def font(key, weight=''):
            points = max(5, int(fonts[key][1] * 0.85 * scale))
            return ('Yu Gothic UI', points, weight) if weight else ('Yu Gothic UI', points)
        canvas.create_text(*at((tx + tx2) / 2, (ty + ty2) / 2), text=item.get('title', ''), fill='white', font=font('title', 'bold'))
        canvas.create_text(*at(qx + px, qy + py), text=item.get('quote', ''), fill='white', anchor='nw', font=font('quote'), width=(qw - px * 2) * scale)
        canvas.create_text(*at(qx + qw - px, qy + qh - py), text=item.get('author', ''), fill='#e6e6e6', anchor='se', font=font('author'))
        canvas.create_text(*at(bx + bw / 2, by + bh / 2), text=item.get('button', '') or '閉じる', fill='white', font=font('button', 'bold'))
        notes = [f'大きさ {place["size"]}%（{window[0]}×{window[1]}）']
        if window[1] > 1000:
            notes.append('高さ1080未満の画面でははみ出します')
        sound = item.get('sound', '').strip()
        if sound:
            kind = '効果音' if _sound_kind(item) == 'sfx' else '音楽' if _sound_kind(item) == 'song' else '（.wav か .ogg を選んでください）'
            notes.append(f'♪ {kind}：{Path(sound).name}')
        canvas.create_text(screen_left, screen_top + SCREEN[1] * scale + 4, text='　'.join(notes), fill='#c8ccd2', anchor='nw', font=('Yu Gothic UI', 9))

    # --- output --------------------------------------------------------------------------------

    def output(self):
        return build_files(self.snapshot())

    def binary_output(self):
        return binary_files(self.snapshot())

    def preview_code(self):
        try:
            files = self.output()
        except ValueError as exc:
            messagebox.showerror(TITLE, str(exc), parent=self); return False
        source = '\n'.join(f'# ===== {path} =====\n{code}' for path, code in files.items()) or '# まだスーパーイベントがありません。「＋ 追加」から作成してください。\n'
        self.output_text.configure(state='normal'); self.output_text.delete('1.0', 'end'); self.output_text.insert('1.0', source); self.output_text.configure(state='disabled')
        self.tabs.select(self.code_tab)
        return True

    def export(self, folder=None):
        try:
            files, binaries = self.output(), self.binary_output()
        except (ValueError, OSError) as exc:
            messagebox.showerror(TITLE, str(exc), parent=self); return False
        if not files:
            messagebox.showinfo(TITLE, '出力するスーパーイベントがありません。', parent=self); return False
        folder = folder or filedialog.askdirectory(title='スーパーイベントを書き出すModフォルダー', parent=self)
        if not folder:
            return False
        root = Path(folder)
        if (root / 'hoi4.exe').exists():
            messagebox.showerror('出力先', 'HOI4本体ではなくModフォルダーを選択してください。', parent=self); return False
        existing = [path for path in list(files) + list(binaries) if (root / path).exists()]
        if existing and not messagebox.askyesno('上書き確認', 'バックアップして更新します。\n' + '\n'.join(existing[:20]), parent=self):
            return False
        try:
            for path, source in files.items():
                target = root / path; target.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_write_text(target, source, encoding='utf-8-sig' if target.suffix == '.yml' else 'utf-8', backup=True)
            for path, payload in binaries.items():
                write_binary(root / path, payload)
        except OSError as exc:
            messagebox.showerror('出力エラー', str(exc), parent=self); return False
        messagebox.showinfo('出力完了', f'スーパーイベントを {len(files) + len(binaries)}ファイル書き出しました。\n{root}', parent=self)
        return True
