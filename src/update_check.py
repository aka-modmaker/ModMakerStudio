"""Checks GitHub for a newer version, and counts users once per PC.

Both only make ordinary requests to GitHub (the same kind the launcher makes to look for updates);
no name, file or PC information is sent.

Counting: the first start on a PC downloads a tiny file from the ``usage-counter`` release once, and
GitHub's download count of that file is the number of people who have used the app.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

import remake_support as support

REPO = 'aka-modmaker/ModMakerStudio'
API = os.environ.get('MMS_LAUNCHER_API', 'https://api.github.com')
RELEASES_PAGE = f'https://github.com/{REPO}/releases/latest'
COUNTER_URL = os.environ.get('MMS_COUNTER_URL', f'https://github.com/{REPO}/releases/download/usage-counter/counter.txt')
COUNTED_FILE = 'usage_counted.json'
USER_AGENT = 'ModMakerStudio'


def network_allowed() -> bool:
    """Self-tests and offline use set MMS_NO_NETWORK=1."""
    return os.environ.get('MMS_NO_NETWORK') != '1'


def version_key(text):
    """Sort key of a version: 1.3 < 1.3.1β < 1.3.1β2 < 1.3.1 < 1.3.2. A test version (β, beta, b…) comes before the
    release of the same number; missing parts count as 0 (1.3 == 1.3.0)."""
    match = re.match(r'\s*[vV]?(\d+(?:\.\d+)*)(.*)$', text or '')
    if not match:
        return ()
    numbers = [int(part) for part in match[1].split('.')]
    numbers += [0] * (3 - len(numbers))
    while len(numbers) > 3 and numbers[-1] == 0:
        numbers.pop()
    rest = match[2].strip()
    if not rest:
        return (*numbers, 1, 0)
    count = re.findall(r'\d+', rest)
    return (*numbers, 0, int(count[0]) if count else 1)


def latest_release(timeout=8):
    """{'version', 'notes', 'url'} of the newest public release (raises on network errors)."""
    request = urllib.request.Request(f'{API}/repos/{REPO}/releases/latest',
                                     headers={'User-Agent': USER_AGENT, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        release = json.load(response)
    version = (release.get('tag_name') or '').lstrip('vV')
    for asset in release.get('assets', []):
        match = re.match(r'^ModMakerStudio_(\d+(?:\.\d+)*)\.exe$', asset.get('name', ''), re.IGNORECASE)
        if match:
            version = match[1]
            break
    return dict(version=version, notes=release.get('body') or '', url=release.get('html_url') or RELEASES_PAGE)


def newer_release(current, timeout=8):
    """The latest release when it is newer than ``current``, else None."""
    release = latest_release(timeout)
    return release if version_key(release['version']) > version_key(current) else None


def launcher_path():
    """The launcher EXE that installed this app (it records itself in launcher.json), or None."""
    try:
        path = json.loads((support.data_dir() / 'launcher.json').read_text(encoding='utf-8')).get('path', '')
    except (OSError, ValueError, AttributeError):
        return None
    return path if path and os.path.isfile(path) else None


def startup_block(current, timeout=4):
    """The newer release when this version must not start any more; None when it may start
    (no newer version, or GitHub could not be reached: offline use stays possible)."""
    if not network_allowed():
        return None
    try:
        return newer_release(current, timeout)
    except Exception:
        return None


def show_block_dialog(release, current):
    """A small window that explains why the app does not start and offers the ways to update. Returns the choice."""
    import subprocess
    import tkinter as tk
    import webbrowser
    from tkinter import ttk
    root = tk.Tk(); root.title('Mod Maker Studio'); root.resizable(False, False)
    choice = {'value': 'close'}
    frame = ttk.Frame(root, padding=18); frame.pack()
    ttk.Label(frame, text=f'新しい版 {release["version"]} が公開されています', font=('Yu Gothic UI', 13, 'bold')).pack(anchor='w')
    ttk.Label(frame, wraplength=420, justify='left',
              text=f'いまの版（{current}）は起動できません。新しい版に更新してから使ってください。\n'
                   'ランチャーがあれば「ランチャーで更新」を押すと、そのまま更新できます。').pack(anchor='w', pady=(6, 12))
    launcher = launcher_path()
    buttons = ttk.Frame(frame); buttons.pack(fill='x')

    def finish(value):
        choice['value'] = value
        try:
            if value == 'launcher':
                subprocess.Popen([launcher], cwd=os.path.dirname(launcher), close_fds=True)
            elif value == 'page':
                webbrowser.open(release.get('url') or RELEASES_PAGE)
        finally:
            root.destroy()
    if launcher:
        ttk.Button(buttons, text='ランチャーで更新', command=lambda: finish('launcher')).pack(side='left')
    ttk.Button(buttons, text='公開ページを開く', command=lambda: finish('page')).pack(side='left', padx=6)
    ttk.Button(buttons, text='閉じる', command=lambda: finish('close')).pack(side='right')
    root.protocol('WM_DELETE_WINDOW', lambda: finish('close'))
    root.mainloop()
    return choice['value']


def already_counted() -> bool:
    return (support.data_dir() / COUNTED_FILE).is_file()


def count_user_once(timeout=8) -> bool:
    """Download the counter file once per PC. Returns True when this call counted the user."""
    if already_counted() or not network_allowed():
        return False
    request = urllib.request.Request(COUNTER_URL, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read(64)
    except (OSError, ValueError):
        return False  # try again on the next start
    path = support.data_dir() / COUNTED_FILE
    path.write_text(json.dumps({'counted': True}), encoding='utf-8')
    return True
