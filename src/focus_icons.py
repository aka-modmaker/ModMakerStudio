"""Pro: NF icons on the focus tree. Only the .gfx files the user lists are read, and a texture is
decoded only when a focus that uses it is drawn (cached per icon and size)."""
from __future__ import annotations

from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hoi4modstudio as core

SPRITE_BLOCK = re.compile(r'spriteType\s*=\s*\{(.*?)\}', re.IGNORECASE | re.DOTALL)
NAME = re.compile(r'\bname\s*=\s*"?([A-Za-z0-9_.\-]+)', re.IGNORECASE)
TEXTURE = re.compile(r'texturefile\s*=\s*"([^"]+)"', re.IGNORECASE)
FRAMES = re.compile(r'noOfFrames\s*=\s*(\d+)', re.IGNORECASE)


def default_sources():
    game = core.find_hoi4_install()
    goals = Path(game) / 'interface' / 'goals.gfx' if game else None
    return [str(goals)] if goals and goals.is_file() else []


def mod_root_of(gfx):
    """`<root>/interface/.../x.gfx` -> `<root>`; textures in a .gfx are relative to that root."""
    path = Path(gfx).resolve()
    for parent in path.parents:
        if parent.name.casefold() == 'interface':
            return parent.parent
    return path.parent


def find_definitions(roots, names):
    """The .gfx under `<root>/interface` that defines each of the given sprite names (later roots win)."""
    names, found = set(names), {}
    for root in roots:
        folder = Path(root) / 'interface' if root else None
        if folder is None or not folder.is_dir():
            continue
        for path in sorted(folder.rglob('*.gfx')):
            try:
                text = path.read_text(encoding='utf-8-sig', errors='replace')
            except OSError:
                continue
            if not any(name in text for name in names):
                continue
            for block in SPRITE_BLOCK.finditer(text):
                name = NAME.search(block[1])
                if name and name[1] in names and TEXTURE.search(block[1]):
                    found[name[1]] = str(path)
    return found


class IconLibrary:
    def __init__(self, sources=(), extra_roots=()):
        self.sources = [str(s) for s in sources]
        self.extra_roots = [Path(r) for r in extra_roots if r]
        self.sprites = None          # name -> (texture path or None, frames)
        self.errors = []
        self._images = {}            # (name, size) -> PhotoImage or None
        self._decoded = {}           # name -> PIL image (frame 0) or None
        self.decoded_files = 0

    def configure(self, sources, extra_roots=()):
        sources = [str(s) for s in sources]
        if sources != self.sources or [Path(r) for r in extra_roots if r] != self.extra_roots:
            self.sources, self.extra_roots = sources, [Path(r) for r in extra_roots if r]
            self.sprites = None
            self._images.clear(); self._decoded.clear(); self.decoded_files = 0

    def index(self):
        """Parse only the listed .gfx files (once). Later files override earlier ones, like a mod over the game."""
        if self.sprites is not None:
            return self.sprites
        sprites, self.errors = {}, []
        roots_seen = []
        for source in self.sources:
            path = Path(source)
            try:
                text = path.read_text(encoding='utf-8-sig', errors='replace')
            except OSError as exc:
                self.errors.append(f'{path.name}: {exc}')
                continue
            root = mod_root_of(path)
            roots_seen.append(root)
            for block in SPRITE_BLOCK.finditer(text):
                name, texture = NAME.search(block[1]), TEXTURE.search(block[1])
                if not name or not texture:
                    continue
                relative = Path(texture[1].replace('\\', '/'))
                if relative.is_absolute() or '..' in relative.parts:
                    continue
                frames = FRAMES.search(block[1])
                sprites[name[1]] = (relative, root, int(frames[1]) if frames else 1)
        self._roots = roots_seen + self.extra_roots
        self.sprites = sprites
        return sprites

    def texture_path(self, name):
        entry = self.index().get(name)
        if not entry:
            return None
        relative, root, _ = entry
        for base in [root] + [r for r in getattr(self, '_roots', []) if r != root]:
            candidate = base / relative
            if candidate.is_file():
                return candidate
        return None

    def _decode(self, name):
        if name in self._decoded:
            return self._decoded[name]
        picture = None
        path = self.texture_path(name)
        if path is not None:
            try:
                from PIL import Image
                with Image.open(path) as source:
                    picture = source.convert('RGBA')
                frames = self.index()[name][2]
                if frames > 1:
                    picture = picture.crop((0, 0, max(1, picture.width // frames), picture.height))
                self.decoded_files += 1
            except (OSError, ValueError, ImportError):
                picture = None
        self._decoded[name] = picture
        return picture

    def image(self, name, size, master):
        """PhotoImage fitting a size x size box, or None when the icon is unknown or unreadable."""
        if not name:
            return None
        size = max(12, int(size) // 4 * 4)  # size buckets keep the cache small while zooming
        key = (name, size)
        if key not in self._images:
            picture = self._decode(name)
            if picture is None:
                self._images[key] = None
            else:
                from PIL import Image, ImageTk
                copy = picture.copy()
                copy.thumbnail((size, size), Image.Resampling.LANCZOS)
                self._images[key] = ImageTk.PhotoImage(copy, master=master)
        return self._images[key]


class IconGallery(tk.Toplevel):
    """Icons defined in the chosen .gfx files, one page at a time (only that page's textures are decoded)."""
    PAGE = 24
    COLUMNS = 6

    def __init__(self, app, view):
        super().__init__(app)
        self.app, self.view, self.library = app, view, view.icon_library
        self.title('NFアイコン一覧')
        self.geometry('860x700')
        self.transient(app)
        self.page = 0
        self.names = []
        top = ttk.Frame(self, padding=10)
        top.pack(fill=tk.X)
        ttk.Label(top, text='検索').pack(side=tk.LEFT)
        self.query = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        self.query.trace_add('write', lambda *_: self.filter())
        self.used_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text='このツリーで使用中だけ', variable=self.used_only, command=self.filter).pack(side=tk.LEFT, padx=6)
        ttk.Button(top, text='ファイル設定…', command=view.show_icon_settings).pack(side=tk.LEFT)
        if getattr(app, 'nf_icon_unlocked', False):
            # The /icon picker searches every .gfx of the game and the Mod; what it picks is added to this list.
            ttk.Button(top, text='全フォルダーから探す…', command=app.show_nf_icon_picker).pack(side=tk.LEFT, padx=(6, 0))
        self.grid_frame = ttk.Frame(self, padding=10)
        self.grid_frame.pack(fill=tk.BOTH, expand=True)
        for column in range(self.COLUMNS):
            self.grid_frame.columnconfigure(column, weight=1, uniform='icons')
        foot = ttk.Frame(self, padding=10)
        foot.pack(fill=tk.X)
        ttk.Button(foot, text='← 前', command=lambda: self.turn(-1)).pack(side=tk.LEFT)
        self.page_label = tk.StringVar()
        ttk.Label(foot, textvariable=self.page_label).pack(side=tk.LEFT, padx=8)
        ttk.Button(foot, text='次 →', command=lambda: self.turn(1)).pack(side=tk.LEFT)
        self.status = tk.StringVar(value='クリックで編集中のNFのアイコンに設定、ダブルクリックで設定して閉じます。')
        ttk.Label(foot, textvariable=self.status, wraplength=520).pack(side=tk.RIGHT)
        self.bind('<Prior>', lambda _e: self.turn(-1)); self.bind('<Next>', lambda _e: self.turn(1))
        self.filter()
        entry.focus_set()
        if hasattr(app, '_style_plain_widgets'):
            app._style_plain_widgets(self)

    def filter(self):
        query = self.query.get().strip().casefold()
        used = {nf.get('icon', '') for nf in self.app.focuses}
        self.names = [name for name in self.library.index()
                      if (not query or query in name.casefold()) and (not self.used_only.get() or name in used)]
        self.page = 0
        self.show()

    def turn(self, step):
        pages = max(1, -(-len(self.names) // self.PAGE))
        self.page = (self.page + step) % pages
        self.show()

    def show(self):
        for child in self.grid_frame.winfo_children():
            child.destroy()
        pages = max(1, -(-len(self.names) // self.PAGE))
        self.page_label.set(f'{self.page + 1} / {pages} ページ（{len(self.names)}件）')
        if not self.names:
            ttk.Label(self.grid_frame, text='アイコンがありません。「ファイル設定…」で .gfx ファイルを指定してください。' if not self.view.icon_sources
                      else '該当するアイコンがありません。').grid(row=0, column=0, columnspan=self.COLUMNS, pady=40)
            return
        current = self.app.ent_icon.get().strip() if hasattr(self.app, 'ent_icon') else ''
        for index, name in enumerate(self.names[self.page * self.PAGE:(self.page + 1) * self.PAGE]):
            cell = ttk.Frame(self.grid_frame, padding=4, style='RemakeCard.TFrame' if name == current else 'TFrame')
            cell.grid(row=index // self.COLUMNS, column=index % self.COLUMNS, sticky='nsew', padx=3, pady=3)
            image = self.library.image(name, 76, self)
            picture = ttk.Label(cell, image=image, text='' if image else '画像なし', anchor='center')
            picture.pack(fill=tk.X)
            caption = ttk.Label(cell, text=name.removeprefix('GFX_goal_'), wraplength=120, justify='center', font=('Segoe UI', 7))
            caption.pack(fill=tk.X)
            for widget in (cell, picture, caption):
                widget.bind('<Button-1>', lambda _e, n=name: self.choose(n))
                widget.bind('<Double-Button-1>', lambda _e, n=name: self.choose(n, close=True))
        self.status.set(f'読み込んだ画像 {self.library.decoded_files}件（表示中のページの分だけ読み込みます）')

    def choose(self, name, close=False):
        if not hasattr(self.app, 'ent_icon'):
            return
        self.app._set_entry_value(self.app.ent_icon, name)
        self.app.set_status(f'NFアイコンを {name} にしました。「登録・更新」で反映します。')
        self.status.set(f'設定: {name}（「登録・更新」でNFに反映）')
        if close:
            self.destroy()
        else:
            self.show()


class IconSettings(tk.Toplevel):
    """Choose which .gfx files define NF icons."""

    def __init__(self, app, view):
        super().__init__(app)
        self.app, self.view = app, view
        self.title('NFアイコンの設定')
        self.geometry('720x440')
        self.transient(app)
        body = ttk.Frame(self, padding=14)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, wraplength=680, text='NFアイコンを定義している .gfx ファイルを指定してください（例：ゲームの interface/goals.gfx、Modの interface/*.gfx）。'
                  '指定したファイルだけを読み、画像はツリーに表示するアイコンの分だけ読み込みます。下にあるファイルほど優先します（Modの定義をゲームより下に置くと上書きできます）。').pack(anchor='w')
        self.enabled = tk.BooleanVar(value=view.icons_enabled)
        ttk.Checkbutton(body, text='NFツリーにアイコンを表示する', variable=self.enabled, command=self.apply).pack(anchor='w', pady=(10, 6))
        frame = ttk.Frame(body)
        frame.pack(fill=tk.BOTH, expand=True)
        self.files = tk.Listbox(frame, selectmode=tk.EXTENDED, exportselection=False)
        self.files.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        buttons = ttk.Frame(frame, padding=(8, 0, 0, 0))
        buttons.pack(side=tk.LEFT, fill=tk.Y)
        for text, command in (('ファイルを追加…', self.add), ('ゲームの goals.gfx', self.add_game), ('選択を削除', self.remove), ('↑', lambda: self.move(-1)), ('↓', lambda: self.move(1)), ('アイコン一覧を開く', self.view.show_icon_gallery)):
            ttk.Button(buttons, text=text, command=command).pack(fill=tk.X, pady=2)
        self.status = tk.StringVar()
        ttk.Label(body, textvariable=self.status, wraplength=680).pack(anchor='w', pady=(8, 0))
        ttk.Button(body, text='閉じる', command=self.destroy, style='RemakePrimary.TButton').pack(anchor='e', pady=(8, 0))
        for path in view.icon_sources:
            self.files.insert(tk.END, path)
        self.refresh_status()
        if hasattr(app, '_style_plain_widgets'):
            app._style_plain_widgets(self)

    def sources(self):
        return list(self.files.get(0, tk.END))

    def add(self):
        chosen = filedialog.askopenfilenames(parent=self, title='NFアイコンの .gfx ファイルを選択', filetypes=[('GFX定義', '*.gfx')],
                                             initialdir=str(self.app.workspace_root or '') or None)
        for path in chosen:
            if path not in self.sources():
                self.files.insert(tk.END, str(Path(path)))
        self.apply()
        if chosen:
            self.view.show_icon_gallery()

    def add_game(self):
        for path in default_sources():
            if path not in self.sources():
                self.files.insert(0, path)
        if not default_sources():
            messagebox.showinfo('NFアイコン', 'HOI4本体の interface/goals.gfx が見つかりませんでした。「ファイルを追加…」で指定してください。', parent=self)
        self.apply()

    def remove(self):
        for index in reversed(self.files.curselection()):
            self.files.delete(index)
        self.apply()

    def move(self, step):
        chosen = self.files.curselection()
        if len(chosen) != 1:
            return
        index, target = chosen[0], chosen[0] + step
        if 0 <= target < self.files.size():
            value = self.files.get(index)
            self.files.delete(index); self.files.insert(target, value); self.files.selection_set(target)
            self.apply()

    def apply(self):
        self.view.set_icon_settings(self.sources(), self.enabled.get())
        self.refresh_status()

    def refresh_status(self):
        library = self.view.icon_library
        if not self.view.icon_sources:
            self.status.set('ファイルが指定されていません。アイコンは表示されません。')
            return
        sprites = library.index()
        used = {nf.get('icon', '') for nf in self.app.focuses if nf.get('icon')}
        missing = sorted(name for name in used if name not in sprites)
        self.status.set(f'定義 {len(sprites)}件を読み込みました・読み込んだ画像 {library.decoded_files}件'
                        + (f'・このツリーで定義が見つからないアイコン {len(missing)}件（例 {", ".join(missing[:3])}）' if missing else '')
                        + ('・読めないファイル: ' + ' / '.join(library.errors) if library.errors else ''))
