# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
base = Path(SPECPATH)
a = Analysis(
    [str(base / 'remake_entry.py')],
    pathex=[str(base)],
    binaries=[],
    datas=[(str(base / 'app_icon.ico'), '.'), (str(base / 'super_event_assets'), 'super_event_assets'), (str(base / 'sample_plugins'), 'sample_plugins')],
    hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='ModMakerStudio', debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False, console=False, disable_windowed_traceback=False,
    icon=str(base / 'app_icon.ico'))
