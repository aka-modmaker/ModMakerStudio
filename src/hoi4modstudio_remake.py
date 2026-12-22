"""Mod Maker Studio: workspace shell around the editors (Blueprint UI; based on Chronicle Forge / HOI4 Mod Studio Pro)."""
from __future__ import annotations
from pathlib import Path
import json
import os
import sys
import traceback
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import hoi4modstudio as core
import remake_support as support
import codex_link
import nf_templates
import plugin_host
import mcp_shim
import threading
import update_check
from changelog import APP_NAME, APP_VERSION, changelog_text
from focus_tree_view import FocusTreeView
from nf_id_feature import NFAutoIdFeature
from balance_of_power import BalanceOfPowerBuilder
from scripted_library import ScriptedLibraryBuilder
from ai_editor import AIEditor
from dynamic_modifiers import DynamicModifierBuilder
from super_events import SuperEventBuilder
import super_events
from advisor_traits import AdvisorTraitBuilder
from shared_focus import SharedFocusBuilder
from bookmark_editor import BookmarkEditor
from idea_list import IdeaListPanel
from country_slots import CountrySlotsPanel
from mod_checker import ModCheckPage
from mod_test import ModTestPage
from flag_picker import FlagPicker, copy_flags, flag_roots
from event_studio import EventStudio
from claude_bridge import Bridge
from character_studio import CharacterStudio
from division_builder import DivisionBuilder
from nf_icon_picker import NFIconPicker

FEATURES = [
    ('home', 'ホーム', '制作の開始とプロジェクトの確認', None),
    ('country', '国家作成', '国家名・政治・外交・初期設定と、初期師団・生産ライン・初期海軍をまとめて作成', 'tab_country'),
    ('divisions', '初期師団・海軍', '国家画面の中のタブ：開始時の師団編成・師団の配備・生産ライン・艦艇の設計と艦隊', 'tab_divisions'),
    ('focus', '国家方針（NF）', '条件と報酬を設定し、ツリーを組み立てる', 'tab_canvas'),
    ('characters', 'キャラクター', '名前を入れて Enter で追加。指導者・将軍・提督・顧問の能力・特性・肖像を編集し、Modへまとめて出力', 'tab_characters'),
    ('events', 'イベント', '本文・発生条件・選択肢を編集し、プレビューからModへ出力', 'tab_event'),
    ('superevents', 'スーパーイベント', '大きな画像・見出し・引用文・音楽や効果音で演出する特別なイベントを作成。NF・イベント・ディシジョンから表示', 'tab_superevents'),
    ('ideas', '国民精神', '一覧から選んで編集。「＋ 追加」で新しい国民精神を作成（最大100件）', 'tab_idea'),
    ('sharednf', '共有NF', 'ベルギーとコンゴのように複数の国のツリーで使う共有NF（shared_focus）を作成。国ごとの位置のずらし（offset）も設定できる', 'tab_sharednf'),
    ('advtraits', '政治顧問の特性', '顧問に付ける特性を国民精神と同じ感覚で作成。補正を入れるとゲームでの表示を確認でき、キャラクター画面の特性候補にも出ます', 'tab_advtraits'),
    ('decisions', '国家形成・ディシジョン', '実行条件・必要州・効果を設定', 'tab_decisions'),
    ('bop', '勢力均衡', '左右の勢力・段階・補正・移動時の効果を作成', 'tab_bop'),
    ('scripted', 'Scripted effects / triggers', 'くり返し使う効果・条件を部品として登録し、NF・イベント・ディシジョンから名前で呼び出す', 'tab_scripted'),
    ('dynmod', 'ダイナミックモディファイア', 'ゲーム中に値が変わる補正を作成。NFやイベントで「〇〇に以下の修正:」と表示して増減できる', 'tab_dynmod'),
    ('ai', 'AI設定', 'NFの優先度（ai_will_do）・イベント選択肢の確率（ai_chance）・AI戦略プランを編集し、AIが進みやすいルートを確認', 'tab_ai'),
    ('bookmark', '国家選択画面', 'シナリオの国家選択に並ぶ大国・小国と、解説文・国民精神・国家方針を編集', 'tab_bookmark'),
    ('map', '世界地図・州ID', '地図を移動し、州を複数選択してIDをコピー', 'tab_map_view'),
    ('states', 'ステート編集', '読み込んだ州の所有国・中核・資源を編集', 'tab_states'),
    ('workspace', 'Modファイル', 'フォルダーからファイルを探し、コードを編集', 'tab_workspace'),
    ('localisation', '翻訳・表示名', '日本語の表示名を確認し、YAMLを保存', 'tab_loc'),
    ('modcheck', 'Mod整合性チェック', 'Mod全体のID重複・参照切れ・画像や翻訳の抜け・構文エラーをまとめて検出', 'tab_modcheck'),
    ('modtest', 'Modテスト', 'ゲームを起動せずに、ゲームが読み込むときに出るエラー（文字コード・未知の効果や補正・画像・名前空間など）を調べる。ゲームの error.log も読み込める', 'tab_modtest'),
    ('plugins', 'プラグイン', 'Python で作った画面（プラグイン）を追加・有効/無効・削除。作り方の説明書と見本もここから', 'tab_plugins'),
]

# Every screen except the home belongs to exactly one group; the lists also give the display order.
FEATURE_GROUPS = (
    ('作成する', ('country', 'divisions', 'focus', 'sharednf', 'characters', 'events', 'superevents', 'ideas', 'advtraits', 'decisions')),
    ('しくみ・部品', ('bop', 'dynmod', 'scripted', 'ai')),
    ('シナリオ・地図', ('bookmark', 'map', 'states')),
    ('ファイル・確認', ('workspace', 'localisation', 'modcheck', 'modtest')),
    ('プラグイン', ('plugins',)),
)


def register_plugin_features(features):
    """Put the screens added by plugins in FEATURES and in the プラグイン group (menus are built from these)."""
    global FEATURE_GROUPS
    FEATURES[:] = [row for row in FEATURES if not row[0].startswith('plugin_')] + list(features)
    FEATURE_GROUPS = tuple(group for group in FEATURE_GROUPS if group[0] != 'プラグイン') + (
        ('プラグイン', ('plugins',) + tuple(row[0] for row in features)),)
# Short hints shown beside the entries of the "その他" menu.
MENU_HINTS = {'divisions': '開始時の師団・生産・海軍', 'superevents': '大きな画像と音楽の演出イベント', 'sharednf': '複数の国で使うNFの枝', 'advtraits': '顧問に付ける特性と補正', 'bop': '左右の勢力と段階', 'dynmod': '値が変わる補正・「以下の修正」', 'scripted': '効果・条件の部品', 'ai': 'AIの優先度・戦略プラン',
              'bookmark': 'シナリオに並ぶ国', 'map': '州IDを調べる', 'states': '所有国・中核・資源', 'workspace': 'Modのファイルを直接編集',
              'localisation': '日本語の表示名', 'modcheck': 'Mod全体の検査', 'modtest': '起動時のエラーを調べる', 'plugins': '画面を足す・管理する'}

FEATURE_KEYWORDS = {
    'superevents': 'スーパーイベント super event 演出 全画面 引用 音楽 BGM 効果音 サウンド 画像 GUI scripted_gui',
    'divisions': '師団 編成 配備 生産ライン 海軍 艦隊 艦艇 戦艦 駆逐艦 空母 潜水艦 OOB naval',
    'country': '経済法 部分動員 徴兵法 初期国民精神 陣営 傀儡 技術 開始日 1939 シナリオ',
    'decisions': 'ミッション 期限 時限 連鎖 mission',
    'map': 'プロビンス プロビ ID province',
    'bop': 'バランス balance',
    'focus': 'バランス 分析 日数 報酬 分岐 比較',
    'dynmod': 'dynamic modifier 動的 補正 変数 修正 以下の修正 ツールチップ 可変 国民精神',
    'ai': 'ai_will_do ai_chance ai_strategy_plans ai_strategy ai_templates ai_equipment 優先度 倍率 ルート 歴史的AI 戦略 プラン 師団編成 装備設計 モジュール 戦い方',
    'scripted': 'スクリプト 部品 共通 効果 条件 関数 再利用 scripted_effects scripted_triggers',
    'characters': '指導者 顧問 将軍 提督',
    'sharednf': '共有 shared_focus 共有ツリー 枝 ベルギー コンゴ 複数の国 オフセット offset 国家方針 NF',
    'advtraits': '特性 顧問 政治顧問 アドバイザー advisor trait leader_traits country_leader 補正',
    'modcheck': 'チェック 整合性 エラー 参照 重複 翻訳抜け 検証 pro',
    'modtest': 'テスト 実行 起動 エラー error.log ログ デバッグ 綴り 未知 効果 条件 補正 BOM 文字コード dds 名前空間',
    'bookmark': 'ブックマーク bookmark シナリオ 国家を選択 開始日 大国 小国',
}

AUTOSAVE_MS = 60_000
TAB_LABELS = {'home':'概要','country':'国家・師団・海軍','focus':'国家方針','characters':'キャラクター','events':'イベント',
              'ideas':'国民精神','decisions':'ディシジョン','map':'地図・州','modcheck':'チェック'}
TAB_COUNTS = {'focus':'focus','characters':'characters','events':'events','ideas':'ideas'}
PAGE_FOR_TARGET = (('共有NF','sharednf'),('共有ツリー','sharednf'),('政治顧問の特性','advtraits'),('ダイナミック','dynmod'),('AI戦略','ai'),('Scripted','scripted'),('国家方針','focus'),('イベント','events'),('キャラクター','characters'),('国民精神','ideas'),
                   ('ディシジョン','decisions'),('勢力均衡','bop'),('国家','country'))
NAV_GLYPHS = {'home':'◆','country':'■','focus':'◇','characters':'●','events':'▶','ideas':'★','sharednf':'◈','advtraits':'☆','decisions':'▲','bop':'⇔','scripted':'ƒ','ai':'♟','dynmod':'±','superevents':'✦','divisions':'▣',
              'bookmark':'≡','map':'◎','states':'□','workspace':'§','localisation':'あ','modcheck':'√','modtest':'▷','plugins':'✚'}
DIRTY_LABEL = '未保存の変更'


def matching_features(query):
    words=query.strip().casefold().split()
    return [row for row in FEATURES if all(word in (' '.join(row[:3])+' '+FEATURE_KEYWORDS.get(row[0],'')).casefold() for word in words)]


class RemakeStudio(core.HOI4NFGeneratorAdvanced):
    def _apply_app_icon(self):
        """Window / taskbar icon (app_icon.ico, bundled next to the code); every dialog inherits it."""
        icon = Path(__file__).resolve().with_name('app_icon.ico')
        if not icon.is_file():
            return
        try:
            if sys.platform == 'win32':
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('ModMakerStudio')
            self.iconbitmap(default=str(icon))
        except (tk.TclError, OSError, AttributeError):
            pass

    def setup_ui(self):
        super().setup_ui()
        # The initial divisions and navy are tabs of the country screen (built with it, see setup_country_tab).
        self.division_builder=DivisionBuilder(self)
        self.character_builder.destroy()
        self.character_builder=CharacterStudio(self.tab_characters,self)
        self.character_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_bop=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_bop,text='勢力均衡')
        self.bop_builder=BalanceOfPowerBuilder(self.tab_bop,self)
        self.bop_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_scripted=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_scripted,text='Scripted effects / triggers')
        self.scripted_builder=ScriptedLibraryBuilder(self.tab_scripted,self)
        self.scripted_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_dynmod=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_dynmod,text='ダイナミックモディファイア')
        self.dynamic_builder=DynamicModifierBuilder(self.tab_dynmod,self)
        self.dynamic_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_superevents=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_superevents,text='スーパーイベント')
        self.super_event_builder=SuperEventBuilder(self.tab_superevents,self)
        self.super_event_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_sharednf=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_sharednf,text='共有NF')
        self.shared_focus_builder=SharedFocusBuilder(self.tab_sharednf,self)
        self.shared_focus_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_advtraits=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_advtraits,text='政治顧問の特性')
        self.advisor_trait_builder=AdvisorTraitBuilder(self.tab_advtraits,self)
        self.advisor_trait_builder.pack(fill=tk.BOTH,expand=True,padx=4,pady=4)
        self.tab_ai=ttk.Frame(self.notebook)
        self.notebook.add(self.tab_ai,text='AI設定')
        self.ai_builder=AIEditor(self.tab_ai,self)
        self.ai_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_bookmark=ttk.Frame(self.notebook,padding=4)
        self.notebook.add(self.tab_bookmark,text='国家選択画面')
        self.bookmark_builder=BookmarkEditor(self.tab_bookmark,self)
        self.bookmark_builder.pack(fill=tk.BOTH,expand=True)
        self.tab_modcheck=ttk.Frame(self.notebook,padding=4)
        self.notebook.add(self.tab_modcheck,text='Mod整合性チェック')
        self.mod_check_page=ModCheckPage(self.tab_modcheck,self)
        self.mod_check_page.pack(fill=tk.BOTH,expand=True)
        self.tab_modtest=ttk.Frame(self.notebook,padding=4)
        self.notebook.add(self.tab_modtest,text='Modテスト')
        self.mod_test_page=ModTestPage(self.tab_modtest,self)
        self.mod_test_page.pack(fill=tk.BOTH,expand=True)
        # plugins: screens written in Python by users (plugin_host); the manager screen comes first
        self.plugin_host=plugin_host.PluginHost(self)
        self.tab_plugins=ttk.Frame(self.notebook,padding=4)
        self.notebook.add(self.tab_plugins,text='プラグイン')
        register_plugin_features(self.plugin_host.load_all())
        self.plugin_manager=plugin_host.PluginManagerPage(self.tab_plugins,self)
        self.plugin_manager.pack(fill=tk.BOTH,expand=True)

    def __init__(self):
        self.remake_ready = False
        self.settings = support.load_settings()
        self.remake_light = self.settings.get('theme', 'light') == 'light'
        self._home_job = None
        self._autosave_job = None
        self._autosaved_snapshot = None
        self._exported_data = None
        self._export_state = 'Mod出力未確認'
        self._reported_errors = set()
        self._error_window = None
        self.sidebar_visible = False
        self._last_feature = None
        super().__init__()
        self._apply_app_icon()
        self.title(f'{APP_NAME} v{APP_VERSION}')
        self._restore_window_size()
        self.minsize(min(1120,self.winfo_screenwidth()-40), min(700,self.winfo_screenheight()-60))
        self._build_remake_shell()
        self.remake_ready = True
        self.focus_tree = FocusTreeView(self)
        self.nf_id_feature = NFAutoIdFeature(self)
        # The ID generator is shown from the start; an empty NF form gets the next ID ready.
        self.nf_id_feature.unlock()
        if self.nf_id_feature.fill_if_empty():
            # A prepared ID is not a user edit: keep the fresh project clean.
            self._nf_form_baseline=self.nf_form_snapshot()
            self._saved_project_snapshot=self._project_snapshot()
        self.nf_icon_unlocked=False
        self.nf_icon_button=None
        self.current_theme='light' if self.remake_light else 'dark'
        self.apply_theme()
        self.navigate('home')
        self.bind_all('<Control-k>', self.focus_command_bar)
        self.bind_all('<Alt-Home>', lambda _: self.navigate('home'))
        self.bind_all('<Control-Shift-S>', self._save_as_shortcut)
        self.bind_all('<Control-Return>', self.quick_nf_register)
        self.bind_all('<MouseWheel>', self._shell_wheel, add='+')
        # Choice boxes and number boxes keep their value under the mouse wheel (it scrolls the page instead).
        for widget_class in ('TCombobox', 'TSpinbox', 'Spinbox'):
            self.bind_class(widget_class, '<MouseWheel>', lambda _e: None)
        self._refresh_home()
        self._render_recent_projects()
        self._autosave_job = self.after(AUTOSAVE_MS, self._autosave_tick)
        self.after(300, self._offer_recovery)
        self.claude_bridge = Bridge(self)
        if self.settings.get('claude_bridge'):
            self.set_claude_link(True, remember=False)
        self._update_claude_badge()
        self.update_mcp_shim()
        self.after(1500, self._start_update_check)
        if self.settings.get('seen_version') != APP_VERSION:
            # First start of this version: show what changed once.
            self.settings['seen_version'] = APP_VERSION
            support.save_settings(self.settings)
            self.after(900, self.show_changelog)
        self.set_status('上部のタブか検索欄（Ctrl+K）から作業を選んでください。')

    # --- Window, settings and recent projects -------------------------------------------------

    def _restore_window_size(self):
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(1480, screen_w-60), min(940, screen_h-80)
        saved = self.settings.get('window') if isinstance(self.settings.get('window'), dict) else {}
        try:
            w, h = (int(v) for v in str(saved.get('size', '')).split('x'))
            width, height = max(900, min(w, screen_w)), max(600, min(h, screen_h))
        except ValueError:
            pass
        self.geometry(f'{width}x{height}')
        if saved.get('zoomed'):
            try:
                self.state('zoomed')
            except tk.TclError:
                pass

    def _store_settings(self):
        try:
            zoomed = self.state() == 'zoomed'
            window = dict(self.settings.get('window') or {}, zoomed=zoomed)
            if not zoomed and self.winfo_width() > 1:
                window['size'] = f'{self.winfo_width()}x{self.winfo_height()}'
            self.settings['window'] = window
        except tk.TclError:
            pass
        self.settings['theme'] = 'light' if self.remake_light else 'dark'
        support.save_settings(self.settings)

    def setup_menu(self):
        super().setup_menu()
        menubar = self.nametowidget(self.cget('menu'))
        file_menu = self.nametowidget(menubar.entrycget(0, 'menu'))
        self.recent_menu = tk.Menu(file_menu, tearoff=False, postcommand=self._fill_recent_menu)
        file_menu.insert_cascade(1, label='最近使ったプロジェクト', menu=self.recent_menu)
        file_menu.insert_command(file_menu.index(tk.END), label='エラーログの場所を開く', command=self.open_log_folder)
        help_menu = self.nametowidget(menubar.entrycget(menubar.index(tk.END), 'menu'))
        help_menu.add_command(label=f'更新内容（v{APP_VERSION}）', command=self.show_changelog)
        help_menu.add_command(label='Claude連携（MCP）…', command=self.show_claude_link)

    def recent_projects(self):
        return [row for row in self.settings.get('recent_projects', []) if isinstance(row, str)]

    def _fill_recent_menu(self):
        self.recent_menu.delete(0, tk.END)
        recent = self.recent_projects()
        for index, path in enumerate(recent, 1):
            self.recent_menu.add_command(label=f'{index}  {Path(path).name}', command=lambda p=path: self.open_recent_project(p))
        if not recent:
            self.recent_menu.add_command(label='（まだありません）', state=tk.DISABLED)
        else:
            self.recent_menu.add_separator()
            self.recent_menu.add_command(label='一覧を消去', command=self.clear_recent_projects)

    def _remember_project(self, path):
        if not path:
            return
        support.remember_recent(self.settings, path)
        support.save_settings(self.settings)
        self._render_recent_projects()

    def clear_recent_projects(self):
        self.settings['recent_projects'] = []
        support.save_settings(self.settings)
        self._render_recent_projects()

    def open_recent_project(self, path):
        if not Path(path).is_file():
            messagebox.showwarning('最近使ったプロジェクト', f'ファイルが見つかりません。一覧から外します。\n{path}', parent=self)
            support.forget_recent(self.settings, path)
            support.save_settings(self.settings)
            self._render_recent_projects()
            return False
        return self.load_project(path)

    def _render_recent_projects(self):
        frame = getattr(self, 'home_recent', None)
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()
        recent = self.recent_projects()[:6]
        if hasattr(self, 'home_recent_count'):
            self.home_recent_count.set(str(len(recent)))
        if not recent:
            ttk.Label(frame, text='保存した・開いたプロジェクトがここに表示されます。', style='RemakeCardText.TLabel').pack(anchor='w')
            return
        for path in recent:
            row = ttk.Frame(frame, style='RemakeCardPlain.TFrame')
            row.pack(fill=tk.X, pady=(0, 4))
            ttk.Button(row, text=Path(path).stem, command=lambda p=path: self.open_recent_project(p), style='RemakeQuiet.TButton').pack(side=tk.LEFT)
            ttk.Label(row, text=str(Path(path).parent), style='RemakeMuted.TLabel').pack(side=tk.LEFT, padx=10)

    def save_project(self):
        saved = super().save_project()
        if saved:
            self._remember_project(self.project_path)
            support.discard_recovery()
            self._autosaved_snapshot = None
        return saved

    def _project_will_be_replaced(self):
        # only now: the unsaved-changes question before this still has to see (and save) every NF tree
        self.focus_trees,self.current_tree=None,0

    def load_project(self, filepath=None):
        if self.focus_context is not None and not self.switch_focus_context(None):
            return False
        previous=(self.focus_trees,self.current_tree)
        loaded = super().load_project(filepath)
        if not loaded:
            self.focus_trees,self.current_tree=previous
        else:
            self._restore_focus_trees()
            self._exported_data = None
            self._export_state = 'Mod出力未確認'
            self._remember_project(self.project_path)
            support.discard_recovery()
            self._autosaved_snapshot = None
        return loaded

    def _save_as_shortcut(self, _event=None):
        if self.tab_workspace is not None and self.notebook.select() == str(self.tab_workspace):
            self.save_code_document_as()
        else:
            self.save_project_as()
        return 'break'

    def _refresh_project_dirty_indicator(self):
        super()._refresh_project_dirty_indicator()
        if not self.remake_ready:
            return
        name = Path(self.project_path).stem if self.project_path else '未保存のプロジェクト'
        title = f"{'● ' if self.project_dirty_var.get() == DIRTY_LABEL else ''}{name} — {APP_NAME} v{APP_VERSION}"
        if self.title() != title:
            self.title(title)

    # --- Autosave and crash recovery ----------------------------------------------------------

    def _autosave_tick(self):
        try:
            self.autosave_now()
        finally:
            self._autosave_job = self.after(AUTOSAVE_MS, self._autosave_tick)

    def autosave_now(self):
        """Write unsaved work to the recovery file. Returns True when a file was written."""
        snapshot = self._project_snapshot()
        if snapshot == self._saved_project_snapshot:
            if self._autosaved_snapshot is not None:
                support.discard_recovery()
                self._autosaved_snapshot = None
            return False
        if snapshot == self._autosaved_snapshot:
            return False
        try:
            support.write_recovery(json.loads(snapshot), self.project_path)
        except OSError:
            return False
        self._autosaved_snapshot = snapshot
        return True

    def _offer_recovery(self):
        rows = support.orphaned_recoveries()
        if not rows:
            return
        entry = rows[0]
        name = Path(entry['project_path']).name if entry['project_path'] else '未保存のプロジェクト'
        answer = messagebox.askyesnocancel('作業の復旧',
            f"前回、保存されずに終了した作業が見つかりました。\n\n対象：{name}\n自動保存：{entry['saved_at'].replace('T', ' ')}\n\n"
            '復旧しますか？\n「いいえ」で復旧データを削除します。「キャンセル」で次回の起動まで保留します。', parent=self)
        if answer is None:
            return
        if answer:
            self.restore_recovery(entry)
        else:
            support.discard_recovery(entry['file'])

    def restore_recovery(self, entry):
        previous=(self.focus_trees,self.current_tree)
        if not super().load_project(str(entry['file'])):
            self.focus_trees,self.current_tree=previous
            return False
        self._restore_focus_trees(entry['file'],mark_saved=False)
        self._exported_data = None
        self._export_state = 'Mod出力未確認'
        original = entry.get('project_path') or ''
        self.project_path = original if original and Path(original).is_file() else None
        self._saved_project_snapshot = ''  # differs from every file on disk until the user saves
        self._autosaved_snapshot = None
        self.autosave_now()
        support.discard_recovery(entry['file'])
        target = Path(original).name if self.project_path else '新しいファイル'
        self.set_status(f'自動保存から作業を復旧しました。保存すると {target} に書き込みます。')
        return True

    # --- Unexpected errors --------------------------------------------------------------------

    def report_callback_exception(self, exc, value, tb):
        text = support.log_exception(exc, value, tb, 'callback')
        if sys.stderr is not None:
            traceback.print_exception(exc, value, tb)
        try:
            self.autosave_now()
        except Exception:
            pass
        key = traceback.format_exception_only(exc, value)[-1] + (traceback.extract_tb(tb)[-1].line or '' if tb else '')
        if key in self._reported_errors or (self._error_window is not None and self._error_window.winfo_exists()):
            self.set_status(f'エラーが発生しました（詳細はエラーログ）：{value}')
            return
        self._reported_errors.add(key)
        self._show_error_dialog(text)

    def _show_error_dialog(self, text):
        window = self._error_window = tk.Toplevel(self)
        window.title('予期しないエラー')
        window.geometry('720x420')
        window.transient(self)
        ttk.Label(window, padding=12, wraplength=680, text=
            '操作中にエラーが発生しました。未保存の変更は復旧用に自動保存しました。作業は続けられますが、念のためプロジェクトを保存してください。\n'
            f'同じエラーは再表示せず、エラーログへ記録します：{support.log_path()}').pack(fill=tk.X)
        details = tk.Text(window, height=12, wrap='none', font=('Consolas', 9))
        details.insert('1.0', text)
        details.configure(state=tk.DISABLED)
        details.pack(fill=tk.BOTH, expand=True, padx=12)
        buttons = ttk.Frame(window, padding=12)
        buttons.pack(fill=tk.X)
        def copy():
            self.clipboard_clear()
            self.clipboard_append(text)
            self.set_status('エラーの詳細をコピーしました')
        ttk.Button(buttons, text='閉じる', command=window.destroy, style='RemakePrimary.TButton').pack(side=tk.RIGHT)
        ttk.Button(buttons, text='ログの場所を開く', command=self.open_log_folder).pack(side=tk.RIGHT, padx=6)
        ttk.Button(buttons, text='詳細をコピー', command=copy).pack(side=tk.RIGHT)
        window.bind('<Escape>', lambda _: window.destroy())
        self._style_plain_widgets(window)
        return window

    def show_changelog(self):
        previous = getattr(self, 'changelog_window', None)
        if previous is not None and previous.winfo_exists():
            previous.lift()
            return previous
        window = self.changelog_window = tk.Toplevel(self)
        window.title(f'更新内容 — {APP_NAME} v{APP_VERSION}')
        window.geometry('760x560')
        window.transient(self)
        ttk.Label(window, text=f'{APP_NAME}  v{APP_VERSION}　更新内容', style='RemakeSection.TLabel', padding=(14, 12)).pack(fill=tk.X)
        frame = ttk.Frame(window, padding=(14, 0))
        frame.pack(fill=tk.BOTH, expand=True)
        text = tk.Text(frame, wrap='word', font=('Yu Gothic UI', 10), spacing1=2, spacing3=2)
        bar = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert('1.0', changelog_text())
        text.tag_configure('version', font=('Yu Gothic UI', 12, 'bold'), spacing1=10, foreground=self.colors['accent'])
        for index, line in enumerate(text.get('1.0', 'end-1c').splitlines(), 1):
            if line.startswith(('v', 'Pro ', 'Remake ')):
                text.tag_add('version', f'{index}.0', f'{index}.end')
        text.configure(state=tk.DISABLED)
        ttk.Button(window, text='閉じる', command=window.destroy, style='RemakePrimary.TButton').pack(anchor='e', padx=14, pady=12)
        window.bind('<Escape>', lambda _: window.destroy())
        self._style_plain_widgets(window)
        return window

    # --- Update notice and user count ----------------------------------------------------------

    def _start_update_check(self):
        """Ask GitHub in the background; the Tk thread picks the answer up with after()."""
        if not update_check.network_allowed():
            return
        self._update_result = None
        def work():
            update_check.count_user_once()
            try:
                self._update_result = ('ok', update_check.newer_release(APP_VERSION))
            except Exception as exc:  # offline or GitHub busy: just stay quiet
                self._update_result = ('error', str(exc))
        threading.Thread(target=work, name='update-check', daemon=True).start()
        self.after(500, self._poll_update_check)

    def _poll_update_check(self):
        result = getattr(self, '_update_result', None)
        if result is None:
            self.after(500, self._poll_update_check); return
        status, release = result
        if status == 'ok' and release:
            self.apply_update_notice(release)

    def apply_update_notice(self, release):
        self.available_update = release
        self.update_notice_button.configure(text=f'新しい版 {release["version"]} があります')
        if not self.update_notice_button.winfo_ismapped():
            self.update_notice_button.pack(side=tk.LEFT, padx=(0, 18), after=self.version_label)
        self.set_status(f'新しい版 {release["version"]} が公開されています。ランチャーから起動すると更新できます。')

    def show_update_notice(self):
        release = getattr(self, 'available_update', None)
        if not release:
            return None
        window = tk.Toplevel(self); window.title('新しい版があります'); window.geometry('620x460'); window.transient(self)
        window.configure(bg=self.colors['root'])
        body = ttk.Frame(window, padding=16, style='RemakeRoot.TFrame'); body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text=f'v{APP_VERSION} → v{release["version"]}', style='RemakeSection.TLabel').pack(anchor='w')
        ttk.Label(body, style='RemakeDescription.TLabel', wraplength=580,
                  text='「ModMakerStudio_Launcher.exe」（ランチャー）から起動すると、「更新して起動」で新しい版に入れ替えられます。'
                       'ランチャーを使っていない場合は、下のボタンから公開ページを開いてダウンロードしてください。').pack(anchor='w', pady=(4, 8))
        text = tk.Text(body, height=12, wrap='char', font=('Yu Gothic UI', 10))
        text.insert('1.0', release.get('notes') or '（更新内容の説明はありません）'); text.configure(state=tk.DISABLED)
        text.pack(fill=tk.BOTH, expand=True)
        row = ttk.Frame(body, style='RemakeRoot.TFrame'); row.pack(fill=tk.X, pady=(10, 0))
        def open_page():
            import webbrowser
            webbrowser.open(release.get('url') or update_check.RELEASES_PAGE)
        ttk.Button(row, text='公開ページを開く', command=open_page, style='RemakePrimary.TButton').pack(side=tk.LEFT)
        ttk.Button(row, text='閉じる', command=window.destroy).pack(side=tk.RIGHT)
        window.bind('<Escape>', lambda _: window.destroy())
        self._style_plain_widgets(window)
        return window

    # --- Claude (MCP) link --------------------------------------------------------------------

    def mcp_command(self):
        """Program and arguments Claude uses to start the MCP server.
        The EXE is registered through mcp.cmd, which every start of the app points at the newest EXE,
        so updating with the launcher does not break the registration."""
        if getattr(sys, 'frozen', False):
            self.update_mcp_shim()
            return mcp_shim.registration()
        return sys.executable, [str(Path(__file__).resolve().with_name('remake_entry.py')), '--mcp']

    def update_mcp_shim(self):
        if not getattr(sys, 'frozen', False):
            return False
        try:
            return mcp_shim.update([sys.executable], APP_VERSION)
        except OSError as exc:
            support.log_exception(type(exc), exc, exc.__traceback__, 'mcp shim')
            return False

    def claude_setup_texts(self):
        program, args = self.mcp_command()
        quoted = ' '.join(f'"{a}"' if ' ' in a else a for a in [program, *args])
        code = f'claude mcp add mod-maker-studio --scope user -- {quoted}'
        desktop = json.dumps({'mcpServers': {'mod-maker-studio': {'command': program, 'args': args}}}, ensure_ascii=False, indent=2)
        return code, desktop

    def _update_claude_badge(self):
        bridge = getattr(self, 'claude_bridge', None)
        if hasattr(self, 'claude_badge'):
            self.claude_badge.set('Claude連携: オン' if bridge and bridge.running else 'Claude連携: オフ')

    def set_claude_link(self, enabled, remember=True):
        try:
            self.claude_bridge.start() if enabled else self.claude_bridge.stop()
        except OSError as exc:
            messagebox.showerror('Claude連携', f'連携を開始できませんでした。\n{exc}', parent=self)
            enabled = False
        if remember:
            self.settings['claude_bridge'] = bool(enabled)
            support.save_settings(self.settings)
        self._update_claude_badge()
        self.set_status('Claude連携をオンにしました。Claudeから操作できます。' if enabled else 'Claude連携をオフにしました。')
        return enabled

    def show_claude_link(self):
        previous = getattr(self, 'claude_window', None)
        if previous is not None and previous.winfo_exists():
            previous.lift(); return previous
        window = self.claude_window = tk.Toplevel(self)
        window.title('Claude・Codex連携（MCP）'); window.geometry('760x780'); window.transient(self)
        window.configure(bg=self.colors['root'])
        body = ttk.Frame(window, padding=16, style='RemakeRoot.TFrame'); body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text='Claude と連携する', style='RemakeSection.TLabel').pack(anchor='w')
        ttk.Label(body, style='RemakeDescription.TLabel', wraplength=700, text='オンにすると、Claude（Claude Code・Claude デスクトップ）や Codex（ChatGPT）から、このアプリで開いているプロジェクトの国家方針・イベント・国民精神・キャラクターを確認・追加できます。'
                  'このPCの中だけで受け付け、外部からは接続できません。プロジェクトの保存とModへの出力は、これまでどおりアプリで確認してから行えます。').pack(anchor='w', pady=(4, 10))
        enabled = tk.BooleanVar(value=self.claude_bridge.running)
        status = tk.StringVar()
        def refresh_status():
            status.set(f'状態: オン（127.0.0.1:{self.claude_bridge.port} で待機中・実行 {self.claude_bridge.calls}回）' if self.claude_bridge.running else '状態: オフ')
        def toggle():
            enabled.set(self.set_claude_link(enabled.get())); refresh_status()
        ttk.Checkbutton(body, text='Claude連携をオンにする（次回の起動時も維持）', variable=enabled, command=toggle).pack(anchor='w')
        ttk.Label(body, textvariable=status, style='RemakeDescription.TLabel').pack(anchor='w', pady=(4, 12)); refresh_status()
        code, desktop = self.claude_setup_texts()
        for title, text, note in (('Claude Code への登録（コマンド・1回だけ）', code, 'ターミナルで実行してください。登録後に Claude Code を開き直すと使えます。'),
                                  ('Claude デスクトップへの登録（claude_desktop_config.json に追記）', desktop, '設定 → 開発者 → 構成を編集 で開くファイルに追記し、Claude デスクトップを再起動してください。')):
            ttk.Label(body, text=title, style='RemakeCardTitle.TLabel').pack(anchor='w', pady=(8, 2))
            box = tk.Text(body, height=2 if title.startswith('Claude Code') else 9, wrap='char', font=('Consolas', 9))
            box.insert('1.0', text); box.configure(state=tk.DISABLED); box.pack(fill=tk.X)
            row = ttk.Frame(body, style='RemakeRoot.TFrame'); row.pack(fill=tk.X, pady=(4, 0))
            ttk.Button(row, text='コピー', command=lambda t=text: (self.clipboard_clear(), self.clipboard_append(t), self.set_status('コピーしました'))).pack(side=tk.LEFT)
            ttk.Label(row, text=note, style='RemakeDescription.TLabel', wraplength=600).pack(side=tk.LEFT, padx=8)
        self._codex_link_section(body)
        ttk.Label(body, text='Claude への頼み方の例', style='RemakeCardTitle.TLabel').pack(anchor='w', pady=(14, 2))
        ttk.Label(body, style='RemakeDescription.TLabel', wraplength=700, text='「日本の工業化ツリーを10個のNFで作って」「MY_events.1 の続きのイベントを2択で作って」「このModの整合性チェックをして直すべき点を教えて」').pack(anchor='w')
        ttk.Button(body, text='閉じる', command=window.destroy, style='RemakePrimary.TButton').pack(anchor='e', pady=(14, 0))
        self._style_plain_widgets(window)
        return window

    def codex_status_text(self):
        program, args = self.mcp_command()
        current = codex_link.registered_command()
        if current is None:
            return 'Codex: まだ登録されていません。'
        if mcp_shim.is_registration(current, codex_link.registered_block()):
            return 'Codex: 登録されています（ランチャーで更新しても、そのまま使えます）。'
        if os.path.normcase(current) == os.path.normcase(program):
            return 'Codex: このアプリが登録されています。'
        return f'Codex: 別のファイルが登録されています（{current}）。もう一度「Codex に登録する」を押すと、このアプリに置き換えます。'

    def register_codex(self):
        program, args = self.mcp_command()
        try:
            path = codex_link.register(program, args)
        except OSError as exc:
            messagebox.showerror('Codex連携', f'Codex の設定ファイルに書き込めませんでした。\n{exc}', parent=self)
            return None
        self.set_status(f'Codex に登録しました（{path}）。Codex を開き直すと使えます。')
        return path

    def _codex_link_section(self, body):
        program, args = self.mcp_command()
        ttk.Label(body, text='Codex（ChatGPT）への登録', style='RemakeCardTitle.TLabel').pack(anchor='w', pady=(8, 2))
        status = tk.StringVar(value=self.codex_status_text())
        row = ttk.Frame(body, style='RemakeRoot.TFrame'); row.pack(fill=tk.X)
        def register():
            if self.register_codex():
                status.set(self.codex_status_text())
        ttk.Button(row, text='Codex に登録する', command=register).pack(side=tk.LEFT)
        command = codex_link.add_command(program, args)
        ttk.Button(row, text='コマンドをコピー', command=lambda: (self.clipboard_clear(), self.clipboard_append(command), self.set_status('コピーしました'))).pack(side=tk.LEFT, padx=6)
        ttk.Label(body, textvariable=status, style='RemakeDescription.TLabel', wraplength=700).pack(anchor='w', pady=(4, 0))
        ttk.Label(body, style='RemakeDescription.TLabel', wraplength=700,
                  text=f'{codex_link.config_path()} に登録します（元のファイルは .bak-modmakerstudio として残します）。登録後に Codex を開き直すと使えます。'
                       'Codex から使うときも、上の「Claude連携をオンにする」をオンにしてください。'
                       '1.2 からは、ランチャーで新しい版に更新しても登録し直す必要はありません（1.1.4 までに登録した人は、一度だけ登録し直してください）。').pack(anchor='w')

    def open_log_folder(self):
        folder = support.data_dir()
        try:
            os.startfile(folder)
        except (AttributeError, OSError):
            messagebox.showinfo('エラーログ', str(folder), parent=self)

    def destroy(self):
        if self.remake_ready:
            self.remake_ready = False
            for job in (self._autosave_job, self._home_job):
                if job:
                    self.after_cancel(job)
            self._store_settings()
            support.discard_recovery()
            if getattr(self, 'claude_bridge', None):
                self.claude_bridge.stop()
        super().destroy()

    def _build_remake_shell(self):
        # Keep the original editors and model intact. Replace only their outer navigation.
        packed = list(self.pack_slaves())
        self._legacy_top = [w for w in packed if w not in (self.main_pane,) and str(w.cget('style') if isinstance(w,ttk.Label) else '') != 'Status.TLabel']
        for widget in self._legacy_top:
            widget.pack_forget()
        self.main_pane.pack_forget()
        # Blueprint chrome: brand, command bar and actions on one row, page tabs below, then an ink rule.
        self.chrome = ttk.Frame(self, style='RemakeChrome.TFrame', padding=(18,10))
        self.chrome.pack(side=tk.TOP,fill=tk.X,before=self.pack_slaves()[0] if self.pack_slaves() else None)
        ttk.Button(self.chrome,text='☰ 全機能',command=self.toggle_sidebar,style='RemakeQuiet.TButton').pack(side=tk.LEFT,padx=(0,14))
        brand=ttk.Frame(self.chrome,style='RemakeChrome.TFrame');brand.pack(side=tk.LEFT)
        ttk.Label(brand,text='Mod Maker',style='RemakeBrand.TLabel').pack(side=tk.LEFT)
        ttk.Label(brand,text='/',style='RemakeBrandAccent.TLabel').pack(side=tk.LEFT)
        ttk.Label(brand,text='Studio',style='RemakeBrand.TLabel').pack(side=tk.LEFT)
        self.version_label=ttk.Label(self.chrome,text=f'v{APP_VERSION}',style='RemakeMono.TLabel');self.version_label.pack(side=tk.LEFT,padx=(8,18))
        # Shown only when GitHub has a newer version (see _start_update_check).
        self.update_notice_button=ttk.Button(self.chrome,text='',command=self.show_update_notice,style='RemakePrimary.TButton')
        self.project_caption=tk.StringVar(value='未保存のプロジェクト')
        ttk.Button(self.chrome,text='すべてをModへ出力',command=self.export_whole_mod,style='RemakePrimary.TButton').pack(side=tk.RIGHT,padx=(8,0))
        ttk.Button(self.chrome,text='プロジェクトを保存',command=self.save_project,style='RemakePrimary.TButton').pack(side=tk.RIGHT,padx=(8,0))
        ttk.Button(self.chrome,text='開く',command=self.load_project,style='RemakeQuiet.TButton').pack(side=tk.RIGHT)
        ttk.Button(self.chrome,text='明るさ',command=self.toggle_theme,style='RemakeQuiet.TButton').pack(side=tk.RIGHT,padx=(0,8))
        self.claude_badge=tk.StringVar(value='Claude連携: オフ')
        ttk.Button(self.chrome,textvariable=self.claude_badge,command=self.show_claude_link,style='RemakeQuiet.TButton').pack(side=tk.RIGHT,padx=(0,8))
        self.workflow_status = tk.StringVar()
        bar=ttk.Frame(self.chrome,style='RemakeCommand.TFrame',padding=(10,2));bar.pack(side=tk.LEFT,fill=tk.X,expand=True,padx=(0,18))
        ttk.Label(bar,text='検索',style='RemakeCommandHint.TLabel').pack(side=tk.LEFT,padx=(0,8))
        self.command_query=tk.StringVar()
        self.command_entry=ttk.Entry(bar,textvariable=self.command_query,style='RemakeCommand.TEntry')
        self.command_entry.pack(side=tk.LEFT,fill=tk.X,expand=True)
        ttk.Label(bar,text='Enterで移動  Ctrl+K',style='RemakeCommandHint.TLabel').pack(side=tk.LEFT,padx=(8,0))
        self.command_entry.bind('<Return>',self.run_command)
        self.command_entry.bind('<Escape>',lambda _e:(self.command_query.set(''),self.notebook.focus_set(),'break')[2])
        self.tabbar=ttk.Frame(self,style='RemakeChrome.TFrame',padding=(14,0))
        self.tabbar.pack(side=tk.TOP,fill=tk.X,after=self.chrome)
        ttk.Label(self.tabbar,textvariable=self.workflow_status,style='RemakeChromeMuted.TLabel').pack(side=tk.BOTTOM,anchor='e')
        self.tab_cells={}
        for key,label in TAB_LABELS.items():
            cell=ttk.Frame(self.tabbar,style='RemakeChrome.TFrame');cell.pack(side=tk.LEFT)
            button=ttk.Button(cell,text=label,style='RemakeTab.TButton',command=lambda k=key:self.navigate(k));button.pack()
            line=tk.Frame(cell,height=3,bd=0,highlightthickness=0);line.pack(fill=tk.X)
            self.tab_cells[key]=(button,line)
        cell=ttk.Frame(self.tabbar,style='RemakeChrome.TFrame');cell.pack(side=tk.LEFT)
        self.more_button=ttk.Menubutton(cell,text='その他 ▾',style='RemakeTab.TMenubutton');self.more_button.pack()
        self.more_line=tk.Frame(cell,height=3,bd=0,highlightthickness=0);self.more_line.pack(fill=tk.X)
        more=self.more_menu=tk.Menu(self.more_button,tearoff=False,font=('Yu Gothic UI',10))
        self.more_choice=tk.StringVar(value='')
        titles={row[0]:row[1] for row in FEATURES}
        for group,keys in FEATURE_GROUPS:
            keys=[key for key in keys if key not in TAB_LABELS and key!='divisions']
            if not keys:continue
            if more.index('end') is not None:more.add_separator()
            # A disabled entry serves as the group heading.
            more.add_command(label=group,state='disabled',font=('Yu Gothic UI',9,'bold'))
            for key in keys:
                more.add_radiobutton(label=NAV_GLYPHS.get(key,'・')+'  '+titles[key],accelerator=MENU_HINTS.get(key,''),variable=self.more_choice,value=key,
                                     command=lambda k=key:self.navigate(k))
        self.more_button['menu']=more
        self.chrome_rule=tk.Frame(self,height=2,bd=0,highlightthickness=0)
        self.chrome_rule.pack(side=tk.TOP,fill=tk.X,after=self.tabbar)
        self.body=ttk.Frame(self,style='RemakeRoot.TFrame')
        remaining=self.pack_slaves()
        self.body.pack(side=tk.TOP,fill=tk.BOTH,expand=True,before=remaining[-1] if remaining else None)
        self.sidebar=tk.Frame(self.body,width=218,bd=0,highlightthickness=0)
        self.sidebar.pack_propagate(False)  # hidden by default; "☰ 全機能" shows it
        self.content=ttk.Frame(self.body,style='RemakeRoot.TFrame',padding=(22,16,22,8))
        self.content.pack(side=tk.LEFT,fill=tk.BOTH,expand=True)
        side_head=ttk.Frame(self.sidebar,style='RemakeSidebar.TFrame',padding=(14,16,14,12));side_head.pack(fill=tk.X)
        ttk.Label(side_head,text='プロジェクト',style='RemakeEyebrow.TLabel').pack(anchor='w')
        ttk.Label(side_head,textvariable=self.project_caption,style='RemakeSidebarName.TLabel',wraplength=185).pack(anchor='w',pady=(7,0))
        self.nav_query=tk.StringVar()
        nav_search=ttk.Entry(side_head,textvariable=self.nav_query)
        nav_search.pack(fill=tk.X,pady=(12,0))
        self.nav_canvas=tk.Canvas(self.sidebar,highlightthickness=0,bd=0)
        side_scroll=ttk.Scrollbar(self.sidebar,command=self.nav_canvas.yview)
        side_scroll.pack(side=tk.RIGHT,fill=tk.Y)
        self.nav_canvas.configure(yscrollcommand=side_scroll.set)
        self.nav_canvas.pack(fill=tk.BOTH,expand=True)
        self.nav_inner=ttk.Frame(self.nav_canvas,style='RemakeSidebar.TFrame')
        nav_window=self.nav_canvas.create_window(0,0,window=self.nav_inner,anchor='nw')
        self.nav_inner.bind('<Configure>',lambda _:self.nav_canvas.configure(scrollregion=self.nav_canvas.bbox('all')))
        self.nav_canvas.bind('<Configure>',lambda e:self.nav_canvas.itemconfigure(nav_window,width=e.width))
        self.nav_buttons={}
        self.nav_groups={}
        titles={row[0]:row[1] for row in FEATURES}
        for group,keys in (('',('home',)),*FEATURE_GROUPS):
            if group:
                self.nav_groups[group]=ttk.Label(self.nav_inner,text=group,style='RemakeNavGroup.TLabel',padding=(16,13,0,5))
                self.nav_groups[group].pack(fill=tk.X)
            for key in keys:
                button=ttk.Button(self.nav_inner,text=NAV_GLYPHS.get(key,'・')+'   '+titles[key],command=lambda k=key:self.navigate(k),style='RemakeNav.TButton')
                button.pack(fill=tk.X,padx=9,pady=2)
                self.nav_buttons[key]=button
        self.nav_query.trace_add('write',lambda *_:self.filter_navigation())
        side_bottom=ttk.Frame(self.sidebar,style='RemakeSidebar.TFrame',padding=12);side_bottom.pack(fill=tk.X,side=tk.BOTTOM)
        ttk.Button(side_bottom,text='Claude連携（MCP）',command=self.show_claude_link,style='RemakeQuiet.TButton').pack(fill=tk.X,pady=(0,6))
        ttk.Button(side_bottom,text='プロジェクト全体をチェック',command=self.check_project,style='RemakeQuiet.TButton').pack(fill=tk.X,pady=(0,6))
        ttk.Button(side_bottom,text='プロジェクトを別名で保存',command=self.save_project_as,style='RemakeQuiet.TButton').pack(fill=tk.X,pady=(0,6))
        ttk.Button(side_bottom,text='明るさを切り替える',command=self.toggle_theme,style='RemakeQuiet.TButton').pack(fill=tk.X)
        self.page_header=ttk.Frame(self.content,style='RemakeRoot.TFrame');self.page_header.pack(fill=tk.X,pady=(0,12))
        title_group=ttk.Frame(self.page_header,style='RemakeRoot.TFrame');title_group.pack(side=tk.LEFT,fill=tk.X,expand=True)
        self.page_title=tk.StringVar();self.page_description=tk.StringVar()
        ttk.Label(title_group,textvariable=self.page_title,style='RemakeTitle.TLabel').pack(anchor='w')
        self.page_desc_label=ttk.Label(title_group,textvariable=self.page_description,style='RemakeDescription.TLabel',wraplength=820)
        self.page_desc_label.pack(anchor='w',pady=(4,0))
        self.content.bind('<Configure>',lambda e:self.page_desc_label.configure(wraplength=max(300,e.width-70)))
        self.nf_views=ttk.Frame(self.content,style='RemakeRoot.TFrame')
        for title,tab in (('ツリー',self.tab_canvas),('一覧',self.tab_list),('生成コード',self.tab_code)):
            ttk.Button(self.nf_views,text=title,command=lambda p=tab:self.notebook.select(p),style='RemakeQuiet.TButton').pack(side=tk.LEFT,padx=(0,6))
        # Which tree the NF screen edits: the project's own tree or one of the shared branches (共有NF).
        self.focus_context_var=tk.StringVar()
        self.focus_context_box=ttk.Combobox(self.nf_views,textvariable=self.focus_context_var,state='readonly',width=34)
        self.focus_context_box.pack(side=tk.RIGHT)
        self.focus_context_box.bind('<<ComboboxSelected>>',lambda _e:self._choose_focus_context())
        ttk.Button(self.nf_views,text='ツリー削除',command=self.delete_focus_tree,style='RemakeQuiet.TButton').pack(side=tk.RIGHT,padx=(6,0))
        ttk.Button(self.nf_views,text='＋ ツリー追加',command=self.add_focus_tree,style='RemakeQuiet.TButton').pack(side=tk.RIGHT,padx=(6,0))
        # (the box itself is packed first, so it sits right of these buttons)
        ttk.Label(self.nf_views,text='編集中のツリー',style='RemakeDescription.TLabel').pack(side=tk.RIGHT,padx=(12,6))
        self.focus_context_note=ttk.Label(self.nf_views,text='',style='RemakeDescription.TLabel')
        self.focus_context_note.pack(side=tk.RIGHT)
        self.refresh_focus_contexts()
        self.nf_actions=ttk.Frame(self.content,style='RemakeRoot.TFrame')
        for title,action in (('登録・更新  Ctrl+Enter',self.quick_nf_register),('登録して次へ',self.quick_nf_chain),('選択NFの続き',self.quick_nf_child),('新規',self.quick_nf_new)):
            button=ttk.Button(self.nf_actions,text=title,command=action);button.pack(side=tk.LEFT,padx=(0,5))
            if action==self.quick_nf_register:button.bind('<Shift-Button-1>',self.add_nf_as_parent)
        ttk.Button(self.nf_actions,text='テンプレートから追加…',command=lambda:nf_templates.open_dialog(self),style='RemakeQuiet.TButton').pack(side=tk.RIGHT)
        ttk.Button(self.nf_actions,text='テンプレート登録',command=lambda:nf_templates.register_selected(self),style='RemakeQuiet.TButton').pack(side=tk.RIGHT,padx=(0,5))
        ttk.Label(self.nf_actions,text='Shift+クリックで登録すると、次のNFの親・前提にして1段下へ',style='RemakeDescription.TLabel').pack(side=tk.LEFT,padx=8)
        self.btn_add_nf.bind('<Shift-Button-1>',self.add_nf_as_parent)
        self.main_pane.pack(in_=self.content,fill=tk.BOTH,expand=True,padx=0,pady=0)
        self.main_pane.lift()
        self.notebook.configure(style='Remake.TNotebook')
        self.tab_home=ttk.Frame(self.notebook,style='RemakeRoot.TFrame')
        self.notebook.add(self.tab_home,text='ホーム')
        self.notebook.insert(0,self.tab_home)
        self._build_home()
        # The inherited status variable remains the single status source.

    def _build_home(self):
        canvas=tk.Canvas(self.tab_home,highlightthickness=0,bd=0)
        self.home_canvas=canvas
        scroll=ttk.Scrollbar(self.tab_home,command=canvas.yview);canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT,fill=tk.Y);canvas.pack(fill=tk.BOTH,expand=True)
        form=ttk.Frame(canvas,style='RemakeRoot.TFrame',padding=(4,0,8,20))
        window=canvas.create_window(0,0,window=form,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        form.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        self._home_separators=[];self._home_vars=[]
        hero=ttk.Frame(form,style='RemakeRoot.TFrame');hero.pack(fill=tk.X,pady=(4,20))
        left=ttk.Frame(hero,style='RemakeRoot.TFrame');left.pack(side=tk.LEFT,fill=tk.X,expand=True)
        self.home_eyebrow=tk.StringVar(value='PROJECT')
        ttk.Label(left,textvariable=self.home_eyebrow,style='RemakeEyebrowAccent.TLabel').pack(anchor='w')
        ttk.Label(left,textvariable=self.project_caption,style='RemakeHeroTitle.TLabel').pack(anchor='w',pady=(4,2))
        self.home_subtitle=tk.StringVar()
        ttk.Label(left,textvariable=self.home_subtitle,style='RemakeDescription.TLabel').pack(anchor='w')
        strip=ttk.Frame(hero,style='RemakeCard.TFrame',padding=1);strip.pack(side=tk.RIGHT,anchor='s')
        self.home_counts={}
        for i,(key,title) in enumerate((('focus','国家方針'),('events','イベント'),('characters','キャラクター'),('ideas','国民精神'))):
            cell=ttk.Frame(strip,style='RemakeCardPlain.TFrame',padding=(20,10,22,10));cell.grid(row=0,column=i*2,sticky='nsew')
            var=self.home_counts[key]=tk.StringVar(value='0')
            ttk.Label(cell,textvariable=var,style='RemakeMetric.TLabel').pack(anchor='w')
            ttk.Label(cell,text=title,style='RemakeMuted.TLabel').pack(anchor='w')
            if i<3:
                line=tk.Frame(strip,width=1,bd=0,highlightthickness=0);line.grid(row=0,column=i*2+1,sticky='ns')
                self._home_separators.append(line)
        board=ttk.Frame(form,style='RemakeRoot.TFrame');board.pack(fill=tk.X,pady=(0,18))
        def column(index,title):
            card=ttk.Frame(board,style='RemakeCard.TFrame',padding=1);card.grid(row=0,column=index,sticky='nsew',padx=(0,14) if index<2 else 0)
            board.columnconfigure(index,weight=1,uniform='board')
            head=ttk.Frame(card,style='RemakeCardPlain.TFrame',padding=(16,12));head.pack(fill=tk.X)
            ttk.Label(head,text=title,style='RemakeCardTitle.TLabel').pack(side=tk.LEFT)
            count=tk.StringVar(head);self._home_vars.append(count);ttk.Label(head,textvariable=count,style='RemakeCountTag.TLabel',padding=(8,1)).pack(side=tk.RIGHT)
            rule=tk.Frame(card,height=1,bd=0,highlightthickness=0);rule.pack(fill=tk.X);self._home_separators.append(rule)
            body=ttk.Frame(card,style='RemakeCardPlain.TFrame',padding=(16,12,16,16));body.pack(fill=tk.BOTH,expand=True)
            return body,count
        self.home_issues,self.home_issue_count=column(0,'要確認')
        self._home_issue_signature=None
        self.home_recent,self.home_recent_count=column(1,'最近のプロジェクト')
        quick,quick_count=column(2,'すぐに作る');quick_count.set('5')
        for text,key in (('国家を作る','country'),('国家方針（NF）を追加','focus'),('イベントを書く','events'),('キャラクターを追加','characters'),('Mod全体をチェック','modcheck')):
            ttk.Button(quick,text='→  '+text,command=lambda k=key:self.navigate(k),style='RemakeRow.TButton').pack(fill=tk.X,pady=(0,6))
        row=ttk.Frame(form,style='RemakeRoot.TFrame');row.pack(fill=tk.X,pady=(0,18))
        row.columnconfigure(0,weight=1,uniform='row');row.columnconfigure(1,weight=1,uniform='row')
        ink=ttk.Frame(row,style='RemakeInk.TFrame',padding=22);ink.grid(row=0,column=0,sticky='nsew',padx=(0,14))
        ttk.Label(ink,text='CLAUDE',style='RemakeInkEyebrow.TLabel').pack(anchor='w')
        self.home_claude=tk.StringVar()
        ttk.Label(ink,textvariable=self.home_claude,style='RemakeInkText.TLabel',wraplength=520).pack(anchor='w',pady=(8,12))
        ttk.Button(ink,text='Claude連携を開く',command=self.show_claude_link,style='RemakeInvert.TButton').pack(anchor='w')
        note=ttk.Frame(row,style='RemakeCard.TFrame',padding=22);note.grid(row=0,column=1,sticky='nsew')
        ttk.Label(note,text='作業の流れ',style='RemakeCardTitle.TLabel').pack(anchor='w')
        ttk.Label(note,text='1 入力・編集  →  2 プロジェクトを保存（Ctrl+S）  →  3 チェック  →  4 「すべてをModへ出力」（各画面からも出力できます）',style='RemakeCardText.TLabel',wraplength=520).pack(anchor='w',pady=(8,0))
        self.home_project_note=tk.StringVar()
        ttk.Label(note,textvariable=self.home_project_note,style='RemakeCardText.TLabel',wraplength=520).pack(anchor='w',pady=(8,10))
        buttons=ttk.Frame(note,style='RemakeCardPlain.TFrame');buttons.pack(anchor='w')
        self.home_export_button=ttk.Button(buttons,text='すべてをModへ出力',command=self.export_whole_mod,style='RemakePrimary.TButton')
        self.home_export_button.pack(side=tk.LEFT,padx=(0,8))
        ttk.Button(buttons,text='プロジェクトを開く',command=self.load_project,style='RemakeQuiet.TButton').pack(side=tk.LEFT)
        ttk.Button(buttons,text=f'更新内容（v{APP_VERSION}）',command=self.show_changelog,style='RemakeQuiet.TButton').pack(side=tk.LEFT,padx=8)
        ttk.Label(form,text='すべての機能',style='RemakeSection.TLabel').pack(anchor='w',pady=(0,8))
        titles={row[0]:row[1] for row in FEATURES}
        for group,keys in FEATURE_GROUPS:
            ttk.Label(form,text=group,style='RemakeDescription.TLabel').pack(anchor='w',pady=(2,5))
            grid=ttk.Frame(form,style='RemakeRoot.TFrame');grid.pack(fill=tk.X)
            for i,key in enumerate(keys):
                r,col=divmod(i,4)
                ttk.Button(grid,text=titles[key],command=lambda k=key:self.navigate(k),style='RemakeFeature.TButton').grid(row=r,column=col,sticky='ew',padx=(0,10) if col<3 else 0,pady=(0,10))
            for col in range(4):grid.columnconfigure(col,weight=1,uniform='features')

    # --- 編集中のツリー: the NF screen edits the project's tree or a shared branch ------------------

    focus_context=None      # None = the project's own tree, otherwise the index of a shared branch
    _main_focuses=None      # the project's focuses while a shared branch is on the NF screen
    _main_nf_draft=None

    def shared_branches(self):
        builder=getattr(self,'shared_focus_builder',None)
        return builder.data['branches'] if builder is not None else []

    def main_focuses(self):
        return self.focuses if self.focus_context is None else self._main_focuses

    def sync_focus_context(self):
        """Store the NF screen's list into the edited branch (deleting a focus replaces the list)."""
        branches=self.shared_branches()
        if self.focus_context is not None and 0<=self.focus_context<len(branches):
            branches[self.focus_context]['focuses']=self.focuses

    def drop_focus_context(self):
        """A project is being opened or reset: it sets self.focuses itself."""
        self.focus_context=None;self._main_focuses=None;self._main_nf_draft=None
        self.refresh_focus_contexts()

    def switch_focus_context(self,index,confirm=True):
        branches=self.shared_branches()
        if index is not None and not 0<=index<len(branches):return False
        if index==self.focus_context:
            self.refresh_focus_contexts();return True
        if self.focus_context is None and self.is_code_edited:
            if not confirm or not messagebox.askyesno('編集中のツリー','生成コードを手で編集しています。共有ツリーに切り替えると、その編集は破棄されてNFから作り直されます。続けますか？',parent=self):
                if confirm:self.refresh_focus_contexts()
                return False
        draft=self.nf_form_snapshot() if self.focus_context is None else None
        if not self.clear_nf_form(confirm=confirm):
            self.refresh_focus_contexts();return False
        self.sync_focus_context()
        if self.focus_context is None:
            self._main_focuses=self.focuses;self._main_nf_draft=draft
        self.focus_context=index
        self.focuses=self._main_focuses if index is None else branches[index]['focuses']
        if index is None:
            draft=self._main_nf_draft;self._main_focuses=None;self._main_nf_draft=None
        self.editing_nf_id=None
        self.update_outputs(force_rebuild=True)
        if index is None and draft:
            try:self.restore_nf_form(draft)
            except (ValueError,KeyError,TypeError):pass
        if hasattr(self,'reset_map_view'):self.reset_map_view()
        self._refresh_home_values()
        self.refresh_focus_contexts()
        builder=getattr(self,'shared_focus_builder',None)
        if builder is not None:builder.refresh();builder.refresh_focuses()
        label=self.focus_context_var.get()
        self.set_status(f'編集中のツリー：{label}')
        return True

    def _focus_context_labels(self):
        return self._tree_labels()+[f'共有NF：{b["label"] or b["file"]}（{b["file"]}）' for b in self.shared_branches()]

    # --- NF tree slots: one project can hold several focus trees (one file each) -----------------

    focus_trees=None    # every tree as a dict; the current one lives in self.focuses and the tree fields
    current_tree=0

    def _tree_state(self):
        """The current project tree as a slot (also while a shared branch is on the NF screen)."""
        shared=self.focus_context is not None
        if shared:self.sync_focus_context()
        return dict(focuses=self._main_focuses if shared else self.focuses,
                    tree_id=self.ent_tree_id.get(),tag=self.ent_tag.get(),
                    imported_tree_prefix=self.imported_tree_prefix,imported_tree_suffix=self.imported_tree_suffix,
                    manual_focus_code=None if shared or not self.is_code_edited else self.txt_code.get('1.0','end-1c'),
                    nf_draft=self._main_nf_draft if shared else self.nf_form_snapshot())

    def all_focus_trees(self):
        trees=list(self.focus_trees or [None])
        trees[self.current_tree]=self._tree_state()
        return trees

    def _tree_labels(self):
        trees=self.focus_trees or [None]
        if len(trees)==1:return ['このプロジェクトのツリー']
        labels=[]
        for index,tree in enumerate(trees):
            tree_id=self.ent_tree_id.get() if index==self.current_tree else (tree or {}).get('tree_id','')
            labels.append(f'NFツリー{index+1}：{(tree_id or "").strip() or "my_focus_tree"}')
        return labels

    def _apply_tree(self,tree):
        self.focuses=tree.get('focuses') if isinstance(tree.get('focuses'),list) else []
        self.imported_tree_prefix=tree.get('imported_tree_prefix');self.imported_tree_suffix=tree.get('imported_tree_suffix')
        self._set_entry_value(self.ent_tree_id,tree.get('tree_id') or 'my_focus_tree')
        self._set_entry_value(self.ent_tag,tree.get('tag') or 'GER')
        self.editing_nf_id=None
        self.is_code_edited=False
        self.update_outputs(force_rebuild=True)
        manual=tree.get('manual_focus_code')
        if isinstance(manual,str):
            self.txt_code.delete('1.0',tk.END);self.txt_code.insert('1.0',manual);self.is_code_edited=True
        self.update_ui_state()
        if tree.get('nf_draft'):
            try:self.restore_nf_form(tree['nf_draft'])
            except (ValueError,KeyError,TypeError):pass
        if hasattr(self,'reset_map_view'):self.reset_map_view()
        self._refresh_home_values()

    def switch_tree(self,index,confirm=True):
        """Show another project tree on the NF screen (its unsaved form input is kept with it)."""
        if not 0<=index<len(self.focus_trees or [None]):return False
        if self.focus_context is not None and not self.switch_focus_context(None,confirm=confirm):return False
        if index==self.current_tree:
            self.refresh_focus_contexts();return True
        trees=self.all_focus_trees()
        if not self.clear_nf_form(confirm=confirm):
            self.refresh_focus_contexts();return False
        self.focus_trees=trees;self.current_tree=index
        self._apply_tree(trees[index])
        self.refresh_focus_contexts()
        self.set_status(f'編集中のツリー：{self.focus_context_var.get()}')
        return True

    def add_focus_tree(self,tree_id=None,tag=None):
        trees=self.all_focus_trees()
        used={str(t.get('tree_id','')).strip() for t in trees}
        number=len(trees)+1
        while not tree_id:
            candidate=f'my_focus_tree_{number}'
            tree_id=None if candidate in used else candidate
            number+=1
        if tree_id in used:
            messagebox.showwarning('ツリー追加',f'ツリーID {tree_id} はすでにあります。',parent=self);return False
        added=dict(focuses=[],tree_id=tree_id,tag=tag or self.ent_tag.get(),imported_tree_prefix=None,imported_tree_suffix=None,manual_focus_code=None,nf_draft=None)
        previous=(self.focus_trees,self.current_tree)
        self.focus_trees=trees+[added]
        if not self.switch_tree(len(self.focus_trees)-1):
            self.focus_trees,self.current_tree=previous;self.refresh_focus_contexts();return False
        self.set_status(f'NFツリー {tree_id} を追加しました。ツリーIDは「生成コード」の上の欄で変えられます（出力ファイル名にもなります）。')
        return True

    def delete_focus_tree(self,confirm=True):
        trees=self.all_focus_trees()
        if len(trees)<=1:
            if confirm:messagebox.showinfo('ツリー削除','NFツリーが1つだけのときは削除できません。',parent=self)
            return False
        if self.focus_context is not None and not self.switch_focus_context(None,confirm=confirm):return False
        trees=self.all_focus_trees();current=trees[self.current_tree]
        name=(current.get('tree_id') or '').strip() or 'my_focus_tree'
        if confirm and not messagebox.askyesno('ツリー削除',f'NFツリー「{name}」（NF {len(current.get("focuses") or [])}件）を削除しますか？\nこのツリーのNFもすべて削除されます。',parent=self):
            return False
        self.clear_nf_form(confirm=False)
        del trees[self.current_tree]
        self.focus_trees=trees;self.current_tree=max(0,self.current_tree-1)
        self._apply_tree(trees[self.current_tree])
        if len(trees)==1:self.focus_trees=None;self.current_tree=0
        self.refresh_focus_contexts()
        self.set_status(f'NFツリー {name} を削除しました。')
        return True

    def focus_tree_outputs(self):
        """{path: focus_tree file} for every project tree; IDs must not clash between trees."""
        files,seen={},{}
        trees=self.all_focus_trees()
        for index,tree in enumerate(trees):
            if index==self.current_tree:
                if not tree['focuses']:continue
                with self.main_focus_context():
                    self.update_outputs(force_rebuild=False)
                    code=self.txt_code.get('1.0','end-1c')
            else:
                if not tree.get('focuses'):continue
                manual=tree.get('manual_focus_code')
                code=manual if isinstance(manual,str) else self.focus_tree_source(tree['focuses'],tree.get('tree_id'),tree.get('tag'),
                                                                                    tree.get('imported_tree_prefix'),tree.get('imported_tree_suffix'))
            tree_id=(tree.get('tree_id') or '').strip() or 'my_focus_tree'
            path=f'common/national_focus/{tree_id}.txt'
            if path in files:raise ValueError(f'ツリーID {tree_id} が複数のNFツリーで使われています。ツリーごとに違うIDにしてください。')
            for nf in tree['focuses']:
                if nf['id'] in seen:
                    raise ValueError(f'NFのID {nf["id"]} が、ツリー {seen[nf["id"]]} と {tree_id} の両方にあります。NFのIDはツリーをまたいでも重ならないようにしてください。')
                seen[nf['id']]=tree_id
            files[path]=code
        return files

    def refresh_focus_contexts(self):
        box=getattr(self,'focus_context_box',None)
        if box is None:return
        labels=self._focus_context_labels()
        box.configure(values=labels)
        count=len(self.focus_trees or [None])
        index=self.current_tree if self.focus_context is None else self.focus_context+count
        self.focus_context_var.set(labels[index] if index<len(labels) else labels[0])
        self.focus_context_note.configure(text='共有NFを編集中：出力は「共有NF」画面から' if self.focus_context is not None else '')

    def _choose_focus_context(self):
        index=self.focus_context_box.current()
        count=len(self.focus_trees or [None])
        if index<0:return
        if index<count:
            self.switch_tree(index)
        else:
            self.switch_focus_context(index-count)

    def main_focus_context(self):
        """`with app.main_focus_context():` — the project's own focuses on self.focuses for a while
        (checks, the Claude link), then the edited shared branch again."""
        import contextlib
        @contextlib.contextmanager
        def swapped():
            if self.focus_context is None:
                yield;return
            self.sync_focus_context()
            index,shared=self.focus_context,self.focuses
            self.focuses,self.focus_context=self._main_focuses,None
            try:yield
            finally:
                self._main_focuses=self.focuses
                self.focuses,self.focus_context=shared,index
                self.update_outputs(force_rebuild=True)
        return swapped()

    def generate_focus_tree_code(self):
        branches=self.shared_branches()
        if self.focus_context is None or not 0<=self.focus_context<len(branches):
            return super().generate_focus_tree_code()
        from shared_focus import branch_source
        self.sync_focus_context()
        code=branch_source(branches[self.focus_context],self._focus_block_code)
        self.txt_code.delete('1.0',tk.END);self.txt_code.insert(tk.END,code)

    def generate_loc_code(self):
        """The translation covers every project tree (and never the shared branch on the NF screen)."""
        others=[nf for index,tree in enumerate(self.focus_trees or []) if index!=self.current_tree for nf in (tree or {}).get('focuses') or []]
        if self.focus_context is None and not others:
            return super().generate_loc_code()
        shown=self.focuses
        self.focuses=list(self._main_focuses if self.focus_context is not None else shown)+others
        try:return super().generate_loc_code()
        finally:self.focuses=shown

    def _project_data(self):
        data=super()._project_data()
        if self.focus_context is not None:
            data['focuses']=self._main_focuses
            data['nf_draft']=self._main_nf_draft
            data['manual_focus_code']=None
        if self.focus_trees and len(self.focus_trees)>1:
            data['focus_trees']=self.all_focus_trees();data['current_tree']=self.current_tree
        return data

    def _restore_focus_trees(self,path=None,mark_saved=True):
        """After a project was opened: its other NF trees (the current one is already on screen)."""
        try:
            import json as _json
            data=_json.loads(Path(path or self.project_path).read_text(encoding='utf-8-sig'))
        except (OSError,ValueError,TypeError):
            data={}
        trees=data.get('focus_trees')
        if isinstance(trees,list) and len(trees)>1:
            self.focus_trees=trees;self.current_tree=min(max(int(data.get('current_tree',0) or 0),0),len(trees)-1)
        self.refresh_focus_contexts();self._refresh_home_values()
        if mark_saved:
            self._saved_project_snapshot=self._project_snapshot()
            self.project_dirty_var.set('保存済み')

    def import_focus_tree(self):
        if self.focus_context is not None and not self.switch_focus_context(None):return
        return super().import_focus_tree()

    def feature_for_tab(self):
        current=self.notebook.select()
        if hasattr(self,'tab_home') and current==str(self.tab_home):return 'home'
        if current in {str(self.tab_canvas),str(self.tab_list),str(self.tab_code)}:return 'focus'
        for key,title,desc,attribute in FEATURES:
            if attribute and current==str(getattr(self,attribute)):return key
        return 'home'

    def navigate(self,key):
        if key=='divisions' and getattr(self,'country_notebook',None) is not None:
            # 初期師団・海軍 are tabs of the country screen
            self.notebook.select(self.tab_country)
            if str(self.country_notebook.select())==str(self.country_page):
                self.country_notebook.select(1)
            self._update_workspace_layout()
            return 'break'
        if key=='home':tab=self.tab_home
        else:
            record=next((r for r in FEATURES if r[0]==key),None)
            if not record:return
            tab=getattr(self,record[3])
        self.notebook.select(tab)
        self._update_workspace_layout()
        return 'break'

    def filter_navigation(self):
        query=self.nav_query.get().strip().casefold()
        matching={row[0] for row in matching_features(query)}
        for button in self.nav_buttons.values():button.pack_forget()
        for group in self.nav_groups.values():group.pack_forget()
        for group,keys in (('',('home',)),*FEATURE_GROUPS):
            if group and any(key in matching for key in keys):self.nav_groups[group].pack(fill=tk.X)
            for key in keys:
                if key in matching:self.nav_buttons[key].pack(fill=tk.X,padx=9,pady=2)
        self.nav_canvas.yview_moveto(0)

    def _shell_wheel(self,event):
        widget=event.widget
        while widget is not None:
            if widget in (self.nav_inner,self.home_canvas):
                canvas=self.nav_canvas if widget==self.nav_inner else self.home_canvas
                canvas.yview_scroll(-1 if event.delta>0 else 1,'units')
                return 'break'
            widget=getattr(widget,'master',None)

    def _update_workspace_layout(self,event=None):
        super()._update_workspace_layout(event)
        if not self.remake_ready:return
        key=self.feature_for_tab()
        record=next(r for r in FEATURES if r[0]==key)
        self.page_title.set(record[1]);self.page_description.set(record[2])
        if key=='home':self.page_header.pack_forget()
        elif not self.page_header.winfo_manager():self.page_header.pack(fill=tk.X,pady=(0,12),before=self.main_pane)
        for name,button in self.nav_buttons.items():button.configure(style='RemakeNavActive.TButton' if name==key else 'RemakeNav.TButton')
        self._paint_tabs(key)
        if key=='focus':
            self.nf_views.pack(fill=tk.X,before=self.main_pane,pady=(0,8))
            self.nf_actions.pack(fill=tk.X,before=self.main_pane,pady=(0,8))
            if self._last_feature != key:self.after_idle(self._ensure_focus_width)
        else:self.nf_views.pack_forget();self.nf_actions.pack_forget()
        if key=='states' and self._last_feature!='states' and hasattr(self,'map_viewer'):self.map_viewer.push_selection_to_editor()
        self._last_feature=key
        if key=='home':self._refresh_home_values()

    def _quick_nf_allowed(self):
        if self.is_code_edited:
            messagebox.showinfo('生成コードを編集中','先に編集したコードを保存して読み込み直してください。',parent=self)
            return False
        return True

    def show_nf_balance(self):
        from nf_balance import BalanceWindow
        previous=getattr(self,'nf_balance_window',None)
        if previous is not None and previous.winfo_exists():previous.refresh();previous.lift();return previous
        self.nf_balance_window=BalanceWindow(self)
        return self.nf_balance_window

    def edit_start_dates(self):
        from start_dates import StartDateEditor
        previous=getattr(self,'start_date_editor',None)
        if previous is not None and previous.winfo_exists():previous.lift();return previous
        self.start_date_editor=StartDateEditor(self)
        return self.start_date_editor

    def refresh_start_dates_label(self):
        from start_dates import summary
        label=getattr(self,'country_start_dates_label',None)
        if label is not None:label.configure(text=summary(getattr(self,'country_start_dates','')))

    def choose_country_technologies(self):
        from tech_picker import TechPicker
        previous=getattr(self,'tech_picker',None)
        if previous is not None and previous.winfo_exists():previous.lift();return previous
        self.tech_picker=TechPicker(self)
        return self.tech_picker

    def show_nf_icon_picker(self):
        if not self.nf_icon_unlocked:return
        previous=getattr(self,'nf_icon_picker',None)
        if previous and previous.window.winfo_exists():previous.window.lift();return
        self.nf_icon_picker=NFIconPicker(self)

    def unlock_nf_icons(self):
        if self.nf_icon_unlocked:return False
        self.nf_icon_button=ttk.Button(self.ent_icon.master,text='画像からアイコンを選択…',command=self.show_nf_icon_picker)
        self.nf_icon_button.grid(row=7,column=0,columnspan=2,sticky='ew',pady=(6,0))
        self.nf_icon_unlocked=True
        return True

    def quick_nf_register(self,event=None):
        if event is not None and (self.feature_for_tab()!='focus' or event.widget.winfo_toplevel()!=self):return
        if self._quick_nf_allowed():self.add_nf()
        return 'break'

    def quick_nf_new(self):
        if self._quick_nf_allowed() and self.clear_nf_form():
            self.nf_id_feature.fill_if_empty()
            self._nf_form_baseline=self.nf_form_snapshot()
            self.ent_id.focus_set();self.ent_id.selection_range(0,'end')

    def _prepare_nf_child(self,parent_id,next_id=''):
        parent=next((row for row in self.focuses if row['id']==parent_id),None)
        if parent is None:return False
        self.clear_nf_form(confirm=False)
        self.update_ui_state()
        self.cmb_relative.set(parent_id)
        self.lst_prereq.set_selected([parent_id])
        # Space direct children horizontally while keeping the prerequisite visible.
        occupied={(float(row.get('x',0)),float(row.get('y',0))) for row in self.focuses if row.get('relativeId')==parent_id}
        x=0
        while (x,1) in occupied:x+=2
        for widget,value in ((self.spn_x,str(x)),(self.spn_y,'1'),(self.ent_id,next_id)):
            self._set_entry_value(widget,value)
        self.nf_id_feature.fill_if_empty()
        self.ent_id.focus_set();self.ent_id.selection_range(0,'end')
        self.set_status(f'{parent_id} の続きのNFを入力してください。前提・配置は設定済みです。')
        return True

    def quick_nf_child(self):
        if not self._quick_nf_allowed():return False
        target=self.editing_nf_id or getattr(self.focus_tree,'primary',None)
        if not target:
            messagebox.showinfo('続きのNF','ツリーまたは一覧で元になるNFを選択してください。',parent=self);return False
        pending_id=self.ent_id.get().strip()
        if not self._confirm_nf_form():return False
        if not any(row['id']==target for row in self.focuses):target=pending_id
        return self._prepare_nf_child(target)

    def add_nf_as_parent(self,_event=None):
        """Shift+click on an add button: register, then prepare a child of the new NF one row below (y+1)."""
        self.quick_nf_chain()
        return 'break'

    def quick_nf_chain(self):
        if not self._quick_nf_allowed():return False
        target=self.ent_id.get().strip()
        if not self.add_nf():return False
        return self._prepare_nf_child(target,self.ent_id.get())

    def _ensure_focus_width(self):
        if self.feature_for_tab()!='focus' or len(self.main_pane.panes())<2:return
        self.main_pane.update_idletasks()
        self.main_pane.sashpos(0,390)

    def toggle_sidebar(self):
        self.sidebar_visible=not self.sidebar_visible
        if self.sidebar_visible:self.sidebar.pack(side=tk.LEFT,fill=tk.Y,before=self.content)
        else:self.sidebar.pack_forget()
        if self.feature_for_tab()=='focus':self.after_idle(self._ensure_focus_width)

    def _paint_tabs(self,key=None):
        key=key or self.feature_for_tab()
        c=getattr(self,'colors',None)
        if not c or not hasattr(self,'tab_cells'):return
        for name,(button,line) in self.tab_cells.items():
            button.configure(style='RemakeTabActive.TButton' if name==key else 'RemakeTab.TButton')
            line.configure(bg=c['accent'] if name==key else c['sidebar'])
        other=key not in TAB_LABELS
        title=next((r[1] for r in FEATURES if r[0]==key),'')
        self.more_button.configure(text=f'{title} ▾' if other else 'その他 ▾',style='RemakeTabActive.TMenubutton' if other else 'RemakeTab.TMenubutton')
        self.more_choice.set(key if other else '')
        self.more_line.configure(bg=c['accent'] if other else c['sidebar'])

    def focus_command_bar(self,event=None):
        self.command_entry.focus_set();self.command_entry.select_range(0,tk.END)
        return 'break'

    def run_command(self,event=None):
        """Enter in the command bar: open the first matching screen, or the search dialog when unsure."""
        query=self.command_query.get().strip()
        if not query:return 'break'
        matches=matching_features(query)
        if matches:
            self.navigate(matches[0][0]);self.command_query.set('')
            self.set_status(f'「{query}」→ {matches[0][1]} を開きました'+(f'（ほかに {len(matches)-1}件）' if len(matches)>1 else ''))
        else:
            self.show_feature_search(initial=query)
        return 'break'

    def _refresh_home_values(self):
        if not self.remake_ready:return
        counts={'focus':sum(len(tree.get('focuses') or []) for tree in self.all_focus_trees()) if self.focus_trees else len(self.main_focuses() or []),'characters':len(self.character_builder.items),
                'ideas':sum(bool(r.get('id','').strip()) for r in self.idea_slots_data),'events':len(self.event_editor.events)}
        for key,value in counts.items():self.home_counts[key].set(str(value))
        for key,(button,line) in self.tab_cells.items():
            label=TAB_LABELS[key]+(f'  {counts[TAB_COUNTS[key]]}' if key in TAB_COUNTS and counts[TAB_COUNTS[key]] else '')
            if button.cget('text')!=label:button.configure(text=label)
        path=Path(self.project_path) if self.project_path else None
        self.project_caption.set(path.stem if path else '未保存のプロジェクト')
        tag=self.country_entries['tag'].get().strip().upper() if 'tag' in getattr(self,'country_entries',{}) else ''
        self.home_eyebrow.set(f'PROJECT  //  {tag or "---"}  //  1936.1.1')
        bridge=getattr(self,'claude_bridge',None)
        linked=bool(bridge and bridge.running)
        self.home_subtitle.set('Claude連携 '+('オン' if linked else 'オフ'))
        self.home_claude.set('Claude連携はオンです。Claude に「工業化ツリーを作って」のように頼むと、このプロジェクトに追加されます。' if linked else
                             'Claude連携をオンにすると、国家方針・イベント・キャラクターの作成を Claude に任せられます。')
        self.home_project_note.set(f'プロジェクト：{path if path else "未保存"}')
        self._refresh_home_issues()

    def _update_workflow_status(self, data):
        saved = bool(self.project_path) and self.project_dirty_var.get() == '保存済み'
        project = 'プロジェクト保存済み' if saved else 'プロジェクト未保存'
        state = self._export_state
        if self._exported_data is not None:
            def comparable(snapshot):
                result = snapshot.copy()
                events = dict(result.get('event_builder') or {})
                for key in ('selected', 'selected_option', 'export_root'):
                    events.pop(key, None)
                result['event_builder'] = events
                return result

            baseline = comparable(self._exported_data)
            current = comparable(data)
            if baseline == current:
                state = 'Mod出力済み'
            else:
                old = {row['id']: row for row in baseline['event_builder'].get('events', [])}
                new = {row['id']: row for row in current['event_builder'].get('events', [])}
                changed = sum(old.get(key) != new.get(key) for key in old.keys() | new.keys())
                state = f'イベント{changed}件に未出力の変更' if changed else 'Mod出力後にプロジェクト変更あり'
        self.workflow_status.set(f'{project} ｜ {state}')

    def _refresh_home_issues(self):
        try:
            data = json.loads(self._project_snapshot())
            self._update_workflow_status(data)
            rows = core.project_problems(data)
        except Exception:rows=[]
        signature=tuple(rows[:6]),len(rows)
        if signature==self._home_issue_signature:return
        self._home_issue_signature=signature
        for child in self.home_issues.winfo_children():child.destroy()
        self.home_issue_count.set(str(len(rows)))
        if not rows:
            ttk.Label(self.home_issues,text='問題は見つかりませんでした。',style='RemakeCardText.TLabel').pack(anchor='w')
        for level,target,message in rows[:5]:
            page=next((key for word,key in PAGE_FOR_TARGET if word in target),None)
            text=f'{level}  {target}\n{message[:60]}'
            ttk.Button(self.home_issues,text=text,style='RemakeIssue.TButton',command=(lambda k=page:self.navigate(k)) if page else self.check_project).pack(fill=tk.X,pady=(0,6))
        if len(rows)>5:ttk.Label(self.home_issues,text=f'ほか {len(rows)-5}件',style='RemakeMuted.TLabel').pack(anchor='w')
        ttk.Button(self.home_issues,text='プロジェクト全体をチェック',command=self.check_project,style='RemakeQuiet.TButton').pack(anchor='w',pady=(6,0))

    def _refresh_home(self):
        self._refresh_home_values()
        if getattr(self,'country_slot_panel',None) is not None:self.country_slot_panel.update_current_row()
        self._home_job=self.after(1600,self._refresh_home)

    def show_feature_search(self,event=None,initial=''):
        dialog=tk.Toplevel(self);dialog.title('機能を検索');dialog.geometry('640x460');dialog.transient(self)
        query=tk.StringVar(value=initial);ttk.Label(dialog,text='作りたいものを入力してください',style='RemakeSection.TLabel',padding=14).pack(anchor='w')
        entry=ttk.Entry(dialog,textvariable=query,font=('Yu Gothic UI',12));entry.pack(fill=tk.X,padx=14,pady=(0,10))
        choices=tk.Listbox(dialog,font=('Yu Gothic UI',11),activestyle='none',exportselection=False)
        choices.pack(fill=tk.BOTH,expand=True,padx=14,pady=(0,12))
        visible=[]
        def refresh(*_):
            visible[:]=matching_features(query.get())
            choices.delete(0,tk.END)
            for key,title,desc,attribute in visible:choices.insert(tk.END,title+'  /  '+desc)
            if visible:choices.selection_set(0)
            else:choices.insert(tk.END,'該当する機能がありません。別の言葉で検索してください。')
        def accept(_=None):
            selected=choices.curselection()
            if selected and visible:self.navigate(visible[selected[0]][0]);dialog.destroy()
            return 'break'
        ttk.Button(dialog,text='選んだ機能を開く',command=accept,style='RemakePrimary.TButton').pack(anchor='e',padx=14,pady=(0,14))
        query.trace_add('write',refresh);choices.bind('<Double-1>',accept);dialog.bind('<Return>',accept)
        dialog.bind('<Escape>',lambda _:dialog.destroy());refresh();entry.focus_set();dialog.grab_set()
        self._style_plain_widgets(dialog)
        return 'break'

    def draw_tree_canvas(self):
        if hasattr(self,'focus_tree'):self.focus_tree.sync_model()
        else:super().draw_tree_canvas()

    def setup_country_tab(self,parent):
        split=ttk.PanedWindow(parent,orient=tk.HORIZONTAL);split.pack(fill=tk.BOTH,expand=True)
        left=ttk.Frame(split,padding=(4,0,8,4),width=230);split.add(left,weight=0)
        # the country form and the initial divisions / navy share the screen as tabs (one country slot on the left for all)
        self.country_notebook=ttk.Notebook(split);split.add(self.country_notebook,weight=1)
        right=self.country_page=ttk.Frame(self.country_notebook)
        self.country_notebook.add(right,text='国家設定')
        super().setup_country_tab(right)
        self.tab_divisions=parent
        self.division_builder.embed(parent,notebook=self.country_notebook)
        self.country_slot_panel=CountrySlotsPanel(self,left)
        ttk.Button(self.country_save_button.master,text='全ての国を保存',command=self.save_all_country_files).pack(side=tk.RIGHT,padx=3)

    def choose_country_flag(self):
        entry=self.country_entries['flag_source']
        def chosen(tag):
            self._set_entry_value(entry,tag)
            self.set_status(f'国旗に {tag} の国旗を使います。国家ファイルの保存時にModへコピーします。' if tag else '既存国家の国旗は使いません。gfx/flags に国旗を用意してください。')
        return FlagPicker(self,entry.get(),chosen)

    def all_country_outputs(self):
        """([(tag, values, files)], [problems]) for every country of the project, each with its characters,
        installed leader and initial divisions. Problems: input errors, a tag used twice, and two countries
        writing different contents to one file."""
        panel=getattr(self,'country_slot_panel',None)
        slots=panel.capture() if panel is not None and getattr(panel,'slots',None) else []
        if not slots:
            division=getattr(self,'division_builder',None)
            slots=[{'country':self.collect_country_data(),'division':division.snapshot() if division else None}]
        builder=getattr(self,'character_builder',None)
        items=list(builder.items) if builder else []
        installs=dict(getattr(builder,'leader_installations',{}) or {}) if builder else {}
        countries,problems,owners,tags=[],[],{},[]
        for slot in slots:
            values=dict(core.COUNTRY_DEFAULTS)
            values.update({k:str(v) for k,v in slot.get('country',{}).items() if k in core.COUNTRY_DEFAULTS})
            tag=values.get('tag','').strip().upper() or '（タグなし）'
            if tag in tags:problems.append(f'国家タグ {tag} が複数の国で使われています。')
            tags.append(tag)
            try:files=core.country_output_files(values,items,installs,slot.get('division'))
            except ValueError as exc:
                problems.append(f'{tag}：{exc}');continue
            for path,text in files.items():
                if path in owners and owners[path][1]!=text:
                    problems.append(f'{tag} と {owners[path][0]} が同じファイル {path} に違う内容を出力します（国家作成の「ファイル名」を変えてください）。')
                owners.setdefault(path,(tag,text))
            countries.append((tag,values,files))
        return countries,problems

    def save_all_country_files(self,directory=None):
        """Save the files of every country of the project into one Mod folder."""
        division_builder=getattr(self,'division_builder',None)
        if division_builder:
            division_builder.capture()
        countries,problems=self.all_country_outputs()
        if problems:
            messagebox.showerror('全ての国を保存','次の問題があるため、保存しませんでした。\n\n'+'\n'.join(problems[:15])+(f'\nほか {len(problems)-15}件' if len(problems)>15 else ''),parent=self)
            return False
        if not countries:
            messagebox.showinfo('全ての国を保存','保存する国がありません。',parent=self);return False
        hint=getattr(self,'_last_country_export_dir',None) or self.workspace_root or Path.cwd()
        directory=directory or filedialog.askdirectory(title='全ての国を保存するModフォルダー（common / history の親）',initialdir=hint,parent=self)
        if not directory:return False
        root=Path(directory).resolve()
        if (root/'hoi4.exe').exists():
            messagebox.showerror('全ての国を保存','HOI4本体ではなくModフォルダーを選んでください。',parent=self);return False
        merged={}
        for tag,values,files in countries:
            files=dict(files)
            if not self._keep_existing_history(root,files):return False
            conflicts=core.country_export_conflicts(root,tag,files)
            if conflicts:
                messagebox.showerror('国家ファイルの競合',f'{tag}：既存国家に影響するため書き出しを中止しました。\n\n'+'\n'.join(conflicts),parent=self);return False
            merged.update(files)
        existing=[path for path in merged if (root/path).exists()]
        if existing and not messagebox.askyesno('既存ファイルの上書き',f'保存先: {root}\n\n{len(countries)}か国の国家ファイルを保存します。次の {len(existing)}ファイルを上書きしますか？\n'
                                                +'\n'.join(existing[:20])+(f'\nほか {len(existing)-20}ファイル' if len(existing)>20 else '')+'\n\n変更前のファイルは .studio_backups に保存します。',parent=self):
            return False
        try:
            for relative,code in merged.items():
                target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
                core.atomic_write_text(target,code,encoding='utf-8-sig' if target.suffix=='.yml' else 'utf-8',backup=True)
        except OSError as exc:
            messagebox.showerror('保存エラー',f'保存に失敗しました。一部のファイルは保存済みの可能性があります。\n{exc}',parent=self);return False
        flags=[]
        for tag,values,files in countries:
            source=values.get('flag_source','').strip().upper()
            if source:
                try:flags+=copy_flags(source,tag,root,flag_roots(root,self.workspace_root))
                except (OSError,ValueError) as exc:
                    messagebox.showwarning('国旗のコピー',f'{tag}：国旗をコピーできませんでした。\n{exc}',parent=self)
        self._last_country_export_dir=str(root)
        self.last_country_export=dict(root=str(root),countries=[tag for tag,_,_ in countries],files=sorted(merged),flags=flags)
        self.set_status(f'{len(countries)}か国・{len(merged)}ファイルを保存しました: {root}')
        messagebox.showinfo('全ての国を保存',f'保存先:\n{root}\n\n'+'\n'.join(f'{tag}：{len(files)}ファイル' for tag,_,files in countries)
                            +(f'\n国旗 {len(flags)}ファイル' if flags else ''),parent=self)
        return True

    def export_whole_mod(self,directory=None,quiet=False):
        """Write everything the project makes (all screens, all countries) into one Mod folder.
        quiet: the caller already asked (Claude/Codex tool), so skip the overwrite question and the summary box."""
        import project_check
        division_builder=getattr(self,'division_builder',None)
        if division_builder:
            division_builder.capture()
        files,problems=project_check.project_files(self)
        errors=[f'{label}：{message}' for level,label,message in problems if level=='エラー']
        if errors:
            messagebox.showerror('すべてをModへ出力','次の問題があるため、出力しませんでした。\n\n'+'\n'.join(errors[:15])+(f'\nほか {len(errors)-15}件' if len(errors)>15 else ''),parent=self)
            return False
        if not files:
            messagebox.showinfo('すべてをModへ出力','出力する内容がありません。',parent=self);return False
        test_rows=self._test_before_export()
        if test_rows is None:return False
        def place(path,line):return f'（{path}:{line}）' if path and line else f'（{path}）' if path else ''
        test_errors=[f'{category}：{message}{place(path,line)}' for level,category,message,path,line in test_rows if level=='エラー']
        test_warnings=[f'{category}：{message}{place(path,line)}' for level,category,message,path,line in test_rows if level=='警告']
        if test_errors and not quiet and not messagebox.askyesno('出力前のテスト',f'ゲームで読み込むとエラーになりそうな箇所が {len(test_errors)}件 見つかりました。\n\n'
                +'\n'.join(test_errors[:12])+(f'\nほか {len(test_errors)-12}件' if len(test_errors)>12 else '')
                +'\n\nゲーム本体や別のModで定義しているものなら問題ありません。このまま出力しますか？\n（「チェック」画面のModテストで、場所を開いて確認できます）',
                icon='warning',default='no',parent=self):
            return False
        hint=getattr(self,'_last_mod_export_dir',None) or self.workspace_root or Path.cwd()
        directory=directory or filedialog.askdirectory(title='すべてをModへ出力するModフォルダー（common / events などの親）',initialdir=hint,parent=self)
        if not directory:return False
        root=Path(directory).resolve()
        if (root/'hoi4.exe').exists():
            messagebox.showerror('すべてをModへ出力','HOI4本体ではなくModフォルダーを選んでください。',parent=self);return False
        files=dict(files)
        try:binaries=self.super_event_builder.binary_output() if hasattr(self,'super_event_builder') else {}
        except (OSError,ValueError) as exc:
            messagebox.showerror('すべてをModへ出力',f'スーパーイベントの画像・音を用意できません。\n{exc}',parent=self);return False
        if not self._keep_existing_history(root,files):return False
        countries,_country_problems=self.all_country_outputs()
        for tag,values,country_files in countries:
            conflicts=core.country_export_conflicts(root,tag,country_files)
            if conflicts:
                messagebox.showerror('国家ファイルの競合',f'{tag}：既存国家に影響するため出力を中止しました。\n\n'+'\n'.join(conflicts),parent=self);return False
        existing=[path for path in list(files)+list(binaries) if (root/path).exists()]
        if existing and not quiet and not messagebox.askyesno('既存ファイルの上書き',f'出力先: {root}\n\n{len(files)}ファイルを出力します。次の {len(existing)}ファイルを上書きしますか？\n'
                                                +'\n'.join(existing[:20])+(f'\nほか {len(existing)-20}ファイル' if len(existing)>20 else '')+'\n\n変更前のファイルは .studio_backups に保存します。',parent=self):
            return False
        try:
            for relative,code in files.items():
                target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
                core.atomic_write_text(target,code,encoding='utf-8-sig' if target.suffix=='.yml' else 'utf-8',backup=True)
            # pictures and sounds (super events) are not text: written as they are
            for relative,payload in binaries.items():
                super_events.write_binary(root/relative,payload)
        except OSError as exc:
            self._exported_data = None
            self._export_state = 'Mod出力が一部未完了'
            messagebox.showerror('出力エラー',f'出力に失敗しました。一部のファイルは保存済みの可能性があります。\n{exc}',parent=self);return False
        flags=[]
        flag_failed = False
        for tag,values,_ in countries:
            source=values.get('flag_source','').strip().upper()
            if source:
                try:flags+=copy_flags(source,tag,root,flag_roots(root,self.workspace_root))
                except (OSError,ValueError) as exc:
                    flag_failed = True
                    messagebox.showwarning('国旗のコピー',f'{tag}：国旗をコピーできませんでした。\n{exc}',parent=self)
        warnings=[f'{label}：{message}' for level,label,message in problems if level!='エラー']+test_errors+test_warnings
        self._last_mod_export_dir=str(root)
        data = json.loads(self._project_snapshot())
        self._exported_data = None if flag_failed else data
        self._export_state = 'Mod出力が一部未完了' if flag_failed else 'Mod出力済み'
        self._update_workflow_status(data)
        self.last_mod_export=dict(root=str(root),files=sorted(files),flags=flags,test_errors=test_errors,test_warnings=test_warnings)
        self.set_status(f'すべてをModへ出力しました（{len(files)}ファイル）: {root}')
        folders={}
        for path in list(files)+list(binaries):folders[path.split('/')[0]]=folders.get(path.split('/')[0],0)+1
        if quiet:return True
        messagebox.showinfo('すべてをModへ出力',f'出力先:\n{root}\n\n'+'\n'.join(f'{name}：{count}ファイル' for name,count in sorted(folders.items()))
                            +(f'\n国旗 {len(flags)}ファイル' if flags else '')
                            +(f'\n\n注意 {len(warnings)}件：\n'+'\n'.join(warnings[:8]) if warnings else ''),parent=self)
        return True

    def _test_before_export(self):
        """The Mod test of the チェック screen, run on the project written to a temporary folder (with the open Mod's
        files, so things defined there are not reported). [(level, category, message, path, line)]; [] when the
        test itself cannot run; None when the user stops it."""
        import time
        import mod_test
        import project_check
        try:
            folder,extra,_problems,_files=project_check.stage_project(self,include_mod=True)
        except Exception as exc:  # the export itself still works without the test
            return [('警告','出力前のテスト',f'テストを実行できませんでした：{exc}','',0)]
        box=tk.Toplevel(self);box.title('すべてをModへ出力');box.transient(self);box.resizable(False,False)
        text=tk.StringVar(value='出力前のテスト中です（ゲームを起動せずに、読み込み時のエラーを調べています）…')
        ttk.Label(box,textvariable=text,padding=(18,16,18,8),wraplength=440).pack()
        stop=threading.Event()
        ttk.Button(box,text='中止',command=stop.set).pack(pady=(0,14))
        box.protocol('WM_DELETE_WINDOW',stop.set)
        box.update_idletasks()
        box.geometry(f'+{self.winfo_rootx()+max(0,(self.winfo_width()-box.winfo_width())//2)}+{self.winfo_rooty()+max(0,(self.winfo_height()-box.winfo_height())//3)}')
        result={}
        def work():
            try:result['rows']=mod_test.run_mod_test(folder,core.find_hoi4_install(),lambda message:result.__setitem__('progress',message),stop,True,extra,True)
            except InterruptedError:result['stopped']=True
            except Exception as exc:result['error']=str(exc)
        thread=threading.Thread(target=work,daemon=True);thread.start()
        try:box.grab_set()
        except tk.TclError:pass
        try:
            while thread.is_alive():
                if result.get('progress'):text.set('出力前のテスト中です… '+str(result['progress'])[:80])
                box.update();time.sleep(0.03)
        finally:
            box.destroy()
        if result.get('stopped') or (stop.is_set() and 'rows' not in result):
            self.set_status('出力を中止しました');return None
        if 'error' in result:
            return [('警告','出力前のテスト',f'テストを実行できませんでした：{result["error"]}','',0)]
        return [row for row in result.get('rows',[]) if row[0] in ('エラー','警告')]

    def copy_country_flags(self,root,tag):
        source=self.country_entries['flag_source'].get().strip().upper()
        if not source:return []
        try:
            return copy_flags(source,tag,root,flag_roots(root,self.workspace_root))
        except (OSError,ValueError) as exc:
            messagebox.showwarning('国旗のコピー',f'国家ファイルは保存しましたが、国旗をコピーできませんでした。\n{exc}',parent=self)
            return []

    def setup_idea_tab(self,parent):
        split=ttk.PanedWindow(parent,orient=tk.HORIZONTAL);split.pack(fill=tk.BOTH,expand=True)
        left=ttk.Frame(split,padding=(4,0,8,4),width=250);split.add(left,weight=0)
        right=ttk.Frame(split);split.add(right,weight=1)
        super().setup_idea_tab(right)
        self.idea_list=IdeaListPanel(self,left)

    def _refresh_idea_slot_controls(self):
        super()._refresh_idea_slot_controls()
        if hasattr(self,'idea_list'):self.idea_list.refresh()

    def on_idea_slot_change(self,event=None):
        super().on_idea_slot_change(event)
        if hasattr(self,'idea_list'):self.idea_list.refresh()

    def setup_event_tab(self, parent):
        self.event_editor = EventStudio(self, parent)
        self.txt_event = self.event_editor.code

    def save_current_event_slot(self):
        if hasattr(self, 'event_editor'): self.event_editor.commit()

    def load_event_slot(self, idx):
        if hasattr(self, 'event_editor'): self.event_editor.load_current()

    def generate_event_code(self):
        if hasattr(self, 'event_editor'): self.event_editor.refresh()

    def import_event_file(self):
        return self.event_editor.import_file()

    def save_event_to_file(self):
        return self.event_editor.save_script()

    def reset_map_view(self):
        if hasattr(self,'focus_tree'):return self.focus_tree.reset_view()
        return super().reset_map_view()

    def zoom_map_factor(self,factor):
        if hasattr(self,'focus_tree'):return self.focus_tree.zoom_at(factor)
        return super().zoom_map_factor(factor)

    def zoom_map(self,event,factor):
        if hasattr(self,'focus_tree'):return self.focus_tree.zoom_at(factor,event.x,event.y)
        return super().zoom_map(event,factor)

    def toggle_theme(self):
        self.remake_light=not self.remake_light
        self.current_theme='light' if self.remake_light else 'dark'
        self.apply_theme()
        self.settings['theme']=self.current_theme
        support.save_settings(self.settings)

    def apply_theme(self):
        super().apply_theme()
        if not self.remake_ready:return
        style=ttk.Style(self)
        # Blueprint palette: paper white with ink lines and a blue accent (dark: ink ground, pale blue).
        self.colors = ({'root':'#F6F7F4','panel':'#FFFFFF','sidebar':'#FFFFFF','field':'#FFFFFF','text':'#15171C','muted':'#4A4F5C','border':'#15171C','soft':'#C5CAD6',
                        'accent':'#1E46E0','on_accent':'#FFFFFF','select':'#E3E9FF','hero':'#FFFFFF','button':'#FFFFFF','ink':'#15171C','on_ink':'#F6F7F4','tag':'#E3E9FF','issue':'#FDF0EC'} if self.remake_light else
                      {'root':'#0E1116','panel':'#151A22','sidebar':'#151A22','field':'#10141B','text':'#E8EAF0','muted':'#9AA3B5','border':'#5A6478','soft':'#2A313E',
                        'accent':'#7C9CFF','on_accent':'#0E1116','select':'#1E2A4A','hero':'#151A22','button':'#1B212B','ink':'#E8EAF0','on_ink':'#0E1116','tag':'#1E2A4A','issue':'#2A1F22'})
        c=self.colors
        self.configure(bg=c['root'])
        body=('Yu Gothic UI',10);mono=('Consolas',9)
        style.configure('.',font=body,background=c['panel'],foreground=c['text'],bordercolor=c['border'])
        for name,bg in (('TFrame','panel'),('RemakeRoot.TFrame','root'),('RemakeChrome.TFrame','sidebar'),('RemakeSidebar.TFrame','sidebar'),('RemakeCard.TFrame','panel'),('RemakeHero.TFrame','hero'),
                        ('RemakeCardPlain.TFrame','panel'),('RemakeHeroPlain.TFrame','hero'),('RemakeInk.TFrame','ink'),('RemakeCommand.TFrame','field')):style.configure(name,background=c[bg])
        for name in ('RemakeCard.TFrame','RemakeHero.TFrame','RemakeCommand.TFrame'):style.configure(name,borderwidth=1,relief='solid',bordercolor=c['border'],lightcolor=c['border'],darkcolor=c['border'])
        style.configure('TLabel',background=c['panel'],foreground=c['text'])
        for name,bg,fg,font in (
            ('RemakeBrand.TLabel','sidebar','text',('Segoe UI',16,'bold')),('RemakeBrandAccent.TLabel','sidebar','accent',('Segoe UI',16,'bold')),('RemakeBadge.TLabel','accent','on_accent',('Segoe UI',8,'bold')),
            ('RemakeMono.TLabel','sidebar','muted',mono),('RemakeCommandHint.TLabel','field','muted',('Yu Gothic UI',9)),
            ('RemakeMuted.TLabel','panel','muted',('Yu Gothic UI',9)),('RemakeChromeMuted.TLabel','sidebar','muted',('Yu Gothic UI',9)),('RemakeEyebrow.TLabel','sidebar','muted',('Segoe UI',8,'bold')),
            ('RemakeEyebrowAccent.TLabel','root','accent',('Consolas',10)),('RemakeCountTag.TLabel','tag','text',mono),
            ('RemakeSidebarName.TLabel','sidebar','text',('Yu Gothic UI',10,'bold')),('RemakeNavGroup.TLabel','sidebar','muted',('Yu Gothic UI',9)),
            ('RemakeTitle.TLabel','root','text',('Yu Gothic UI',22,'bold')),('RemakeDescription.TLabel','root','muted',('Yu Gothic UI',10)),
            ('RemakeHeroCaption.TLabel','hero','accent',('Consolas',10)),('RemakeProTag.TLabel','accent','on_accent',('Segoe UI',8,'bold')),('RemakeHeroTitle.TLabel','root','text',('Yu Gothic UI',34,'bold')),
            ('RemakeHeroText.TLabel','hero','muted',('Yu Gothic UI',10)),('RemakeMetric.TLabel','panel','text',('Consolas',24,'bold')),
            ('RemakeSection.TLabel','root','text',('Yu Gothic UI',13,'bold')),('RemakeCardTitle.TLabel','panel','text',('Yu Gothic UI',12,'bold')),
            ('RemakeCardText.TLabel','panel','muted',('Yu Gothic UI',10)),('RemakeInkEyebrow.TLabel','ink','select',mono),('RemakeInkText.TLabel','ink','on_ink',('Yu Gothic UI',13,'bold'))):
            style.configure(name,background=c[bg],foreground=c[fg],font=font)
        outline=dict(relief='solid',borderwidth=1,bordercolor=c['border'],lightcolor=c['border'],darkcolor=c['border'])
        style.configure('TButton',background=c['button'],foreground=c['text'],padding=(10,6),**outline)
        style.map('TButton',background=[('active',c['select']),('pressed',c['select'])],foreground=[('disabled',c['muted']),('active',c['text'])])
        for name,bg,fg,bold,anchor,padding,border in (
            ('RemakeQuiet.TButton','button','text',False,'center',(12,6),True),('RemakePrimary.TButton','accent','on_accent',True,'center',(16,6),False),('Accent.TButton','accent','on_accent',True,'center',(14,6),False),
            ('RemakeNav.TButton','sidebar','text',False,'w',(13,9),False),('RemakeNavActive.TButton','select','accent',True,'w',(13,9),False),
            ('RemakeTab.TButton','sidebar','muted',False,'center',(12,10),False),('RemakeTabActive.TButton','sidebar','text',True,'center',(12,10),False),
            ('RemakeRow.TButton','field','text',False,'w',(12,10),True),('RemakeIssue.TButton','issue','text',False,'w',(10,8),True),
            ('RemakeFeature.TButton','panel','text',True,'w',(14,12),True),('RemakeInvert.TButton','on_ink','ink',True,'center',(14,7),False)):
            options=dict(outline) if border else dict(relief='flat',borderwidth=0)
            style.configure(name,background=c[bg],foreground=c[fg],anchor=anchor,justify='left',padding=padding,font=('Yu Gothic UI',10,'bold' if bold else 'normal'),**options)
            hover='select' if bg not in ('accent','on_ink') else bg
            style.map(name,background=[('active',c[hover]),('pressed',c[hover])],foreground=[('disabled',c['muted']),('active',c[fg] if bg in ('accent','on_ink') else c['text'])])
        for name,active in (('RemakeTab.TMenubutton',False),('RemakeTabActive.TMenubutton',True)):
            style.configure(name,background=c['sidebar'],foreground=c['text'] if active else c['muted'],padding=(12,10),relief='flat',borderwidth=0,arrowcolor=c['sidebar'],
                            font=('Yu Gothic UI',10,'bold' if active else 'normal'))
            style.map(name,background=[('active',c['select'])])
        for name in ('TEntry','TSpinbox','TCombobox'):
            style.configure(name,fieldbackground=c['field'],foreground=c['text'],background=c['button'],insertcolor=c['accent'],bordercolor=c['border'],lightcolor=c['field'],darkcolor=c['field'],padding=5)
        style.configure('RemakeCommand.TEntry',fieldbackground=c['field'],foreground=c['text'],bordercolor=c['field'],lightcolor=c['field'],darkcolor=c['field'],insertcolor=c['accent'],padding=4)
        style.map('TCombobox',fieldbackground=[('readonly',c['field']),('disabled',c['panel'])],foreground=[('readonly',c['text']),('disabled',c['muted'])])
        style.configure('Treeview',background=c['field'],fieldbackground=c['field'],foreground=c['text'],rowheight=29,bordercolor=c['border'])
        style.map('Treeview',background=[('selected',c['select'])],foreground=[('selected',c['text'])])
        style.configure('Treeview.Heading',background=c['root'],foreground=c['muted'],font=('Consolas',9,'bold'),relief='flat')
        style.configure('TLabelframe',background=c['panel'],bordercolor=c['border']);style.configure('TLabelframe.Label',background=c['panel'],foreground=c['text'],font=('Yu Gothic UI',10,'bold'))
        style.configure('Status.TLabel',background=c['sidebar'],foreground=c['muted'],padding=(14,7))
        style.layout('Remake.TNotebook.Tab',[]);style.configure('Remake.TNotebook',background=c['root'],borderwidth=0,tabmargins=0)
        style.configure('TNotebook',background=c['panel'],bordercolor=c['border']);style.configure('TNotebook.Tab',background=c['root'],foreground=c['muted'],padding=(12,6))
        style.map('TNotebook.Tab',background=[('selected',c['panel'])],foreground=[('selected',c['text'])])
        for name in ('TCheckbutton','TRadiobutton'):style.configure(name,background=c['panel'],foreground=c['text'],indicatorbackground=c['field'])
        for name in ('Vertical.TScrollbar','Horizontal.TScrollbar'):style.configure(name,background=c['root'],troughcolor=c['panel'],arrowcolor=c['muted'],bordercolor=c['soft'])
        self.sidebar.configure(bg=c['sidebar']);self.nav_canvas.configure(bg=c['sidebar']);self.home_canvas.configure(bg=c['root'])
        self.chrome_rule.configure(bg=c['border'])
        for line in getattr(self,'_home_separators',[]):line.configure(bg=c['soft'])
        for widget in (self.country_canvas,self.character_builder.canvas,self.decision_builder.canvas,self.focus_scroll_canvas):widget.configure(bg=c['panel'])
        self._style_plain_widgets(self)
        self._paint_tabs()
        # Preserve special map drawing and editor syntax colors; only the surrounding widgets change.
        self.app_header.pack_forget();self.ui_trim.pack_forget()
        for w in self._legacy_top:w.pack_forget()
        if hasattr(self,'focus_tree'):self.focus_tree.request_render()
        if hasattr(self,'bop_builder'):self.bop_builder.draw_gauge()
        for parent in (getattr(self,'bop_builder',None),getattr(self,'character_builder',None),getattr(self,'ai_builder',None)):
            if parent is None:continue
            pending=[parent]
            while pending:
                widget=pending.pop();pending.extend(widget.winfo_children())
                if isinstance(widget,tk.Canvas):widget.configure(bg=c['panel'])
        if hasattr(self,'event_editor'):
            style.configure('EventList.Treeview', rowheight=30)
            self.event_editor.list.configure(style='EventList.Treeview')
            pending = [self.event_editor.parent]
            while pending:
                widget = pending.pop(); pending.extend(widget.winfo_children())
                if isinstance(widget, tk.Canvas): widget.configure(bg=c['panel'])

    def _style_plain_widgets(self,root):
        c=self.colors
        pending=list(root.winfo_children())
        while pending:
            widget=pending.pop();pending.extend(widget.winfo_children())
            if isinstance(widget,(tk.Text,tk.Listbox)):
                widget.configure(bg=c['field'],fg=c['text'],selectbackground=c['select'],selectforeground=c['text'],highlightbackground=c['border'],highlightcolor=c['accent'],relief='flat',borderwidth=0)
                if isinstance(widget,tk.Text):widget.configure(insertbackground=c['accent'],padx=8,pady=6)


if __name__=='__main__':
    RemakeStudio().mainloop()
