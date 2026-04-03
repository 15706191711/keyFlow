# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller：生成目录版 KeyFlow（console=False，data 写在 exe 同目录 \\data）。"""
from __future__ import annotations

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

block_cipher = None

_root = Path(SPECPATH).resolve()
_qta_datas, _qta_binaries, _qta_hidden = collect_all("qtawesome")

a = Analysis(
    [str(_root / "main.py")],
    pathex=[str(_root)],
    binaries=list(_qta_binaries),
    datas=[
        (str(_root / "docs"), "docs"),
        (str(_root / "assets"), "assets"),
    ] + list(_qta_datas),
    hiddenimports=list(_qta_hidden) + ["keyboard"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KeyFlow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(_root / "assets" / "keyflow.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="KeyFlow",
)
