from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from keyflow.models import MacroStep
from keyflow.util_keys import combo_pretty, normalize_key_name


class StepsPreview(QWidget):
    """
    步骤可视化：设计稿风格 — 圆角序号、主副文案、右侧抓手装饰。
    """

    def __init__(self, empty_hint: str = "暂无步骤") -> None:
        super().__init__()
        self._empty_hint = empty_hint
        self._next_idx = 1

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._empty = QLabel(empty_hint)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setWordWrap(True)
        self._empty.setFixedHeight(80)
        self._empty.setToolTip(empty_hint)
        self._empty.setObjectName("StepsEmptyHint")

        self._scroll = QScrollArea()
        self._scroll.setObjectName("StepsScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setMinimumSize(0, 0)
        self._scroll.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        self._scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._inner = QWidget()
        self._inner.setObjectName("StepsInner")
        self._rows_layout = QVBoxLayout(self._inner)
        self._rows_layout.setContentsMargins(2, 2, 2, 8)
        self._rows_layout.setSpacing(10)
        self._scroll.setWidget(self._inner)

        outer.addWidget(self._empty)
        outer.addWidget(self._scroll, stretch=1)

        self._scroll.hide()
        self._empty.show()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def clear(self) -> None:
        self._next_idx = 1
        while self._rows_layout.count():
            item = self._rows_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._scroll.hide()
        self._empty.show()
        self._empty.setText(self._empty_hint)

    def set_steps(self, steps: list[MacroStep]) -> None:
        self.clear()
        if not steps:
            return
        self._empty.hide()
        self._scroll.show()
        for i, step in enumerate(steps, start=1):
            self._rows_layout.addWidget(self._make_row(i, step))
        self._next_idx = len(steps) + 1
        self._scroll_to_bottom()

    def append_step(self, step: MacroStep) -> None:
        if self._rows_layout.count() == 0:
            self._empty.hide()
            self._scroll.show()
        i = self._next_idx
        self._next_idx += 1
        self._rows_layout.addWidget(self._make_row(i, step))
        self._scroll_to_bottom()

    def add_notice(self, text: str) -> None:
        note = QLabel(text)
        note.setWordWrap(True)
        note.setObjectName("StepsNotice")
        self._rows_layout.addWidget(note)
        self._scroll_to_bottom()

    def _scroll_to_bottom(self) -> None:
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _make_row(self, index: int, step: MacroStep) -> QFrame:
        row = QFrame()
        row.setObjectName("StepDesignRow")

        h = QHBoxLayout(row)
        h.setContentsMargins(14, 14, 14, 14)
        h.setSpacing(14)

        idx = QLabel(str(index))
        idx.setObjectName("StepIndexCircle")
        idx.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.addWidget(idx, 0, Qt.AlignmentFlag.AlignTop)

        mid = QVBoxLayout()
        mid.setSpacing(4)
        mid.setContentsMargins(0, 0, 0, 0)

        if step.type == "delay":
            ms_text = QLabel(f"{step.duration_ms}")
            ms_text.setObjectName("DelayMsOrange")
            line = QHBoxLayout()
            line.setSpacing(4)
            line.setContentsMargins(0, 0, 0, 0)
            pre = QLabel("延迟: ")
            pre.setObjectName("StepMainLine")
            suf = QLabel("ms")
            suf.setObjectName("StepMainLine")
            line.addWidget(pre, 0)
            line.addWidget(ms_text, 0)
            line.addWidget(suf, 0)
            rc = max(1, int(getattr(step, "repeat_count", 1) or 1))
            if rc > 1:
                rb = QLabel(f" ×{rc}")
                rb.setObjectName("StepRepeatBadge")
                line.addWidget(rb, 0)
            line.addStretch(1)
            wrap = QWidget()
            wrap.setLayout(line)
            sub = QLabel("WAIT STATE")
            sub.setObjectName("StepSubLine")
            mid.addWidget(wrap)
            mid.addWidget(sub)

        elif step.type == "key" and isinstance(step.value, dict):
            combo = (step.value.get("combo") or "").strip()
            parts = [normalize_key_name(p) for p in combo.replace(" ", "").split("+") if p]
            if not parts and combo:
                parts = [combo]
            pretty = " + ".join(combo_pretty(p) for p in parts) if parts else combo
            main = QLabel(f"按键: {pretty}")
            main.setObjectName("StepMainLine")
            sub = QLabel("INPUT EVENT")
            sub.setObjectName("StepSubLine")
            rc = max(1, int(getattr(step, "repeat_count", 1) or 1))
            mid.addWidget(main)
            mid.addWidget(sub)
            if rc > 1:
                rb = QLabel(f"重复 ×{rc}")
                rb.setObjectName("StepRepeatBadge")
                mid.addWidget(rb)

        else:
            main = QLabel(step.type)
            main.setObjectName("StepMainLine")
            sub = QLabel("UNKNOWN")
            sub.setObjectName("StepSubLine")
            mid.addWidget(main)
            mid.addWidget(sub)

        h.addLayout(mid, 1)

        grip = QLabel("⋮⋮")
        grip.setObjectName("StepGrip")
        grip.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        h.addWidget(grip, 0, Qt.AlignmentFlag.AlignTop)

        return row
