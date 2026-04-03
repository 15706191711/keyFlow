from __future__ import annotations

import sys
try:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
except ImportError as e:
    print(
        "未安装 PySide6，无法启动图形界面。\n"
        "请在项目目录执行：python -m pip install -r requirements.txt\n"
        "若 pip 走代理失败，请检查环境变量 HTTP_PROXY/HTTPS_PROXY 或关闭无效代理。",
        file=sys.stderr,
    )
    raise SystemExit(1) from e

from keyflow.paths import app_icon_path, data_dir
from keyflow.ui.main_window import MainWindow
from keyflow.ui.theme import material_stylesheet


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(material_stylesheet(glass=False))
    _ico = app_icon_path()
    if _ico is not None:
        app.setWindowIcon(QIcon(str(_ico)))

    app_dir = data_dir()
    app_dir.mkdir(parents=True, exist_ok=True)
    win = MainWindow(app_dir)
    win.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

