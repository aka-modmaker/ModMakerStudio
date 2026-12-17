"""A fixed starting point for Claude / Codex, so their registration survives app updates.

The launcher installs each version as ModMakerStudio_<version>.exe, so the EXE path changes on every
update. Claude and Codex are therefore registered with ``cmd /d /c <data folder>\\mcp.cmd`` instead, and
every start of the app points mcp.cmd at the newest EXE it has seen (an older copy never takes it back).
"""
from __future__ import annotations

import ctypes
import json
import os
import re
from pathlib import Path

import remake_support as support

SHIM_NAME = 'mcp.cmd'
RECORD_NAME = 'mcp_shim.json'


def shim_path() -> Path:
    return support.data_dir() / SHIM_NAME


def registration():
    """Program and arguments to give Claude / Codex."""
    return 'cmd', ['/d', '/c', str(shim_path())]


def _version_key(text):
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


def _short_path(path: str) -> str:
    """8.3 name for a path cmd cannot read in its code page (e.g. some user names)."""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer)):
            return buffer.value
    except (AttributeError, OSError):
        pass
    return path


def _encode(text: str) -> bytes:
    try:
        return text.encode('oem')
    except (LookupError, UnicodeEncodeError):
        return text.encode('utf-8')


def _line(command) -> str:
    parts = []
    for part in command:
        part = str(part)
        try:
            part.encode('oem')
        except LookupError:
            pass
        except UnicodeEncodeError:
            part = _short_path(part)
        parts.append(f'"{part}"')
    return ' '.join(parts)


def read_record():
    try:
        record = json.loads((support.data_dir() / RECORD_NAME).read_text(encoding='utf-8'))
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def update(command, version, force=False) -> bool:
    """Point mcp.cmd at ``command`` (program + arguments before --mcp) unless a newer version owns it.
    Returns True when the file was written."""
    record = read_record()
    current = record.get('command') or []
    still_there = bool(current) and Path(str(current[0])).is_file()
    if not force and still_there and _version_key(record.get('version')) > _version_key(version):
        return False
    if not force and record.get('version') == version and current == list(map(str, command)) and shim_path().is_file():
        return False
    # The whole body is one parenthesised block: cmd reads it before running anything, so rewriting the
    # file while an older copy is still running cannot make that copy execute half a line afterwards.
    body = '@echo off\r\n(\r\n' + _line(command) + ' --mcp %*\r\nexit /b\r\n)\r\n'
    target = shim_path()
    tmp = target.with_name(target.name + '.tmp')
    tmp.write_bytes(_encode(body))
    os.replace(tmp, target)
    record_tmp = support.data_dir() / (RECORD_NAME + '.tmp')
    record_tmp.write_text(json.dumps({'version': version, 'command': list(map(str, command))}, ensure_ascii=False), encoding='utf-8')
    os.replace(record_tmp, support.data_dir() / RECORD_NAME)
    return True


def is_registration(command: str | None, text: str = '') -> bool:
    """Whether a registered command (and the text around it) uses this shim."""
    if not command:
        return False
    name = os.path.basename(command).lower()
    return name in ('cmd', 'cmd.exe') and SHIM_NAME in text.lower()
