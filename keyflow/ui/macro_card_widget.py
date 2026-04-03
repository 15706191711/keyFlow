from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QToolButton, QVBoxLayout


class MacroCardWidget(QFrame):
    """宏库列表单行：加粗标题、副标题、右侧 ⋮ 菜单（不冒泡为选中）。"""

    def __init__(
        self,
        *,
        title: str,
        subtitle: str,
        on_card_clicked: Callable[[], None],
        build_menu: Callable[[QMenu], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("MacroCardRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._on_card_clicked = on_card_clicked

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 10, 10)
        outer.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self._title = QLabel(title)
        self._title.setObjectName("MacroCardTitle")
        f = QFont(self._title.font())
        f.setWeight(QFont.Weight.DemiBold)
        self._title.setFont(f)
        self._sub = QLabel(subtitle)
        self._sub.setObjectName("MacroCardSubtitle")
        text_col.addWidget(self._title)
        text_col.addWidget(self._sub)
        top.addLayout(text_col, 1)

        self._menu_btn = QToolButton()
        self._menu_btn.setObjectName("MacroCardMenuBtn")
        self._menu_btn.setToolTip("更多")
        self._menu_btn.setCursor(Qt.CursorShape.ArrowCursor)
        self._menu_btn.setText("⋯")
        self._menu_btn.setAutoRaise(True)
        self._menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)
        build_menu(menu)
        self._menu_btn.setMenu(menu)
        top.addWidget(self._menu_btn, 0, Qt.AlignmentFlag.AlignTop)

        outer.addLayout(top)

        self._apply_selected(False)

    def set_selected(self, on: bool) -> None:
        self._apply_selected(on)

    def _apply_selected(self, on: bool) -> None:
        self.setProperty("selected", on)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            c = self.childAt(event.position().toPoint())
            if c is not None and c is not self and self._menu_btn.isAncestorOf(c):
                super().mousePressEvent(event)
                return
            self._on_card_clicked()
        super().mousePressEvent(event)
