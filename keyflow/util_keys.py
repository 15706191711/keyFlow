from __future__ import annotations

import sys
from typing import Any, Iterable


_MODIFIER_ORDER = ["ctrl", "alt", "shift", "windows"]
_MODIFIER_CANONICAL = frozenset(_MODIFIER_ORDER)
# 供录制/录入判断「修饰键」；和弦在单字母组合时可在该键 keyup 立即落定
MODIFIER_KEY_NAMES = _MODIFIER_CANONICAL


def normalize_key_name(name: str) -> str:
    """
    Normalize keyboard-library key names to a format accepted by `keyboard.send()`.
    """
    n = (name or "").strip().lower()
    if n in ("control", "left ctrl", "right ctrl"):
        return "ctrl"
    if n in ("alt", "left alt", "right alt"):
        return "alt"
    if n in ("shift", "left shift", "right shift"):
        return "shift"
    if n in ("win", "windows", "left windows", "right windows", "left win", "right win"):
        return "windows"
    # keyboard often reports function keys like 'f9' already in lowercase
    return n


def physical_modifiers_win32() -> set[str]:
    """
    用 GetAsyncKeyState 读修饰键（含左/右 Alt、Ctrl、Shift），与 keyboard 库内部表无关。
    在「按住 Alt、第一下 Q 已识别、第二下 Q」时，库内 _pressed_events 常错，只信 OS 状态才稳。
    """
    if sys.platform != "win32":
        return set()
    out: set[str] = set()
    try:
        import ctypes

        u32 = ctypes.windll.user32
        if any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0xA0, 0xA1)):
            out.add("shift")
        if any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x11, 0xA2, 0xA3)):
            out.add("ctrl")
        if any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x12, 0xA4, 0xA5)):
            out.add("alt")
        if any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x5B, 0x5C)):
            out.add("windows")
    except Exception:
        return set()
    return out


def merge_pressed_modifiers_into(pending: set[str], keyboard_mod: Any) -> None:
    """
    并入当前仍按下的修饰键。
    - Windows：只用 physical_modifiers_win32()，不用 keyboard 库（避免 Alt 菜单、第二下字母时状态错乱）。
    - 其它平台：仍用 keyboard 的 _pressed_events + is_pressed。
    """
    if sys.platform == "win32":
        pending.update(physical_modifiers_win32())
        return

    merged: set[str] = set()
    pe = getattr(keyboard_mod, "_pressed_events", None)
    lock = getattr(keyboard_mod, "_pressed_events_lock", None)
    if pe is not None and lock is not None and hasattr(pe, "values"):
        try:
            with lock:
                snap = list(pe.values())
        except Exception:
            snap = []
        else:
            for ev in snap:
                raw = getattr(ev, "name", None) or ""
                n = normalize_key_name(str(raw))
                if n in _MODIFIER_CANONICAL:
                    merged.add(n)
                ls = str(raw).strip().lower()
                if "alt gr" in ls:
                    merged.add("alt")

    for m in _MODIFIER_ORDER:
        try:
            if keyboard_mod.is_pressed(m):
                merged.add(m)
        except Exception:
            pass
    pending.update(merged)


def build_combo(keys: Iterable[str]) -> str:
    """
    Build a deterministic combo string like `ctrl+shift+m`.
    """
    normalized = {normalize_key_name(k) for k in keys if normalize_key_name(k)}
    if not normalized:
        return ""

    mods = [k for k in _MODIFIER_ORDER if k in normalized]
    others = sorted(k for k in normalized if k not in set(mods))
    ordered = mods + others
    return "+".join(ordered)


def normalize_hotkey(hotkey: str) -> str:
    # keyboard uses `ctrl+shift+m` style and accepts `f9`, `alt+q`, etc.
    parts = [normalize_key_name(p) for p in hotkey.replace(" ", "").split("+") if p]
    return "+".join(parts)


_SPECIAL_KEYS: dict[str, str] = {
    "tab": "Tab",
    "space": "空格",
    "enter": "Enter",
    "return": "Enter",
    "esc": "Esc",
    "escape": "Esc",
    "backspace": "Backspace",
    "delete": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "page up": "Page Up",
    "page down": "Page Down",
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
    # 部分键盘库名称
    "pageup": "Page Up",
    "pagedown": "Page Down",
}


def combo_pretty(combo: str) -> str:
    """
    将内部存储的 chord（如 ctrl+tab）格式化为界面展示：Ctrl + Tab
    """
    if not combo:
        return ""
    parts = [normalize_key_name(p) for p in combo.strip().lower().replace(" ", "").split("+") if p]
    out: list[str] = []
    for p in parts:
        if p == "ctrl":
            out.append("Ctrl")
        elif p == "shift":
            out.append("Shift")
        elif p == "alt":
            out.append("Alt")
        elif p == "windows":
            out.append("Win")
        elif p.startswith("f") and len(p) > 1 and p[1:].isdigit():
            out.append(p.upper())
        elif len(p) == 1:
            out.append(p.upper())
        elif p in _SPECIAL_KEYS:
            out.append(_SPECIAL_KEYS[p])
        else:
            out.append(p[:1].upper() + p[1:])
    return " + ".join(out)

