# -*- mode: python ; coding: utf-8 -*-

import os


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('resources', 'resources')],
    hiddenimports=['serial.tools.list_ports_windows'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['scripts/pyi_rth_qt_dll_dirs.py'],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# The build host contains Poppler's version-suffixed ICU DLLs. They share the
# name Qt imports, but do not export the unversioned symbols expected by Qt;
# keep the Windows-provided ICU instead of bundling this unrelated copy.
_incompatible_icu_dlls = {"icuuc.dll", "icudt78.dll"}
a.binaries = [
    entry for entry in a.binaries
    if os.path.basename(entry[0]).lower() not in _incompatible_icu_dlls
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EmbeddedSerialStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='resources/version_info.txt',
    icon=['resources/app.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EmbeddedSerialStudio',
)
