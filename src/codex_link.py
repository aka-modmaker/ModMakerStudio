"""Register Mod Maker Studio's MCP server with Codex (ChatGPT) in ~/.codex/config.toml."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

SERVER = 'mod-maker-studio'
HEADER = f'[mcp_servers.{SERVER}]'
# A one-file EXE needs a few seconds to unpack before it answers; Codex waits 10 s by default.
STARTUP_TIMEOUT = 60
# export_mod waits up to 10 minutes for the user's answer in the app; Codex gives up after 60 s by default.
TOOL_TIMEOUT = 660


def config_path() -> Path:
    home = os.environ.get('CODEX_HOME')
    return Path(home) / 'config.toml' if home else Path.home() / '.codex' / 'config.toml'


def _toml_string(text: str) -> str:
    if "'" not in text and '\n' not in text:
        return f"'{text}'"  # literal string: Windows backslashes need no escaping
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def server_block(program: str, args) -> str:
    return '\n'.join([HEADER, f'command = {_toml_string(program)}',
                      'args = [' + ', '.join(_toml_string(a) for a in args) + ']',
                      f'startup_timeout_sec = {STARTUP_TIMEOUT}', f'tool_timeout_sec = {TOOL_TIMEOUT}', ''])


def add_command(program: str, args) -> str:
    parts = [program, *args]
    return f'codex mcp add {SERVER} -- ' + ' '.join(f'"{p}"' if ' ' in p else p for p in parts)


def _without_server(text: str) -> str:
    """Remove our table (and its sub-tables such as .env) and nothing else."""
    kept, skipping = [], False
    for line in text.splitlines(keepends=True):
        head = line.strip()
        if head.startswith('['):
            name = head.strip('[]').strip()
            skipping = name == f'mcp_servers.{SERVER}' or name.startswith(f'mcp_servers.{SERVER}.')
        if not skipping:
            kept.append(line)
    return ''.join(kept)


def registered_command(path: Path | None = None) -> str | None:
    path = path or config_path()
    try:
        text = path.read_text(encoding='utf-8-sig')
    except OSError:
        return None
    inside = False
    for line in text.splitlines():
        head = line.strip()
        if head.startswith('['):
            inside = head == HEADER
        elif inside and head.startswith('command'):
            value = head.split('=', 1)[1].strip()
            return value[1:-1] if len(value) >= 2 and value[0] in '\'"' else value
    return None


def registered_block(path: Path | None = None) -> str:
    """Text of our table (empty when not registered)."""
    path = path or config_path()
    try:
        text = path.read_text(encoding='utf-8-sig')
    except OSError:
        return ''
    lines, inside = [], False
    for line in text.splitlines():
        head = line.strip()
        if head.startswith('['):
            inside = head == HEADER
        if inside:
            lines.append(line)
    return '\n'.join(lines)


def register(program: str, args, path: Path | None = None) -> Path:
    """Add or replace our entry, keeping every other setting; the old file is kept as a backup."""
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = path.read_bytes() if path.exists() else b''
    original = raw.decode('utf-8-sig').replace('\r\n', '\n')
    if raw:
        shutil.copy2(path, path.with_name(path.name + '.bak-modmakerstudio'))
    rest = _without_server(original).rstrip('\n')
    newline = '\r\n' if b'\r\n' in raw else '\n'
    text = (rest + '\n\n' if rest else '') + server_block(program, args)
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8', newline=newline) as out:
        out.write(text)
    os.replace(tmp, path)
    return path
