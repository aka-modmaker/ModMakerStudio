"""Per-user settings, recent projects, crash recovery files and the error log."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import json
import os
import sys
import traceback

APP_FOLDER = 'ModMakerStudio'
RECENT_LIMIT = 8
RECOVERY_FORMAT = 'hoi4-mod-studio-recovery-v1'


def data_dir():
    """Folder for settings, recovery files and logs. HOI4MS_REMAKE_HOME overrides it (tests)."""
    override = os.environ.get('HOI4MS_REMAKE_HOME')
    if override:
        folder = Path(override)
    else:
        base = os.environ.get('LOCALAPPDATA') or os.environ.get('APPDATA')
        folder = (Path(base) if base else Path.home() / '.local' / 'share') / APP_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _write_json(path, data):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, path)


def load_settings():
    try:
        data = json.loads((data_dir() / 'settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(settings):
    try:
        _write_json(data_dir() / 'settings.json', settings)
        return True
    except OSError:
        return False


def remember_recent(settings, path):
    path = str(Path(path).resolve())
    recent = [row for row in settings.get('recent_projects', []) if isinstance(row, str) and os.path.normcase(row) != os.path.normcase(path)]
    settings['recent_projects'] = [path, *recent][:RECENT_LIMIT]
    return settings['recent_projects']


def forget_recent(settings, path):
    settings['recent_projects'] = [row for row in settings.get('recent_projects', []) if isinstance(row, str) and os.path.normcase(row) != os.path.normcase(str(path))]
    return settings['recent_projects']


def process_running(pid):
    if pid == os.getpid():
        return True
    if pid <= 0:
        return False
    if sys.platform == 'win32':
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def recovery_path(pid=None):
    return data_dir() / f'recovery-{os.getpid() if pid is None else pid}.json'


def write_recovery(project, project_path):
    """Store an unsaved project. The file is an ordinary project plus a _recovery header."""
    data = dict(project)
    data['_recovery'] = {'format': RECOVERY_FORMAT, 'pid': os.getpid(), 'project_path': project_path or '',
                         'saved_at': datetime.now().isoformat(timespec='seconds')}
    _write_json(recovery_path(), data)


def discard_recovery(path=None):
    try:
        Path(path or recovery_path()).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def orphaned_recoveries():
    """Recovery files left by instances that are no longer running, newest first."""
    rows = []
    for path in data_dir().glob('recovery-*.json'):
        try:
            pid = int(path.stem.split('-', 1)[1])
        except ValueError:
            continue
        if process_running(pid):
            continue
        try:
            header = json.loads(path.read_text(encoding='utf-8')).get('_recovery', {})
        except (OSError, ValueError, AttributeError):
            header = {}
        if header.get('format') != RECOVERY_FORMAT:
            continue
        rows.append({'file': path, 'project_path': header.get('project_path', ''), 'saved_at': header.get('saved_at', '')})
    rows.sort(key=lambda row: row['saved_at'], reverse=True)
    return rows


def log_path():
    return data_dir() / 'error.log'


def log_exception(exc_type, value, tb, context=''):
    """Append a traceback to error.log and return the text. Never raises."""
    text = ''.join(traceback.format_exception(exc_type, value, tb))
    try:
        path = log_path()
        if path.is_file() and path.stat().st_size > 1_000_000:
            os.replace(path, path.with_name('error.old.log'))
        with path.open('a', encoding='utf-8') as stream:
            stream.write(f"--- {datetime.now().isoformat(timespec='seconds')} {context}\n{text}\n")
    except OSError:
        pass
    return text
