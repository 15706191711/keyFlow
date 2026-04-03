from __future__ import annotations

"""
Windows 11：可选的 DWM 系统背景材质（Acrylic 类）。

默认不在程序里自动调用：与 Qt 普通 QWidget 窗口一起使用时，部分环境下从边缘拉伸窗口会导致
标题栏错位甚至跑出屏幕。需要实验时可自行在启动后调用 try_apply_windows_backdrop(win)。

界面「毛玻璃」主要靠 theme.material_stylesheet(glass=True) 的半透明卡片即可。
"""

import sys
from typing import Any


def try_apply_windows_backdrop(widget: Any) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = int(widget.winId())
        if hwnd == 0:
            return False

        dwm = ctypes.windll.dwmapi
        # https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/ne-dwmapi-dwm_systembackdrop_type
        DWMWA_SYSTEMBACKDROP_TYPE = 38
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        # 3 = DWMSBT_TRANSIENTWINDOW，亚克力感更强；2 = MAINWINDOW Mica
        DWMSBT_TRANSIENTWINDOW = 3

        hr = dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE),
            ctypes.byref(ctypes.c_int(0)),
            ctypes.sizeof(ctypes.c_int(0)),
        )
        if hr != 0:
            pass

        val = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        hr2 = dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(DWMWA_SYSTEMBACKDROP_TYPE),
            ctypes.byref(val),
            ctypes.sizeof(val),
        )
        return hr2 == 0
    except Exception:
        return False
