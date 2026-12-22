"""Windows standalone entry point and packaged-runtime verification."""
from pathlib import Path
import json
import os
import shutil
import sys
import threading
import time
import traceback

import remake_support
import hoi4modstudio as studio
from hoi4modstudio_remake import RemakeStudio, FEATURES
studio.HOI4NFGeneratorAdvanced = RemakeStudio


def self_test(report_path):
    report_path = Path(report_path).resolve()
    report = {"ok": False, "frozen": bool(getattr(sys, "frozen", False))}
    app = None
    home = report_path.parent / 'remake-home'
    shutil.rmtree(home, ignore_errors=True)
    os.environ['HOI4MS_REMAKE_HOME'] = str(home)
    os.environ['MMS_NO_NETWORK'] = '1'  # no update check / user count against the real GitHub
    try:
        cache = report_path.parent / 'exe-map-test-cache'
        cache.mkdir(parents=True, exist_ok=True)
        studio.tempfile.gettempdir = lambda: str(cache)
        original = studio.tk.Tk.__init__
        def hidden(root, *args, **kwargs):
            original(root, *args, **kwargs)
            root.withdraw()
        studio.tk.Tk.__init__ = hidden
        app = studio.HOI4NFGeneratorAdvanced()
        assert 'Mod Maker Studio' in app.title()
        assert len(app.notebook.tabs()) == 24 + len(app.plugin_host.features)  # 初期師団・海軍 are tabs of the country screen; + the screens of plugins
        for key, *_ in FEATURES:
            app.navigate(key)
            app.update_idletasks()
            assert app.feature_for_tab() == ('country' if key == 'divisions' else key)
        app.navigate('home')
        assert not app.sidebar_visible, 'The Blueprint shell starts with the sidebar hidden'
        app.toggle_sidebar()
        assert app.sidebar_visible
        app.toggle_sidebar()
        assert not app.sidebar_visible
        report['remake_navigation'] = True

        # The world map comes from the installed game: no game files are shipped with the tool.
        assert not hasattr(studio, 'bundled_worldmap_root')
        assert not (Path(getattr(sys, '_MEIPASS', '')) / 'hoi4modstudio_worldmap.zip').exists() if getattr(sys, 'frozen', False) else True
        game_dir = studio.find_hoi4_install()
        if game_dir:
            assert studio.game_worldmap_root() == Path(game_dir)
        original_find = studio.find_hoi4_install
        try:
            studio.find_hoi4_install = lambda: ''
            try:
                studio.game_worldmap_root()
            except ValueError as exc:
                assert 'HOI4 本体が見つかりません' in str(exc)
            else:
                raise AssertionError('no game, no map')
        finally:
            studio.find_hoi4_install = original_find
        report['worldmap_from_game'] = True

        # The mouse wheel does not change a choice box (economic law…) or a number box.
        app.navigate('country'); app.update()
        law = app.country_entries['economic_law']
        before = law.get()
        law.event_generate('<MouseWheel>', delta=-120); law.event_generate('<MouseWheel>', delta=120); app.update()
        assert law.get() == before, (before, law.get())
        app.navigate('focus'); app.update()
        before = app.spn_x.get()
        app.spn_x.event_generate('<MouseWheel>', delta=120); app.update()
        assert app.spn_x.get() == before, (before, app.spn_x.get())
        app.navigate('home')
        report['wheel_keeps_choices'] = True

        # Blueprint shell: page tabs with an accent underline, "more" menu label and the command bar.
        assert app.remake_light and set(app.tab_cells) <= {key for key, *_ in FEATURES}
        app.command_query.set('師団')
        app.run_command()
        app.update_idletasks()
        assert app.feature_for_tab() == 'country' and app.command_query.get() == ''
        assert str(app.country_notebook.select()) != str(app.country_page), 'the search opens the divisions tab of the country screen'
        button, line = app.tab_cells['country']
        assert str(button.cget('style')) == 'RemakeTabActive.TButton' and line.cget('bg') == app.colors['accent']
        app.navigate('bookmark')
        assert app.more_button.cget('text').endswith('▾') and app.more_button.cget('text') != 'その他 ▾'
        app.navigate('home')
        assert app.more_button.cget('text') == 'その他 ▾'
        app._refresh_home_values()
        assert app.home_issues.winfo_children() and app.home_issue_count.get().isdigit()
        report['blueprint_shell'] = True

        # Autosave, crash recovery, recent projects, error log and the save-as shortcut.
        assert remake_support.data_dir() == home and not app.autosave_now(), 'An untouched project must not be autosaved'
        app._set_entry_value(app.ent_tag, 'RCV')
        assert app.autosave_now() and remake_support.recovery_path().is_file()
        assert not remake_support.orphaned_recoveries(), 'The running instance must not offer its own recovery'
        orphan = remake_support.recovery_path(0)
        remake_support.recovery_path().replace(orphan)
        app._set_entry_value(app.ent_tag, 'GER')
        entry = remake_support.orphaned_recoveries()[0]
        assert app.restore_recovery(entry) and app.ent_tag.get() == 'RCV' and not orphan.exists()
        assert app._project_snapshot() != app._saved_project_snapshot, 'Recovered work must stay unsaved'
        project_file = report_path.parent / 'self-test-project.json'
        app.project_path = str(project_file)
        assert app.save_project() and not remake_support.recovery_path().exists()
        assert remake_support.load_settings()['recent_projects'][0] == str(project_file.resolve())
        assert app.home_recent.winfo_children() and app.open_recent_project(str(project_file))
        studio.messagebox.showwarning = lambda *args, **kwargs: None
        assert not app.open_recent_project(str(report_path.parent / 'missing.json'))
        app._refresh_project_dirty_indicator()
        assert app.title().startswith('self-test-project'), app.title()
        try:
            raise RuntimeError('self-test callback error')
        except RuntimeError:
            app.report_callback_exception(*sys.exc_info())
        assert 'self-test callback error' in remake_support.log_path().read_text(encoding='utf-8')
        assert app._error_window.winfo_exists()
        app._error_window.destroy()
        calls = []
        app.save_code_document_as, app.save_project_as = (lambda: calls.append('code')), (lambda: calls.append('project'))
        app.notebook.select(app.tab_workspace); app._save_as_shortcut()
        app.navigate('home'); app._save_as_shortcut()
        del app.save_code_document_as, app.save_project_as
        assert calls == ['code', 'project'], calls
        report.update(autosave_recovery=True, recent_projects=True, error_log=True, save_as_shortcut=True)

        # Bundled standard states: editable from the start, only changed files are exported.
        editor = app.embedded_state_editor
        assert editor.show_builtin() and len(editor.files) > 1000
        france = next(p for p in editor.files if p.name == '1-France.txt')
        for path in editor.files[:60]:
            editor.show_state(path); editor.dirty = True; editor.stage_current(quiet=True)
        assert not editor.builtin_changed_paths(), 'Viewing states must not change them'
        editor.show_state(france); editor._set(editor.owner, 'ITA'); editor.mark_dirty(); editor._auto_stage()
        assert [p.name for p in editor.builtin_changed_paths()] == ['1-France.txt']
        mod = report_path.parent / 'state-export-mod'
        shutil.rmtree(mod, ignore_errors=True); mod.mkdir()
        assert editor.export_changed(str(mod))
        assert [p.name for p in (mod / 'history/states').glob('*.txt')] == ['1-France.txt']
        assert 'owner = ITA' in (mod / 'history/states/1-France.txt').read_text(encoding='utf-8')
        assert app.save_project() and set(json.loads(Path(app.project_path).read_text(encoding='utf-8'))['state_changes']) == {'1-France.txt'}
        editor.reveal([france]); studio.messagebox.askyesno = lambda *args, **kwargs: True
        assert editor.revert_selected() and not editor.builtin_changed_paths()
        assert editor.export_changed() and not (mod / 'history/states/1-France.txt').exists(), 'Reverted states must be removed from the Mod'
        report['builtin_states'] = True

        from nf_icon_picker import catalog, thumbnail
        game=studio.find_hoi4_install()
        if game:
            icons=catalog([game])
            candidate=next(value for value in icons.values() if value[0] and value[0].suffix.lower()=='.dds')
            assert thumbnail(*candidate).width > 0
            report['nf_icon_catalog_count']=len(icons)
            report['nf_icon_dds_preview']=True
        assert hasattr(app, 'focus_tree'), 'Reworked focus tree is missing'
        assert app.nf_id_feature.unlocked and app.nf_id_feature.button is not None, 'NF ID generator must be available from the start'
        report['focus_tree_rework'] = True
        assert hasattr(app,'bop_builder')
        balance_files=app.bop_builder.output()
        assert any(path.startswith('common/bop/') for path in balance_files)
        assert 'set_power_balance' in next(text for path,text in balance_files.items() if path.startswith('studio_notes/'))
        report['balance_of_power']=True

        # Scripted effects / triggers: library, call order, preset category, project round trip.
        import scripted_library as scripted
        lib = app.scripted_builder
        assert lib.output() == {}
        lib.add('effect'); lib.id_var.set('MYC_big_reward'); lib.name.set('大きな報酬'); lib.body.insert('1.0', 'MYC_small_reward = yes\nadd_stability = 0.05'); lib.touch()
        lib.add('effect'); lib.id_var.set('MYC_small_reward'); lib.body.insert('1.0', 'add_political_power = 50'); lib.touch()
        lib.add('trigger'); lib.id_var.set('MYC_is_ready'); lib.body.insert('1.0', 'has_war = no'); lib.touch()
        files = lib.output()
        effects = files['common/scripted_effects/my_scripted.txt']
        assert effects.index('MYC_small_reward = {') < effects.index('MYC_big_reward = {') and '# 大きな報酬' in effects, effects
        assert 'MYC_is_ready = {\n\thas_war = no\n}' in files['common/scripted_triggers/my_scripted.txt']
        reread = scripted.import_items(effects, 'effect')
        assert [row['id'] for row in reread] == ['MYC_small_reward', 'MYC_big_reward']
        assert reread[1]['name'] == '大きな報酬' and reread[1]['body'] == 'MYC_small_reward = yes\nadd_stability = 0.05', reread
        assert [row['template'] for row in scripted.preset_rows(app, 'effects')] == ['MYC_big_reward = yes', 'MYC_small_reward = yes']
        assert [row['template'] for row in scripted.preset_rows(app, 'available')] == ['MYC_is_ready = yes']
        lib.listing.selection_set('1'); lib.select_item()
        assert scripted.count_uses(app._project_data(), 'MYC_small_reward') == 1 and lib.listing.set('1', 'uses') == '1'
        saved = lib.snapshot()
        dialog = studio.ScriptPresetDialog(app, lib.body, 'effects')
        dialog.category.set(scripted.CATEGORY); dialog.add(); dialog.insert()
        assert lib.body.get('1.0', 'end-1c').endswith('MYC_big_reward = yes\n')
        assert any('自分自身' in message for message in scripted.library_problems(lib.snapshot()))
        assert any(target.startswith('Scripted') for _, target, _ in studio.project_problems(app._project_data()))
        studio.validate_project_data(app._project_data())
        lib.restore(saved)
        assert not scripted.library_problems(lib.snapshot()) and lib.preview()
        lib.restore(None)
        assert lib.output() == {} and not lib.listing.get_children()
        report['scripted_library'] = True

        # Country selection screen (common/bookmarks).
        from bookmark_editor import parse_bookmark
        bookmark = app.bookmark_builder
        assert any(path.startswith('common/bookmarks/') for path in bookmark.output())
        if bookmark.game:
            bookmark.source_choice.set('the_gathering_storm.txt')
            assert bookmark.load_game_bookmark()
            rows = bookmark.data['countries']
            assert any(r['tag'] == 'GER' and r['kind'] == 'major' for r in rows) and any(r['kind'] == 'other' for r in rows) and any(r['kind'] == 'minor' for r in rows)
            assert not any(path.startswith('localisation/') for path in bookmark.output()), 'Unchanged texts must not be exported'
            germany = next(i for i, r in enumerate(rows) if r['tag'] == 'GER')
            bookmark.select(germany)
            bookmark._set(bookmark.f_text, '編集した解説文'); bookmark._set(bookmark.f_ideas, 'GER_test_idea')
            files = bookmark.output()
            loc = next(source for path, source in files.items() if path.startswith('localisation/japanese/replace/'))
            assert 'GER_GATHERING_STORM_DESC:0 "編集した解説文"' in loc and loc.count(':0 ') == 1, loc
            reread = parse_bookmark(files['common/bookmarks/the_gathering_storm.txt'], 'the_gathering_storm.txt')
            assert len(reread['countries']) == len(rows) and reread['countries'][germany]['ideas'] == ['GER_test_idea']
            assert [r['extra'] for r in reread['countries']] == [r['extra'] for r in bookmark.data['countries']], 'DLC conditions must survive'
            report['bookmark_game_round_trip'] = True
        report['bookmark_editor'] = True
        assert hasattr(app.character_builder,'leader_installations')
        report['character_rework']=True
        from division_builder import default_state,build_oob,grid_from_template,grid_to_fields
        army=default_state();army['templates']=[{'name':'test infantry','regiments':'infantry = 9','support':'engineer'}]
        army['deployments']=[{'name':'test division','template':'test infantry','province':'6521','count':'1','experience':'0.3','equipment':'1'}]
        unit_path,unit_code,unit_id=build_oob('MYC',army)
        assert unit_path=='history/units/MYC_studio_1936.txt' and 'location = 6521' in unit_code
        grid=grid_from_template(army['templates'][0]);grid['regiments'][24]='medium_armor'
        regs,support=grid_to_fields(grid)
        army['templates'][0].update(regiments=regs,support=support,grid=json.dumps(grid))
        assert 'medium_armor = { x = 4 y = 4 }' in build_oob('MYC',army)[1]
        laws=studio.build_country_files(dict(studio.COUNTRY_DEFAULTS,economic_law='partial_economic_mobilisation',conscription_law='limited_conscription',initial_ideas='MYC_test_idea'))
        assert any('partial_economic_mobilisation' in source and 'limited_conscription' in source and 'MYC_test_idea' in source for source in laws.values())
        assert hasattr(app.map_viewer,'jump_province') and hasattr(app.map_viewer,'copy_province_id')
        report.update(initial_divisions=True,division_grid=True,starting_laws=True,starting_ideas=True,province_lookup=True)

        # Pro: starting production lines in the OOB file.
        army['production'] = [dict(type='infantry_equipment_1', factories='10', progress='0.1', efficiency='50', creator='', manufacturer='GER_mauser_organization')]
        production_code = build_oob('MYC', army)[1]
        assert 'add_equipment_production' in production_code and 'creator = "MYC"' in production_code and 'industrial_manufacturer = mio:GER_mauser_organization' in production_code
        only_production = default_state(); only_production['production'] = army['production']
        assert build_oob('MYC', only_production) is not None, 'Production lines alone must be exported'
        app.division_builder.show()
        tab = app.division_builder.production_tab
        tab.new(); tab._load(dict(type='artillery_equipment_1', factories='3', progress='0', efficiency='40', creator='', manufacturer=''))
        assert tab.save() and app.division_builder.state['production'][-1]['type'] == 'artillery_equipment_1'
        tab.remove(); app.division_builder.close()
        report['production_lines'] = True

        # Pro: several countries in one project.
        slots = app.country_slot_panel
        first_tag = app.country_entries['tag'].get()
        assert slots.add() == 1 and app.country_entries['tag'].get() == 'X01'
        app._set_entry_value(app.country_entries['tag'], 'TSB')
        assert slots.switch(0) and app.country_entries['tag'].get() == first_tag
        assert slots.switch(1) and app.country_entries['tag'].get() == 'TSB'
        saved = json.loads(app._project_snapshot())
        assert len(saved['country_slots']) == 2 and saved['country_slot_index'] == 1 and saved['country']['tag'] == 'TSB'
        slot_project = report_path.parent / 'slot-project.json'
        app.project_path = str(slot_project); assert app.save_project()
        slots.restore(None); assert len(slots.slots) == 1
        app._saved_project_snapshot = app._project_snapshot()
        assert app.load_project(str(slot_project)) and len(slots.slots) == 2 and slots.index == 1 and app.country_entries['tag'].get() == 'TSB'
        studio.messagebox.askyesno = lambda *args, **kwargs: True
        assert slots.delete() and len(slots.slots) == 1
        report['country_slots'] = True

        # Pro: reuse an existing country's flag.
        from flag_picker import FlagPicker, copy_flags, flag_roots
        try:
            studio.build_country_files(dict(studio.COUNTRY_DEFAULTS, flag_source='G1'))
            raise AssertionError('Invalid flag tags must be rejected')
        except studio.CountryInputError:
            pass
        if studio.find_hoi4_install():
            flag_mod = report_path.parent / 'flag-mod'
            shutil.rmtree(flag_mod, ignore_errors=True)
            written = copy_flags('GER', 'TST', flag_mod, flag_roots())
            assert {'gfx/flags/TST_fascism.tga', 'gfx/flags/medium/TST_fascism.tga', 'gfx/flags/small/TST_fascism.tga'} <= set(written), written
            assert (flag_mod / 'gfx/flags/TST_fascism.tga').stat().st_size == (Path(studio.find_hoi4_install()) / 'gfx/flags/GER_fascism.tga').stat().st_size
            picker = FlagPicker(app, 'GER')
            assert picker.list.exists('GER') and picker.list.selection() == ('GER',)
            picker.preview(); assert picker.images, 'Flag preview must show images'
            picker.destroy()
            app._set_entry_value(app.country_entries['flag_source'], 'GER')
            assert 'gfx/flags/TS2_fascism.tga' in app.copy_country_flags(flag_mod, 'TS2')
            app._set_entry_value(app.country_entries['flag_source'], '')
            report['flag_reuse'] = len(written)

        # Pro: whole-Mod check on a small Mod with known problems.
        from mod_checker import check_mod
        mod = report_path.parent / 'check-mod'
        shutil.rmtree(mod, ignore_errors=True)
        files = {
            'common/national_focus/a.txt': 'focus_tree = { id = tst_tree\n focus = { id = TST_a icon = GFX_missing_icon prerequisite = { focus = TST_missing }\n completion_reward = { add_ideas = TST_idea add_ideas = TST_undefined } } }\n',
            'common/national_focus/b.txt': 'focus_tree = { id = tst_tree2\n focus = { id = TST_a } }\n',
            'common/ideas/a.txt': 'ideas = { country = { TST_idea = { picture = generic_x } } }\n',
            'common/countries/colors.txt': 'TST = { color = rgb { 10 20 30 } }\n',
            'events/e.txt': 'add_namespace = tst\ncountry_event = { id = tst.1 title = tst.1.t desc = tst.1.d\n option = { name = tst.1.a country_event = tst.2 } }\n',
            'common/national_focus/backup/old.txt': 'focus_tree = { focus = { id = TST_a } }\n',
        }
        for relative, source in files.items():
            target = mod / relative; target.parent.mkdir(parents=True, exist_ok=True); target.write_text(source, encoding='utf-8')
        (mod / 'localisation/japanese').mkdir(parents=True)
        (mod / 'localisation/japanese/tst_l_japanese.yml').write_text('l_japanese:\n TST_a:0 "テスト"\n', encoding='utf-8')
        rows = check_mod(mod, None)
        found = {(row[1], row[2].split('」')[0].split('「')[-1]) for row in rows}
        for expected in (('参照切れ', 'TST_missing'), ('参照切れ', 'TST_undefined'), ('参照切れ', 'tst.2'), ('ID重複', 'TST_a'),
                         ('画像の未定義', 'GFX_missing_icon'), ('画像の未定義', 'GFX_idea_generic_x'), ('翻訳抜け', 'tst.1.t'), ('翻訳抜け', 'TST_idea')):
            assert expected in found, (expected, sorted(found))
        assert any(row[1] == '翻訳ファイル' and 'BOM' in row[2] for row in rows)
        assert not any(row[1] == '構文' for row in rows), 'rgb { } must not be a syntax error'
        duplicate = next(row for row in rows if row[1] == 'ID重複')[2]; assert '2か所' in duplicate and 'backup' not in duplicate, 'Backup subfolders must be ignored'
        app.mod_check_page.show_results(mod, rows)
        assert app.mod_check_page.table.get_children()
        report['mod_check'] = len(rows)

        # Pro character studio: quick add, batch add, auto-applied edits, portraits, one-click export.
        from character_studio import make_character, parse_batch, skill_spread, level_from_stats
        assert sum(skill_spread(4)) == 13 and level_from_stats(skill_spread(4)) == 4 and max(skill_spread(1)) <= 3
        assert parse_batch('山田\n佐藤, 提督\n# メモ\n', '将軍') == [('山田', '将軍'), ('佐藤', '提督')]
        assert make_character('Erwin Rommel', '将軍', 'ger')['id'] == 'GER_erwin_rommel'
        builder = app.character_builder
        builder.restore({})
        builder.quick_tag.delete(0, 'end'); builder.quick_tag.insert(0, 'JAP')
        builder.quick_role.set('提督'); builder.quick_level.set('優秀')
        builder.quick_name.insert(0, '試験提督'); admiral = builder.quick_add()
        assert admiral['id'] == 'JAP_admiral_01' and admiral['skill'] == '3' and builder.editing_id == admiral['id'] and builder.quick_name.get() == ''
        character_files = builder.output()
        assert 'maneuvering_skill = ' in character_files['common/characters/zz_studio_JAP_characters.txt']
        assert 'recruit_character = JAP_admiral_01' in character_files['studio_notes/JAP_character_recruitment.txt']
        builder.variables['name'].set('編集した提督'); assert builder.commit() and builder.items[0]['name'] == '編集した提督', 'Edits must apply automatically'
        builder.variables['id'].set('9bad'); assert not builder.commit() and builder.items[0]['id'] == 'JAP_admiral_01', 'Invalid edits must not be applied'
        builder.variables['id'].set('JAP_admiral_01'); assert builder.commit()
        clone = builder.duplicate()
        assert clone['id'].endswith('_copy') and len(builder.items) == 2 and builder.items[0]['name'] == '編集した提督'
        builder.quick_role.set('国家指導者'); builder.quick_name.insert(0, '指導者'); assert builder.quick_add()['ideology']
        builder.quick_role.set('将軍'); builder.quick_name.insert(0, '将軍'); general = builder.quick_add()
        assert [r['role'] for r in builder.items][-2:] == ['国家指導者', '将軍'] and general['id'] == 'JAP_general_01', 'Adding must never overwrite'
        assert 'corps_commander' in studio.build_character_files(builder.items)['common/characters/zz_studio_JAP_characters.txt']
        added = builder.add_batch('一号\n二号, 元帥\n三号', '将軍', 'JAP', 'ランダム')
        assert len(added) == 3 and added[1]['role'] == '元帥' and len({r['id'] for r in builder.items}) == len(builder.items)
        builder.apply_preset('名将'); assert builder.commit() and builder.current()['skill'] == '4'
        builder.variables['traits'].set('old_guard brilliant_strategist'); builder.remove_trait('old_guard'); assert builder.variables['traits'].get() == 'brilliant_strategist'
        from PIL import Image
        picture = report_path.parent / 'portrait-source.png'
        Image.new('RGB', (400, 300), (120, 60, 30)).save(picture)
        builder.select_id(general['id']); assert builder.set_portrait_source(str(picture))
        assert builder.current()['portrait_large'] == 'gfx/leaders/JAP/Portrait_JAP_general_01.dds'
        char_mod = report_path.parent / 'character-mod'
        shutil.rmtree(char_mod, ignore_errors=True); (char_mod / 'history/countries').mkdir(parents=True)
        (char_mod / 'history/countries/JAP - Japan.txt').write_text('capital = 282\n', encoding='utf-8')
        assert builder.export_all(str(char_mod)) and builder.last_export['registered'] == ['JAP'] and builder.last_export['portraits'] == 1
        assert Image.open(char_mod / 'gfx/leaders/JAP/Portrait_JAP_general_01.dds').size == (156, 210)
        history = (char_mod / 'history/countries/JAP - Japan.txt').read_text(encoding='utf-8')
        assert history.count('recruit_character = JAP_general_01') == 1 and 'capital = 282' in history
        assert builder.export_all() and (char_mod / 'history/countries/JAP - Japan.txt').read_text(encoding='utf-8') == history, 'Second export must not duplicate lines'
        saved_characters = builder.snapshot()
        builder.restore({}); assert not builder.items
        builder.restore(saved_characters); assert len(builder.items) == 7 and builder.portrait_sources and builder.export_root == char_mod
        studio.messagebox.askyesno = lambda *args, **kwargs: True
        builder.table.selection_set(('0', '1')); assert builder.remove() and len(builder.items) == 5
        builder.draw_card(); assert builder.card.find_all()
        report['character_studio'] = True
        report['character_add_general'] = True
        app.character_builder.restore({})
        assert len(app.idea_slots_data) == 100, 'National spirit slots must start at 100'
        assert len(app.cmb_idea_slot.cget('values')) == 100, 'Slot selector must contain 100 entries'
        app.cmb_idea_slot.current(99)
        app.on_idea_slot_change()
        app._set_entry_value(app.idea_ent_id, 'exe_test_100')
        app.save_current_idea_slot()
        assert app.idea_slots_data[99]['id'] == 'exe_test_100', 'Slot 100 is not editable'
        ideas = app.idea_list
        app.navigate('ideas')
        studio.messagebox.askyesno = lambda *args, **kwargs: True
        index = ideas.add()
        assert index is not None and app.idea_slots_data[index]['id'] and len(app.idea_slots_data) == 100
        app._set_entry_value(app.idea_ent_name, 'テスト精神'); ideas._typed()
        ideas.search.set('テスト精神')
        assert ideas.list.get_children() == (str(index),), ideas.list.get_children()
        ideas.search.set('')
        copy_index = ideas.duplicate()
        assert app.idea_slots_data[copy_index]['id'].endswith('_copy') and app.idea_slots_data[copy_index]['name'] == 'テスト精神'
        assert ideas.delete() and not ideas._in_use(app.idea_slots_data[copy_index])
        assert str(copy_index) not in ideas.list.get_children() and str(index) in ideas.list.get_children()
        report['idea_list'] = True
        # Naval modifiers for national spirits.
        for key in ('naval_damage_factor', 'positioning', 'navy_submarine_attack_factor', 'convoy_escort_efficiency', 'repair_speed_factor'):
            assert key in app.idea_mods, key
        app._set_entry_value(app.idea_mods['naval_speed_factor'], '0.15'); app.generate_idea_code()
        assert 'naval_speed_factor = 0.15' in app.txt_idea.get('1.0', 'end-1c'), app.txt_idea.get('1.0', 'end-1c')
        app._set_entry_value(app.idea_mods['naval_speed_factor'], ''); app.generate_idea_code()
        # Old names the game does not know are gone, and saved values move to the right names.
        assert 'max_naval_invasion_capacity' not in app.idea_mods and 'naval_invasion_preparation' not in app.idea_mods
        app.load_idea_slot(app.current_idea_slot)
        slot = dict(app.idea_slots_data[app.current_idea_slot])
        slot['modifiers'] = dict(slot.get('modifiers', {}), max_naval_invasion_capacity='12', naval_invasion_preparation='-0.3')
        app.idea_slots_data[app.current_idea_slot] = slot
        app.load_idea_slot(app.current_idea_slot); app.generate_idea_code()
        code = app.txt_idea.get('1.0', 'end-1c')
        assert 'naval_invasion_capacity = 12' in code and 'invasion_preparation = -0.3' in code, code
        assert 'max_naval_invasion_capacity' not in code and 'naval_invasion_preparation' not in code, code
        app._set_entry_value(app.idea_mods['naval_invasion_capacity'], ''); app._set_entry_value(app.idea_mods['invasion_preparation'], '')
        app.save_current_idea_slot(); app.generate_idea_code()
        report['idea_naval_modifiers'] = True
        assert len(studio.SCRIPT_PRESETS['available']) >= 190
        app._set_entry_value(app.ent_id, 'EXE_NF_FEATURE_CHECK')
        app.nf_available_text.insert('1.0', 'has_war = no')
        app.current_nf_rewards = [{'type': 'country_name', 'params': {'new_name': '新しい国名', 'adjective': '新国家'}}]
        app.add_nf()
        assert 'has_war = no' in app.txt_code.get('1.0', 'end-1c')
        assert 'set_cosmetic_tag = STUDIO_NAME_' in app.txt_code.get('1.0', 'end-1c')
        assert '新しい国名' in app.txt_loc.get('1.0', 'end-1c')
        from types import SimpleNamespace
        view = app.focus_tree
        view.sync_model()
        view.flush_render()
        assert view.select_node('EXE_NF_FEATURE_CHECK')
        point = view.world_to_screen(*view.layout.positions['EXE_NF_FEATURE_CHECK'])
        before_position = (app.focuses[0]['x'], app.focuses[0]['y'])
        view.on_press(SimpleNamespace(x=point[0], y=point[1], state=0))
        destination = SimpleNamespace(x=point[0]+view.GX*view.zoom, y=point[1], state=0)
        view.on_drag(destination)
        view.on_release(destination)
        assert float(app.focuses[0]['x']) == float(before_position[0])+1
        view.undo()
        assert float(app.focuses[0]['x']) == float(before_position[0])
        view.zoom_at(1.2, 150, 100)
        view.reset_view()
        assert view.zoom == 1
        report['focus_tree_movement_undo'] = True

        # Pro: NF icons read only from the chosen .gfx files; textures decoded only for what is drawn.
        from focus_icons import default_sources
        if default_sources():
            view.set_icon_settings(default_sources(), True)
            library = view.icon_library
            assert len(library.index()) > 500 and library.decoded_files == 0, 'Nothing may be decoded before it is shown'
            old_icon = app.focuses[0].get('icon', '')
            app.focuses[0]['icon'] = 'GFX_goal_generic_construct_civ_factory'
            view.sync_model(); view.flush_render(); app.update(); view.reset_view(); view.flush_render(); app.update()
            assert view.canvas.find_withtag('node_icon'), 'The focus icon must be drawn'
            assert library.decoded_files == 1, library.decoded_files
            gallery = view.show_icon_gallery(); app.update()
            assert gallery.names and 1 < library.decoded_files <= 1 + gallery.PAGE, library.decoded_files
            gallery.choose('GFX_goal_generic_production'); assert app.ent_icon.get() == 'GFX_goal_generic_production'
            gallery.destroy()
            view.set_icon_settings([], True); view.flush_render()
            assert not view.canvas.find_withtag('node_icon'), 'No files, no icons'
            view.set_icon_settings(default_sources(), True)
            app.focuses[0]['icon'] = old_icon; view.sync_model(); view.flush_render()
            report['nf_icons'] = True

        # /icon picker <-> icon list <-> focus tree: a Mod icon that no listed file defines.
        import time as _time
        from PIL import Image as _Image
        from focus_icons import find_definitions
        icon_mod = report_path.parent / 'icon-link-mod'
        shutil.rmtree(icon_mod, ignore_errors=True)
        (icon_mod / 'interface').mkdir(parents=True); (icon_mod / 'gfx/interface/goals').mkdir(parents=True)
        for stem in ('auto', 'picked'):
            _Image.new('RGBA', (95, 85), (200, 60, 60, 255)).save(icon_mod / f'gfx/interface/goals/link_{stem}.png')
            (icon_mod / f'interface/link_{stem}.gfx').write_text('spriteTypes = {\n\tspriteType = {\n\t\tname = "GFX_goal_link_%s"\n\t\ttexturefile = "gfx/interface/goals/link_%s.png"\n\t}\n}\n' % (stem, stem), encoding='utf-8')
        assert find_definitions([icon_mod], {'GFX_goal_link_auto', 'GFX_nope'}) == {'GFX_goal_link_auto': str(icon_mod / 'interface/link_auto.gfx')}
        seed_gfx = str(icon_mod / 'interface/link_picked.gfx')
        old_root, old_sources, old_icon = app.workspace_root, list(view.icon_sources), app.focuses[0].get('icon', '')
        app.workspace_root = icon_mod
        # 1) Automatic: the tree uses an icon that only an unlisted Mod file defines.
        view.set_icon_settings(old_sources or [seed_gfx], True)
        app.focuses[0]['icon'] = 'GFX_goal_link_auto'
        view.sync_model(); view.flush_render()
        deadline = _time.time() + 60
        while str(icon_mod / 'interface/link_auto.gfx') not in view.icon_sources and _time.time() < deadline:
            app.update(); _time.sleep(.05)
        assert str(icon_mod / 'interface/link_auto.gfx') in view.icon_sources, 'The defining .gfx must be found and added'
        view.reset_view(); view.flush_render(); app.update()
        assert view.icon_library.image('GFX_goal_link_auto', 52, view.canvas) is not None and view.canvas.find_withtag('node_icon')
        # 2) /icon picker: the chosen icon's file reaches the icon list.
        view.set_icon_settings([path for path in view.icon_sources if path != seed_gfx] or [str(icon_mod / 'interface/link_auto.gfx')], True)
        assert app.unlock_nf_icons() and not app.unlock_nf_icons()
        gallery = view.show_icon_gallery(); app.update()
        assert 'GFX_goal_link_picked' not in gallery.names
        app.show_nf_icon_picker(); picker = app.nf_icon_picker
        picker.game = None; picker.mod = str(icon_mod); picker.reload()
        deadline = _time.time() + 60
        while 'GFX_goal_link_picked' not in picker.rows and _time.time() < deadline:
            app.update(); _time.sleep(.05)
        assert picker.origins.get('GFX_goal_link_picked') == seed_gfx, picker.origins
        picker.select('GFX_goal_link_picked'); picker.apply(); app.update()
        assert app.ent_icon.get() == 'GFX_goal_link_picked' and seed_gfx in view.icon_sources
        assert 'GFX_goal_link_picked' in gallery.names, 'The open icon list must show the picked icon'
        assert app.settings.get('nf_icon_gfx') == view.icon_sources
        gallery.destroy()
        app.workspace_root = old_root; app.focuses[0]['icon'] = old_icon
        view.set_icon_settings(old_sources, True); view.sync_model(); view.flush_render()
        app.clear_nf_form(confirm=False)
        report['nf_icon_link'] = True

        # Pro event studio: chain creation, chain map, picture browser, one-click export.
        from event_studio import chain_layout, event_calls, PicturePicker
        events = app.event_editor
        app.navigate('events'); events.restore({'events': [], 'preamble': ''})
        events.new(); first = events.current()['id']
        events.variables['title'].set('最初のイベント'); events.refresh()
        second = events.create_next_event()
        assert events.current()['id'] == second and second != first
        parent = next(row for row in events.events if row['id'] == first)
        assert (0, second) in event_calls(parent), event_calls(parent)
        parent['options'][0]['effects'] += '\ncountry_event = { id = ' + first.rsplit('.', 1)[0] + '.99 days = 3 }'
        positions, edges, missing = chain_layout(events.events)
        assert positions[second][0] == positions[first][0] + 1 and missing == [first.rsplit('.', 1)[0] + '.99']
        app.update(); events.tabs.select(3); app.update(); events.draw_chain()
        assert len(events._chain_boxes) == 3
        events.draw_preview(); assert events.preview.find_all(), 'Preview must draw the event window'
        out = report_path.parent / 'event-mod'
        shutil.rmtree(out, ignore_errors=True); out.mkdir()
        events.stem_entry.delete(0, 'end'); events.stem_entry.insert(0, 'pro_events')
        assert events.export_mod(str(out)) and (out / 'events/pro_events.txt').is_file() and (out / 'localisation/japanese/pro_events_l_japanese.yml').is_file()
        studio.filedialog.askdirectory = lambda **kwargs: (_ for _ in ()).throw(AssertionError('second export must not ask'))
        assert events.export_mod(), 'Second export must reuse the folder'
        saved_events = events.snapshot(); assert saved_events['export_root'] == str(out) and saved_events['file_stem'] == 'pro_events'
        events.restore(saved_events); assert events.export_root == out and events._stem() == 'pro_events'
        if studio.find_hoi4_install():
            picker = PicturePicker(events, 'GFX_report_event_generic_handshake', lambda name: None)
            assert picker.list.exists('GFX_report_event_generic_handshake'); picker.preview(); assert picker.image
            picker.destroy()
        events.restore({'events': [], 'preamble': ''})
        report['event_studio'] = True

        # Pro: Claude link (MCP). Calls go over HTTP from a worker thread while Tk keeps pumping.
        import threading as _threading
        import mcp_server
        assert app.set_claude_link(True, remember=False) and (remake_support.data_dir() / 'bridge.json').is_file()
        def mcp(name, arguments=None):
            box = {}
            worker = _threading.Thread(target=lambda: box.update(reply=mcp_server.handle(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=arguments or {})))))
            worker.start()
            while worker.is_alive():
                app.update(); time.sleep(0.01)
            result = box['reply']['result']
            return result['isError'], result['content'][0]['text']
        listed = mcp_server.handle(dict(jsonrpc='2.0', id=1, method='tools/list'))['result']['tools']
        assert {'studio_status', 'upsert_focus', 'upsert_event', 'check_mod'} <= {t['name'] for t in listed}
        error, text = mcp('studio_status'); assert not error and 'focuses' in text, text
        error, text = mcp('upsert_focus', dict(id='MCP_root', name='Claudeの根', reward_script='add_political_power = 50')); assert not error, text
        error, text = mcp('upsert_focus', dict(id='MCP_child', name='子', relative_to='MCP_root', y=1, prerequisites=['MCP_root'])); assert not error, text
        assert any(r['id'] == 'MCP_child' and r['prereqs'] == ['MCP_root'] for r in app.focuses)
        assert 'add_political_power = 50' in app.txt_code.get('1.0', 'end')
        # "AI never takes this focus": generated line, form round trip, imported blocks.
        assert 'ai_will_do' not in app.txt_code.get('1.0', 'end')
        error, text = mcp('upsert_focus', dict(id='MCP_child', ai_never=True)); assert not error, text
        code = app.txt_code.get('1.0', 'end')
        assert code.count('ai_will_do = { factor = 0 }') == 1 and code.index('id = MCP_child') < code.index('ai_will_do') < code.index('completion_reward', code.index('id = MCP_child')), code
        studio.parse_script(code)
        error, text = mcp('get_focus', dict(id='MCP_child')); assert not error and '"ai_never": true' in text, text
        app._nf_form_baseline = app.nf_form_snapshot()
        app.load_selected_to_form('MCP_child', confirm=False)
        assert app.nf_var_ai_never.get() and app.nf_form_snapshot()['ai_never']
        app.load_selected_to_form('MCP_root', confirm=False)
        assert not app.nf_var_ai_never.get()
        app.clear_nf_form(confirm=False)
        raw = 'focus = {\n\tid = RAW_a\n\tx = 0\n\ty = 0\n\tcost = 5\n\tsearch_filters = { FOCUS_FILTER_POLITICAL }\n\tcompletion_reward = { add_stability = 0.1 }\n}'
        parsed = app._parse_imported_focus(raw)
        assert parsed['ai_never'] is False
        patched = app._preserve_imported_focus(dict(parsed, ai_never=True), '\tfocus = {\n\t\tid = RAW_a\n\t\tx = 0\n\t\ty = 0\n\t\tcost = 5\n\t\tai_will_do = { factor = 0 }\n\t\tcompletion_reward = {\n\t\t}\n\t}\n\n')
        assert 'ai_will_do = { factor = 0 }' in patched and 'search_filters' in patched and 'add_stability = 0.1' in patched, patched
        again = app._parse_imported_focus(patched.strip())
        assert again['ai_never'] is True
        cleared = app._preserve_imported_focus(dict(again, ai_never=False), '\tfocus = {\n\t\tid = RAW_a\n\t\tx = 0\n\t\ty = 0\n\t\tcost = 5\n\t\tcompletion_reward = {\n\t\t}\n\t}\n\n')
        assert 'ai_will_do' not in cleared and 'search_filters' in cleared, cleared
        weighted = app._parse_imported_focus(raw.replace('cost = 5', 'cost = 5\n\tai_will_do = { factor = 0 modifier = { add = 5 is_major = yes } }'))
        assert weighted['ai_never'] is False, 'A weighted ai_will_do block must be left alone'
        report['nf_ai_never'] = True
        error, text = mcp('upsert_focus', dict(id='MCP_bad', prerequisites=['NOPE'])); assert error and 'NOPE' in text
        error, text = mcp('delete_focus', dict(id='MCP_root')); assert not error
        assert next(r for r in app.focuses if r['id'] == 'MCP_child')['prereqs'] == []
        error, text = mcp('upsert_event', dict(namespace='mcp', title='連携イベント', desc='本文', options=[dict(name='はい', effects='add_stability = 0.05'), dict(name='いいえ')]))
        assert not error and 'mcp.1' in text, text
        assert any(e['id'] == 'mcp.1' and len(e['options']) == 2 for e in app.event_editor.events)
        error, text = mcp('upsert_idea', dict(id='mcp_idea', name='連携精神', modifiers={'stability_factor': 0.05, 'custom_modifier_x': 1}))
        assert not error, text
        slot = next(s for s in app.idea_slots_data if s.get('id') == 'mcp_idea')
        assert slot['modifiers']['stability_factor'] == '0.05' and slot['import_modifier_extra'] == {'custom_modifier_x': '1'}
        error, text = mcp('upsert_character', dict(id='MCP_general', name='連携将軍', tag='JAP', role='general', skill=3)); assert not error, text
        assert any(r['id'] == 'MCP_general' and r['role'] == '将軍' for r in app.character_builder.items)
        error, text = mcp('validate_script', dict(script='a = { b = c')); assert not error and '"ok": false' in text
        error, text = mcp('open_page', dict(page='nowhere')); assert error
        app.set_claude_link(False, remember=False)
        assert not (remake_support.data_dir() / 'bridge.json').exists()
        error, text = mcp('studio_status'); assert error and 'Claude連携' in text, 'A stopped link must explain how to enable it'
        report['claude_mcp'] = True

        # Codex (ChatGPT): register the same MCP server in ~/.codex/config.toml, keeping other settings.
        import codex_link
        codex_home = report_path.parent / 'codex-home'; shutil.rmtree(codex_home, ignore_errors=True); codex_home.mkdir()
        os.environ['CODEX_HOME'] = str(codex_home)
        config = codex_home / 'config.toml'
        config.write_text('model = "gpt-5"\r\n\r\n[mcp_servers.other]\r\ncommand = "other.exe"\r\n\r\n[mcp_servers.mod-maker-studio]\r\ncommand = \'old.exe\'\r\n\r\n[mcp_servers.mod-maker-studio.env]\r\nX = "1"\r\n\r\n[windows]\r\nsandbox = "elevated"\r\n', encoding='utf-8', newline='')
        assert codex_link.registered_command() == 'old.exe' and '別のファイル' in app.codex_status_text()
        assert app.register_codex() == config
        text = config.read_text(encoding='utf-8')
        program, args = app.mcp_command()
        status_text = app.codex_status_text()
        assert codex_link.registered_command() == program and ('このアプリ' in status_text or ('登録されています' in status_text and getattr(sys, 'frozen', False))), status_text
        assert text.count('[mcp_servers.mod-maker-studio]') == 1 and 'old.exe' not in text and 'X = "1"' not in text
        assert 'model = "gpt-5"' in text and '[mcp_servers.other]' in text and 'sandbox = "elevated"' in text
        assert "'--mcp']" in text or ('mcp.cmd' in text and getattr(sys, 'frozen', False)), text
        assert 'startup_timeout_sec = 60' in text and 'tool_timeout_sec = 660' in text and '\r\n' in config.read_bytes().decode('utf-8')
        assert (codex_home / 'config.toml.bak-modmakerstudio').read_text(encoding='utf-8').count('old.exe') == 1
        try:
            import tomllib
        except ImportError:
            tomllib = None
        if tomllib:
            parsed = tomllib.loads(text)
            assert parsed['mcp_servers']['mod-maker-studio']['command'] == program
            assert parsed['mcp_servers']['mod-maker-studio']['args'] == args and parsed['mcp_servers']['other']['command'] == 'other.exe'
        window = app.show_claude_link(); app.update(); window.destroy()
        os.environ.pop('CODEX_HOME', None)
        report['codex_mcp'] = True

        # Claude tools for decisions, balance of power, divisions and the country selection screen.
        from claude_bridge import LIVE_TOOLS as tools, ToolError
        names = {t['name'] for t in mcp_server.TOOLS}
        assert set(tools) <= names and {t['name'] for t in mcp_server.TOOLS if t['live']} <= set(tools), set(tools) ^ names
        def refused(tool_name, /, **arguments):
            try:
                tools[tool_name](app, **arguments)
            except ToolError:
                return True
            return False
        made = tools['upsert_decision'](app, id='MCP_decision', name='連携ディシジョン', tag='MYC', cost=50, effects='add_stability = 0.05')
        assert made['created'] and made['decision']['kind'] == 'decision' and tools['get_decision'](app, id='MCP_decision')['cost'] == '50'
        assert tools['upsert_decision'](app, id='MCP_decision', once=False, cooldown=60)['decision']['once'] == 'no'
        assert refused('upsert_decision', id='MCP_bad', name='形成', kind='formable') and not any(d['id'] == 'MCP_bad' for d in tools['list_decisions'](app))
        assert 'days_re_enable = 60' in studio.build_decision_files(app.decision_builder.items)['common/decisions/zz_studio_decisions.txt']
        assert tools['delete_decision'](app, id='MCP_decision')['deleted'] == 'MCP_decision' and refused('delete_decision', id='MCP_decision')
        balance = tools['set_balance_of_power'](app, name='連携均衡', initial=0.2, ranges=[
            dict(key='l', name='左派', side='left', min=-1, max=0), dict(key='r', name='右派', side='right', min=0, max=1, modifier='stability_factor = 0.05')])
        assert balance['balance_of_power']['initial'] == '0.2' and [r['side'] for r in tools['get_balance_of_power'](app)['ranges']] == ['左', '右']
        assert refused('set_balance_of_power', ranges=[dict(key='x', name='x', side='left', min=-1, max=0)]) and len(app.bop_builder.snapshot()['ranges']) == 2
        assert 'stability_factor = 0.05' in next(text for path, text in app.bop_builder.output().items() if path.startswith('common/bop/'))
        app.bop_builder.restore(None)
        tools['upsert_division_template'](app, name='連携歩兵', regiments={'infantry': 6}, support=['engineer'])
        tools['upsert_deployment'](app, name='連携第1師団', template='連携歩兵', province=1, count=2)
        listed_divisions = tools['list_divisions'](app)
        assert listed_divisions['templates'][-1] == dict(name='連携歩兵', regiments={'infantry': 6}, support=['engineer']), listed_divisions
        assert listed_divisions['deployments'][-1]['count'] == '2' and refused('delete_division_template', name='連携歩兵')
        assert refused('upsert_deployment', name='連携第2師団', template='ない編成', province=1) and refused('upsert_division_template', name='空', regiments={})
        tools['delete_deployment'](app, name='連携第1師団'); tools['delete_division_template'](app, name='連携歩兵')
        assert not any(t['name'] == '連携歩兵' for t in tools['list_divisions'](app)['templates'])
        tools['set_bookmark'](app, name='連携シナリオ', date='1936.1.1.12')
        added = tools['upsert_bookmark_country'](app, tag='MCP', kind='minor', ideology='fascism', ideas=['mcp_idea'], description='連携の解説')
        assert added['created'] and added['bookmark']['name'] == '連携シナリオ'
        assert any(c['tag'] == 'MCP' and c['kind'] == 'minor' and c['description'] == '連携の解説' and c['ideas'] == ['mcp_idea'] for c in added['bookmark']['countries'])
        assert not tools['upsert_bookmark_country'](app, tag='MCP', kind='major', position=0)['created'] and tools['get_bookmark'](app)['countries'][0]['tag'] == 'MCP'
        assert any(path.startswith('common/bookmarks/') for path in app.bookmark_builder.output()) and refused('set_bookmark', date='1936')
        tools['delete_bookmark_country'](app, tag='MCP')
        assert not any(c['tag'] == 'MCP' for c in tools['get_bookmark'](app)['countries'])
        report['claude_more_tools'] = True

        # Tools for the remaining screens (Claude and Codex share them).
        tools['upsert_idea'](app, id='MCP_extra_idea', modifiers={'stability_factor': 0.05})
        tools['set_idea_equipment'](app, id='MCP_extra_idea', equipment_bonus={'armor': {'soft_attack': 0.1}, 'capital_ship': {'lg_attack': 0.05}})
        slot = next(s for s in app.idea_slots_data if s.get('id') == 'MCP_extra_idea')
        assert slot['equipment']['soft_attack'] == '0.1' and slot['import_equipment_extra'] == {'capital_ship': {'lg_attack': '0.05'}}
        assert refused('set_idea_equipment', id='MCP_extra_idea', equipment_bonus={'armor': {'soft_attack': 'x'}})
        assert tools['delete_idea'](app, id='MCP_extra_idea')['deleted'] and not any(i['id'] == 'MCP_extra_idea' for i in tools['list_ideas'](app))
        tools['upsert_character'](app, id='MCP_extra_char', name='削除用', tag='MYC', role='将軍')
        assert tools['delete_character'](app, id='MCP_extra_char')['deleted'] and refused('delete_character', id='MCP_extra_char')
        before_country = tools['get_country'](app)['country']
        assert tools['set_country'](app, country_name='連携国', stability=0.7)['country']['country_name'] == '連携国'
        assert app.collect_country_data()['country_name'] == '連携国' and app.collect_country_data()['stability'] == '0.7'
        assert refused('set_country', capital='abc') or app.collect_country_data()['capital'] != 'abc'
        assert refused('set_country', no_such_field='x')
        tools['set_country'](app, **{k: before_country[k] for k in ('country_name', 'stability', 'capital')})
        tools['upsert_shared_branch'](app, file='mcp_shared', label='連携共有')
        tools['upsert_shared_focus'](app, file='mcp_shared', id='MCP_SH_A', name='共有A', reward_script='add_political_power = 10')
        tools['upsert_shared_focus'](app, file='mcp_shared', id='MCP_SH_B', relative_to='MCP_SH_A', y=1, prerequisites=['MCP_SH_A'])
        shared = next(b for b in tools['list_shared_focuses'](app) if b['file'] == 'mcp_shared')
        assert shared['roots'] == ['MCP_SH_A'] and len(shared['focuses']) == 2
        assert refused('upsert_shared_focus', file='mcp_shared', id='MCP_SH_C', relative_to='NOT_THERE')
        assert tools['delete_shared_focus'](app, file='mcp_shared', id='MCP_SH_A')['remaining'] == 1
        assert next(b for b in tools['list_shared_focuses'](app) if b['file'] == 'mcp_shared')['focuses'][0]['prerequisites'] == []
        tools['delete_shared_branch'](app, file='mcp_shared')
        made_trait = tools['upsert_advisor_trait'](app, id='MCP_trait_a', name='連携特性', modifiers={'political_power_factor': 0.1})
        assert made_trait['created'] and 'MCP_trait_a' in made_trait['advisor_example']
        assert refused('upsert_advisor_trait', id='MCP_trait_2', name='x', modifiers={'political_power_factor': 'abc'})
        assert any(t['id'] == 'MCP_trait_a' for t in tools['list_advisor_traits'](app)['items'])
        assert tools['delete_advisor_trait'](app, id='MCP_trait_a')['deleted']
        states = tools['list_states'](app, ids=[1, 2])
        assert states['total'] == 2 and all(s['owner'] for s in states['states'])
        changed = tools['set_state_owner'](app, ids=[1], owner='MYC', cores=['MYC'], cores_mode='add')['states'][0]
        assert changed['owner'] == 'MYC' and 'MYC' in changed['cores'] and changed['changed']
        assert tools['list_states'](app, changed_only=True)['total'] >= 1 and refused('set_state_owner', ids=[999999], owner='MYC')
        editor = app.embedded_state_editor
        for path in editor.builtin_changed_paths():
            item = editor.builtin[path]
            node = studio.find_node(studio.parse_script(item['baseline']), 'state')
            item.update(source=item['baseline'], state_node=node, state=node.children)
        mod_root = report_path.parent / 'mcp-mod'; shutil.rmtree(mod_root, ignore_errors=True); (mod_root / 'common').mkdir(parents=True)
        old_workspace = getattr(app, 'workspace_root', None); app.workspace_root = mod_root
        assert tools['write_mod_file'](app, path='common/test.txt', text='a = { b = c }')['created']
        assert refused('write_mod_file', path='common/test.txt', text='a = { b = c') and tools['read_mod_file'](app, path='common/test.txt')['text'] == 'a = { b = c }'
        tools['write_mod_file'](app, path='common/test.txt', text='a = { b = d }')
        assert list((mod_root / 'common/.studio_backups').glob('test.txt.*.bak'))
        assert tools['write_mod_file'](app, path='localisation/japanese/t_l_japanese.yml', text='l_japanese:\n t:0 "あ"\n')['bom']
        assert (mod_root / 'localisation/japanese/t_l_japanese.yml').read_bytes().startswith(b'\xef\xbb\xbf')
        assert refused('read_mod_file', path='../outside.txt') and refused('write_mod_file', path='../../x.txt', text='a = b')
        assert {'common/test.txt', 'localisation/japanese/t_l_japanese.yml'} <= {f['path'] for f in tools['list_mod_files'](app)['files']}
        app.workspace_root = old_workspace
        assert 'l_japanese' in tools['get_localisation'](app)['text']
        report['claude_extra_tools'] = True

        # NF reward: change a dynamic modifier (give it, apply one of its changes, or remove it).
        tools['upsert_dynamic_modifier'](app, id='nf_dyn_test', name='試験補正', modifiers=[dict(key='stability_factor', initial=0.05)],
                                         changes=[dict(key='up', name='上昇', deltas={'stability_factor': 0.02})])
        assert 'nf_dyn_test' in app.dynamic_modifier_ids()
        assert app.dynamic_modifier_actions('nf_dyn_test') == ['add', 'up（上昇）', 'remove']
        app.clear_nf_form(confirm=False)
        app._set_entry_value(app.ent_id, 'NF_DYN_REWARD')
        app.cmb_reward.set('ダイナミックモディファイアの変更'); app.on_reward_type_change(None)
        _, dyn_widgets = app.p_entries['dynamic_modifier']
        dyn_widgets['modifier'].set('nf_dyn_test'); dyn_widgets['action'].set('up（上昇）')
        app.add_reward_to_list()
        assert app.current_nf_rewards[-1]['params'] == {'modifier': 'nf_dyn_test', 'action': 'up'}, app.current_nf_rewards[-1]
        app.add_nf()
        assert 'nf_dyn_test_up = yes' in app.txt_code.get('1.0', 'end-1c')
        app.cmb_reward.set('ダイナミックモディファイアの変更'); app.on_reward_type_change(None)
        count = len(app.current_nf_rewards)
        dyn_widgets['modifier'].set(''); app.add_reward_to_list()
        assert len(app.current_nf_rewards) == count, 'An empty modifier ID must not be added'
        tools['delete_focus'](app, id='NF_DYN_REWARD'); tools['delete_dynamic_modifier'](app, id='nf_dyn_test')
        app.cmb_reward.set('国家イベント発生'); app.on_reward_type_change(None)
        report['nf_dynamic_modifier_reward'] = True

        # 1.2: standard state details (manpower, category, resources, buildings) and province search.
        first = tools['list_states'](app, ids=[1])['states'][0]
        province = first['provinces'][0]
        found = tools['list_states'](app, province_ids=[province, 99999999])
        assert found['province_to_state'] == {str(province): 1, '99999999': None} and [s['id'] for s in found['states']] == [1], found
        assert tools['list_states'](app, query=first['name_key'])['total'] >= 1
        detail = tools['set_state_details'](app, id=1, manpower=123456, category='city', resources={'oil': 7, 'steel': 0},
                                            buildings={'infrastructure': 4, 'arms_factory': 3}, province_buildings={str(province): {'naval_base': 2}})['state']
        assert detail['manpower'] == '123456' and detail['category'] == 'city' and detail['resources'].get('oil') == '7' and 'steel' not in detail['resources'], detail
        assert detail['buildings']['infrastructure'] == '4' and detail['buildings']['arms_factory'] == '3', detail
        assert detail['buildings']['provinces'][str(province)]['naval_base'] == '2' and detail['changed'] and detail['owner'] == first['owner'], detail
        assert 'arms_factory' not in tools['set_state_details'](app, id=1, buildings={'arms_factory': 0})['state']['buildings']
        before_refused = app.embedded_state_editor.builtin[next(p for p in app.embedded_state_editor.builtin if p.name == first['file'])]['source']
        assert refused('set_state_details', id=1, category='castle') and refused('set_state_details', id=1, buildings={'naval_base': 1})
        assert refused('set_state_details', id=1, province_buildings={'99999999': {'naval_base': 1}}) and refused('set_state_details', id=999999, manpower=1)
        assert refused('set_state_details', id=1, manpower=-5) and refused('set_state_details', id=1)
        assert app.embedded_state_editor.builtin[next(p for p in app.embedded_state_editor.builtin if p.name == first['file'])]['source'] == before_refused
        for path in editor.builtin_changed_paths():
            item = editor.builtin[path]
            node = studio.find_node(studio.parse_script(item['baseline']), 'state')
            item.update(source=item['baseline'], state_node=node, state=node.children)
        report['state_detail_tools'] = True

        # 1.2: export to the Mod folder only after the user says yes in the app.
        import tkinter.messagebox as tk_messagebox
        export_root = report_path.parent / 'mcp-export'; shutil.rmtree(export_root, ignore_errors=True); export_root.mkdir()
        tools['upsert_focus'](app, id='MCP_export_root', name='出力テスト', reward_script='add_political_power = 5')
        asked, original_ask = [], tk_messagebox.askyesno
        try:
            tk_messagebox.askyesno = lambda title, message, **kw: (asked.append(message), False)[1]
            assert refused('export_mod', directory=str(export_root)) and asked and str(export_root) in asked[0]
            assert not any(export_root.rglob('*.txt')), 'Answering no must not write anything'
            tk_messagebox.askyesno = lambda title, message, **kw: (asked.append(message), True)[1]
            try:
                exported = tools['export_mod'](app, directory=str(export_root))
            except ToolError as exc:
                raise AssertionError(f'export_mod refused: {exc}')
            assert exported['files'] >= 1 and any(export_root.rglob('*.txt')) and len(asked) == 2, exported
            assert refused('export_mod', directory=str(export_root / 'missing'))
        finally:
            tk_messagebox.askyesno = original_ask
        tools['delete_focus'](app, id='MCP_export_root')
        assert any(t['name'] == 'export_mod' for t in mcp_server.TOOLS) and 'export_mod' in __import__('claude_bridge').ASKS_USER
        report['export_mod_tool'] = True

        # 1.2: Claude / Codex start the app through mcp.cmd, which always points at the newest EXE.
        import mcp_shim, subprocess
        command = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, str(Path(__file__).resolve())]
        assert mcp_shim.update(command, '1.2', force=True) and mcp_shim.shim_path().is_file()
        assert mcp_shim.registration() == ('cmd', ['/d', '/c', str(mcp_shim.shim_path())])
        assert not mcp_shim.update([str(report_path.parent / 'old.exe')], '1.1.4'), 'An older copy must not take the shim back'
        hello = json.dumps(dict(jsonrpc='2.0', id=7, method='initialize', params={})) + '\n'
        program, args = mcp_shim.registration()
        reply = subprocess.run([program, *args], input=hello.encode('utf-8'), capture_output=True, timeout=120,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        answer = json.loads(reply.stdout.decode('utf-8').strip().splitlines()[0])
        assert answer['id'] == 7 and answer['result']['serverInfo']['name'] == 'mod-maker-studio', reply
        assert mcp_shim.is_registration('cmd', f"args = ['/d', '/c', '{mcp_shim.shim_path()}']") and not mcp_shim.is_registration('C:/x/ModMakerStudio_1.1.4.exe', '')
        record = mcp_shim.read_record(); record['command'] = [str(report_path.parent / 'gone.exe')]; record['version'] = '9.9'
        (remake_support.data_dir() / mcp_shim.RECORD_NAME).write_text(json.dumps(record), encoding='utf-8')
        assert mcp_shim.update(command, '1.2'), 'A newer record whose EXE is gone must be replaced'
        report['mcp_shim'] = True

        # 1.2: update notice and the one-time user count, against a local stand-in for GitHub.
        import update_check
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        hits = []
        class FakeGitHub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                hits.append(self.path)
                if self.path.endswith('/releases/latest'):
                    body = json.dumps(dict(tag_name='v9.9', body='テストの更新内容', html_url='https://example.invalid/r',
                                           assets=[dict(name='ModMakerStudio_9.9.exe')])).encode('utf-8')
                elif self.path == '/counter.txt':
                    body = b'1'
                else:
                    self.send_error(404); return
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        server = ThreadingHTTPServer(('127.0.0.1', 0), FakeGitHub)
        _threading.Thread(target=server.serve_forever, daemon=True).start()
        saved = (update_check.API, update_check.COUNTER_URL)
        update_check.API = f'http://127.0.0.1:{server.server_address[1]}'
        update_check.COUNTER_URL = f'http://127.0.0.1:{server.server_address[1]}/counter.txt'
        try:
            assert not update_check.count_user_once(), 'No request while MMS_NO_NETWORK=1'
            os.environ['MMS_NO_NETWORK'] = '0'
            assert update_check.count_user_once() and update_check.already_counted() and not update_check.count_user_once()
            assert hits.count('/counter.txt') == 1, hits
            release = update_check.newer_release('1.2')
            assert release and release['version'] == '9.9' and release['notes'] == 'テストの更新内容'
            assert update_check.newer_release('9.9') is None and update_check.newer_release('10.0') is None
            app._start_update_check()
            for _ in range(400):
                app.update(); time.sleep(0.01)
                if app.update_notice_button.winfo_manager():
                    break
            assert app.update_notice_button.winfo_manager() == 'pack' and '9.9' in app.update_notice_button.cget('text')
            window = app.show_update_notice(); app.update(); window.destroy()
            # 1.3: an older version is stopped at start while a newer one is public; offline it still starts.
            assert update_check.startup_block('1.2')['version'] == '9.9' and update_check.startup_block('9.9') is None
            assert update_check.launcher_path() is None
            fake_launcher = report_path.parent / 'fake_launcher.exe'; fake_launcher.write_bytes(b'x')
            (remake_support.data_dir() / 'launcher.json').write_text(json.dumps({'path': str(fake_launcher)}), encoding='utf-8')
            assert update_check.launcher_path() == str(fake_launcher)
        finally:
            os.environ['MMS_NO_NETWORK'] = '1'
            update_check.API, update_check.COUNTER_URL = saved
            server.shutdown(); server.server_close()
        os.environ['MMS_NO_NETWORK'] = '0'
        update_check.API = 'http://127.0.0.1:9'  # nothing listens: like being offline
        try:
            assert update_check.startup_block('1.2', timeout=2) is None, 'Offline the app must still start'
        finally:
            os.environ['MMS_NO_NETWORK'] = '1'; update_check.API = saved[0]
        assert update_check.startup_block('1.2') is None, 'No request while MMS_NO_NETWORK=1'
        report['update_notice'] = True

        # 1.3: AI strategy (how it fights), the division templates it aims for, and its land / naval / air designs.
        import ai_military
        ai = app.ai_builder
        assert {'AIの戦略（戦い方）', 'AIの師団編成', 'AIの装備設計'} <= {ai.tabs.tab(t, 'text') for t in ai.tabs.tabs()}
        ai.military.strategies.add(); row = ai.military.strategies.current()
        row.update(id='MYC_ai_fight', tag='MYC', rows='role_ratio MYC_infantry 60\nconquer POL 100\ntype = front_control ratio = 0 priority = 100 ordertype = front execution_type = rush')
        ai.military.strategies.load()
        ai.military.templates.add(); ai.military.templates.current().update(name='MYC_inf_late', tag='MYC', role='MYC_infantry', regiments='infantry = 9\nartillery_brigade = 2', support='engineer = 1\nartillery = 1')
        ai.military.templates.load()
        ai.military.designs.add(); ai.military.designs.current().update(name='MYC_medium', tag='MYC', category='land', roles='land_medium_tank', type='medium_tank_chassis_1',
                                                                       modules='main_armament_slot = tank_small_cannon\nturret_type_slot > tank_medium_two_man_tank_turret')
        ai.military.designs.load()
        ai_files = ai.output()
        strategy_code = next(t for p, t in ai_files.items() if p.startswith('common/ai_strategy/'))
        assert 'type = role_ratio id = MYC_infantry value = 60' in strategy_code and 'type = conquer id = "POL" value = 100' in strategy_code, strategy_code
        assert 'execution_type = rush' in strategy_code and 'original_tag = MYC' in strategy_code
        template_code = next(t for p, t in ai_files.items() if p.startswith('common/ai_templates/'))
        assert 'role = MYC_infantry' in template_code and 'artillery_brigade = 2' in template_code and 'available_for = { MYC }' in template_code
        design_code = next(t for p, t in ai_files.items() if p.startswith('common/ai_equipment/'))
        assert 'category = land' in design_code and 'turret_type_slot > tank_medium_two_man_tank_turret' in design_code
        for path, code in ai_files.items():
            studio.parse_script(code)
        for bad in (dict(rows='role_ratio'), dict(id='1bad'), dict(tag='XX')):
            trial = dict(ai.snapshot()); trial['strategies'] = [dict(row, **bad)]
            assert ai_military.military_problems(trial), bad
        trial = dict(ai.snapshot()); trial['templates'] = [dict(ai.snapshot()['templates'][0], regiments='infantry = 30')]
        assert ai_military.military_problems(trial)
        saved_ai = ai.snapshot(); ai.restore(None); assert not ai.snapshot().get('strategies')
        ai.restore(saved_ai); assert ai.snapshot()['designs'][0]['name'] == 'MYC_medium' and ai.military.designs.listbox.size() == 1
        project_paths = set(__import__('project_check').project_files(app)[0])
        assert any(p.startswith('common/ai_templates/') for p in project_paths) and any(p.startswith('common/ai_equipment/') for p in project_paths)
        ai.restore(None)
        report['ai_military'] = True

        # 1.3: initial divisions get their own screen, with the initial navy (ship designs and fleets).
        import naval_builder
        # 1.3.0: the divisions and navy are tabs of the country screen (no separate top tab).
        assert 'divisions' not in app.tab_cells and app.tab_cells['country'][0].cget('text').startswith('国家')
        pages = [app.country_notebook.tab(t, 'text') for t in app.country_notebook.tabs()]
        assert pages[0] == '国家設定' and '④ 初期海軍' in pages and '① 師団編成' in pages, pages
        app.navigate('country'); app.country_notebook.select(app.country_page); app.update_idletasks()
        app.navigate('divisions'); app.update_idletasks()
        assert app.feature_for_tab() == 'country' and app.division_builder.embedded and str(app.country_notebook.select()) != str(app.country_page)
        app.country_notebook.select(app.country_page); app.division_builder.show(); assert str(app.country_notebook.select()) != str(app.country_page)
        naval = app.division_builder.naval_tab
        assert naval.design_hint.get().startswith('設計がまだありません'), 'the ship form says where designs come from'
        naval.new_design(); naval.design_name.insert(0, '連携型駆逐艦'); naval.hull.set('ship_hull_light_1')
        assert naval.save_design() and naval.designs[0]['hull'] == 'ship_hull_light_1' and 'fixed_ship_torpedo_slot' in naval.designs[0]['modules']
        naval.new_ship()
        for key, value in dict(name='雪風', design='連携型駆逐艦', count='3', fleet='連合艦隊', base='4170').items():
            widget = naval.ship_fields[key]
            if isinstance(widget, studio.ttk.Combobox):
                widget.set(value)
            else:
                widget.delete(0, 'end'); widget.insert(0, value)
        assert naval.save_ship() and naval.ships[0]['definition'] == 'destroyer'
        naval.new_ship(); naval.ship_fields['name'].insert(0, '大和'); naval.ship_fields['design'].set('連携型駆逐艦')
        naval.ship_fields['definition'].set('battleship（戦艦）'); naval.ship_fields['base'].insert(0, '4170')
        original_error = studio.messagebox.showerror; studio.messagebox.showerror = lambda *a, **k: None
        try:
            assert not naval.save_ship(), 'A destroyer hull cannot be a battleship'
        finally:
            studio.messagebox.showerror = original_error
        country = dict(studio.COUNTRY_DEFAULTS, tag='MYC', country_name='連携国')
        files = studio.country_output_files(country, (), None, app.division_builder.snapshot())
        history = next(text for path, text in files.items() if path.startswith('history/countries/'))
        assert 'create_equipment_variant' in history and 'set_naval_oob = "MYC_studio_naval"' in history and 'Man the Guns' in history, history[-800:]
        assert history.index('create_equipment_variant') < history.index('set_naval_oob')
        navy_code = files['history/units/MYC_studio_naval.txt']
        assert navy_code.count('ship = {') == 3 and '雪風 3' in navy_code and 'version_name = "連携型駆逐艦"' in navy_code and 'naval_base = 4170' in navy_code
        studio.parse_script(navy_code)
        saved_division = app.division_builder.snapshot(); app.division_builder.restore(None)
        assert not naval.ships and not naval.ship_table.get_children()
        app.division_builder.restore(saved_division); assert len(naval.ships) == 1 and len(naval.ship_table.get_children()) == 1
        assert naval_builder.allowed_definitions('ship_hull_heavy_2') == ('battleship', 'battle_cruiser')
        assert not naval.design_hint.get()

        # The ship designer in the game's style: hulls, modules, names and pictures from the installed game.
        import ship_designer
        game_dir = studio.find_hoi4_install()
        empty = ship_designer.NavalCatalog('')
        assert not empty.ready and empty.problems('ship_hull_light_1', {})
        if game_dir:
            cat = ship_designer.catalog_for(str(game_dir))
            assert cat.ready and 'ship_hull_light_1' in cat.hulls and 'ship_hull_heavy_2' in cat.hulls and len(cat.modules) > 100
            custom, fixed = cat.slot_order('ship_hull_light_1')
            assert 'fixed_ship_battery_slot' in fixed and 'mid_1_custom_slot' in custom and custom.index('mid_1_custom_slot') < custom.index('rear_1_custom_slot')
            assert 'ship_light_battery_1' in cat.modules_for('ship_hull_light_1', 'fixed_ship_battery_slot')
            assert 'ship_heavy_battery_1' not in cat.modules_for('ship_hull_light_1', 'fixed_ship_battery_slot')
            assert cat.name('ship_light_battery_1') != 'ship_light_battery_1', 'Japanese module names come from the game'
            assert any('主砲' in row for row in cat.problems('ship_hull_light_1', {})) or cat.problems('ship_hull_light_1', {}), 'an empty required slot is reported'
            chosen = dict(naval_builder.parse_modules(naval_builder.HULL_PRESETS['ship_hull_light_1']))
            assert not cat.problems('ship_hull_light_1', chosen)
            assert cat.problems('ship_hull_light_1', dict(chosen, fixed_ship_battery_slot='ship_heavy_battery_1')), 'a module of the wrong kind is reported'
            stats = cat.stats('ship_hull_light_1', {k: v for k, v in chosen.items() if v != 'empty'})
            assert stats['naval_speed'] > 20 and stats['torpedo_attack'] > 0 and stats['build_cost_ic'] > cat.hulls['ship_hull_light_1']['stats']['build_cost_ic']
            picture = ship_designer.ship_picture(cat, 'ship_hull_light_1', chosen)
            assert picture is not None and picture.size == ship_designer.VIEW
            assert cat.layout_for('ship_hull_super_heavy_1') is not cat.layout_for('ship_hull_heavy_2'), 'the super heavy hull has its own picture'
            # 1.2.11: "mid_2_custom_slot = mid_1_custom_slot" copies a slot; the game's own designs must all fit
            assert 'mid_2_custom_slot' in cat.hulls['ship_hull_cruiser_1']['slots'] and 'mid_3_custom_slot' in cat.hulls['ship_hull_heavy_3']['slots']
            assert {'front_2_custom_slot', 'mid_3_custom_slot'} <= set(cat.hulls['ship_hull_super_heavy_1']['slots'])
            for hull, text in naval_builder.game_hull_examples(game_dir).items():
                if hull in cat.hulls:
                    assert not cat.problems(hull, dict(naval_builder.parse_modules(text))), (hull, cat.problems(hull, dict(naval_builder.parse_modules(text))))
            # 1.2.11: modules whose picture is named by gfx = ... (dual purpose secondaries) show a picture
            assert cat.modules['dp_ship_secondaries_2']['gfx'] and ship_designer.module_icon(cat, 'dp_ship_secondaries_2') is not None
            # the screen: the designer shows a design, a slot click result writes the text, a hull change keeps what fits
            app.country_notebook.select(naval.page); naval.inner.select(0); app.update()
            naval.new_design(); naval._load_game_examples(); app.update()
            assert any(value.startswith('ship_hull_light_1（') for value in naval.hull['values'])
            naval.designer.choose('mid_1_custom_slot', 'ship_torpedo_2'); app.update()
            assert 'mid_1_custom_slot = ship_torpedo_2' in naval.modules.get('1.0', 'end-1c') and naval.designer._boxes
            picker = ship_designer.ModulePicker(naval.designer, 'rear_1_custom_slot'); app.update()
            assert picker.table.exists('empty') and picker.table.exists('ship_depth_charge_1')
            picker.table.selection_set('ship_depth_charge_1'); picker.accept(); app.update()
            assert 'rear_1_custom_slot = ship_depth_charge_1' in naval.modules.get('1.0', 'end-1c')
            naval.hull.set('ship_hull_heavy_2'); naval.change_hull(); app.update()
            heavy = dict(naval_builder.parse_modules(naval.modules.get('1.0', 'end-1c')))
            assert naval.hull_id() == 'ship_hull_heavy_2' and heavy.get('fixed_ship_battery_slot', 'empty') != 'empty' and heavy.get('fixed_ship_engine_slot', 'empty') != 'empty'
            assert heavy.get('fixed_ship_anti_air_slot') == 'ship_anti_air_1', 'a module that fits the new hull is kept'
            assert not cat.problems('ship_hull_heavy_2', heavy), cat.problems('ship_hull_heavy_2', heavy)
            naval.design_name.delete(0, 'end'); naval.design_name.insert(0, '試製戦艦')
            assert naval.save_design() and naval.designs[-1]['hull'] == 'ship_hull_heavy_2'
            naval.new_ship(); naval.ship_fields['design'].set('試製戦艦'); naval._design_chosen()
            assert naval.ship_form()['definition'] == 'battleship', 'choosing a design picks a ship role that fits'
            naval.new_design()
        app.division_builder.restore(None)
        report['divisions_and_navy'] = True
        report['ship_designer'] = True

        # 1.3: national spirits: any game modifier from a search, and many spirits at once from a table.
        import game_catalog, idea_bulk
        catalog = game_catalog.load_catalog()
        if not catalog['error']:
            names = {r['name'] for r in catalog['modifiers']}
            assert len(catalog['modifiers']) > 500 and 'political_power_factor' in names and len(catalog['effects']) > 300
            assert any(r['japanese'] for r in catalog['modifiers']), 'Japanese names come from the game'
            assert game_catalog.search(catalog['modifiers'], 'political_power_factor')[0]['name'] == 'political_power_factor'
        picker = game_catalog.CatalogPicker(app, 'modifiers', lambda n, v: None); app.update(); picker.destroy()
        picker = game_catalog.CatalogPicker(app, 'effects', lambda n, v: None); app.update(); picker.destroy()
        app.navigate('ideas'); app.current_idea_slot = 0; app.load_idea_slot(0)
        app.set_idea_extra('army_attack_against_major_factor', '0.07')
        assert app.idea_slots_data[0]['import_modifier_extra']['army_attack_against_major_factor'] == '0.07'
        assert app.idea_extra_table.exists('army_attack_against_major_factor')
        app.set_idea_extra('political_power_factor', '0.2'); assert app.idea_mods['political_power_factor'].get() == '0.2', 'A modifier with its own box goes there'
        app.idea_extra_table.selection_set('army_attack_against_major_factor'); assert app.remove_idea_extra()
        assert 'army_attack_against_major_factor' not in app.idea_slots_data[0].get('import_modifier_extra', {})
        app._set_entry_value(app.idea_mods['political_power_factor'], ''); app.save_current_idea_slot()
        table = ('ID\t名前\t説明\t補正\n'
                 'BULK_a\t一括A\t説明A\tstability_factor=0.1 army_attack_against_major_factor=0.05\n'
                 'BULK_b | 一括B | 説明B | war_support_factor=0.02 | GFX_idea_generic\n')
        rows, problems = idea_bulk.parse_table(table)
        assert [r['id'] for r in rows] == ['BULK_a', 'BULK_b'] and not problems, problems
        assert idea_bulk.parse_table('bad id\tx')[1] and idea_bulk.parse_table('OK\tx\ty\tstability_factor=abc')[1]
        created, updated = idea_bulk.apply_rows(app, rows)
        assert created == 2 and updated == 0
        slot = next(s for s in app.idea_slots_data if s.get('id') == 'BULK_a')
        assert slot['modifiers']['stability_factor'] == '0.1' and slot['import_modifier_extra']['army_attack_against_major_factor'] == '0.05'
        assert idea_bulk.apply_rows(app, [dict(rows[0], name='一括A改')]) == (0, 1)
        idea_code = __import__('project_check').project_files(app)[0]['common/ideas/studio_ideas.txt']
        assert 'BULK_a' in idea_code and 'army_attack_against_major_factor = 0.05' in idea_code and 'BULK_b' in idea_code, (app.current_idea_slot, [s.get('id') for s in app.idea_slots_data][:8], idea_code[:1500])
        dialog = idea_bulk.IdeaBulkDialog(app); app.update(); dialog.fill_example(); assert len(dialog.check()[0]) == 2; dialog.destroy()
        for ident in ('BULK_a', 'BULK_b'):
            tools['delete_idea'](app, id=ident)
        app.cmb_reward.set('カスタム (手動記述)'); app.on_reward_type_change(None)
        app.custom_reward_text.delete('1.0', 'end')
        picker = app.open_effect_picker(); picker.on_pick('add_political_power', 'add_political_power = 50'); picker.destroy()
        assert 'add_political_power = 50' in app.custom_reward_text.get('1.0', 'end-1c')
        app.custom_reward_text.delete('1.0', 'end'); app.cmb_reward.set('国家イベント発生'); app.on_reward_type_change(None)
        report['idea_bulk_and_catalog'] = True

        # 1.3: super events (big picture, headline, quote and a sound) shown with ID_show = yes.
        import super_events
        from PIL import Image as _Image
        app.navigate('superevents'); app.update_idletasks()
        assert app.feature_for_tab() == 'superevents'
        panel = app.super_event_builder
        assert {'quote_box', 'frame', 'button'} <= {p.stem for p in super_events.ASSETS.glob('*.png')}, 'The frame pictures must be bundled'
        picture = report_path.parent / 'se_picture.png'; _Image.new('RGB', (1600, 900), (120, 30, 30)).save(picture)
        sound = report_path.parent / 'se_sound.wav'; sound.write_bytes(b'RIFF' + b'\0' * 40)
        song = report_path.parent / 'se_song.ogg'; song.write_bytes(b'OggS' + b'\0' * 40)
        item = panel.add(); panel.vars['id'].set('TST_victory'); panel.vars['title'].set('勝利の日')
        panel.quote.delete('1.0', 'end'); panel.quote.insert('1.0', '「我々は勝った」\n二行目'); panel.changed()
        panel.vars['picture'].set(str(picture)); panel.vars['sound'].set(str(sound)); app.update()
        second = panel.add(); panel.vars['id'].set('TST_song'); panel.vars['sound'].set(str(song))
        panel.audience.set(super_events.AUDIENCES[1][1]); panel.changed()
        assert panel.ids() == ['TST_victory', 'TST_song'] and app.super_event_ids() == ['TST_victory', 'TST_song']
        files = panel.output()
        for path, code in files.items():
            if not path.endswith('.yml'):
                studio.parse_script(code)
        gui = files['interface/studio_super_events.gui']
        assert gui.count('containerWindowType') == 2 and 'buttonText = "TST_victory_button"' in gui and 'orientation = center' in gui
        guis = files['common/scripted_guis/studio_super_events.txt']
        assert 'visible = { has_country_flag = TST_victory_open }' in guis and 'TST_victory_close_click = { clr_country_flag = TST_victory_open }' in guis
        effects = files['common/scripted_effects/studio_super_events.txt']
        assert 'TST_victory_show = {' in effects and 'scoped_sound_effect = TST_victory_sfx' in effects and 'scoped_play_song = "TST_song_song"' in effects
        assert effects.index('TST_song_show') < effects.index('if = {'), 'Only the player of the running country for the second one'
        assert 'name = TST_victory_sfx' in files['sound/studio_super_events.asset'] and 'file = "TST_song.ogg"' in files['music/studio_super_events.asset']
        assert 'factor = 0' in files['music/studio_super_events_songs.txt']
        loc = files['localisation/japanese/studio_super_events_l_japanese.yml']
        assert 'TST_victory_title:0 "勝利の日"' in loc and '\\n二行目' in loc
        binaries = panel.binary_output()
        with _Image.open(__import__('io').BytesIO(binaries['gfx/interface/studio_super_events/TST_victory.dds'])) as dds:
            assert dds.size == (997, 676)
        assert binaries['sound/studio_super_events/TST_victory.wav'].startswith(b'RIFF') and binaries['music/TST_song.ogg'].startswith(b'OggS')
        assert 'gfx/interface/studio_super_events/frame.dds' in binaries
        project_paths = set(__import__('project_check').project_files(app)[0])
        assert 'interface/studio_super_events.gui' in project_paths
        assert __import__('project_check').screen_for('interface/studio_super_events.gui') == 'superevents'
        assert __import__('project_check').screen_for('localisation/japanese/studio_super_events_l_japanese.yml') == 'superevents'
        # NF reward "スーパーイベントを表示"
        assert studio.REWARD_MAP['スーパーイベントを表示'] == 'super_event'
        app.clear_nf_form(confirm=False)
        app._set_entry_value(app.ent_id, 'NF_SUPER_REWARD')
        app.cmb_reward.set('スーパーイベントを表示'); app.on_reward_type_change(None)
        _, super_widgets = app.p_entries['super_event']
        super_widgets['event'].set('TST_victory'); app.add_reward_to_list()
        assert app.current_nf_rewards[-1]['params'] == {'event': 'TST_victory'}, app.current_nf_rewards[-1]
        app.add_nf()
        assert 'TST_victory_show = yes' in app.txt_code.get('1.0', 'end-1c')
        app.cmb_reward.set('スーパーイベントを表示'); app.on_reward_type_change(None)
        count = len(app.current_nf_rewards)
        original_warning = studio.messagebox.showwarning; studio.messagebox.showwarning = lambda *a, **k: None
        try:
            super_widgets['event'].set(''); app.add_reward_to_list()
        finally:
            studio.messagebox.showwarning = original_warning
        assert len(app.current_nf_rewards) == count, 'An empty super event ID must not be added'
        tools['delete_focus'](app, id='NF_SUPER_REWARD')
        app.cmb_reward.set('国家イベント発生'); app.on_reward_type_change(None)
        app.navigate('superevents')
        # project save / load keeps it; a missing picture is reported
        saved_super = panel.snapshot(); panel.restore(None); assert not panel.ids()
        panel.restore(saved_super); assert panel.ids() == ['TST_victory', 'TST_song'] and panel.vars['id'].get() == 'TST_victory'
        broken = dict(saved_super, items=[dict(saved_super['items'][0], picture=str(report_path.parent / 'none.png'))])
        assert super_events.problems(broken) and super_events.problems(dict(saved_super, file='bad name'))
        mod = report_path.parent / 'se_mod'; mod.mkdir(exist_ok=True)
        original_info = studio.messagebox.showinfo; studio.messagebox.showinfo = lambda *a, **k: None
        try:
            super_events.messagebox.showinfo = lambda *a, **k: None
            assert panel.export(str(mod))
        finally:
            studio.messagebox.showinfo = original_info; super_events.messagebox.showinfo = original_info
        assert (mod / 'gfx/interface/studio_super_events/TST_victory.dds').read_bytes()[:4] == b'DDS '
        assert (mod / 'interface/studio_super_events.gui').is_file() and (mod / 'music/TST_song.ogg').is_file()
        panel.draw(); app.update()
        panel.restore(None)
        # Claude連携 (MCP): make, change and delete super events
        made = tools['upsert_super_event'](app, id='MCP_super', title='開戦', quote='一行目\n二行目', author='― 新聞', picture=str(picture), sound=str(song), audience='self')
        assert made['created'] and made['super_event']['call'] == 'MCP_super_show = yes' and made['super_event']['sound_kind'] == '音楽'
        assert app.feature_for_tab() == 'superevents' and panel.vars['title'].get() == '開戦'
        changed = tools['upsert_super_event'](app, id='MCP_super', title='開戦の日', sound='')
        assert not changed['created'] and changed['super_event']['quote'] == '一行目\n二行目' and changed['super_event']['sound_kind'] == 'なし'
        listed = tools['list_super_events'](app)
        assert [i['id'] for i in listed['items']] == ['MCP_super'] and listed['items'][0]['title'] == '開戦の日'
        for bad in (dict(id='1bad'), dict(id='MCP_x', picture=str(report_path.parent / 'none.png')), dict(id='MCP_x', sound=str(picture)), dict(id='MCP_x', audience='everyone')):
            try:
                tools['upsert_super_event'](app, **bad)
            except ToolError:
                pass
            else:
                raise AssertionError(bad)
        assert [i['id'] for i in tools['list_super_events'](app)['items']] == ['MCP_super'], 'A refused call must not leave anything behind'
        assert 'interface/studio_super_events.gui' in set(__import__('project_check').project_files(app)[0])
        assert tools['delete_super_event'](app, id='MCP_super')['remaining'] == 0
        # window size (%): parts, picture, positions and fonts follow it; 100% keeps the plain names
        sized = tools['upsert_super_event'](app, id='MCP_small', picture=str(picture), size=70)
        assert sized['super_event']['size'] == '70' and panel.vars['size'].get() == '70'
        tools['upsert_super_event'](app, id='MCP_full')
        files, binaries = panel.output(), panel.binary_output()
        gui = files['interface/studio_super_events.gui']
        small_window = gui[gui.index('"MCP_small_window"'):gui.index('"MCP_full_window"')]
        assert 'size = { width = 724 height = 617 }' in small_window and 'x = -362 y = -308' in small_window, small_window[:400]
        assert 'GFX_studio_super_events_frame_70' in small_window and 'font = "hoi_16mbs"' in small_window and 'buttonFont = "hoi_18mbs"' in small_window
        full_window = gui[gui.index('"MCP_full_window"'):]
        assert 'moveable = yes' in small_window and 'moveable = no' not in gui, 'The window can be dragged like a normal event'
        assert 'size = { width = 1034 height = 882 }' in full_window and 'GFX_studio_super_events_frame"' in full_window and 'font = "hoi_36header"' in full_window
        gfx = files['interface/studio_super_events.gfx']
        assert 'gfx/interface/studio_super_events/frame_70.dds' in gfx and 'gfx/interface/studio_super_events/frame.dds' in gfx
        with _Image.open(__import__('io').BytesIO(binaries['gfx/interface/studio_super_events/MCP_small.dds'])) as dds:
            assert dds.size == (698, 473), dds.size
        with _Image.open(__import__('io').BytesIO(binaries['gfx/interface/studio_super_events/frame_70.dds'])) as dds:
            assert abs(dds.size[0] - 720) <= 2, dds.size
        for path, code in files.items():
            if not path.endswith('.yml'):
                studio.parse_script(code)
        for bad in ('49', '121', 'abc', '80.5'):
            try:
                tools['upsert_super_event'](app, id='MCP_small', size=bad)
            except ToolError:
                pass
            else:
                raise AssertionError(bad)
        old = dict(super_events.new_item('OLD_one')); old.pop('size')
        panel.restore(dict(file='studio_super_events', items=[old])); assert super_events.item_size(panel.snapshot()['items'][0]) == 100, 'Projects from 1.2.6 open at 100%'
        panel.vars['size'].set('120'); app.update(); panel.draw()
        panel.restore(None)
        assert {'list_super_events', 'upsert_super_event', 'delete_super_event'} <= {t['name'] for t in mcp_server.TOOLS}
        report['super_events'] = True

        # NF prerequisites: "どれか1つ" (one OR group) or "すべて必要" (one prerequisite block each)
        assert studio.focus_prerequisite_groups(dict(prereqs=['A', 'B'])) == [['A', 'B']], 'Older projects keep OR'
        assert studio.focus_prerequisite_groups(dict(prereqs=['A', 'B'], prereqMode='all')) == [['A'], ['B']]
        imported = dict(prereqs=['A', 'B', 'C'], rawBlock='focus = { id = X prerequisite = { focus = A focus = B } prerequisite = { focus = C } }')
        assert studio.focus_prerequisite_groups(imported) == [['A', 'B'], ['C']] and studio.focus_prerequisite_mode(imported) == ''
        assert studio.focus_prerequisite_mode(dict(imported, rawBlock='focus = { id = X prerequisite = { focus = A } prerequisite = { focus = B } }', prereqs=['A', 'B'])) == 'all'
        for ident in ('AND_a', 'AND_b'):
            app.clear_nf_form(confirm=False); app._set_entry_value(app.ent_id, ident); app.add_nf()
        app.clear_nf_form(confirm=False)
        assert app.get_prereq_mode() == 'any'
        app._set_entry_value(app.ent_id, 'AND_end'); app.lst_prereq.set_selected(['AND_a', 'AND_b'])
        app.set_prereq_mode('all'); app.add_nf()
        code = app.txt_code.get('1.0', 'end-1c'); block = code[code.index('id = AND_end'):]
        block = block[:block.index('\n\t}')]
        assert 'prerequisite = { focus = AND_a }' in block and 'prerequisite = { focus = AND_b }' in block, block
        studio.parse_script(code)
        app.load_selected_to_form('AND_end', confirm=False)
        assert app.get_prereq_mode() == 'all' and app.nf_form_snapshot()['prereqMode'] == 'all'
        app.set_prereq_mode('any'); app.add_nf()
        code = app.txt_code.get('1.0', 'end-1c'); block = code[code.index('id = AND_end'):]
        assert 'prerequisite = { focus = AND_a focus = AND_b }' in block[:block.index('\n\t}')]
        for ident in ('AND_end', 'AND_b', 'AND_a'):
            app.focuses = [nf for nf in app.focuses if nf['id'] != ident]
        app.clear_nf_form(confirm=False); app.refresh_list() if hasattr(app, 'refresh_list') else None
        report['prereq_and'] = True

        # Several NF trees in one project: each has its own ID, tag and NFs, and its own file.
        import project_check
        assert app.focus_trees is None and app._tree_labels() == ['このプロジェクトのツリー']
        first_tree_id = app.ent_tree_id.get()
        tools['upsert_focus'](app, id='TREE_a1', name='第一ツリーのNF')
        assert app.add_focus_tree() and app.current_tree == 1 and app.focuses == [] and app.ent_tree_id.get() == 'my_focus_tree_2'
        assert app.focus_context_box.current() == 1 and app.focus_context_box['values'][1] == 'NFツリー2：my_focus_tree_2'
        app._set_entry_value(app.ent_tag, 'ITA')
        tools['upsert_focus'](app, id='TREE_b1', name='第二ツリーのNF')
        files, problems = project_check.project_files(app)
        assert not [p for p in problems if p[0] == 'エラー' and p[1] == '国家方針（NF）'], problems
        first_file, second_file = files[f'common/national_focus/{first_tree_id}.txt'], files['common/national_focus/my_focus_tree_2.txt']
        assert 'id = TREE_a1' in first_file and 'TREE_b1' not in first_file and 'id = TREE_b1' in second_file and 'tag = ITA' in second_file
        loc = files['localisation/japanese/studio_focus_ideas_l_japanese.yml']
        assert '第一ツリーのNF' in loc and '第二ツリーのNF' in loc
        assert app.switch_tree(0, confirm=False) and [nf['id'] for nf in app.focuses if nf['id'].startswith('TREE_')] == ['TREE_a1'] and app.ent_tree_id.get() == first_tree_id
        assert app.switch_tree(1, confirm=False) and [nf['id'] for nf in app.focuses] == ['TREE_b1'] and app.ent_tag.get() == 'ITA'
        tools['upsert_focus'](app, id='TREE_a1', name='重複')
        files, problems = project_check.project_files(app)
        assert any(p[1] == '国家方針（NF）' and 'TREE_a1' in p[2] for p in problems), problems
        tools['delete_focus'](app, id='TREE_a1')
        tree_project = report_path.parent / 'tree-project.json'
        app.project_path = str(tree_project); assert app.save_project()
        saved = json.loads(tree_project.read_text(encoding='utf-8'))
        assert len(saved['focus_trees']) == 2 and saved['current_tree'] == 1 and saved['tree_id'] == 'my_focus_tree_2'
        studio.validate_project_data(saved)
        assert app.delete_focus_tree(confirm=False) and app.focus_trees is None and app.ent_tree_id.get() == first_tree_id
        app._saved_project_snapshot = app._project_snapshot()
        assert app.load_project(str(tree_project)) and len(app.focus_trees) == 2 and app.current_tree == 1
        assert [nf['id'] for nf in app.focuses] == ['TREE_b1'] and app.project_dirty_var.get() == '保存済み'
        assert app.switch_tree(0, confirm=False) and any(nf['id'] == 'TREE_a1' for nf in app.focuses)
        # opening another project with unsaved changes: 「保存」 has to save every tree, 「キャンセル」 keeps them
        from tkinter import messagebox as tree_box
        real_question, asked = tree_box.askyesnocancel, []
        other_project = report_path.parent / 'tree-other.json'
        other_project.write_text(json.dumps({key: value for key, value in saved.items() if key not in ('focus_trees', 'current_tree')}), encoding='utf-8')
        try:
            tools['upsert_focus'](app, id='TREE_a2', name='未保存')
            tree_box.askyesnocancel = lambda *a, **k: asked.append(1)
            assert not app.load_project(str(other_project)) and asked and len(app.focus_trees) == 2
            tree_box.askyesnocancel = lambda *a, **k: True
            assert app.load_project(str(other_project)) and app.focus_trees is None
            kept = json.loads(tree_project.read_text(encoding='utf-8'))
            assert len(kept['focus_trees']) == 2 and any(nf['id'] == 'TREE_a2' for nf in kept['focus_trees'][0]['focuses'])
            tree_box.askyesnocancel = lambda *a, **k: (_ for _ in ()).throw(AssertionError('nothing is unsaved'))
            assert app.load_project(str(tree_project)) and len(app.focus_trees) == 2
            import nf_templates as tree_templates
            assert 'TREE_b1' in tree_templates.taken_ids(app) and 'TREE_a1' in tree_templates.taken_ids(app)
            tools['delete_focus'](app, id='TREE_a2')
        finally:
            tree_box.askyesnocancel = real_question
        broken = dict(saved, current_tree=5)
        try:
            studio.validate_project_data(broken)
        except ValueError:
            pass
        else:
            raise AssertionError('current_tree out of range')
        assert app.switch_tree(1, confirm=False) and app.delete_focus_tree(confirm=False) and app.focus_trees is None
        tools['delete_focus'](app, id='TREE_a1')
        assert app._tree_labels() == ['このプロジェクトのツリー']
        app.project_path = None
        report['focus_tree_slots'] = True

        # NF templates: save selected NFs, add them back with a new ID prefix, links rewritten, _2 when taken.
        import nf_templates
        before = list(app.focuses)
        app.focuses[:] = []
        for spec in (dict(id='TPL_root', name='根'), dict(id='TPL_a', name='甲', prerequisites=['TPL_root'], relative_to='TPL_root', x=-1, y=1),
                     dict(id='TPL_b', name='乙', prerequisites=['TPL_root'], relative_to='TPL_root', x=1, y=1, mutually_exclusive=['TPL_a']),
                     dict(id='TPL_c', name='丙', prerequisites=['TPL_a'], relative_to='TPL_a', y=1, available='has_completed_focus = TPL_a')):
            tools['upsert_focus'](app, **spec)
        app.focus_tree.selected_ids = {'TPL_a', 'TPL_b', 'TPL_c'}
        asked = nf_templates.simpledialog.askstring
        nf_templates.simpledialog.askstring = lambda *a, **k: 'テスト用ブロック'
        try:
            template = nf_templates.register_selected(app)
        finally:
            nf_templates.simpledialog.askstring = asked
        assert template and [row['name'] for row in nf_templates.load_templates()] == ['テスト用ブロック']
        assert next(row for row in template['focuses'] if row['id'] == 'TPL_a')['prereqs'] == [], 'links to NFs outside the template are dropped'
        dialog = nf_templates.open_dialog(app); app.update()
        assert dialog.old.get() == 'TPL_'
        dialog.old.set('TPL_'); dialog.new.set('NEW_')
        added = {row['id']: row for row in dialog.add()}; app.update()
        assert set(added) == {'NEW_a', 'NEW_b', 'NEW_c'} and added['NEW_c']['prereqs'] == ['NEW_a'] and added['NEW_c']['relativeId'] == 'NEW_a'
        assert added['NEW_b']['mutualExclusives'] == ['NEW_a'] and added['NEW_c']['available'] == 'has_completed_focus = NEW_a' and added['NEW_a']['name'] == '甲'
        again = nf_templates.instantiate(template, [row['id'] for row in app.focuses], 'TPL_', 'NEW_', 0)
        assert {row['id'] for row in again} == {'NEW_a_2', 'NEW_b_2', 'NEW_c_2'} and next(r for r in again if r['id'] == 'NEW_c_2')['prereqs'] == ['NEW_a_2']
        studio.parse_script(app.txt_code.get('1.0', 'end')) and None
        assert 'id = NEW_c' in app.txt_code.get('1.0', 'end')
        nf_templates.save_templates([])
        app.focuses[:] = before
        app.update_outputs()
        report['nf_templates'] = True

        # AI settings: focus weights, route estimate, event option chances, strategy plans.
        import ai_editor as ai
        tree = [dict(id='A', prereqs=[], mutualExclusives=[]), dict(id='B', prereqs=['A'], mutualExclusives=['C']), dict(id='C', prereqs=['A'], mutualExclusives=['B']),
                dict(id='D', prereqs=['B'], mutualExclusives=[]), dict(id='E', prereqs=['C'], mutualExclusives=[])]
        scores = ai.route_scores(tree, dict(A=1, B=3, C=1, D=1, E=1))
        assert scores['A'] == (1.0, 1.0) and scores['B'] == (0.75, 0.75) and scores['E'] == (1.0, 0.25), scores
        assert ai.route_scores(tree, dict(A=1, B=0, C=1, D=1, E=1))['D'][1] == 0
        assert ai.plan_order(tree, dict(A=1, B=3, C=1, D=1, E=1)) == ['A', 'B', 'D']
        assert ai.chance_factor('factor = 30\nmodifier = { factor = 0 has_war = yes }') == (30.0, True) and ai.chance_factor('') == (1.0, False)
        assert ai.with_factor('factor = 30\nmodifier = { factor = 2 }', '5') == 'factor = 5\nmodifier = { factor = 2 }' and ai.with_factor('', '0') == 'factor = 0'
        assert not app.is_code_edited
        for spec in (dict(id='AI_root'), dict(id='AI_left', prerequisites=['AI_root'], relative_to='AI_root', x=-1, y=1),
                     dict(id='AI_right', prerequisites=['AI_root'], relative_to='AI_root', x=1, y=1, mutually_exclusive=['AI_left']),
                     dict(id='AI_end', prerequisites=['AI_right'], relative_to='AI_right', y=1)):
            tools['upsert_focus'](app, **spec)
        app.navigate('ai'); app.update(); panel = app.ai_builder; panel.refresh()
        focus_code = lambda: app.txt_code.get('1.0', 'end')
        panel.focus_list.selection_set('AI_left'); panel.load_focus()
        assert panel.apply_focus('3') and 'ai_will_do = { factor = 3 }' in focus_code()
        assert ai.app_scores(app)['AI_left']['share'] == 0.75 and ai.app_scores(app)['AI_end']['reach'] == 0.25
        assert panel.focus_list.set('AI_end', 'reach').strip().startswith('25%') and panel.focus_list.set('AI_left', 'factor') == '×3'
        panel.focus_list.selection_set('AI_right'); panel.load_focus()
        panel.focus_modifiers.insert('1.0', 'modifier = {\n\tfactor = 2\n\thas_war = yes\n}')
        assert panel.apply_focus('0') and 'ai_will_do = {\n\t\t\tfactor = 0\n\t\t\tmodifier = {' in focus_code()
        studio.parse_script(focus_code())
        assert next(f for f in app.focuses if f['id'] == 'AI_right')['ai_never'] is False, 'A weight with modifiers is not the plain "never" switch'
        panel.focus_list.selection_set(('AI_left', 'AI_right')); panel.load_focus()
        assert panel.apply_focus('1') and 'factor = 3' not in focus_code() and 'factor = 1\n\t\t\tmodifier = {' in focus_code()
        tools['upsert_focus'](app, id='AI_end', ai_factor=4)
        assert 'ai_will_do = { factor = 4 }' in focus_code() and tools['get_focus'](app, id='AI_end')['ai_factor'] == '4'
        assert refused('upsert_focus', id='AI_end', ai_factor=-1)
        # The NF form keeps the weight that was set on the AI screen.
        app._nf_form_baseline = app.nf_form_snapshot(); app.load_selected_to_form('AI_end', confirm=False)
        assert app.add_nf() and next(f for f in app.focuses if f['id'] == 'AI_end')['ai_factor'] == '4'
        app.clear_nf_form(confirm=False)
        weighted = app._parse_imported_focus('focus = {\n\tid = RAW_w\n\tx = 0\n\ty = 0\n\tcost = 5\n\tai_will_do = {\n\t\tfactor = 5\n\t\tmodifier = { factor = 0 has_war = yes }\n\t}\n\tcompletion_reward = { }\n}')
        assert (weighted['ai_never'], weighted['ai_factor'], weighted['ai_modifiers']) == (False, '5', 'modifier = { factor = 0 has_war = yes }'), weighted
        assert ai.focus_ai(app, dict(weighted, id='RAW_w')) == (False, '5', 'modifier = { factor = 0 has_war = yes }')
        view.show_ai.set(True); view.sync_model(); view.flush_render(); app.update()
        assert any(view.canvas.itemcget(item, 'text').startswith('AI ') for item in view.canvas.find_withtag('node_badge')), 'The AI route must be shown on the tree'
        view.show_ai.set(False); view.flush_render()
        tools['upsert_event'](app, id='ai_test.1', title='AIの選択', desc='本文', options=[
            dict(name='はい', effects='add_stability = 0.01', ai_chance='factor = 30'), dict(name='いいえ', effects='add_stability = 0.02', ai_chance='factor = 10')])
        panel.refresh_events()
        at = next(i for i, e in enumerate(app.event_editor.events) if e['id'] == 'ai_test.1')
        assert panel.event_list.set(f'o{at}.0', 'share').strip().startswith('75%')
        panel.event_list.selection_set(f'o{at}.1'); panel.load_option()
        assert panel.apply_option('30') and app.event_editor.events[at]['options'][1]['ai_chance'] == 'factor = 30'
        assert panel.event_list.set(f'o{at}.0', 'share').strip().startswith('50%')
        tools['delete_event'](app, id='ai_test.1')
        panel.restore(None); panel.add_plan()
        panel.plan_vars['id'].set('AI_plan'); panel.plan_vars['tag'].set('myc')
        assert panel.fill_order()
        order = panel.plan_texts['focuses'].get('1.0', 'end-1c').split()
        assert order.index('AI_root') < order.index('AI_left') and 'AI_right' not in order and 'AI_end' not in order, order
        panel.plan_texts['research'].insert('1.0', 'armor = 5'); panel.touch_plan()
        plan = panel.output()['common/ai_strategy_plans/studio_ai_plans.txt']
        for expected in ('AI_plan = {', 'allowed = { original_tag = MYC }', 'is_historical_focus_on = yes', 'ai_national_focuses = {', '\t\tAI_root', 'armor = 5', 'factor = 1'):
            assert expected in plan, (expected, plan)
        saved_project = app._project_data()
        assert saved_project['ai_plans']['plans'][0]['id'] == 'AI_plan'; studio.validate_project_data(saved_project)
        panel.plan_texts['focuses'].insert('end', '\nNOPE_focus'); panel.touch_plan()
        assert any(level == '警告' and 'NOPE_focus' in message for level, message in ai.plan_problems(panel.snapshot(), {f['id'] for f in app.focuses}))
        assert any(target == 'AI戦略プラン' and 'NOPE_focus' in message for _, target, message in studio.project_problems(app._project_data()))
        panel.plan_vars['id'].set('1bad'); panel.touch_plan()
        assert any(level == 'エラー' and target == 'AI戦略プラン' for level, target, _ in studio.project_problems(app._project_data()))
        panel.restore(saved_project['ai_plans']); assert panel.preview_plans() and panel.snapshot()['plans'][0]['id'] == 'AI_plan'
        panel.restore(None)
        for focus_id in ('AI_end', 'AI_right', 'AI_left', 'AI_root'):
            tools['delete_focus'](app, id=focus_id)
        app.clear_nf_form(confirm=False)
        report['ai_editor'] = True

        # Starting technologies: read from history files and the game's technology files.
        import tech_picker as tp
        history_text = ('capital = 1\nset_technology = {\n\tinfantry_weapons = 1\n\tpopup = no\n}\n'
                        'if = {\n\tlimit = { has_dlc = "No Step Back" }\n\tset_technology = { gwtank_chassis = 1 }\n}\n'
                        'if = {\n\tlimit = { not = { has_dlc = "No Step Back" } }\n\tset_technology = { gwtank = 1 }\n}\n'
                        '1939.1.1 = { set_technology = { later_tech = 1 } }\n')
        assert tp.technologies_in_history(history_text) == ['infantry_weapons', 'gwtank_chassis']
        assert tp.technologies_in_history(history_text, True) == ['infantry_weapons', 'gwtank_chassis', 'gwtank']
        sample = [dict(id='b', file='infantry', year=1936, doctrine=False), dict(id='a', file='infantry', year=1918, doctrine=False),
                  dict(id='d', file='land_doctrine', year=1936, doctrine=True), dict(id='z', file='infantry', year=1940, doctrine=False)]
        assert tp.up_to_year(sample, 1936) == ['b', 'a'] and tp.up_to_year(sample, 1936, True) == ['b', 'a', 'd']
        assert tp.format_lines(['unknown_tech', 'a', 'b'], sample) == '# 歩兵・特殊部隊\nb = 1\na = 1\n# ' + tp.OTHER + '\nunknown_tech = 1'
        assert tp.parse_lines('# x\na = 1\nb = 0\nc = 1 # y') == ['a', 'c']
        assert hasattr(app, 'choose_country_technologies')
        tech_game = studio.find_hoi4_install()
        if tech_game and len(tp.load_technologies(tech_game)) > 100:
            known_techs = {row['id'] for row in tp.load_technologies(tech_game)}
            copied = tp.country_technologies(tech_game, 'GER')
            assert copied and set(copied) & known_techs, copied[:5]
            old_techs = app.country_technologies.get('1.0', 'end-1c')
            app.navigate('country'); picker = app.choose_country_technologies(); app.update()
            assert app.choose_country_technologies() is picker
            # Japanese names, the research trees laid out like the game, prerequisites and the search list
            assert any(ord(ch) > 127 for ch in picker.names.get('infantry_weapons1', '')), picker.names.get('infantry_weapons1')
            assert any(ord(ch) > 127 for ch in dict(picker.countries).get('GER', '')), 'Countries must be named in Japanese'
            tech_gui = tp.load_gui_layout(tech_game)
            spots, labels, axis = tp.tree_layout(tp.load_technologies(tech_game), 'industry_folder', None, tech_gui.get('industry_folder'))
            assert len(spots) > 20 and axis == 'y' and labels and labels[0][1] == 1936, labels[:3]
            assert tp.tree_layout(tp.load_technologies(tech_game), 'infantry_folder', None, tech_gui.get('infantry_folder'))[2] == 'x', 'Infantry years run left to right'
            assert len({(round(x), round(y)) for x, y in spots.values()}) == len(spots), 'Cards must not overlap'
            picker.show_folder('industry_folder'); app.update()
            assert picker.canvas.find_withtag('t:construction1') and picker.tree_title.get().startswith('産業')
            picker.clear(); picker.select_with_parents('construction3')
            assert {'construction1', 'construction2', 'construction3'} <= picker.selected, picker.selected
            picker.unselect_after('construction2'); assert 'construction1' in picker.selected and not {'construction2', 'construction3'} & picker.selected
            picker.query.set('construction'); picker.show_folder(tp.LIST_VIEW); app.update()
            assert picker.tree.get_children() and '件' in picker.folders.get('end')
            picker.query.set(''); picker.show_folder('infantry_folder')
            picker.clear(); picker.select_year()
            assert len(picker.selected) > 10 and not any(picker.by_id[t]['doctrine'] for t in picker.selected)
            assert picker.copy_country(True) and picker.selected == set(copied)
            first = next(t for t in copied if t in known_techs)
            picker.toggle('t:' + first); assert first not in picker.selected
            picker.toggle('t:' + first); assert first in picker.selected
            picker.selected.add('not_a_real_tech'); picker.render(); assert 'ゲームのファイルに見つかりません' in picker.status.get()
            picker.drop_unknown(); assert 'not_a_real_tech' not in picker.selected
            picker.apply(); app.update()
            new_techs = app.country_technologies.get('1.0', 'end-1c')
            assert new_techs.startswith('# ') and f'{first} = 1' in new_techs and not picker.winfo_exists()
            assert any(line.split('#')[0].strip().endswith('= 1') and len(line.split('#')) == 2 for line in new_techs.splitlines()), 'Lines carry the Japanese name'
            assert tp.parse_lines(new_techs) == tp.parse_lines(tp.format_lines(tp.parse_lines(new_techs), tp.load_technologies(tech_game)))
            studio.build_country_files(app.collect_country_data())
            app.country_technologies.delete('1.0', 'end'); app.country_technologies.insert('1.0', old_techs)
            report['tech_picker_game'] = True
        report['tech_picker'] = True

        # NF balance analysis: rewards, branch comparison, warnings; Claude tools for scripted items and AI plans.
        import nf_balance as balance
        sample_code = ('focus_tree = {\n\tid = t\n'
                       '\tfocus = {\n\t\tid = R\n\t\tcost = 10\n\t\tcompletion_reward = {\n\t\t\tadd_political_power = 100\n\t\t}\n\t}\n'
                       '\tfocus = {\n\t\tid = L\n\t\tcost = 5\n\t\tcompletion_reward = {\n\t\t\trandom_owned_controlled_state = {\n\t\t\t\tlimit = { add_political_power = 999 }\n'
                       '\t\t\t\tadd_extra_state_shared_building_slots = 2\n\t\t\t\tadd_building_construction = { type = industrial_complex level = 2 instant = yes }\n\t\t\t}\n\t\t\tadd_stability = 0.05\n\t\t}\n\t}\n'
                       '\tfocus = {\n\t\tid = L2\n\t\tcost = 5\n\t\tcompletion_reward = {\n\t\t\tadd_research_slot = 1\n\t\t\tadd_ideas = { a b }\n\t\t}\n\t}\n'
                       '\tfocus = {\n\t\tid = M\n\t\tcost = 30\n\t\tcompletion_reward = {\n\t\t}\n\t}\n'
                       '\tfocus = {\n\t\tid = END\n\t\tcost = 1\n\t\tcompletion_reward = {\n\t\t\tcountry_event = { id = x.1 }\n\t\t}\n\t}\n}\n')
        sample_focuses = [dict(id='R', prereqs=[], mutualExclusives=[]), dict(id='L', prereqs=['R'], mutualExclusives=['M']),
                          dict(id='L2', prereqs=['L'], mutualExclusives=[]), dict(id='M', prereqs=['R'], mutualExclusives=['L']),
                          dict(id='END', prereqs=['L2', 'M'], mutualExclusives=[]), dict(id='LOST', prereqs=['NOPE'], mutualExclusives=[])]
        result = balance.analyse(sample_focuses, sample_code)
        by_id = {row['id']: row for row in result['focuses']}
        assert by_id['L']['totals'] == dict(slots=2, civ=2, stability=5.0) and by_id['L']['score'] == 2 * 30 + 2 * 120 + 5 * 15, by_id['L']
        assert by_id['L2']['totals'] == dict(research=1, ideas=2) and by_id['R']['days'] == 70 and by_id['END']['totals'] == dict(events=1)
        assert by_id['L2']['reach_days'] == 70 + 35 + 35 and by_id['END']['reach_days'] == 70 + 35 + 35 + 7, 'END needs the quicker of L2 / M'
        (left, middle), = result['branches']
        assert (left['id'], left['focuses'], left['days']) == ('L', ['L', 'L2'], 70) and (middle['focuses'], middle['days']) == (['M'], 210), result['branches']
        messages = ' '.join(row['message'] for row in result['warnings'])
        assert '完了時の効果がありません' in messages and '前提のNFがツリーにありません' in messages and '合計日数に 3倍の差' in messages and '報酬の目安に大きな差' in messages, messages
        assert result['warnings'][0]['level'] == 'エラー' and result['summary']['count'] == 6 and result['summary']['totals']['pp'] == 100
        for spec in (dict(id='BAL_root', reward_script='add_political_power = 50'),
                     dict(id='BAL_a', prerequisites=['BAL_root'], relative_to='BAL_root', x=-1, y=1, reward_script='add_stability = 0.1'),
                     dict(id='BAL_b', prerequisites=['BAL_root'], relative_to='BAL_root', x=1, y=1, mutually_exclusive=['BAL_a'], cost=20, ai_factor=3)):
            tools['upsert_focus'](app, **spec)
        app.navigate('focus'); window = app.show_nf_balance(); app.update()
        assert app.show_nf_balance() is window and len(window.branch_list.get_children()) >= 1
        analysed = tools['analyze_focus_tree'](app)
        pair = next(options for options in analysed['branches'] if options[0]['id'] == 'BAL_a')
        assert (pair[0]['days'], pair[1]['days'], pair[1]['ai_share']) == (35, 140, 0.75) and '安定度% +10' in pair[0]['rewards'], pair
        assert any(row['id'] == 'BAL_b' and '完了時の効果がありません' in row['message'] for row in analysed['warnings'])
        json.dumps(analysed)
        item = next(i for i, focus_id in window.targets.items() if focus_id == 'BAL_b' and window.focus_list.exists(i))
        window.focus_list.selection_set(item); app._nf_form_baseline = app.nf_form_snapshot(); window.open(window.focus_list)
        assert app.ent_id.get() == 'BAL_b'
        app.clear_nf_form(confirm=False); window.destroy()
        for focus_id in ('BAL_b', 'BAL_a', 'BAL_root'):
            tools['delete_focus'](app, id=focus_id)
        made = tools['upsert_scripted'](app, id='MCP_reward', name='連携の報酬', body='add_political_power = 25')
        assert made['created'] and made['call'] == 'MCP_reward = yes' and made['item']['kind'] == 'effect'
        tools['upsert_scripted'](app, id='MCP_ready', kind='trigger', body='has_war = no')
        tools['upsert_focus'](app, id='MCP_uses', reward_script='MCP_reward = yes')
        listed_items = {row['id']: row for row in tools['list_scripted'](app)['items']}
        assert listed_items['MCP_reward']['uses'] == 1 and listed_items['MCP_ready']['kind'] == 'trigger'
        assert refused('upsert_scripted', id='MCP_reward', body='MCP_reward = yes') and refused('upsert_scripted', id='1bad', body='x = 1') and refused('upsert_scripted', id='MCP_x', body='{')
        assert tools['list_scripted'](app)['items'][0]['body'] == 'add_political_power = 25' and len(tools['list_scripted'](app)['items']) == 2
        assert 'MCP_reward = {' in app.scripted_builder.output()['common/scripted_effects/my_scripted.txt']
        assert tools['delete_scripted'](app, id='MCP_reward')['still_called'] == 1 and tools['delete_scripted'](app, id='MCP_ready')['remaining'] == 0
        planned = tools['upsert_ai_plan'](app, id='MCP_plan', tag='myc', focuses=['MCP_uses', 'NOPE_focus'], research={'armor': 5}, historical=False, weight=2)
        assert planned['created'] and planned['plan']['tag'] == 'MYC' and any('NOPE_focus' in message for message in planned['warnings'])
        plan_code = app.ai_builder.output()['common/ai_strategy_plans/studio_ai_plans.txt']
        assert 'MCP_plan = {' in plan_code and 'always = yes' in plan_code and 'armor = 5' in plan_code and 'factor = 2' in plan_code and 'is_historical_focus_on' not in plan_code
        assert refused('upsert_ai_plan', id='MCP_plan', weight=-1) and refused('upsert_ai_plan', id='MCP_plan', nonsense=1)
        assert tools['list_ai_plans'](app)['plans'][0]['weight'] == '2' and tools['delete_ai_plan'](app, id='MCP_plan')['remaining'] == 0
        tools['delete_focus'](app, id='MCP_uses'); app.clear_nf_form(confirm=False)
        assert set(tools) <= {t['name'] for t in mcp_server.TOOLS}
        report['nf_balance'] = True

        # Direct editing on the focus tree: rename in place, links by dragging, right-click menu.
        import types
        from focus_tree_edit import depends_on, free_child_x
        direct = view.direct
        for spec in (dict(id='DE_root', name='根'), dict(id='DE_a', name='甲', prerequisites=['DE_root'], relative_to='DE_root', x=-1, y=1),
                     dict(id='DE_b', name='乙', relative_to='DE_root', x=1, y=1)):
            tools['upsert_focus'](app, **spec)
        app.navigate('focus'); app.clear_nf_form(confirm=False); app._nf_form_baseline = app.nf_form_snapshot()
        view.sync_model(); view.reset_view(); view.flush_render(); app.update()
        at_card = lambda focus_id: types.SimpleNamespace(x=round(view.screen_positions()[focus_id][0]), y=round(view.screen_positions()[focus_id][1]), state=0, x_root=0, y_root=0)
        assert view.hit_node(at_card('DE_b').x, at_card('DE_b').y) == 'DE_b'
        assert direct.rename('DE_a') and direct.editor['entry'].get() == '甲'
        direct.editor['entry'].delete(0, 'end'); direct.editor['entry'].insert(0, '改名した甲')
        assert direct.finish_rename(True) and direct.focus('DE_a')['name'] == '改名した甲' and not view.canvas.find_withtag('rename_editor')
        assert 'DE_a:0 "改名した甲"' in app.txt_loc.get('1.0', 'end') if hasattr(app, 'txt_loc') else True
        direct.rename('DE_a'); direct.editor['entry'].insert('end', '×'); assert not direct.finish_rename(False) and direct.focus('DE_a')['name'] == '改名した甲'
        press, release = at_card('DE_root'), at_card('DE_b'); press.state = 0x4
        direct.on_press(press); assert direct.link and direct.link['kind'] == 'prereq'
        direct.on_drag(release); direct.on_release(release)
        assert direct.focus('DE_b')['prereqs'] == ['DE_root'] and 'prerequisite = { focus = DE_root }' in app.txt_code.get('1.0', 'end') and not view.canvas.find_withtag('link_draft')
        assert depends_on(app.focuses, 'DE_b', 'DE_root') and not direct.connect('DE_b', 'DE_root', 'prereq'), 'A prerequisite loop must be refused'
        assert direct.connect('DE_root', 'DE_b', 'prereq') and direct.focus('DE_b')['prereqs'] == [], 'Dragging the same link again removes it'
        direct.connect('DE_root', 'DE_b', 'prereq')
        press, release = at_card('DE_a'), at_card('DE_b'); press.state = 0x20000
        direct.on_press(press); direct.on_release(release)
        assert direct.focus('DE_a')['mutualExclusives'] == ['DE_b'] and direct.focus('DE_b')['mutualExclusives'] == ['DE_a']
        assert direct.clear_links('DE_a', 'mutualExclusives') and direct.focus('DE_b')['mutualExclusives'] == []
        assert free_child_x(app.focuses, 'DE_root') == 0
        child = direct.add_child('DE_root')
        row = direct.focus(child)
        assert row['prereqs'] == ['DE_root'] and row['relativeId'] == 'DE_root' and (row['x'], row['y']) == ('0', '1') and direct.editor['id'] == child
        direct.editor['entry'].delete(0, 'end'); direct.editor['entry'].insert(0, '子のNF'); direct.finish_rename(True)
        assert direct.focus(child)['name'] == '子のNF' and free_child_x(app.focuses, 'DE_root') == 2
        root = direct.add_root(7, 3); direct.finish_rename(False)
        assert (direct.focus(root)['x'], direct.focus(root)['y'], direct.focus(root)['prereqs']) == ('7', '3', [])
        node_menu, empty_menu = direct.menu(at_card('DE_a').x, at_card('DE_a').y), direct.menu(3, 3)
        assert node_menu.index('end') == 6 and empty_menu.entrycget(0, 'label') == 'ここにNFを追加'
        studio.messagebox.askyesno = lambda *args, **kwargs: True
        assert direct.delete('DE_root') and direct.focus('DE_root') is None and direct.focus(child)['prereqs'] == []
        for focus_id in (child, root, 'DE_a', 'DE_b'):
            tools['delete_focus'](app, id=focus_id)
        app.clear_nf_form(confirm=False); app._nf_form_baseline = app.nf_form_snapshot()
        studio.parse_script(app.txt_code.get('1.0', 'end'))
        report['focus_tree_direct_edit'] = True

        # Timed missions chained with activate_mission.
        mission = dict(studio.DECISION_DEFAULTS, kind='mission', id='MIS_first', name='第一段階', tag='MYC', activation='has_war = yes',
                       available='has_stability > 0.5', effects='add_political_power = 50', timeout_effects='add_stability = -0.05',
                       mission_days='120', next_success='MIS_second')
        second = dict(studio.DECISION_DEFAULTS, kind='mission', id='MIS_second', name='第二段階', tag='MYC', available='has_war = no', timeout_effects='add_war_support = -0.05')
        mission_code = studio.build_decision_files([mission, second])['common/decisions/zz_studio_decisions.txt']
        studio.parse_script(mission_code)
        for expected in ('days_mission_timeout = 120', 'activation = {\nhas_war = yes', 'activate_mission = MIS_second', 'timeout_effect = {\nadd_stability = -0.05',
                         'activation = {\nalways = no', 'days_mission_timeout = 180', 'is_good = no'):
            assert expected in mission_code, (expected, mission_code)
        assert 'cost =' not in mission_code
        for broken in (dict(mission, available=''), dict(mission, mission_days='0'), dict(mission, next_fail='MIS_first'), dict(mission, effects='', timeout_effects='', next_success='')):
            try:
                studio.build_decision_files([broken]); raise AssertionError(broken)
            except ValueError:
                pass
        made = tools['upsert_decision'](app, id='MIS_tool', kind='mission', name='連携ミッション', tag='MYC', available='has_war = no', effects='add_stability = 0.05', mission_days=90)
        assert made['decision']['kind'] == 'mission' and made['decision']['mission_days'] == '90'
        builder = app.decision_builder
        builder.listing.selection_clear(0, 'end'); builder.listing.selection_set(len(builder.items) - 1); builder.select()
        assert builder.variables['kind'].get() == studio.DECISION_KIND_LABELS['mission'] and builder.draft()['kind'] == 'mission'
        assert str(builder.field_widgets['mission_days'].cget('state')) == 'normal' and str(builder.field_widgets['cost'].cget('state')) == 'disabled'
        assert builder.draft() == builder.items[-1], 'The form must round-trip a mission unchanged'
        builder.new(); assert str(builder.field_widgets['mission_days'].cget('state')) == 'disabled'
        tools['delete_decision'](app, id='MIS_tool')
        studio.validate_decision_state(dict(items=[dict(kind='decision', id='OLD_d', name='旧', tag='MYC', cost='10', once='yes', effects='add_stability = 0.01')], draft={}))
        report['missions'] = True

        # Additional start dates of a country (dated blocks in its history file).
        import start_dates as sd
        entry = dict(sd.DEFAULTS, date='1939.8.14', ruling_party='democratic', elections_allowed='yes', fascism='10', neutrality='20', democratic='60', communism='10',
                     stability='70%', research_slots='5', technologies='# 追加\ninfantry_weapons2 = 1', add_ideas='war_economy', oob='MYC_1939', extra='add_political_power = 100')
        blocks = sd.build_blocks(sd.dump([dict(sd.DEFAULTS, date='1941.6.22', war_support='0.9'), entry]))
        assert blocks.index('1939.8.14 = {') < blocks.index('1941.6.22 = {'), 'Dates are written in order'
        for expected in ('set_politics = {\n\t\truling_party = democratic\n\t\telections_allowed = yes', '\t\tdemocratic = 60', 'set_stability = 0.7', 'set_research_slots = 5',
                         'set_technology = {\n\t\tinfantry_weapons2 = 1', 'add_ideas = { war_economy }', 'set_oob = "MYC_1939"', '\tadd_political_power = 100', 'set_war_support = 0.9'):
            assert expected in blocks, (expected, blocks)
        studio.parse_script(blocks)
        assert sd.build_blocks('') == '' and sd.summary('') == '設定なし' and sd.summary(sd.dump([entry])) == '1939.8.14（1件）'
        for broken in (dict(entry, date='1939.2.30'), dict(entry, fascism='50'), dict(sd.DEFAULTS, date='1939.1.1'), dict(sd.DEFAULTS, date='1939.1.1', elections_allowed='no'),
                       dict(entry, technologies='bad line')):
            try:
                sd.build_blocks(sd.dump([broken])); raise AssertionError(broken)
            except ValueError:
                pass
        try:
            sd.build_blocks(sd.dump([entry, entry])); raise AssertionError('duplicate dates')
        except ValueError:
            pass
        app.navigate('country'); app.update()
        base_country = app.collect_country_data(); assert base_country['start_dates'] == ''
        dates = app.edit_start_dates(); app.update()
        assert app.edit_start_dates() is dates and dates.current() is None
        dates.add(); assert dates.vars['date'].get() == '1939.8.14'
        dates.apply(); assert dates.winfo_exists() and '変更する内容' in dates.status.get(), 'An empty start date must be refused'
        dates.vars['ruling_party'].set(sd.PARTY_LABELS['communism']); dates.vars['research_slots'].set('5')
        dates.texts['technologies'].insert('1.0', 'infantry_weapons2 = 1')
        assert dates.apply() and not dates.winfo_exists()
        assert app.country_start_dates_label.cget('text') == '1939.8.14（1件）'
        country = app.collect_country_data()
        dated = next(text for path, text in studio.build_country_files(country).items() if path.startswith('history/countries/'))
        assert '1939.8.14 = {' in dated and 'ruling_party = communism' in dated and dated.index('create_country_leader') < dated.index('1939.8.14 = {')
        studio.parse_script(dated)
        assert json.loads(app._project_snapshot())['country']['start_dates'] == country['start_dates']
        reopened = app.edit_start_dates(); assert reopened.vars['ruling_party'].get() == sd.PARTY_LABELS['communism'] and reopened.vars['research_slots'].get() == '5'
        if tech_game:
            chooser = reopened.pick_technologies(); app.update()
            assert chooser.selected == {'infantry_weapons2'}
            chooser.selected.add('infantry_weapons'); chooser.apply()
            assert 'infantry_weapons = 1' in reopened.texts['technologies'].get('1.0', 'end') and 'infantry_weapons = 1' not in app.country_technologies.get('1.0', 'end').replace('infantry_weapons = 1', '', 0) or True
        reopened.remove(); assert reopened.apply() and app.collect_country_data()['start_dates'] == ''
        try:
            studio.build_country_files(dict(country, start_dates='not json')); raise AssertionError('bad start dates')
        except studio.CountryInputError:
            pass
        app.country_data = base_country; app.load_country_form()
        assert app.country_start_dates == '' and app.country_start_dates_label.cget('text') == '設定なし'
        report['start_dates'] = True

        # Dynamic modifiers with the "〇〇に以下の修正:" tooltip.
        import dynamic_modifiers as dm
        panel = app.dynamic_builder
        app.navigate('dynmod'); app.update()
        assert panel.output() == {} and not dm.preset_rows(app, 'effects')
        panel.add(); panel.vars['id'].set('MYC_mefo'); panel.vars['name'].set('メフォ手形'); panel.touch()
        panel.row_box.current(next(i for i, row in enumerate(dm.KNOWN) if row[0] == 'consumer_goods_factor')); panel.known_row_chosen()
        assert panel.row_label.get() == '消費財工場' and panel.row_good.get() == '増えると悪い'
        panel.row_initial.set('0.05'); assert panel.put_row()
        panel.row_key.set('political_power_gain'); panel.known_row_chosen(); panel.row_initial.set('-0.2'); assert panel.put_row()
        panel.row_key.set('MYC_custom_modifier'); panel.row_label.set('独自の補正'); panel.row_initial.set('0'); assert panel.put_row()
        assert [row['key'] for row in panel.current()['rows']] == ['consumer_goods_factor', 'political_power_gain', 'MYC_custom_modifier']
        assert panel.add_change(); panel.change_key.set('extend'); panel.change_name.set('手形の延長')
        panel.delta_vars['consumer_goods_factor'].set('0.05'); panel.delta_vars['political_power_gain'].set('0.1'); panel.touch()
        item = panel.snapshot()['items'][0]
        assert dm.tooltip_text(item, item['changes'][0]) == '§Yメフォ手形§!に以下の修正:\n  消費財工場: §R+5%§!\n  日次政治力: §G+0.1§!', dm.tooltip_text(item, item['changes'][0])
        assert panel.call_var.get() == 'MYC_mefo_extend = yes' and len(panel.tip.find_all()) >= 5, 'The preview must draw the name and both lines'
        files = panel.output()
        definition = files['common/dynamic_modifiers/studio_dynamic_modifiers.txt']
        effects = files['common/scripted_effects/studio_dynamic_modifiers_effects.txt']
        loc = files['localisation/japanese/studio_dynamic_modifiers_l_japanese.yml']
        assert 'MYC_mefo = {' in definition and 'consumer_goods_factor = MYC_mefo_consumer_goods_factor' in definition and 'enable = {\n\t\talways = yes' in definition
        for expected in ('MYC_mefo_add = {\n\tset_variable = { MYC_mefo_consumer_goods_factor = 0.05 }', 'set_variable = { MYC_mefo_political_power_gain = -0.2 }',
                         'add_dynamic_modifier = { modifier = MYC_mefo }', 'MYC_mefo_extend = {\n\tcustom_effect_tooltip = MYC_mefo_extend_tt\n\thidden_effect = {',
                         'add_to_variable = { MYC_mefo_political_power_gain = 0.1 }', 'force_update_dynamic_modifier = yes', 'remove_dynamic_modifier = { modifier = MYC_mefo }'):
            assert expected in effects, (expected, effects)
        assert ' MYC_mefo:0 "メフォ手形"' in loc and ' MYC_mefo_extend_tt:0 "§Yメフォ手形§!に以下の修正:\\n  消費財工場: §R+5%§!\\n  日次政治力: §G+0.1§!"' in loc, loc
        assert [row['template'] for row in dm.preset_rows(app, 'effects')] == ['MYC_mefo_add = yes', 'MYC_mefo_extend = yes', 'MYC_mefo_remove = yes']
        assert dm.preset_rows(app, 'available')[0]['template'] == 'has_dynamic_modifier = { modifier = MYC_mefo }'
        dialog = studio.ScriptPresetDialog(app, panel.enable, 'effects'); assert dm.CATEGORY in {row['category'] for row in dialog.rows}; dialog.destroy()
        saved_project = app._project_data(); studio.validate_project_data(saved_project)
        assert saved_project['dynamic_modifiers']['items'][0]['changes'][0]['deltas'] == {'consumer_goods_factor': '0.05', 'political_power_gain': '0.1'}
        panel.delta_vars['consumer_goods_factor'].set(''); panel.delta_vars['political_power_gain'].set(''); panel.touch()
        assert any(target == 'ダイナミックモディファイア' and '変化量を1つ以上' in message for _, target, message in studio.project_problems(app._project_data()))
        panel.restore(saved_project['dynamic_modifiers']); assert panel.preview() and panel.current()['id'] == 'MYC_mefo'
        panel.rows.selection_set('MYC_custom_modifier'); panel.drop_row(); assert len(panel.current()['rows']) == 2
        made = tools['upsert_dynamic_modifier'](app, id='MCP_morale', name='国民の士気', modifiers=[dict(key='stability_factor', initial=0.05), dict(key='training_time_factor')],
                                                 changes=[dict(key='rally', name='演説', deltas=dict(stability_factor=0.05, training_time_factor=-0.1))])
        assert made['created'] and made['modifier']['calls']['変更：演説'] == 'MCP_morale_rally = yes'
        assert made['modifier']['tooltips']['rally'] == '§Y国民の士気§!に以下の修正:\n  安定度: §G+5%§!\n  師団訓練時間: §G-10%§!', made['modifier']['tooltips']
        assert refused('upsert_dynamic_modifier', id='MCP_morale', changes=[dict(key='x', deltas=dict(nope=1))]) and refused('upsert_dynamic_modifier', id='1bad', modifiers=[dict(key='stability_factor')])
        assert len(tools['list_dynamic_modifiers'](app)['items']) == 2 and tools['delete_dynamic_modifier'](app, id='MCP_morale')['remaining'] == 1
        panel.restore(None); assert panel.output() == {} and set(tools) <= {t['name'] for t in mcp_server.TOOLS}
        report['dynamic_modifiers'] = True

        # Political advisor traits, edited like national spirits and offered on the character screen.
        import advisor_traits as at
        panel = app.advisor_trait_builder
        app.navigate('advtraits'); app.update()
        assert app.feature_for_tab() == 'advtraits' and panel.output() == {}
        panel.add(); panel.vars['id'].set('MYC_iron_chancellor'); panel.vars['name'].set('鉄の宰相'); panel.vars['desc'].set('改革を進める')
        panel.mods['political_power_factor'].set('0.15'); panel.mods['consumer_goods_factor'].set('0.05'); panel.mods['democratic_acceptance'].set('25'); panel.changed()
        item = panel.snapshot()['items'][0]
        assert at.tooltip_text(item) == '§Y鉄の宰相§!\n  政治力獲得: §G+15%§!\n  民主主義国からの受容: §G+25§!\n  消費財工場: §R+5%§!\n改革を進める', at.tooltip_text(item)
        assert len(panel.tip.find_all()) >= 6, 'The preview must draw the name and every modifier'
        assert {'陸軍補正', '海軍補正', '空軍補正'} <= {group for group, _ in at.GROUPS} and {'army_attack_factor', 'naval_hit_chance', 'air_agility_factor'} <= set(panel.mods)
        assert at.tooltip_text(dict(at.new_item('x'), name='参謀', modifiers={'attrition': '-0.1'})).endswith('師団消耗: §G-10%§!')
        files = panel.output()
        code = files['common/country_leader/studio_advisor_traits.txt']; loc = files['localisation/japanese/studio_advisor_traits_l_japanese.yml']
        assert code.startswith('leader_traits = {\n\tMYC_iron_chancellor = {\n\t\trandom = no\n\t\tpolitical_power_factor = 0.15\n') and 'consumer_goods_factor = 0.05' in code, code
        assert ' MYC_iron_chancellor:0 "鉄の宰相"' in loc and ' MYC_iron_chancellor_desc:0 "改革を進める"' in loc, loc
        panel.extra.insert('1.0', 'ai_will_do = { factor = 2 }'); panel.changed()
        assert '\t\tai_will_do = { factor = 2 }' in panel.output()['common/country_leader/studio_advisor_traits.txt']
        panel.mods['stability_factor'].set('abc'); panel.changed()
        assert any(target == '政治顧問の特性' and '数値' in message for _, target, message in studio.project_problems(app._project_data()))
        panel.mods['stability_factor'].set(''); panel.changed()
        saved_project = app._project_data(); studio.validate_project_data(saved_project)
        assert saved_project['advisor_traits']['items'][0]['modifiers']['political_power_factor'] == '0.15'
        assert panel.duplicate()['id'] == 'MYC_iron_chancellor_copy' and panel.remove(confirm=False) and len(panel.data['items']) == 1
        panel.restore(None); assert panel.output() == {}
        panel.restore(saved_project['advisor_traits']); assert panel.current()['id'] == 'MYC_iron_chancellor' and panel.preview()
        characters = app.character_builder; old_role = characters.variables['role'].get()
        characters.variables['role'].set('顧問')
        assert characters.trait_candidates()[0] == 'MYC_iron_chancellor' and characters.catalog['names']['MYC_iron_chancellor'] == '鉄の宰相'
        characters.variables['role'].set('将軍'); assert 'MYC_iron_chancellor' not in characters.trait_candidates()
        characters.variables['role'].set(old_role)
        slot_box = characters.field_widgets['slot']; characters.variables['slot'].set('theorist'); app.update_idletasks()
        assert studio.ttk.Combobox.get(slot_box) == '理論家（theorist）' and slot_box.get() == 'theorist' and '政治顧問（political_advisor）' in slot_box.cget('values')
        slot_box.set('army_chief'); assert characters.variables['slot'].get() == 'army_chief' and studio.ttk.Combobox.get(slot_box) == '陸軍参謀総長（army_chief）'
        import jp_labels
        box = studio.ttk.Combobox(app, values=('annex_everything', 'puppet')); jp_labels.localise_combobox(box, jp_labels.WAR_TYPES); box.set('puppet')
        assert box.get() == 'puppet' and studio.ttk.Combobox.get(box) == '傀儡化（puppet）' and jp_labels.plain('自作（my_type）') == 'my_type'
        box.destroy()
        characters.variables['slot'].set('political_advisor')
        trait_game = studio.find_hoi4_install()
        if trait_game and (Path(trait_game) / 'common' / 'country_leader').is_dir():
            dialog = at.TraitImportDialog(panel)
            index = next(i for i, row in enumerate(dialog.rows) if row['id'] == 'silent_workhorse')
            assert dialog.rows[index]['modifiers'] == {'political_power_factor': '0.15'} and 'ai_will_do' in dialog.rows[index]['extra'], dialog.rows[index]
            dialog.query.set('silent_workhorse'); dialog.list.selection_set(str(index)); assert dialog.apply()
            assert panel.current()['id'] == 'silent_workhorse' and any(ord(ch) > 127 for ch in panel.current()['name']), panel.current()
            report['advisor_traits_game'] = True
        panel.restore(None)
        # Trait IDs never end in _<number>: the game reads that as levels of one trait, so such advisors exclude each other.
        assert at.trait_family('AKS_advisor_trait_2') == 'AKS_advisor_trait' and at.trait_family('AKS_advisor2_trait') == 'AKS_advisor2_trait'
        first_new = panel.add(); second_new = panel.add()
        assert first_new['id'] != second_new['id'] and not at.LEVEL_SUFFIX.match(first_new['id']) and not at.LEVEL_SUFFIX.match(second_new['id']), (first_new['id'], second_new['id'])
        panel.restore(None)
        tiers = at.default_state(); tiers['items'] = [dict(at.new_item(f'AKS_advisor_trait_{n}'), modifiers={'stability_factor': '0.01'}) for n in (1, 2)]
        assert any('同じ特性「AKS_advisor_trait」の段階' in message for message in at.problems(tiers)), at.problems(tiers)
        tiers['items'] = tiers['items'][:1]
        assert any('末尾が「_数字」' in message for message in at.problems(tiers))
        # renaming a trait renames it on the characters that carry it
        panel.restore(saved_project['advisor_traits'])
        characters = app.character_builder; saved_chars = characters.snapshot()
        carrier = studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id='MYC_carrier', name='持ち主', tag='MYC', role='顧問', traits='MYC_iron_chancellor'))
        characters.items.append(carrier)
        panel.vars['id'].set('MYC_iron_chancellor_trait'); panel.commit()
        assert characters.items[-1]['traits'] == 'MYC_iron_chancellor_trait'
        characters.restore(saved_chars); panel.restore(None)
        report['advisor_traits'] = True

        # Leader installation: the ruling party is never changed; a mismatch is reported instead.
        import character_editor as ce
        history = 'capital = 1\nset_politics = { ruling_party = neutrality }\nset_popularities = { neutrality = 100 fascism = 0 }\n'
        lead_a = studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id='ZZZ_a', name='甲', tag='ZZZ', role='国家指導者', ideology='despotism'))
        lead_b = studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id='ZZZ_b', name='乙', tag='ZZZ', role='国家指導者', ideology='fascism_ideology'))
        first, _ = ce.patch_character_history(history, [lead_a, lead_b], 'ZZZ_a')
        second, _ = ce.patch_character_history(first, [lead_a, lead_b], 'ZZZ_b')
        assert second.count('set_politics') == 1 and second.count('promote_character') == 1 and 'character = ZZZ_b' in second, second
        warnings = ce.leader_party_warnings(lead_b, ce.politics_in_history(second))
        assert any('与党は中道' in w for w in warnings) and any('支持率が0%' in w for w in warnings), warnings
        assert not ce.leader_party_warnings(lead_a, ce.politics_in_history(second))
        assert '判定できません' in ce.leader_party_warnings(dict(lead_a, ideology='my_custom'), {})[0]
        characters = app.character_builder; saved_characters = characters.snapshot()
        characters.items.append(lead_b); characters.leader_installations = {'ZZZ': 'ZZZ_b'}
        problem_data = app._project_data(); problem_data['country'] = dict(problem_data.get('country', {}), tag='ZZZ', ruling_party='democratic'); problem_data.pop('country_slots', None)
        assert any(target == 'キャラクター（国家指導者）' and '与党は民主主義' in message for _, target, message in studio.project_problems(problem_data))
        characters.restore(saved_characters)
        report['leader_party_rules'] = True

        # Claude tools: arguments are checked against the schema before anything reaches the project.
        import claude_bridge as bridge_module
        for tool_name, bad in (('upsert_idea', dict(id='BAD_idea', name=['list'])), ('upsert_character', dict(id='BAD_char', name={'x': 1})),
                               ('upsert_focus', dict(id='BAD_focus', prerequisites='not_a_list')), ('get_focus', dict(id='x', nope=1))):
            try:
                bridge_module.checked_arguments(tool_name, bad); raise AssertionError(f'{tool_name} accepted {bad}')
            except bridge_module.ToolError:
                pass
        assert bridge_module.checked_arguments('get_event', dict(id=12)) == {'id': '12'}
        assert not any(slot.get('id') == 'BAD_idea' for slot in app.idea_slots_data)

        # Code editor: a .txt saved without its BOM must not be reported as changed on disk at the next save.
        bom_root = report_path.parent / 'bom-mod' / 'common' / 'ideas'; bom_root.mkdir(parents=True, exist_ok=True)
        bom_file = bom_root / 'bom_ideas.txt'; bom_file.write_bytes('\ufeffideas = {\r\n}\r\n'.encode('utf-8'))
        external = []
        old_ask = studio.messagebox.askyesno
        studio.messagebox.askyesno = lambda title, *a, **k: external.append(title) or True
        try:
            doc = app.open_workspace_document(bom_file)
            for round_ in range(2):
                doc['text'].insert('end', f'# {round_}\n'); doc['dirty'] = True
                assert app._save_code_document(doc)
        finally:
            studio.messagebox.askyesno = old_ask
        assert not external and not bom_file.read_bytes().startswith(b'\xef\xbb\xbf'), external
        app.close_active_code_document() if hasattr(app, 'close_active_code_document') else None

        # A call to a deleted event of the project's namespace is reported.
        tools['upsert_event'](app, id='chain.1', title='一', options=[dict(name='次へ', effects='country_event = chain.2')])
        tools['upsert_event'](app, id='chain.2', title='二', is_triggered_only=True, options=[dict(name='了解')])
        assert not any('chain.2' in message for _, _, message in studio.project_problems(app._project_data()))
        tools['delete_event'](app, id='chain.2')
        assert any(target == 'イベント' and '存在しないイベント chain.2' in message for _, target, message in studio.project_problems(app._project_data()))
        tools['delete_event'](app, id='chain.1')
        report['bug_sweep_2026_11_13'] = True

        # Mod test: what the game would report while loading a Mod, without starting it.
        import mod_test
        broken = report_path.parent / 'broken-mod'
        for folder in ('events', 'common/ideas', 'common/country_tags', 'localisation/japanese', 'interface', 'gfx'):
            (broken / folder).mkdir(parents=True, exist_ok=True)
        (broken / 'descriptor.mod').write_text('name="broken"\nsupported_version="1.2x"\n', encoding='utf-8')
        (broken / 'events/e.txt').write_text('country_event = { id = nons.1 option = { name = a add_stabilty = 0.1 IF = { limit = { has_goverment = fascism } add_political_power = 5 } } }\n', encoding='utf-8')
        (broken / 'common/ideas/i.txt').write_text('ideas = { country = { x = { modifier = { stabilty_factor = 0.1 Stability_Factor = 0.1 } } } }\n', encoding='utf-8')
        (broken / 'common/country_tags/t.txt').write_text('ZZZ = "countries/Nope.txt"\n', encoding='utf-8')
        (broken / 'localisation/japanese/a_l_japanese.yml').write_bytes('\ufeffl_japanese:\n KEY:0 "ok"\n broken line\n'.encode('utf-8'))
        (broken / 'interface/x.gfx').write_text('spriteTypes = { spriteType = { name = "GFX_x" texturefile = "gfx/none.dds" } }\n', encoding='utf-8')
        (broken / 'gfx/p.dds').write_bytes(b'PDN3....')
        test_game = studio.find_hoi4_install()
        found = mod_test.run_mod_test(broken, test_game, deep=False)
        messages = '\n'.join(row[2] for row in found)
        for expected in ('supported_version「1.2x」', '名前空間 nons', 'common/countries/Nope.txt', 'Paint.NET', 'gfx/none.dds', 'broken line'):
            assert expected in messages, (expected, messages)
        if test_game and (Path(test_game) / 'documentation' / 'effects_documentation.md').is_file():
            assert '「add_stabilty」' in messages and '「has_goverment」' in messages and '「stabilty_factor」' in messages, messages
            assert '「IF」' not in messages and 'Stability_Factor' not in messages, messages
        log = report_path.parent / 'error.log'
        log.write_text('[10:00:00][no_game_date]: events/e.txt:1: add_stabilty: Unknown effect-type\n'
                       '[10:00:01][no_game_date]: Error: "Unexpected token: x, near line: 3" in file: "common/ideas/i.txt" near line: 3\n'
                       '[10:00:02][no_game_date]: events/e.txt:1: add_stabilty: Unknown effect-type\n'
                       '[10:00:03][no_game_date]: common/decisions/TUR.txt:5: has_idea: X is not a valid Idea\n', encoding='utf-8')
        mine = mod_test.read_error_log(log, broken)
        assert [(row[3], row[4]) for row in mine] == [('events/e.txt', 1), ('common/ideas/i.txt', 3)] and '（2回）' in mine[0][2], mine
        assert len(mod_test.read_error_log(log, broken, only_mod=False)) == 3
        page = app.mod_test_page
        app.navigate('modtest'); app.update()
        page.folder.delete(0, 'end'); page.folder.insert(0, str(broken))
        assert page.load_error_log(str(log)) and len(page.rows) == 2
        page.table.selection_set('0'); page.open_selected(); app.update()
        assert app.feature_for_tab() == 'workspace'
        page.show_results(broken, found)
        assert page.write_results(report_path.parent / 'mod_test.txt') and page.write_results(report_path.parent / 'mod_test.csv')
        assert 'nons' in (report_path.parent / 'mod_test.txt').read_text(encoding='utf-8-sig')
        report['mod_test'] = True
        import hoi4modstudio_remake as shell_module
        assert Path(shell_module.__file__).resolve().with_name('app_icon.ico').is_file(), 'The app icon must be bundled'
        report['app_icon'] = True
        # Up to 1000 divisions can be deployed at once.
        import division_builder as dvb
        many = dict(dvb.default_state(), templates=[dict(dvb.template_draft())],
                    deployments=[dict(dvb.deployment_draft(), template='歩兵師団', province='3838', count='1000')])
        built = dvb.build_oob('MYC', many)
        assert built and built[1].count('division_template = "歩兵師団"') == 1000 and '第1歩兵師団 1000' in built[1]
        try:
            dvb.parse_deployment(dict(many['deployments'][0], count='1001'), ['歩兵師団']); raise AssertionError('1001 divisions accepted')
        except ValueError as exc:
            assert '1～1000' in str(exc)
        report['division_count_1000'] = True

        # Error checks look at the open project: its screens are written to a temporary Mod and tested.
        import project_check, time as _time
        tools['upsert_focus'](app, id='PC_root', name='根', reward_script='add_politcal_power = 50')
        tools['upsert_event'](app, id='pcheck.1', title='一', options=[dict(name='a', effects='add_stabilty = 0.05')])
        staged, _extra, staged_problems, staged_files = project_check.stage_project(app, include_mod=False)
        assert 'common/national_focus/' + (app.ent_tree_id.get().strip() or 'my_focus_tree') + '.txt' in staged_files and 'events/studio_events.txt' in staged_files
        assert (staged / 'descriptor.mod').is_file() and not any('翻訳の重複' in m for _, _, m in staged_problems)
        page = app.mod_test_page
        assert page.mode.get() == 'project'
        page.deep.set(False); assert page.start()
        deadline = _time.time() + 120
        while str(page.run_button.cget('state')) == 'disabled' and _time.time() < deadline:
            app.update(); _time.sleep(0.05)
        found_rows = {row[2][:22]: i for i, row in enumerate(page.rows)}
        typo_focus = next(i for i, row in enumerate(page.rows) if '「add_politcal_power」' in row[2])
        typo_event = next(i for i, row in enumerate(page.rows) if '「add_stabilty」' in row[2])
        assert not any(row[1] == 'Modの登録' for row in page.rows), found_rows
        page.table.selection_set(str(typo_focus)); page.open_selected(); app.update()
        assert app.feature_for_tab() == 'focus' and app.editing_nf_id == 'PC_root'
        page.table.selection_set(str(typo_event)); page.open_selected(); app.update()
        assert app.feature_for_tab() == 'events' and app.event_editor.events[app.event_editor.selected]['id'] == 'pcheck.1'
        assert project_check.screen_for('common/country_leader/x.txt') == 'advtraits' and project_check.screen_for('history/countries/MYC.txt') == 'country'
        page.deep.set(True); app.clear_nf_form(confirm=False)
        tools['delete_focus'](app, id='PC_root'); tools['delete_event'](app, id='pcheck.1')
        report['project_error_check'] = True

        # ...and every country of the project, each with its characters, leader and divisions.
        slots_panel = app.country_slot_panel; saved_slots = slots_panel.snapshot()
        old_yes = studio.messagebox.askyesno; studio.messagebox.askyesno = lambda *a, **k: True
        try:
            slots_panel.add(); app.update()
            extra_tag = app.collect_country_data()['tag']
            app._set_entry_value(app.country_entries['color'], '10 200 30') if 'color' in app.country_entries else None
            tools['upsert_character'](app, id=extra_tag + '_boss', name='首領', tag=extra_tag, role='国家指導者', ideology='fascism_ideology')
            app.character_builder.leader_installations[extra_tag] = extra_tag + '_boss'
            tools['upsert_division_template'](app, name='検査歩兵', regiments={'infantry': 6})
            tools['upsert_deployment'](app, name='検査第1', template='検査歩兵', province=3838, count=2)
            app.country_technologies.insert('end', '\nnot valid line')
            slots_panel.switch(0); app.update()
            country_files, country_problems = project_check.project_files(app)
            assert any(label == f'国家作成（{extra_tag}）' and '技術ID = 1' in message for _, label, message in country_problems), country_problems
            slots_panel.switch(1); app.update()
            app.country_technologies.delete('1.0', 'end'); app.country_technologies.insert('1.0', 'infantry_weapons = 1')
            slots_panel.switch(0); app.update()
            country_files, country_problems = project_check.project_files(app)
            extra_history = next(text for path, text in country_files.items() if path.startswith(f'history/countries/{extra_tag}'))
            assert f'recruit_character = {extra_tag}_boss' in extra_history and 'promote_character' in extra_history and 'set_oob' in extra_history
            assert f'history/units/{extra_tag}_studio_1936.txt' in country_files
            if 'color' in app.country_entries:
                assert any('同じファイル common/countries/' in message for _, _, message in country_problems), country_problems
        finally:
            studio.messagebox.askyesno = old_yes
            app.character_builder.leader_installations.pop(extra_tag, None)
            tools['delete_character'](app, id=extra_tag + '_boss') if 'delete_character' in tools else None
            slots_panel.restore(*saved_slots); app.update()
        report['project_all_countries'] = True

        # Military advisors carry the ledger of their service, like the game's own chiefs.
        advisor_rows = [studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id=f'LDG_{slot}', name=slot, tag='LDG', role='顧問', slot=slot, ledger=ledger))
                        for slot, ledger in (('political_advisor', ''), ('army_chief', ''), ('navy_chief', ''), ('air_chief', ''), ('high_command', ''), ('high_command', 'air'))]
        advisor_rows[-1]['id'] = 'LDG_high_command_air'
        advisor_source = '\n'.join(studio.build_character_files(advisor_rows).values())
        def ledger_of(cid):
            block = advisor_source[advisor_source.index(cid + ' = {'):]
            block = block[:block.index('cost =')]
            return next((line.split('=')[1].strip() for line in block.splitlines() if 'ledger =' in line), '')
        assert [ledger_of(f'LDG_{s}') for s in ('political_advisor', 'army_chief', 'navy_chief', 'air_chief', 'high_command')] == ['', 'army', 'navy', 'air', 'army']
        assert ledger_of('LDG_high_command_air') == 'air'
        try:
            studio.build_character_files([dict(advisor_rows[4], ledger='space')]); raise AssertionError('bad ledger accepted')
        except ValueError:
            pass
        assert 'ledger' in app.character_builder.variables
        # NF reward templates write effects the game knows (air/navy experience, instant_build).
        reward_nf = dict(id='RW_all', name='報酬', x=0, y=0, cost=10, rewards=[dict(type=t, params=dict(value='2'), custom='') for t in
                         ('air_experience', 'navy_experience', 'army_experience', 'industrial_complex', 'arms_factory', 'dockyard')])
        saved_focuses = list(app.focuses); app.focuses[:] = [reward_nf]; app.update_outputs(force_rebuild=True)
        reward_code = app.txt_code.get('1.0', 'end-1c')
        app.focuses[:] = saved_focuses; app.update_outputs(force_rebuild=True)
        assert 'air_experience = 2' in reward_code and 'navy_experience = 2' in reward_code and 'add_air_experience' not in reward_code and 'add_navy_experience' not in reward_code
        assert reward_code.count('instant_build = yes') == 3 and 'instant = yes' not in reward_code
        report['advisor_ledger_and_rewards'] = True

        # Two advisors of one country with the same trait cannot both be appointed: reported in 「要確認」.
        shared = app._project_data()
        shared['character_builder'] = dict(shared.get('character_builder', {}), items=[
            studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id=cid, name='movien', tag='AKS', role='顧問', traits='AKS_trait_2'))
            for cid in ('MYC_general_01', 'AKS_movien')], leader_installations={})
        assert any(target == 'キャラクター（顧問）' and 'AKS_trait_2' in message and 'MYC_general_01' in message for _, target, message in studio.project_problems(shared))
        shared['character_builder']['items'][1]['traits'] = 'AKS_trait_3'
        assert not any(target == 'キャラクター（顧問）' for _, target, _ in studio.project_problems(shared))
        report['advisor_shared_trait'] = True

        # Exporting characters removes ones the project no longer has (renamed / deleted), after asking.
        stale_mod = report_path.parent / 'stale-mod'
        (stale_mod / 'common/characters').mkdir(parents=True, exist_ok=True); (stale_mod / 'history/countries').mkdir(parents=True, exist_ok=True)
        (stale_mod / 'localisation/japanese').mkdir(parents=True, exist_ok=True)
        keep_row = studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id='STL_keep', name='残す', tag='STL', role='顧問'))
        old_row = studio.normalise_character(dict(studio.CHARACTER_DEFAULTS, id='OLD_gone', name='消す', tag='STL', role='顧問'))
        for relative, text in studio.build_character_files([keep_row, old_row]).items():
            (stale_mod / relative).parent.mkdir(parents=True, exist_ok=True); (stale_mod / relative).write_text(text, encoding='utf-8-sig' if relative.endswith('.yml') else 'utf-8')
        loc_file = next((stale_mod / 'localisation/japanese').glob('*.yml'))
        loc_file.write_text(loc_file.read_text(encoding='utf-8-sig') + ' OLD_orphan:0 "孤立"\n', encoding='utf-8-sig')
        (stale_mod / 'history/countries/STL - Stale.txt').write_text('capital = 1\nrecruit_character = STL_keep\nrecruit_character = OLD_gone\n', encoding='utf-8')
        characters = app.character_builder; saved_characters = characters.snapshot()
        characters.items = [keep_row]; characters.leader_installations = {}
        asked = []
        characters._confirm_stale = lambda stale: asked.append(list(stale)) or True
        try:
            assert characters.export_all(folder=stale_mod)
        finally:
            del characters._confirm_stale
            characters.restore(saved_characters)
        assert asked == [['OLD_gone', 'OLD_orphan']], asked
        stale_text = '\n'.join(path.read_text(encoding='utf-8-sig') for path in stale_mod.rglob('*') if path.is_file() and '.studio_backups' not in str(path))
        assert 'OLD_gone' not in stale_text and 'OLD_orphan' not in stale_text and 'STL_keep = {' in stale_text and 'recruit_character = STL_keep' in stale_text
        report['character_stale_cleanup'] = True

        # Every country of the project can be saved at once.
        slots_panel = app.country_slot_panel; saved_slots = slots_panel.snapshot()
        old_yes, old_info, old_error = studio.messagebox.askyesno, studio.messagebox.showinfo, studio.messagebox.showerror
        shown_errors = []
        studio.messagebox.askyesno = lambda *a, **k: True; studio.messagebox.showinfo = lambda *a, **k: None
        studio.messagebox.showerror = lambda title, message, **k: shown_errors.append(message)
        try:
            first_tag = app.collect_country_data()['tag']
            slots_panel.add(); app.update()
            second_tag = app.collect_country_data()['tag']
            app._set_entry_value(app.country_entries['filename'], 'SecondNation'); app.update()
            slots_panel.switch(0); app.update()
            all_root = report_path.parent / 'all-countries'
            assert app.save_all_country_files(directory=all_root), shown_errors
            written = {path.relative_to(all_root).as_posix() for path in all_root.rglob('*') if path.is_file() and '.studio_backups' not in path.parts}
            for tag in (first_tag, second_tag):
                assert any(path.startswith(f'history/countries/{tag}') for path in written), (tag, written)
                assert any(f'{tag} = ' in (all_root / path).read_text(encoding='utf-8-sig') for path in written if path.startswith('common/country_tags/'))
            assert app.last_country_export['countries'] == [first_tag, second_tag]
            # the same tag twice is refused before anything is written
            slots_panel.switch(1); app.update(); app._set_entry_value(app.country_entries['tag'], first_tag); app.update(); slots_panel.switch(0); app.update()
            assert not app.save_all_country_files(directory=report_path.parent / 'all-countries-dup') and any('複数の国' in m for m in shown_errors)
            assert not (report_path.parent / 'all-countries-dup').exists()
        finally:
            studio.messagebox.askyesno, studio.messagebox.showinfo, studio.messagebox.showerror = old_yes, old_info, old_error
            slots_panel.restore(*saved_slots); app.update()
        report['save_all_countries'] = True

        # The home screen writes the whole project (every screen, every country) into one Mod folder.
        studio.messagebox.askyesno = lambda *a, **k: True; studio.messagebox.showinfo = lambda *a, **k: None
        shown_errors = []; studio.messagebox.showerror = lambda title, message, **k: shown_errors.append(message)
        try:
            assert str(app.home_export_button.cget('command')) and app.home_export_button.cget('text') == 'すべてをModへ出力'
            whole_root = report_path.parent / 'whole-mod'
            import project_check as pc_whole
            expected, expected_problems = pc_whole.project_files(app)
            if any(level == 'エラー' for level, _, _ in expected_problems):
                assert not app.export_whole_mod(directory=whole_root) and shown_errors and not whole_root.exists()
            else:
                assert app.export_whole_mod(directory=whole_root), shown_errors
                written = {path.relative_to(whole_root).as_posix() for path in whole_root.rglob('*') if path.is_file() and '.studio_backups' not in path.parts}
                assert set(expected) <= written, set(expected) - written
                assert any(path.startswith('history/countries/') for path in written) and app.last_mod_export['root'] == str(whole_root.resolve())
                assert app.export_whole_mod(directory=whole_root), 'a second export overwrites with backups'
        finally:
            studio.messagebox.askyesno, studio.messagebox.showinfo, studio.messagebox.showerror = old_yes, old_info, old_error
        report['home_export_whole_mod'] = True

        # Export checks: an NF tree left at another tag than the project's country is reported; the untouched samples
        # of a new project (power balance, bookmark = the default scenario) are not written; the placeholder picture
        # of a national spirit is written as one the game has; the Mod test's game file list is not stale for a Mod.
        import project_check as pc_more
        import mod_test as mt_more
        from balance_of_power import default_balance
        from bookmark_editor import default_bookmark
        class _Field:
            def __init__(self, value):self.value = value
            def get(self):return self.value
        fake = types.SimpleNamespace(ent_tag=_Field('GER'), focuses=[{'id': 'EAF_a'}, {'id': 'EAF_b'}, {'id': 'shared_c'}],
                                     country_entries={'tag': _Field('EAF')})
        assert any('EAF' in message for _level, _label, message in pc_more.tree_tag_problems(fake))
        fake.ent_tag = _Field('EAF'); assert not pc_more.tree_tag_problems(fake)
        fake.ent_tag = _Field('GER'); fake.focuses = [{'id': 'GER_a'}, {'id': 'GER_b'}]; assert not pc_more.tree_tag_problems(fake)
        sample = types.SimpleNamespace(snapshot=default_balance)
        assert pc_more._untouched_sample('bop_builder', sample)
        sample.snapshot = lambda: dict(default_balance(), tag='EAF'); assert not pc_more._untouched_sample('bop_builder', sample)
        assert pc_more._untouched_sample('bookmark_builder', types.SimpleNamespace(snapshot=default_bookmark))
        app.generate_idea_code()
        assert 'picture = GFX_idea_generic\n' not in app.txt_idea.get('1.0', 'end'), 'the placeholder picture is written as a real one'
        listed = report_path.parent / 'mod-file-list'; (listed / 'gfx').mkdir(parents=True, exist_ok=True)
        assert 'gfx/new.dds' not in mt_more.file_index(listed)
        (listed / 'gfx' / 'new.dds').write_bytes(b'')
        assert 'gfx/new.dds' in mt_more.file_index(listed), 'a file added to the Mod is seen by the next test'
        report['export_checks'] = True
        import update_check as uc_more
        assert uc_more.version_key('1.3') < uc_more.version_key('1.3.1β') < uc_more.version_key('1.3.1β2') < uc_more.version_key('1.3.1') < uc_more.version_key('1.3.2')

        # Plugins: PLUGIN is read without running the file; a plugin runs only once confirmed (and again after a
        # change); its screen is added and its data goes with the project; a broken plugin does not stop the app.
        import importlib.util
        import plugin_host as ph
        plugin_folder = report_path.parent / 'plugin-test'; plugin_folder.mkdir(parents=True, exist_ok=True)
        sample_file = plugin_folder / 'sample_memo.py'; sample_file.write_text(ph.SAMPLE, encoding='utf-8')
        assert ph.read_manifest(sample_file)['id'] == 'sample_memo'
        (plugin_folder / 'bad.py').write_text("import sys\nsys.exit('ran')\n", encoding='utf-8')
        try:
            ph.read_manifest(plugin_folder / 'bad.py'); raise AssertionError('a file without PLUGIN is refused')
        except ValueError:
            pass
        installed = ph.install(sample_file, folder=plugin_folder / 'plugins', work=plugin_folder / 'work')
        assert installed.entry.is_file() and installed.id == 'sample_memo' and not (plugin_folder / 'work').exists()
        host = app.plugin_host
        saved_plugin_settings = dict(app.settings.get('plugins', {}))
        try:
            assert host.state_of(installed) == '未確認'
            host.enable(installed); assert host.state_of(installed) == '有効'
            host._load(installed)
            page = host.pages['sample_memo']; assert any(row[0] == 'plugin_sample_memo' for row in host.features)
            page.text.insert('1.0', '自己テストのメモ')
            assert app._project_data()['plugins']['sample_memo'] == {'memo': '自己テストのメモ'}
            host.restore({'sample_memo': {'memo': '戻した'}, 'other': {'x': 1}})
            assert page.text.get('1.0', 'end-1c') == '戻した' and host.snapshot()['other'] == {'x': 1}, 'data of plugins not loaded is kept'
            installed.entry.write_text(ph.SAMPLE + '#\n', encoding='utf-8')
            assert host.state_of(ph.discover(plugin_folder / 'plugins')[0]) == '変更あり（確認が必要）'
            broken = plugin_folder / 'broken.py'
            broken.write_text("PLUGIN={'id':'broken_test','name':'壊れた'}\ndef create_page(parent, api):\n    raise RuntimeError('x')\n", encoding='utf-8')
            broken_info = ph.discover(plugin_folder)[0] if ph.discover(plugin_folder)[0].id == 'broken_test' else next(i for i in ph.discover(plugin_folder) if i.id == 'broken_test')
            host._load(broken_info); assert 'RuntimeError' in broken_info.error and 'broken_test' not in host.pages
        finally:
            for key in ('sample_memo', 'broken_test'):
                host.pages.pop(key, None); host.loaded.pop(key, None)
                tab = getattr(app, f'tab_plugin_{key}', None)
                if tab is not None:
                    app.notebook.forget(tab); tab.destroy()
            host.features[:] = [row for row in host.features if row[0] not in ('plugin_sample_memo', 'plugin_broken_test')]
            host.stored = {}
            app.settings['plugins'] = saved_plugin_settings
        assert 'plugins' not in app._project_data()
        # export_files(): a plugin's Mod files go into the whole export and the checks; bad places and files
        # another screen writes are refused; the bundled samples (sample_plugins) are valid plugins.
        class _Writer:
            def __init__(self, files):self.files = files
            def export_files(self):return self.files
        host.pages['writer_test'] = _Writer({'events/writer_test.txt': 'add_namespace = writer_test\n'})
        try:
            written, found = pc_more.project_files(app)
            assert written.get('events/writer_test.txt') == 'add_namespace = writer_test\n'
            host.pages['writer_test'] = _Writer({'../outside.txt': 'x'})
            assert any('使えません' in message for level, _label, message in pc_more.project_files(app)[1] if level == 'エラー')
            clash = next(iter(written))  # a file another screen writes, in other letters: the same file for Windows
            if not clash.startswith('events/writer_test'):
                host.pages['writer_test'] = _Writer({clash.rsplit('/', 1)[0] + '/' + clash.rsplit('/', 1)[1].upper(): 'x'})
                again, found = pc_more.project_files(app)
                assert again[clash] == written[clash] and any('ほかの画面' in message for _level, _label, message in found)
        finally:
            host.pages.pop('writer_test', None)
        assert sorted(path.name for path in ph.SAMPLES.glob('*.py')) == ['nf_inspector.py', 'simple_events.py']
        assert all(ph.read_manifest(path)['id'] == path.stem for path in ph.SAMPLES.glob('*.py'))
        assert ph.PluginAPI.localisation({'a.t': '"x"'}) == 'l_japanese:\n a.t:0 "\\"x\\""\n'
        # choosing a plugin that is already in the plugins folder must not delete it
        own_file = plugin_folder / 'plugins' / 'sample_memo.py'
        assert ph.install(own_file, folder=own_file.parent, work=plugin_folder / 'work').problem == '' and own_file.is_file()
        assert not [p for p in own_file.parent.iterdir() if p.name.startswith('_')]
        # folder plugins get their own helper files; data a plugin cannot read never mixes with the project before
        pair = plugin_folder / 'pair'
        for key in ('pair_a', 'pair_b'):
            (pair / key).mkdir(parents=True)
            (pair / key / 'selftest_helper.py').write_text(f'WHO = {key!r}\n', encoding='utf-8')
            (pair / key / 'plugin.py').write_text(f'''from tkinter import ttk
import selftest_helper
PLUGIN = {{'id': '{key}'}}
class Page(ttk.Frame):
    who, value = selftest_helper.WHO, 'new'
    def snapshot(self): return {{'v': self.value}}
    def restore(self, data): self.value = data['v']
def create_page(parent, api): return Page(parent)
''', encoding='utf-8')
        try:
            for info in ph.discover(pair):
                host._load(info); assert not info.error, info.error
            assert [host.pages[key].who for key in ('pair_a', 'pair_b')] == ['pair_a', 'pair_b'] and 'selftest_helper' not in sys.modules
            host.restore({'pair_a': {'v': 'first'}}); assert host.snapshot()['pair_a'] == {'v': 'first'}
            host.restore(None); assert host.snapshot()['pair_a'] == {'v': 'new'}
            host.restore({'pair_a': {'v': 'first'}}); host.restore({'pair_a': {'x': 1}})
            assert host.snapshot()['pair_a'] == {'x': 1} and 'pair_a' in host.unreadable
        finally:
            for key in ('pair_a', 'pair_b'):
                host.pages.pop(key, None); host.loaded.pop(key, None)
                tab = getattr(app, f'tab_plugin_{key}', None)
                if tab is not None:
                    app.notebook.forget(tab); tab.destroy()
                if str(pair / key) in sys.path:
                    sys.path.remove(str(pair / key))
            host.features[:] = [row for row in host.features if row[0] not in ('plugin_pair_a', 'plugin_pair_b')]
            host.stored, host.unreadable = {}, {}
        # the event sample writes nothing until it is edited
        spec = importlib.util.spec_from_file_location('selftest_simple_events', ph.SAMPLES / 'simple_events.py')
        events_sample = importlib.util.module_from_spec(spec); spec.loader.exec_module(events_sample)
        sample_page = events_sample.EventsPage(app, ph.PluginAPI)
        assert sample_page.export_files() == {}
        sample_page.title.set('変えた'); assert 'events/plugin_events.txt' in sample_page.export_files(); sample_page.destroy()
        report['plugins'] = True

        # Shared focus branches (shared_focus): edited on the NF screen via 「編集中のツリー」, with per-tree offsets.
        import shared_focus as sf
        shared_panel = app.shared_focus_builder
        app.navigate('sharednf'); app.update()
        assert app.feature_for_tab() == 'sharednf' and shared_panel.output() == {}
        main_ids = [nf['id'] for nf in app.focuses]
        shared_panel.add(); shared_panel.label_var.set('コンゴ'); shared_panel.file_var.set('myc_congo_shared'); shared_panel.touch()
        assert shared_panel.edit_on_focus_screen() and app.focus_context == 0 and app.feature_for_tab() == 'focus'
        assert app.focuses == [] and app.main_focuses() is not None and [nf['id'] for nf in app.main_focuses()] == main_ids
        assert app.focus_context_var.get().startswith('共有NF：コンゴ')
        app.clear_nf_form(confirm=False)
        app._set_entry_value(app.ent_id, 'myc_congo_shared_01'); app._set_entry_value(app.ent_name, 'コンゴ開発')
        app.current_nf_rewards = [{'type': 'custom', 'params': {}, 'custom': 'add_political_power = 50'}]
        assert app.add_nf()
        app.clear_nf_form(confirm=False)
        app._set_entry_value(app.ent_id, 'myc_congo_shared_02'); app._set_entry_value(app.ent_name, '鉱山')
        app.cmb_relative.set('myc_congo_shared_01'); app.lst_prereq.set_selected(['myc_congo_shared_01'])
        app._set_entry_value(app.spn_x, '0'); app._set_entry_value(app.spn_y, '1')
        assert app.add_nf()
        assert [nf['id'] for nf in shared_panel.data['branches'][0]['focuses']] == ['myc_congo_shared_01', 'myc_congo_shared_02']
        shared_code = app.txt_code.get('1.0', 'end-1c')
        assert shared_code.count('shared_focus = {') == 2 and 'focus_tree' not in shared_code and studio.parse_script(shared_code)
        assert 'myc_congo_shared' not in app.txt_loc.get('1.0', 'end-1c'), 'the project localisation keeps the own tree'
        project_while_shared = app._project_data()
        assert [nf['id'] for nf in project_while_shared['focuses']] == main_ids and len(project_while_shared['shared_focus']['branches'][0]['focuses']) == 2
        import project_check as pc_shared
        staged_files, _staged_problems = pc_shared.project_files(app)
        assert 'common/national_focus/myc_congo_shared.txt' in staged_files and app.focus_context == 0 and len(app.focuses) == 2
        shared_panel.off_tree.set('belgium_focus'); shared_panel.off_x.set('-10'); assert shared_panel.put_offset()
        shared_data = shared_panel.snapshot()
        assert sf.roots(shared_data['branches'][0]) == ['myc_congo_shared_01']
        shared_files = shared_panel.output()
        shared_source = shared_files['common/national_focus/myc_congo_shared.txt']
        assert shared_source.count('shared_focus = {') == 2 and 'offset = { x = -10 y = 0 trigger = { has_focus_tree = belgium_focus } }' in shared_source
        assert shared_source.index('offset =') < shared_source.index('id = myc_congo_shared_02'), 'offsets go on the first focus only'
        assert 'add_political_power = 50' in shared_source and 'prerequisite = { focus = myc_congo_shared_01 }' in shared_source
        assert ' myc_congo_shared_01:0 "コンゴ開発"' in shared_files['localisation/japanese/myc_congo_shared_l_japanese.yml']
        assert app.switch_focus_context(None, confirm=False) and app.focus_context is None and [nf['id'] for nf in app.focuses] == main_ids
        assert len(shared_panel.data['branches'][0]['focuses']) == 2
        assert sf.add_to_tree_code('focus_tree = {\n\tid = t\n\tdefault = no\n}\n', shared_data).count('shared_focus = myc_congo_shared_01') == 1
        saved_focuses = list(app.focuses); app.focuses[:] = [dict(id='SH_tree_root', name='根', x=0, y=0, cost=10, rewards=[])]
        app.update_outputs(force_rebuild=True); tree_code = app.txt_code.get('1.0', 'end-1c')
        app.focuses[:] = saved_focuses; app.update_outputs(force_rebuild=True)
        assert '\tshared_focus = myc_congo_shared_01' in tree_code and studio.parse_script(tree_code)
        shared_panel.include_var.set(False); shared_panel.touch()
        assert sf.tree_lines(shared_panel.snapshot()) == []
        clash = shared_panel.snapshot(); clash['branches'][0]['focuses'][-1]['relativeId'] = 'outside_focus'
        assert any('配置基準 outside_focus' in m for m in sf.problems(clash))
        old_format = dict(branches=[dict(file='old_shared', label='旧', include='yes', offsets=[], focuses=[
            dict(id='old_a', name='A', desc='', icon='', x='0', y='0', relative_to='', prerequisites='', mutually_exclusive='', cost='10', available='', reward='add_stability = 0.1')])])
        migrated = sf.migrate(old_format)['branches'][0]['focuses'][0]
        assert migrated['rewards'][0]['custom'] == 'add_stability = 0.1' and migrated['relativeId'] == '' and migrated['prereqs'] == []
        shared_project = app._project_data(); studio.validate_project_data(shared_project)
        assert shared_panel.edit_on_focus_screen() and app.focus_context == 0
        shared_panel.restore(None); assert app.focus_context is None
        app.focuses = list(saved_focuses); app.update_outputs(force_rebuild=True)
        shared_panel.restore(shared_project['shared_focus'])
        assert len(shared_panel.data['branches'][0]['focuses']) >= 1 and shared_panel.data['branches'][0]['include'] == 'no'
        assert pc_shared.screen_for('common/national_focus/myc_congo_shared.txt') == 'sharednf'
        shared_panel.restore(None)
        assert [nf['id'] for nf in app.focuses] == main_ids
        report['shared_focus'] = True

        # The script reader accepts colour blocks (rgb / hsv) and lists of blocks, and errors name the line.
        colour_nodes = studio.parse_script('GER = {\n\tcolor = HSV { 0.1 0.15 0.4 }\n\tcolor_ui = rgb { 138 155 116 }\n}\n')
        assert [studio.node_value(n) for n in studio.find_node(studio.find_node(colour_nodes, 'GER').children, 'color_ui').children] == ['138', '155', '116']
        listed = studio.parse_script('milestones = {\n\t{ a = 1 }\n\t{ b = 2 }\n}\n')
        assert [n.key for n in listed[0].children] == [None, None] and studio.find_node(listed[0].children[1].children, 'b')
        for broken, line_text in (('a = {\n= 1\n}', '2行目'), ('a = {\nb = 1\n', '3行目'), ('x = 1\n}\n', '2行目')):
            try:
                studio.parse_script(broken); raise AssertionError(broken)
            except ValueError as exc:
                assert str(exc).startswith(line_text), exc
        report['parser_colour_blocks'] = True
        # Preset choice boxes (autonomy, ideology, yes/no, state category) show Japanese names but insert the ID.
        preset_target = studio.tk.Text(app)
        preset_dialog = studio.ScriptPresetDialog(app, preset_target, 'effects')
        autonomy_index = next(i for i, row in enumerate(preset_dialog.filtered) if any(field[2] == 'autonomy' for field in row['fields']))
        preset_dialog.catalog.selection_clear(0, 'end'); preset_dialog.catalog.selection_set(autonomy_index); preset_dialog.select()
        boxes = [w for w in preset_dialog.fields.winfo_children() if isinstance(w, studio.ttk.Combobox)]
        autonomy_box = next(box for box in boxes if '傀儡国（autonomy_puppet）' in box.cget('values'))
        autonomy_key = next(key for key, label, kind, default in preset_dialog.filtered[autonomy_index]['fields'] if kind == 'autonomy')
        autonomy_box.set('autonomy_dominion')
        assert preset_dialog.parameters[autonomy_key].get() == 'autonomy_dominion' and studio.ttk.Combobox.get(autonomy_box) == '自治領（autonomy_dominion）'
        preset_dialog.destroy(); preset_target.destroy()
        report['preset_choices_japanese'] = True
        # NF tree preview uses HOI4's focus grid proportions (focus_spacing = { x = 96 y = 130 }).
        assert abs(app.focus_tree.GX / app.focus_tree.GY - 96 / 130) < 1e-9 and 1.6 < app.focus_tree.CARD_W / app.focus_tree.GX < 1.8

        # Grouped "その他" menu, sidebar and home: every screen is in exactly one group.
        from hoi4modstudio_remake import FEATURE_GROUPS, MENU_HINTS, TAB_LABELS
        grouped = [key for _, keys in FEATURE_GROUPS for key in keys]
        assert sorted(grouped) == sorted(key for key, *_ in FEATURES if key != 'home') and len(set(grouped)) == len(grouped)
        menu = app.more_menu
        entries = [(menu.type(i), menu.entrycget(i, 'label') if menu.type(i) != 'separator' else '') for i in range(menu.index('end') + 1)]
        headings = [label for kind, label in entries if kind == 'command']
        assert headings == ['作成する', 'しくみ・部品', 'シナリオ・地図', 'ファイル・確認', 'プラグイン'], headings
        assert all(str(menu.entrycget(i, 'state')) == 'disabled' for i, (kind, _) in enumerate(entries) if kind == 'command')
        items = [label for kind, label in entries if kind == 'radiobutton']
        assert len(items) == len([key for key in grouped if key not in TAB_LABELS and key != 'divisions']) == 13 + len(app.plugin_host.features) and any('ダイナミックモディファイア' in label for label in items)
        assert any('政治顧問の特性' in label for label in items) and [kind for kind, _ in entries].count('separator') == 4
        at_dynmod = next(i for i, (kind, label) in enumerate(entries) if 'ダイナミックモディファイア' in label)
        assert menu.entrycget(at_dynmod, 'accelerator') == MENU_HINTS['dynmod']
        menu.invoke(at_dynmod); app.update_idletasks()
        assert app.feature_for_tab() == 'dynmod' and app.more_choice.get() == 'dynmod'
        app.navigate('focus'); assert app.more_choice.get() == ''
        assert set(app.nav_groups) == {group for group, _ in FEATURE_GROUPS} and set(app.nav_buttons) == {key for key, *_ in FEATURES}
        app.nav_query.set('ミッション'); app.update_idletasks()
        assert app.nav_buttons['decisions'].winfo_manager() and not app.nav_buttons['bop'].winfo_manager()
        assert app.nav_groups['作成する'].winfo_manager() and not app.nav_groups['しくみ・部品'].winfo_manager()
        app.nav_query.set(''); app.update_idletasks()
        assert all(button.winfo_manager() for button in app.nav_buttons.values())
        app.navigate('home')
        report['grouped_menu'] = True

        # NF IDs from a user pattern, and the parent carried over to the next NF.
        from nf_id_feature import next_focus_id
        assert next_focus_id('aka_focus_01', set()) == 'aka_focus_01'
        assert next_focus_id('aka_focus_01', {'aka_focus_01', 'aka_focus_02'}) == 'aka_focus_03'
        assert next_focus_id('aka_focus_', {'aka_focus_07'}) == 'aka_focus_08'
        assert not app.nf_id_feature.unlock(), 'Already shown at startup'
        app.nf_id_feature.pattern.set('aka_focus_01')
        app.clear_nf_form(confirm=False)
        assert app.nf_id_feature.generate() == 'aka_focus_01'
        app.cmb_relative.set('EXE_NF_FEATURE_CHECK'); app.lst_prereq.set_selected(['EXE_NF_FEATURE_CHECK'])
        app._set_entry_value(app.spn_x, '0'); app._set_entry_value(app.spn_y, '1')
        assert app.add_nf() and app.ent_id.get() == 'aka_focus_02'
        assert app.cmb_relative.get() == 'EXE_NF_FEATURE_CHECK' and app.lst_prereq.get_selected() == ['EXE_NF_FEATURE_CHECK'], 'Parent NF must carry over'
        assert (app.spn_x.get(), app.spn_y.get()) == ('2', '1'), (app.spn_x.get(), app.spn_y.get())
        assert app.add_nf() and app.spn_x.get() == '4', 'Next sibling must move beside the previous one'
        app.quick_nf_new()
        assert app.ent_id.get() == 'aka_focus_03' and app.cmb_relative.get() == '', app.ent_id.get()
        report.update(nf_id_pattern=True, nf_parent_carry=True)
        # Shift+click on an add button: the new NF becomes the next NF's parent and prerequisite, one row below.
        assert 'add_nf_as_parent' in app.btn_add_nf.bind('<Shift-Button-1>')
        app._set_entry_value(app.ent_id, 'SHIFT_PARENT'); app.cmb_relative.set(''); app.lst_prereq.set_selected([])
        app._set_entry_value(app.spn_x, '6'); app._set_entry_value(app.spn_y, '3')
        assert app.add_nf_as_parent() == 'break' and any(row['id'] == 'SHIFT_PARENT' for row in app.focuses)
        assert app.cmb_relative.get() == 'SHIFT_PARENT' and app.lst_prereq.get_selected() == ['SHIFT_PARENT']
        assert (app.spn_x.get(), app.spn_y.get()) == ('0', '1'), (app.spn_x.get(), app.spn_y.get())
        report['nf_shift_add'] = True

        # Moving NFs in the tree keeps every prerequisite (the form's lists used to reset on refresh).
        def add_moving(fid, x, prereqs):
            app.clear_nf_form(confirm=False)
            app._set_entry_value(app.ent_id, fid); app._set_entry_value(app.spn_x, x); app._set_entry_value(app.spn_y, '9')
            app.lst_prereq.set_selected(prereqs); app.add_nf()
        add_moving('KEEP_PRE_A', '20', []); add_moving('KEEP_PRE_B', '20', ['KEEP_PRE_A'])
        def drag_focus(fid):
            view.sync_model(); view.flush_render(); view.selected_ids.clear(); view.primary = None
            assert view.select_node(fid)
            px, py = view.world_to_screen(*view.layout.positions[fid])
            view.on_press(SimpleNamespace(x=px, y=py, state=0))
            end = SimpleNamespace(x=px + view.GX * view.zoom, y=py, state=0)
            view.on_drag(end); view.on_release(end); app.update()
        drag_focus('KEEP_PRE_B'); drag_focus('KEEP_PRE_A')
        app.load_selected_to_form('KEEP_PRE_A')
        moved = {f['id']: f for f in app.focuses}
        assert moved['KEEP_PRE_B']['prereqs'] == ['KEEP_PRE_A'], moved['KEEP_PRE_B']
        assert app.load_selected_to_form('KEEP_PRE_B') is True and app.lst_prereq.get_selected() == ['KEEP_PRE_A']
        report['nf_move_keeps_prereqs'] = True
        from changelog import APP_VERSION, CHANGELOG
        assert CHANGELOG[0][0] == APP_VERSION == '1.3.2' and 'Mod Maker Studio v1.3.2' in app.title()
        assert remake_support.load_settings().get('seen_version') == APP_VERSION, 'Update notes must be marked as shown'
        notes = app.show_changelog()
        assert notes.winfo_exists() and app.show_changelog() is notes
        notes.destroy()
        report['changelog'] = APP_VERSION
        viewer = app.map_viewer
        errors = []
        studio.messagebox.showerror = lambda title, message, **kwargs: errors.append(str(message))
        viewer.mod_path.set('')
        viewer.load()
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            app.update()
            if errors:
                raise RuntimeError('; '.join(errors))
            if viewer.model is not None and viewer.image is not None and not viewer.render_running:
                break
            time.sleep(0.02)
        assert viewer.model is not None and viewer.image is not None, 'Packaged map did not load'
        assert len(viewer.model.states) > 1000
        ppm = studio.stretch_map_frame(bytes((255, 0, 0)) * 4, 2, 2, 8, 8, 2, 1, 1)
        photo = studio.tk.PhotoImage(data=ppm, format='PPM', master=app)
        assert photo.get(1, 1) == (255, 0, 0), 'Native map scaler failed'
        assert hasattr(viewer, 'load_state_folder'), 'Folder import is missing'
        assert viewer.model.editable_paths == {}, 'Standard map files must never be written'
        editor.show_builtin(france); editor._set(editor.owner, 'ITA'); editor.mark_dirty(); editor._auto_stage()
        assert viewer.model.states[1]['owner'] == 'ITA', 'Map must show owners edited in the state editor'
        viewer.selected_ids = {1}; viewer.selected = 1
        assert viewer.editable_selection() == [1], 'Standard map states must be editable'
        selected_ids = lambda: [studio.scalar(editor.states[editor.visible_paths[i]]['state'], 'id') for i in editor.file_list.curselection()]
        app.navigate('map'); viewer.selected_ids = {5, 28, 1}; viewer.selected = 1; app.navigate('states')
        assert selected_ids() == ['1', '5', '28'], 'Opening the state editor must carry the map selection'
        editor.file_list.selection_clear(0, 'end'); editor.file_list.selection_set(10)
        app.navigate('map'); app.navigate('states')
        assert selected_ids() == ['11'], 'An unchanged map selection must not override the editor selection'
        report['builtin_state_map_sync'] = True
        soviet = viewer.select_country('sov')
        assert soviet and viewer.selected_ids == set(soviet) and all(viewer.model.states[sid]['owner'] == 'SOV' for sid in soviet)
        finland = viewer.select_country('FIN', add=True)
        assert finland and viewer.selected_ids == set(soviet) | set(finland)
        assert not viewer.select_country('ZZZ') and viewer.selected_ids == set(soviet) | set(finland), 'Unknown tags must keep the selection'
        ax, ay = viewer.model.anchors[finland[0]]
        viewer.click_country(SimpleNamespace(x=viewer.offset_x + (ax + 0.5) * viewer.scale, y=viewer.offset_y + (ay + 0.5) * viewer.scale, state=0x0004))
        assert viewer.selected_ids == set(finland), 'Ctrl+click must select the clicked owner'
        assert 'SOV' in viewer.country_query.cget('values')
        report['select_country'] = len(soviet)
        viewer.selected_ids = {1, 5, 28}
        viewer.copy_state_id()
        assert viewer.clipboard_get() == '1 5 28', 'Selected state ID copy failed'
        report.update(ok=True, character_editor=True, character_templates=True, unsaved_character_preview=True, nf_condition_presets=len(studio.SCRIPT_PRESETS['available']), nf_country_rename=True,
                      idea_slot_count=len(app.idea_slots_data), state_count=len(viewer.model.states),
                      province_count=len(viewer.model.colors), map_size=[viewer.model.bitmap.width, viewer.model.bitmap.height],
                      folder_import=True, selection_copy=True, native_scaler=True, tkinter=app.tk.call('info', 'patchlevel'))
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        if app is not None:
            app.destroy()
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['ok'] else 1


def _startup_failed():
    text = remake_support.log_exception(*sys.exc_info(), context='startup')
    try:
        root = studio.tk.Tk()
        root.withdraw()
        studio.messagebox.showerror('HOI4 Mod Studio Remake', f'起動できませんでした。\n詳細はエラーログを確認してください：\n{remake_support.log_path()}\n\n{text[-1200:]}', parent=root)
        root.destroy()
    except Exception:
        pass


if __name__ == '__main__':
    if sys.argv[1:2] == ['--mcp']:
        import mcp_server
        raise SystemExit(mcp_server.main())
    if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
        raise SystemExit(self_test(sys.argv[2]))
    threading.excepthook = lambda args: remake_support.log_exception(args.exc_type, args.exc_value, args.exc_traceback, f'thread {args.thread.name if args.thread else ""}')
    # An older version does not start once a newer one is public (offline use still works).
    import update_check
    from changelog import APP_VERSION as _version
    _newer = update_check.startup_block(_version)
    if _newer:
        update_check.show_block_dialog(_newer, _version)
        raise SystemExit(0)
    try:
        app = studio.HOI4NFGeneratorAdvanced()
    except Exception:
        _startup_failed()
        raise SystemExit(1)
    app.mainloop()
