"""运行路径：开发目录与 PyInstaller 打包后（frozen）行为一致。"""
from __future__ import annotations

import sys
from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _PKG_DIR.parent


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """可执行文件所在目录（用户可写：data、宏库等落在此目录下）。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return _REPO_ROOT


def data_dir() -> Path:
    return bundle_dir() / "data"


def docs_readme_path() -> Path:
    """说明文档；打包时用 --add-data 放进 _MEIPASS/docs。"""
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", bundle_dir()))
        return base / "docs" / "说明.md"
    return _REPO_ROOT / "docs" / "说明.md"


def app_icon_path() -> Path | None:
    """应用图标 keyflow.ico；打包时把 assets 目录打进 _MEIPASS/assets。"""
    if is_frozen():
        p = Path(getattr(sys, "_MEIPASS", bundle_dir())) / "assets" / "keyflow.ico"
    else:
        p = _REPO_ROOT / "assets" / "keyflow.ico"
    return p if p.exists() else None
