"""Mod Maker Studio ランチャー.

GitHub の Release に置かれた最新の ModMakerStudio_<版>.exe を確かめ、
新しければダウンロードしてから起動する。ネットに繋がらないときは手元の版を起動する。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

APP_NAME = 'Mod Maker Studio'
ASSET_RE = re.compile(r'^ModMakerStudio_(\d+(?:\.\d+)*)\.exe$', re.IGNORECASE)
# 更新元の GitHub リポジトリ（"持ち主/名前"）。launcher_config.json の "repo" で上書きできる。
DEFAULT_REPO = 'aka-modmaker/ModMakerStudio'
API_BASE = os.environ.get('MMS_LAUNCHER_API', 'https://api.github.com')
HOME = Path(os.environ.get('MMS_LAUNCHER_HOME') or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'ModMakerStudio')
APP_DIR = HOME / 'app'
STATE_FILE = HOME / 'installed.json'
# The app reads this to start the launcher when it finds a newer version.
LAUNCHER_FILE = HOME / 'launcher.json'
LAUNCHER_ASSET = 'ModMakerStudio_Launcher.exe'


def launcher_folder():
    return Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent


def version_key(text):
    return tuple(int(part) for part in re.findall(r'\d+', text or ''))


def load_config():
    config = {'repo': DEFAULT_REPO}
    path = launcher_folder() / 'launcher_config.json'
    try:
        config.update(json.loads(path.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        pass
    return config


def load_state():
    try:
        state = json.loads(STATE_FILE.read_text(encoding='utf-8'))
        if (APP_DIR / state['file']).is_file():
            return state
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def save_state(version, file_name):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps({'version': version, 'file': file_name}, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, STATE_FILE)


def adopt_local_copy():
    """まだ何も入っていなければ、ランチャーと同じフォルダーにある最新の EXE を取り込む."""
    found = []
    for path in launcher_folder().glob('ModMakerStudio_*.exe'):
        match = ASSET_RE.match(path.name)
        if match:
            found.append((version_key(match[1]), match[1], path))
    if not found:
        return None
    _, version, source = max(found)
    APP_DIR.mkdir(parents=True, exist_ok=True)
    target = APP_DIR / source.name
    tmp = target.with_suffix('.part')
    shutil.copy2(source, tmp)
    os.replace(tmp, target)
    save_state(version, target.name)
    return load_state()


def fetch_latest(repo):
    request = urllib.request.Request(f'{API_BASE}/repos/{repo}/releases/latest',
                                     headers={'User-Agent': 'ModMakerStudio-Launcher', 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(request, timeout=10) as response:
        release = json.load(response)
    launcher = next(({'name': a['name'], 'url': a['browser_download_url'], 'size': a.get('size'), 'digest': a.get('digest') or ''}
                     for a in release.get('assets', []) if a.get('name', '').lower() == LAUNCHER_ASSET.lower()), None)
    for asset in release.get('assets', []):
        match = ASSET_RE.match(asset.get('name', ''))
        if match:
            return {'version': match[1], 'name': asset['name'], 'url': asset['browser_download_url'],
                    'size': asset.get('size'), 'digest': asset.get('digest') or '', 'notes': release.get('body') or '',
                    'launcher': launcher}
    raise RuntimeError('Release に ModMakerStudio_<版>.exe が見つかりません')


# --- Updating the launcher itself ---------------------------------------------------------------

def own_exe():
    """Path of the running launcher EXE, or None when run from source."""
    return Path(sys.executable) if getattr(sys, 'frozen', False) else None


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def launcher_needs_update(asset, exe=None):
    """True when GitHub's launcher differs from this one (compared by SHA-256)."""
    exe = exe or own_exe()
    expected = (asset or {}).get('digest', '')
    if not exe or not expected.startswith('sha256:'):
        return False
    try:
        return file_digest(exe) != expected[7:].lower()
    except OSError:
        return False


def remember_launcher(exe=None):
    exe = exe or own_exe()
    if not exe:
        return
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        tmp = LAUNCHER_FILE.with_suffix('.tmp')
        tmp.write_text(json.dumps({'path': str(exe)}, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, LAUNCHER_FILE)
    except OSError:
        pass


def clean_old_launcher(exe=None):
    exe = exe or own_exe()
    if exe:
        old = exe.with_name(exe.name + '.old')
        try:
            if old.exists():
                old.unlink()
        except OSError:
            pass  # still running: removed next time


def replace_launcher(asset, progress, exe=None):
    """Download the new launcher next to this one and swap it in. A running EXE can be renamed (not
    overwritten) on Windows, so the old one becomes <name>.old and is deleted on the next start."""
    exe = exe or own_exe()
    new = exe.with_name(exe.name + '.new')
    digest = hashlib.sha256()
    done = 0
    request = urllib.request.Request(asset['url'], headers={'User-Agent': 'ModMakerStudio-Launcher'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response, open(new, 'wb') as out:
            total = asset.get('size') or int(response.headers.get('Content-Length') or 0)
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk); digest.update(chunk); done += len(chunk)
                progress(done, total)
        if asset.get('size') and done != asset['size']:
            raise RuntimeError(f'ダウンロードが途中で切れました（{done}/{asset["size"]} バイト）')
        expected = asset.get('digest', '')
        if expected.startswith('sha256:') and expected[7:].lower() != digest.hexdigest():
            raise RuntimeError('ダウンロードしたランチャーが壊れています（ハッシュ不一致）')
        old = exe.with_name(exe.name + '.old')
        if old.exists():
            old.unlink()
        os.replace(exe, old)
        try:
            os.replace(new, exe)
        except OSError:
            os.replace(old, exe)  # put the working launcher back
            raise
    finally:
        if new.exists():
            try:
                new.unlink()
            except OSError:
                pass
    return exe


def release_notes(repo, local_version, latest=None):
    """Notes of every public release newer than the local version, newest first: [(version, text)].
    Falls back to the latest release's own notes when the list cannot be read."""
    notes = []
    try:
        request = urllib.request.Request(f'{API_BASE}/repos/{repo}/releases?per_page=30',
                                         headers={'User-Agent': 'ModMakerStudio-Launcher', 'Accept': 'application/vnd.github+json'})
        with urllib.request.urlopen(request, timeout=10) as response:
            releases = json.load(response)
        for release in releases:
            if release.get('draft') or release.get('prerelease'):
                continue
            version = next((m[1] for m in (ASSET_RE.match(a.get('name', '')) for a in release.get('assets', [])) if m), None)
            if version and version_key(version) > version_key(local_version):
                notes.append((version, (release.get('body') or '').strip()))
    except (OSError, ValueError, TypeError, AttributeError):
        notes = []
    if not notes and latest:
        notes = [(latest['version'], latest.get('notes', '').strip())]
    notes.sort(key=lambda item: version_key(item[0]), reverse=True)
    return notes


def notes_text(notes):
    return '\n\n'.join(f'■ {version}\n{text or "（説明なし）"}' for version, text in notes)


def download(asset, progress):
    """一時ファイルに落とし、大きさとハッシュを確かめてから本物の名前に置き換える."""
    APP_DIR.mkdir(parents=True, exist_ok=True)
    target = APP_DIR / asset['name']
    tmp = target.with_suffix('.part')
    digest = hashlib.sha256()
    done = 0
    request = urllib.request.Request(asset['url'], headers={'User-Agent': 'ModMakerStudio-Launcher'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response, open(tmp, 'wb') as out:
            total = asset.get('size') or int(response.headers.get('Content-Length') or 0)
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(done, total)
        if asset.get('size') and done != asset['size']:
            raise RuntimeError(f'ダウンロードが途中で切れました（{done}/{asset["size"]} バイト）')
        expected = asset.get('digest', '')
        if expected.startswith('sha256:') and expected[7:].lower() != digest.hexdigest():
            raise RuntimeError('ダウンロードしたファイルが壊れています（ハッシュ不一致）')
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink()
    save_state(asset['version'], target.name)
    return load_state()


def run_app(state):
    subprocess.Popen([str(APP_DIR / state['file'])], cwd=str(APP_DIR), close_fds=True)


class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f'{APP_NAME} ランチャー')
        self.resizable(False, False)
        self.config_data = load_config()
        self.state_data = load_state() or adopt_local_copy()
        self.latest = None
        self.must_update = False
        clean_old_launcher(); remember_launcher()

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text=APP_NAME, font=('Yu Gothic UI', 16, 'bold')).pack(anchor='w')
        self.local_var = tk.StringVar()
        self.status_var = tk.StringVar(value='更新を確認しています…')
        ttk.Label(frame, textvariable=self.local_var).pack(anchor='w', pady=(8, 0))
        ttk.Label(frame, textvariable=self.status_var, wraplength=360).pack(anchor='w', pady=(4, 8))
        # What changed in the newer versions; packed only when an update is available.
        self.notes_frame = ttk.LabelFrame(frame, text='更新内容', padding=6)
        self.notes_box = tk.Text(self.notes_frame, width=52, height=10, wrap='char', font=('Yu Gothic UI', 9), relief='flat')
        notes_scroll = ttk.Scrollbar(self.notes_frame, orient='vertical', command=self.notes_box.yview)
        self.notes_box.configure(yscrollcommand=notes_scroll.set, state='disabled')
        self.notes_box.pack(side='left', fill='both', expand=True)
        notes_scroll.pack(side='right', fill='y')
        self.progress = ttk.Progressbar(frame, length=360, mode='determinate')
        self.progress.pack(fill='x')
        buttons = ttk.Frame(frame)
        buttons.pack(fill='x', pady=(12, 0))
        self.update_button = ttk.Button(buttons, text='更新して起動', command=self.update_and_run, state='disabled')
        self.update_button.pack(side='left')
        self.run_button = ttk.Button(buttons, text='起動', command=self.run_current)
        self.run_button.pack(side='right')
        self.show_local()
        threading.Thread(target=self.check, daemon=True).start()

    def show_local(self):
        version = self.state_data['version'] if self.state_data else 'なし'
        self.local_var.set(f'手元の版：{version}')
        self.run_button.config(state='normal' if self.state_data else 'disabled')

    def check(self):
        repo = self.config_data.get('repo', '').strip()
        if not repo:
            self.after(0, self.status_var.set, '更新元（GitHub）がまだ設定されていません。手元の版を起動できます。')
            return
        try:
            latest = fetch_latest(repo)
        except Exception as error:  # ネット不調でも手元の版は使えるようにする
            self.after(0, self.status_var.set, f'更新を確認できませんでした（{error}）。手元の版を起動できます。')
            return
        if launcher_needs_update(latest.get('launcher')):
            self.after(0, self.update_launcher, latest['launcher'])
            return
        local = self.state_data['version'] if self.state_data else ''
        notes = release_notes(repo, local, latest) if version_key(latest['version']) > version_key(local) else []
        self.after(0, self.show_latest, latest, notes)

    def update_launcher(self, asset):
        self.status_var.set('ランチャーの新しい版があります。ランチャーを更新しています…')
        self.update_button.config(state='disabled'); self.run_button.config(state='disabled')

        def work():
            try:
                exe = replace_launcher(asset, self.set_progress)
            except Exception as error:
                self.after(0, self.launcher_update_failed, error)
                return
            self.after(0, self.restart_launcher, exe)
        threading.Thread(target=work, daemon=True).start()

    def launcher_update_failed(self, error):
        self.status_var.set(f'ランチャーを更新できませんでした（{error}）。このまま本体の更新を確認します。')
        self.run_button.config(state='normal' if self.state_data else 'disabled')
        threading.Thread(target=self.check_app_only, daemon=True).start()

    def check_app_only(self):
        try:
            latest = fetch_latest(self.config_data.get('repo', '').strip())
        except Exception as error:
            self.after(0, self.status_var.set, f'更新を確認できませんでした（{error}）。手元の版を起動できます。')
            return
        local = self.state_data['version'] if self.state_data else ''
        notes = release_notes(self.config_data.get('repo', '').strip(), local, latest) if version_key(latest['version']) > version_key(local) else []
        self.after(0, self.show_latest, latest, notes)

    def restart_launcher(self, exe):
        try:
            subprocess.Popen([str(exe)], cwd=str(exe.parent), close_fds=True)
        except OSError as error:
            messagebox.showerror(APP_NAME, f'新しいランチャーを起動できませんでした：{error}\nもう一度ランチャーを開いてください。')
        self.destroy()

    def show_latest(self, latest, notes=()):
        self.latest = latest
        local = self.state_data['version'] if self.state_data else ''
        if version_key(latest['version']) > version_key(local):
            self.status_var.set(f'新しい版 {latest["version"]} があります。「更新して起動」を押してください（古い版のままでは起動できません）。')
            self.update_button.config(state='normal')
            self.must_update = bool(self.state_data)
            self.run_button.config(state='disabled')
            if notes:
                self.notes_box.configure(state='normal')
                self.notes_box.delete('1.0', 'end')
                self.notes_box.insert('1.0', notes_text(notes))
                self.notes_box.configure(state='disabled')
                self.notes_frame.pack(fill='both', expand=True, pady=(0, 8), before=self.progress)
        else:
            self.status_var.set('最新の版です。')

    def set_progress(self, done, total):
        def apply():
            self.progress.config(maximum=total or 1, value=done)
            if total:
                self.status_var.set(f'ダウンロード中… {done * 100 // total}%')
        self.after(0, apply)

    def update_and_run(self):
        self.update_button.config(state='disabled')
        self.run_button.config(state='disabled')

        def work():
            try:
                state = download(self.latest, self.set_progress)
            except Exception as error:
                self.after(0, self.update_failed, error)
                return
            self.after(0, self.updated, state)
        threading.Thread(target=work, daemon=True).start()

    def update_failed(self, error):
        self.status_var.set(f'更新できませんでした（{error}）。もう一度「更新して起動」を押してください。')
        self.update_button.config(state='normal')
        self.show_local()
        if self.must_update:
            self.run_button.config(state='disabled')

    def updated(self, state):
        self.state_data = state
        self.must_update = False
        self.show_local()
        self.run_current()

    def run_current(self):
        if not self.state_data:
            messagebox.showinfo(APP_NAME, '起動できる版がまだありません。')
            return
        if self.must_update:
            messagebox.showinfo(APP_NAME, '新しい版があります。「更新して起動」を押してください。')
            return
        try:
            run_app(self.state_data)
        except OSError as error:
            messagebox.showerror(APP_NAME, f'起動できませんでした：{error}')
            return
        self.destroy()


if __name__ == '__main__':
    Launcher().mainloop()
