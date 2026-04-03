from __future__ import annotations

from typing import Any


def get_keyboard() -> Any:
    """
    延迟导入 keyboard，避免未安装依赖时无法导入其它纯数据/存储代码。
    """
    try:
        import keyboard as kb

        return kb
    except ImportError as e:
        raise RuntimeError(
            "未安装 keyboard 库。请在项目目录执行：python -m pip install -r requirements.txt"
        ) from e
