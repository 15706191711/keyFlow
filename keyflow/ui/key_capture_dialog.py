from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from keyflow.engine.chord_capture import ChordKeyListener
from keyflow.util_keys import combo_pretty


class KeyCaptureDialog(QDialog):
    """
    用户通过真实键盘输入一条组合键；识别方式与全局录制一致（和弦窗口）。
    """

    _preview_sig = Signal(str)
    _chord_sig = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("录入组合键")
        self.setMinimumWidth(420)
        self.resize(480, 260)

        self._captured: str = ""
        self._listener: ChordKeyListener | None = None
        self._last_chord_norm: str = ""
        self._chord_repeat: int = 0

        layout = QVBoxLayout(self)
        self._hint = QLabel(
            "请直接按键盘：多键会合并为一次组合（例如 Alt+Q）。按住 Alt 连按 Q 可识别多次，下方会显示第几次。\n"
            "一次「完成」只保存一条步骤；要录两次 Alt+Q 请点完成后再打开本窗口添加。若预览异常请先松开所有键再试。"
        )
        self._hint.setWordWrap(True)
        self._hint.setObjectName("TipHint")
        layout.addWidget(self._hint)

        self._live = QLabel("正在按下：—")
        self._live.setObjectName("StatusStrip")
        self._live.setWordWrap(True)
        layout.addWidget(self._live)

        self._final = QLabel("已识别组合：（尚未录入）")
        self._final.setStyleSheet("font-size:15px;font-weight:600;")
        self._final.setWordWrap(True)
        layout.addWidget(self._final)

        self._preview_sig.connect(self._on_preview_slot)
        self._chord_sig.connect(self._on_chord_slot)

        box = QDialogButtonBox()
        self._btn_use = box.addButton("采用当前", QDialogButtonBox.ButtonRole.ActionRole)
        self._btn_ok = box.addButton("完成", QDialogButtonBox.ButtonRole.AcceptRole)
        self._btn_cancel = box.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
        self._btn_use.clicked.connect(self._on_use_current)
        box.accepted.connect(self._accept_with_combo)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

        self._btn_ok.setEnabled(False)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._captured = ""
        self._last_chord_norm = ""
        self._chord_repeat = 0
        try:
            self._listener = ChordKeyListener(
                on_preview=lambda s: self._preview_sig.emit(s),
                on_chord=lambda s: self._chord_sig.emit(s),
            )
            self._listener.start()
        except RuntimeError as e:
            self._live.setText(f"无法启动键盘监听：{e}")
            self._listener = None
            return

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._stop_listener()
        super().closeEvent(event)

    def done(self, result: int) -> None:  # type: ignore[override]
        self._stop_listener()
        super().done(result)

    def _stop_listener(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _on_preview_slot(self, combo: str) -> None:
        if combo:
            self._live.setText(f"正在按下：{combo_pretty(combo)}")
        else:
            self._live.setText("正在按下：—")

    def _on_chord_slot(self, combo: str) -> None:
        self._apply_recognized_chord(combo)

    def _apply_recognized_chord(self, combo: str) -> None:
        self._captured = combo
        c = (combo or "").strip().lower()
        if c == self._last_chord_norm:
            self._chord_repeat += 1
        else:
            self._last_chord_norm = c
            self._chord_repeat = 1
        pretty = combo_pretty(combo)
        if self._chord_repeat > 1:
            self._final.setText(f"已识别组合：{pretty}（第 {self._chord_repeat} 次）")
        else:
            self._final.setText(f"已识别组合：{pretty}")
        self._btn_ok.setEnabled(True)

    def _on_use_current(self) -> None:
        if self._listener is None:
            return
        combo = self._listener.flush_pending()
        if combo:
            self._apply_recognized_chord(combo)
            self._live.setText("正在按下：—")

    def _accept_with_combo(self) -> None:
        if self._listener is not None:
            # 若用户只按了一键还未自动落键，再尝试刷一次
            if not self._captured:
                combo = self._listener.flush_pending()
                if combo:
                    self._captured = combo
        if not self._captured:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.information(self, "未录入", "尚未识别到组合键。请先按键，或点「采用当前」。")
            return
        self.accept()

    @property
    def captured_combo(self) -> str:
        return self._captured
