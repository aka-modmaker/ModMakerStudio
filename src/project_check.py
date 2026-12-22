"""Error checks on the open project: write every screen's output into a temporary Mod folder (as "Modへ出力"
would) so the Mod test / consistency check can read it, and map findings back to the screen they came from."""
from __future__ import annotations
import re
import shutil
import tempfile
from pathlib import Path

import hoi4modstudio as core
import remake_support as support

# output path prefix -> the screen that makes it
SCREEN_FOR_PATH = (('common/national_focus/', 'focus'), ('common/ideas/', 'ideas'), ('events/', 'events'), ('common/decisions/', 'decisions'),
                   ('common/characters/', 'characters'), ('common/country_leader/', 'advtraits'), ('common/scripted_effects/studio_dynamic', 'dynmod'),
                   ('common/scripted_effects/studio_super', 'superevents'), ('common/scripted_guis/studio_super', 'superevents'), ('interface/studio_super', 'superevents'),
                   ('sound/', 'superevents'), ('music/', 'superevents'), ('gfx/interface/studio_super', 'superevents'),
                   ('common/dynamic_modifiers/', 'dynmod'), ('common/scripted_', 'scripted'), ('common/ai_strategy_plans/', 'ai'),
                   ('common/bop/', 'bop'), ('common/bookmarks/', 'bookmark'), ('history/', 'country'), ('common/country', 'country'),
                   ('common/countries/', 'country'), ('common/factions/', 'country'), ('gfx/flags/', 'country'), ('localisation/', None))
LOCALISATION_SCREEN = (('super_event', 'superevents'), ('focus', 'focus'), ('idea', 'ideas'), ('event', 'events'), ('decision', 'decisions'), ('character', 'characters'),
                       ('advisor_trait', 'advtraits'), ('dynamic', 'dynmod'), ('balance', 'bop'), ('bop', 'bop'), ('bookmark', 'bookmark'),
                       ('countries', 'country'))


def screen_for(path):
    path = (path or '').replace('\\', '/')
    if path.startswith('common/national_focus/') and 'shared' in Path(path).name.casefold():
        return 'sharednf'
    for prefix, key in SCREEN_FOR_PATH:
        if path.startswith(prefix):
            if key is None:
                name = Path(path).name.casefold()
                return next((screen for word, screen in LOCALISATION_SCREEN if word in name), None)
            return key
    return None


def _text(widget):
    return widget.get('1.0', 'end-1c') if widget is not None else ''


def project_files(app):
    """({relative path: text}, [(level, screen label, message)]) for everything the project would export.
    A screen whose input is not exportable yet is reported instead of written."""
    switch = getattr(app, 'main_focus_context', None)
    if switch is not None and getattr(app, 'focus_context', None) is not None:
        with switch():  # a shared branch is on the NF screen: check the project's own tree
            files, problems = _project_files(app)
            return files, problems + tree_tag_problems(app)
    files, problems = _project_files(app)
    return files, problems + tree_tag_problems(app)


def _project_files(app):
    files, problems = {}, []

    def collect(label, make, into=None):
        try:
            produced = make()
        except ValueError as exc:
            problems.append(('エラー', label, f'出力できません：{exc}'))
            return
        except Exception as exc:  # a broken screen must not stop the other checks
            problems.append(('エラー', label, f'出力中にエラーが発生しました：{exc}'))
            return
        for path, text in (produced or {}).items():
            if isinstance(text, str):
                (files if into is None else into)[path] = text

    # every country of the project, each with its characters, installed leader and initial divisions
    characters = getattr(app, 'character_builder', None)
    items = list(characters.items) if characters is not None else []
    installations = dict(getattr(characters, 'leader_installations', {}) or {})
    panel = getattr(app, 'country_slot_panel', None)
    slots = panel.capture() if panel is not None and getattr(panel, 'slots', None) else []
    if not slots:
        division = getattr(app, 'division_builder', None)
        slots = [{'country': app.collect_country_data(), 'division': division.snapshot() if division else None}]
    tags, owners = [], {}
    for slot in slots:
        values = dict(core.COUNTRY_DEFAULTS)
        values.update({k: str(v) for k, v in slot.get('country', {}).items() if k in core.COUNTRY_DEFAULTS})
        tag = values.get('tag', '').strip().upper()
        if tag in tags:
            problems.append(('エラー', '国家作成', f'国家タグ {tag} が複数の国で使われています。'))
        tags.append(tag)
        before = dict(files)
        collect(f'国家作成（{tag or "タグなし"}）', lambda values=values, slot=slot: core.country_output_files(values, items, installations, slot.get('division')))
        for path, owner in owners.items():
            if path in before and files.get(path) != before[path]:
                problems.append(('エラー', f'国家作成（{tag}）', f'{owner} と同じファイル {path} に出力します。後の国が上書きするので、国家作成の「ファイル名」を変えてください。'))
        owners.update({path: tag for path in files if path not in before or files[path] != before[path]})

    def focus():
        if hasattr(app, 'focus_tree_outputs'):
            produced = app.focus_tree_outputs()
            for code in produced.values():
                core.parse_script(code)
            return produced
        if not app.focuses:
            return {}
        app.update_outputs(force_rebuild=False)
        tree_id = app.ent_tree_id.get().strip() or 'my_focus_tree'
        code = _text(app.txt_code)
        core.parse_script(code)
        return {f'common/national_focus/{tree_id}.txt': code}
    collect('国家方針（NF）', focus)

    def ideas():
        if not any(str(slot.get('id', '')).strip() for slot in getattr(app, 'idea_slots_data', [])):
            return {}
        app.generate_idea_code()
        return {'common/ideas/studio_ideas.txt': _text(app.txt_idea)}
    collect('国民精神', ideas)

    def localisation():
        any_focus = any(tree.get('focuses') for tree in app.all_focus_trees()) if hasattr(app, 'all_focus_trees') else bool(app.focuses)
        if not any_focus and not any(str(slot.get('id', '')).strip() for slot in getattr(app, 'idea_slots_data', [])):
            return {}
        app.generate_loc_code()
        text = _text(app.txt_loc)
        return {'localisation/japanese/studio_focus_ideas_l_japanese.yml': text} if text.strip() else {}
    collect('翻訳（国家方針・国民精神）', localisation)

    def events():
        editor = getattr(app, 'event_editor', None)
        if editor is None or not editor.events:
            return {}
        script, loc = editor.checked_output(all_events=True)
        stem = editor._stem() if hasattr(editor, '_stem') else 'studio_events'
        return {f'events/{stem}.txt': script, f'localisation/japanese/{stem}_l_japanese.yml': loc}
    collect('イベント', events)

    builders = (('shared_focus_builder', '共有NF'), ('decision_builder', '国家形成・ディシジョン'), ('character_builder', 'キャラクター'), ('advisor_trait_builder', '政治顧問の特性'),
                ('bop_builder', '勢力均衡'), ('scripted_builder', 'Scripted effects / triggers'), ('dynamic_builder', 'ダイナミックモディファイア'), ('super_event_builder', 'スーパーイベント'),
                ('ai_builder', 'AI設定'), ('bookmark_builder', '国家選択画面'))
    for attr, label in builders:
        builder = getattr(app, attr, None)
        if builder is None or not hasattr(builder, 'output'):
            continue
        if attr in ('decision_builder', 'character_builder') and not getattr(builder, 'items', None):
            continue
        if attr in ('bop_builder', 'bookmark_builder') and _untouched_sample(attr, builder):
            continue  # the sample a new project starts with: not written until the user edits it
        collect(label, builder.output)
    # screens added by plugins (export_files): never over a file another screen writes
    host = getattr(app, 'plugin_host', None)
    for label, make in (host.exporters() if host is not None else []):
        made, used = {}, {path.casefold() for path in files}  # Windows ignores case in file names
        collect(f'プラグイン「{label}」', make, made)
        for path, text in made.items():
            if path.casefold() in used:
                problems.append(('エラー', f'プラグイン「{label}」', f'{path} はほかの画面も出力するファイルです。プラグインの出力先の名前を変えてください。'))
                continue
            used.add(path.casefold())
            files[path] = text
    # the NF / national spirit translation screen also lists keys that other screens write themselves
    own = 'localisation/japanese/studio_focus_ideas_l_japanese.yml'
    if own in files:
        key = re.compile(r'^\s+([A-Za-z0-9_.\-]+):')
        elsewhere = {match[1] for path, text in files.items() if path != own and path.endswith('.yml')
                     for match in map(key.match, text.splitlines()) if match}
        files[own] = '\n'.join(line for line in files[own].splitlines() if not (key.match(line) and key.match(line)[1] in elsewhere)) + '\n'
    return files, problems


def _untouched_sample(attr, builder):
    """True while the power balance / bookmark screen still holds the sample of a new project. The sample
    bookmark is the default scenario (default = yes), so writing it unasked would change the game's start screen."""
    try:
        if attr == 'bop_builder':
            from balance_of_power import default_balance
            return builder.snapshot() == default_balance()
        from bookmark_editor import default_bookmark
        return builder.snapshot() == default_bookmark()
    except Exception:  # an unexpected state is exported (and checked) as before
        return False


def tree_tag_problems(app):
    """[(level, label, message)]: the NF tree is for one tag (NF画面「対象国 Tag」) while its focus IDs start with
    the tag of a country made in this project — usually the tag field was left at its default."""
    tag_entry = getattr(app, 'ent_tag', None)
    focuses = getattr(app, 'focuses', None) or []
    if tag_entry is None or not focuses:
        return []
    tree_tag = tag_entry.get().strip().upper()
    tags = set()
    try:
        panel = getattr(app, 'country_slot_panel', None)
        slots = panel.capture() if panel is not None and getattr(panel, 'slots', None) else []
        tags = {str(slot.get('country', {}).get('tag', '')).strip().upper() for slot in slots if isinstance(slot, dict)}
        if not tags and hasattr(app, 'country_entries'):
            tags = {app.country_entries['tag'].get().strip().upper()}
    except Exception:
        return []
    tags.discard('')
    if not tags or tree_tag in tags:
        return []
    ids = [str(nf.get('id', '')) for nf in focuses if isinstance(nf, dict)]
    best = max(tags, key=lambda tag: sum(i.upper().startswith(tag + '_') for i in ids))
    if sum(i.upper().startswith(best + '_') for i in ids) * 2 < len(ids):
        return []
    return [('警告', '国家方針（NF）', f'NFツリーの対象国が {tree_tag or "（空）"} になっています。NFのIDは {best}_ で始まっているので、'
             f'{best} 用なら NF画面の「対象国 Tag」を {best} にしてください（このままでは {best} でこのツリーが使われません）。')]


def stage_project(app, include_mod=True):
    """Write the project into a fresh temporary Mod folder. With `include_mod`, the script / interface /
    localisation text files of the open Mod folder (Modファイル画面) are copied under it first, so references
    to things defined only there are not reported as missing. Returns (folder, extra roots, problems, files)."""
    files, problems = project_files(app)
    base = Path(support.data_dir()) / 'project_check'
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='project_', dir=base))
    extra = []
    mod = getattr(app, 'workspace_root', None)
    if include_mod and mod and Path(mod).is_dir() and (Path(mod) / 'descriptor.mod').is_file():
        mod = Path(mod)
        extra.append(mod)
        for top in ('common', 'events', 'history', 'interface', 'localisation'):
            for path in (mod / top).rglob('*') if (mod / top).is_dir() else []:
                if path.is_file() and path.suffix.lower() in ('.txt', '.yml', '.gfx', '.gui'):
                    target = folder / path.relative_to(mod)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        shutil.copyfile(path, target)
                    except OSError:
                        continue
    name = getattr(app, 'project_path', None)
    (folder / 'descriptor.mod').write_text(f'name="{Path(name).stem if name else "project"}"\nsupported_version="1.*"\n', encoding='utf-8')
    for relative, text in files.items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        core.atomic_write_text(target, text, encoding='utf-8-sig' if target.suffix == '.yml' else 'utf-8')
    builder = getattr(app, 'super_event_builder', None)
    if builder is not None and hasattr(builder, 'binary_output'):
        try:  # otherwise the Mod test reports the super event pictures as missing
            import super_events
            for relative, payload in builder.binary_output().items():
                super_events.write_binary(folder / relative, payload, backup=False)
        except (OSError, ValueError) as exc:
            problems = problems + [('警告', 'スーパーイベント', f'画像・音を用意できません：{exc}')]
    return folder, extra, problems, files


def project_rows(app, problems):
    """The home screen's 「要確認」 (project_problems) plus screens that could not be exported, as result rows."""
    rows = [(level, 'プロジェクト: ' + label, message, '', 0) for level, label, message in problems]
    try:
        rows += [(level, 'プロジェクト: ' + label, message, '', 0) for level, label, message in core.project_problems(app._project_data())]
    except Exception as exc:
        rows.append(('エラー', 'プロジェクト', f'プロジェクトの確認中にエラーが発生しました：{exc}', '', 0))
    return rows


ID_LINE = re.compile(r'^\s*id\s*=\s*"?([A-Za-z0-9_.\-]+)')


def item_at(text, line):
    """ID of the focus / event block that a line of a generated file belongs to (the nearest `id = ...` above)."""
    lines = (text or '').splitlines()[:max(0, line)]
    return next((match[1] for match in map(ID_LINE.match, reversed(lines)) if match), None)


def show_item(app, screen, item):
    """Select the focus / event `item` on its screen; False when there is nothing to select."""
    if not item:
        return False
    if screen == 'focus' and any(nf.get('id') == item for nf in app.focuses):
        app.load_selected_to_form(item, confirm=False)
        return True
    editor = getattr(app, 'event_editor', None)
    if screen == 'events' and editor is not None and hasattr(editor, 'select_event'):
        return bool(editor.select_event(item))
    return False


def screen_for_label(label):
    """Screen key for a 「要確認」 label (same words as the home screen uses)."""
    from hoi4modstudio_remake import PAGE_FOR_TARGET
    text = re.sub(r'^プロジェクト: ', '', label or '')
    return next((key for word, key in PAGE_FOR_TARGET if word in text), None)


def label_item(app, label):
    """(screen, item) for a 「要確認」 label that names a focus or an event directly (e.g. `MY_focus_001` or `x.1 / 選択肢`)."""
    text = re.sub(r'^プロジェクト: ', '', label or '').split(' / ')[0].strip()
    if any(nf.get('id') == text for nf in app.focuses):
        return 'focus', text
    editor = getattr(app, 'event_editor', None)
    if editor is not None and any(row.get('id') == text for row in getattr(editor, 'events', [])):
        return 'events', text
    return None, None
