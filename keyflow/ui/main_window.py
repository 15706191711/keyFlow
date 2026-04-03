from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QShowEvent
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QInputDialog,
    QLayout,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from keyflow.engine.executor import MacroExecutor
from keyflow.engine.hotkeys import HotkeyService
from keyflow.engine.recorder import MacroRecorder
from keyflow.models import Macro, MacroStep
from keyflow.paths import docs_readme_path
from keyflow.storage import MacroRepository, SettingsStore
from keyflow.ui.key_capture_dialog import KeyCaptureDialog
from keyflow.ui.macro_card_widget import MacroCardWidget
from keyflow.ui.steps_preview import StepsPreview
from keyflow.util_keys import combo_pretty, normalize_hotkey

try:
    import qtawesome as qta

    _HAS_QTA = True
except Exception:
    qta = None  # type: ignore[assignment]
    _HAS_QTA = False


def _steps_payload_json(steps: list[MacroStep]) -> str:
    payload = [
        {
            "type": s.type,
            "value": s.value,
            "duration_ms": s.duration_ms,
            "label": s.label,
            "repeat_count": max(1, int(getattr(s, "repeat_count", 1) or 1)),
        }
        for s in steps
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _copy_steps(steps: list[MacroStep]) -> list[MacroStep]:
    out: list[MacroStep] = []
    for s in steps:
        v = s.value
        if isinstance(v, dict):
            v = dict(v)
        rc = max(1, int(getattr(s, "repeat_count", 1) or 1))
        out.append(MacroStep(type=s.type, value=v, duration_ms=s.duration_ms, label=s.label, repeat_count=rc))
    return out


def _human_last_run(iso: str) -> str:
    if not iso or not str(iso).strip():
        return "尚未运行"
    try:
        s = str(iso).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        sec = int((now - dt).total_seconds())
        if sec < 60:
            return "刚刚"
        if sec < 3600:
            return f"{sec // 60} 分钟前"
        if sec < 86400:
            return f"{sec // 3600} 小时前"
        if sec < 86400 * 7:
            return f"{sec // 86400} 天前"
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return "未知"


def _apply_soft_shadow(w: QWidget, blur: int = 22, dy: int = 3, alpha: int = 36) -> None:
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    eff.setColor(QColor(15, 23, 42, alpha))
    w.setGraphicsEffect(eff)


def _draft_row_label(index: int, step: MacroStep) -> str:
    mx = ""
    if getattr(step, "repeat_count", 1) > 1:
        mx = f" ×{step.repeat_count}"
    if step.type == "delay":
        return f"{index}. 等待 {step.duration_ms} ms{mx}"
    if step.type == "key" and isinstance(step.value, dict):
        return f"{index}. 按键 · {combo_pretty(step.value.get('combo') or '')}{mx}"
    return f"{index}. {step.type}{mx}"


class MainWindow(QWidget):
    progress_signal = Signal(str)
    macro_list_signal = Signal()
    key_down_signal = Signal(str)
    chord_preview_signal = Signal(str)
    step_added_signal = Signal(object)

    def __init__(self, app_dir: Path) -> None:
        super().__init__()
        self.setObjectName("Root")
        self.setWindowTitle("KeyFlow · 键流")
        self.resize(1220, 760)
        self.setMinimumSize(720, 480)

        self.app_dir = app_dir
        self.settings_store = SettingsStore(app_dir)
        self.settings = self.settings_store.load()

        self.repo = MacroRepository(self.settings.storage_dir)
        self.executor = MacroExecutor()
        self.recorder = MacroRecorder()
        self.hotkeys = HotkeyService()
        self.hotkeys.start(self._on_hotkey_trigger)

        self._bind_lock = threading.Lock()
        self._recording_active = False

        self._draft_steps: list[MacroStep] = []
        self._draft_editing_macro_id: str | None = None
        self._draft_panel_block = False
        self._idx_editor_tab = 2  # 与 STACK_LIBRARY 一致
        self._selected_macro_id: str | None = None
        self._stack_macro_list = 0
        self._stack_record = 1
        self._stack_library = 2
        self._stack_settings = 3

        self._build_ui()
        self._apply_icons()
        self._apply_tooltips()

        self.recorder.set_on_key_down(lambda k: self.key_down_signal.emit(k))
        self.recorder.set_on_chord_preview(lambda c: self.chord_preview_signal.emit(c))
        self.recorder.set_on_step(lambda s: self.step_added_signal.emit(s))

        self.refresh_macros_and_bind()
        self.progress_signal.connect(self._set_status)
        self.macro_list_signal.connect(self._refresh_macro_list_widget)
        self.key_down_signal.connect(self._on_live_key_down)
        self.chord_preview_signal.connect(self._on_chord_preview_ui)
        self.step_added_signal.connect(self._on_record_step_appended)

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        self.progress_signal.emit("就绪。录制开始后会暂停宏热键，并拦截本窗口的快捷键（如 Ctrl+Tab）。")
        self._refresh_draft_ui()
        self._update_draft_status()

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        # 关键：QWidget 默认 minimumSizeHint 会汇总布局子项；子项一多 effective min 会远大于
        # setMinimumSize，进而大于我们按工作区设的 maximumSize，Windows 即 setGeometry 失败、底边越界。
        return QSize(self.minimumWidth(), self.minimumHeight())

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(1220, 760)

    def hasHeightForWidth(self) -> bool:  # type: ignore[override]
        return False

    def _apply_icons(self) -> None:
        if not _HAS_QTA or qta is None:
            return
        blue = "#1A73E8"
        acc = "#1d66d5"
        dark = "#202124"
        red = "#C5221F"

        def _icon(name: str, color: str):
            try:
                return qta.icon(name, color=color)
            except Exception:
                return None

        def _set(btn: QPushButton, name: str, color: str, sz: int = 18) -> None:
            ic = _icon(name, color)
            if ic is not None:
                btn.setIcon(ic)
                btn.setIconSize(QSize(sz, sz))

        _set(self.side_automation, "fa5s.bolt", acc)
        _set(self.side_resources, "fa5s.folder-open", dark)
        _set(self.side_analysis, "fa5s.chart-line", dark)
        _set(self.side_config, "fa5s.cog", dark)

        _set(self.macro_refresh_header_btn, "fa5s.sync-alt", acc, 16)
        _set(self.macro_add_btn, "fa5s.plus", acc, 16)
        _set(self.macro_delete_header_btn, "fa5s.trash", red, 16)
        _set(self.macro_view_json_btn, "fa5s.code", dark, 16)
        _set(self.steps_play_btn, "fa5s.play", acc, 16)
        _set(self.steps_trash_btn, "fa5s.trash", red, 16)

        _set(self.refresh_btn, "fa5s.sync-alt", blue)
        _set(self.play_btn, "fa5s.play", blue)
        _set(self.save_btn, "fa5s.save", blue)
        _set(self.export_btn, "fa5s.file-export", dark)
        _set(self.import_btn, "fa5s.file-import", dark)
        _set(self.stop_exec_btn, "fa5s.hand-paper", red)
        _set(self.save_settings_btn, "fa5s.check", blue)
        _set(self.record_view_json_btn, "fa5s.code", dark)
        _set(self.delete_macro_btn, "fa5s.trash", red)
        _set(self.draft_load_btn, "fa5s.folder-open", dark)
        _set(self.draft_clear_btn, "fa5s.eraser", dark)
        _set(self.draft_add_key_btn, "fa5s.keyboard", blue)
        _set(self.draft_add_delay_btn, "fa5s.hourglass-half", blue)
        _set(self.draft_remove_btn, "fa5s.minus-circle", red)
        _set(self.draft_up_btn, "fa5s.arrow-up", dark)
        _set(self.draft_down_btn, "fa5s.arrow-down", dark)
        _set(self.draft_save_btn, "fa5s.check-circle", "#FFFFFF")
        self._set_record_button_icon(False)

    def _apply_tooltips(self) -> None:
        self.refresh_btn.setToolTip("重新读取宏目录中的 JSON 文件，并重新绑定全局热键。")
        self.delete_macro_btn.setToolTip("删除当前选中宏对应的磁盘文件，删除前会弹出确认框。")
        self.play_btn.setToolTip("立即执行当前选中宏（与全局触发热键效果相同）。")
        self.macro_view_json_btn.setToolTip("在弹窗中查看步骤的原始 JSON，便于备份或发给他人。")
        self.trigger_hotkey_edit.setToolTip("格式示例：f9、alt+q、ctrl+shift+m（保存录制时写入宏）。")
        self.loop_enabled_check.setToolTip("勾选后，下方次数表示整条动作序列重复执行多少轮。")
        self.loop_count_spin.setToolTip("宏级循环次数：从第 1 步到末尾再从头开始，共执行 N 轮。")
        self.name_edit.setToolTip("保存「录制结果」时使用的宏名称，也会用于生成文件名。")
        self.save_btn.setToolTip("跳转到「编辑 / 入库」页，在核对步骤后再正式保存到宏库。")
        self.export_btn.setToolTip("将选中宏导出为单个 JSON 文件。")
        self.import_btn.setToolTip("从 JSON 文件导入宏到当前宏库目录。")
        self.record_btn.setToolTip("开始：系统级捕获按键；停止：再次点击。期间本窗口键盘被拦截。")
        self.stop_exec_btn.setToolTip("中断正在运行的宏序列（也可按设置中的紧急停止键）。")
        self.record_view_json_btn.setToolTip("查看最近一次录制产生的步骤 JSON（停止录制后可点）。")
        self.storage_dir_edit.setToolTip("所有宏 JSON 存放的文件夹路径，可改到网盘同步目录等。")
        self.save_settings_btn.setToolTip("写入 data/settings.json 并重新加载宏库路径与热键。")
        self.emergency_key_edit.setToolTip("宏执行过程中按住该键可打断执行，默认 esc。")
        self.draft_load_btn.setToolTip("把左侧列表当前选中的宏载入草稿；保存时将覆盖该宏文件。")
        self.draft_clear_btn.setToolTip("清空草稿步骤与编辑标记（不会删库里的文件）。")
        self.draft_add_key_btn.setToolTip(
            "手动追加一步组合键：弹出窗口后请直接按键盘（与录制相同的和弦识别，支持 Ctrl+Tab 等）。"
        )
        self.draft_add_delay_btn.setToolTip("手动追加等待时间（毫秒）。")
        self.draft_remove_btn.setToolTip("删除左侧列表当前选中的步骤。")
        self.draft_up_btn.setToolTip("将当前步骤与上一条交换顺序。")
        self.draft_down_btn.setToolTip("将当前步骤与下一条交换顺序。")
        self.draft_save_btn.setToolTip("将草稿写入宏库 JSON，并刷新左侧列表。")

    def _set_record_button_icon(self, recording: bool) -> None:
        if not _HAS_QTA or qta is None:
            return
        try:
            if recording:
                self.record_btn.setIcon(qta.icon("fa5s.stop", color="#FFFFFF"))
            else:
                self.record_btn.setIcon(qta.icon("fa5s.circle", color="#C5221F"))
            self.record_btn.setIconSize(QSize(18, 18))
        except Exception:
            pass

    def _card(self) -> QFrame:
        f = QFrame()
        f.setObjectName("Card")
        return f

    def _dash_card(self) -> QFrame:
        """与首页相同的圆角白卡片 + 轻阴影。"""
        f = QFrame()
        f.setObjectName("DashCard")
        _apply_soft_shadow(f)
        return f

    def _hint(self, text: str) -> QLabel:
        """
        固定高度，避免 QLabel 参与 height-for-width：否则拉窗口时宽度变 → 换行高度变 →
        整窗 minimumSizeHint 抖动，与 Windows setGeometry 冲突（控制台 Unable to set geometry、界面「撑开」）。
        """
        lb = QLabel(text)
        lb.setObjectName("TipHint")
        lb.setWordWrap(True)
        lb.setFixedHeight(72)
        lb.setToolTip(text)
        lb.setAlignment(Qt.AlignmentFlag.AlignTop)
        return lb

    def _wrap_stack_page(self, w: QWidget) -> QWidget:
        w.setObjectName("StackPage")
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        outer = QWidget()
        ol = QVBoxLayout(outer)
        ol.setContentsMargins(16, 16, 16, 16)
        ol.setSpacing(0)
        ol.addWidget(w, stretch=1)
        return outer

    def _build_ui(self) -> None:
        root = QVBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)

        root.addWidget(self._build_top_bar())

        self._stack = QStackedWidget()
        self._stack.setObjectName("MainStack")
        self._stack.setMinimumSize(0, 0)
        self._stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._stack.addWidget(self._build_dashboard_page())
        self._stack.addWidget(self._wrap_stack_page(self._build_record_tab()))
        self._stack.addWidget(self._wrap_stack_page(self._build_draft_tab()))
        self._stack.addWidget(self._wrap_stack_page(self._build_settings_tab()))
        self._stack.currentChanged.connect(self._on_stack_index_changed)
        root.addWidget(self._stack, stretch=1)

        root.addWidget(self._build_footer())

        self.setLayout(root)
        self._set_top_nav_checked(self._stack_macro_list)
        self.side_automation.setChecked(True)

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("TopBar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(20, 0, 16, 0)
        h.setSpacing(8)

        logo = QLabel("KeyFlow")
        logo.setObjectName("NavLogo")
        h.addWidget(logo, 0)

        h.addStretch(1)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        nav_specs = [
            (self._stack_macro_list, "宏列表"),
            (self._stack_record, "录制"),
            (self._stack_library, "资源库"),
            (self._stack_settings, "设置"),
        ]
        self._nav_buttons: list[QPushButton] = []
        for idx, text in nav_specs:
            b = QPushButton(text)
            b.setObjectName("NavTab")
            b.setCheckable(True)
            b.setAutoExclusive(False)
            b.clicked.connect(lambda _checked=False, i=idx: self._navigate_stack(i))
            self._nav_group.addButton(b)
            self._nav_buttons.append(b)
            h.addWidget(b, 0)
        self._nav_buttons[0].setChecked(True)

        return bar

    def _navigate_stack(self, index: int) -> None:
        if self._recording_active and index != self._stack_record:
            self.progress_signal.emit("录制中请先在「录制」页停止录制后再切换。")
            self._set_top_nav_checked(self._stack.currentIndex())
            return
        self._stack.setCurrentIndex(index)
        self._set_top_nav_checked(index)
        self._sync_sidebar_for_stack(index)

    def _set_top_nav_checked(self, index: int) -> None:
        for i, btn in enumerate(self._nav_buttons):
            btn.blockSignals(True)
            btn.setChecked(i == index)
            btn.blockSignals(False)

    def _on_stack_index_changed(self, index: int) -> None:
        self._set_top_nav_checked(index)
        self._sync_sidebar_for_stack(index)

    def _sync_sidebar_for_stack(self, index: int) -> None:
        self.side_automation.blockSignals(True)
        self.side_resources.blockSignals(True)
        self.side_analysis.blockSignals(True)
        self.side_config.blockSignals(True)
        self.side_automation.setChecked(index == self._stack_macro_list)
        self.side_resources.setChecked(index == self._stack_library)
        self.side_analysis.setChecked(False)
        self.side_config.setChecked(index == self._stack_settings)
        self.side_automation.blockSignals(False)
        self.side_resources.blockSignals(False)
        self.side_analysis.blockSignals(False)
        self.side_config.blockSignals(False)

    def _build_footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("FooterBar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(20, 8, 20, 8)

        self.footer_status_label = QLabel("运行引擎 v1.0 · 状态: ● 已连接")
        self.footer_status_label.setObjectName("FooterStatus")
        h.addWidget(self.footer_status_label, 0)

        h.addStretch(1)

        doc_btn = QPushButton("使用文档")
        doc_btn.setObjectName("FooterLink")
        doc_btn.clicked.connect(self._show_user_docs_dialog)
        h.addWidget(doc_btn, 0)

        return bar

    def _show_user_docs_dialog(self) -> None:
        path = docs_readme_path()
        if not path.exists():
            QMessageBox.information(self, "使用文档", f"未找到文档文件：\n{path}")
            return
        try:
            md = path.read_text(encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "使用文档", f"无法读取文档：{e}")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("使用文档 · 说明")
        dlg.resize(780, 640)
        layout = QVBoxLayout(dlg)
        browser = QTextBrowser()
        browser.setReadOnly(True)
        browser.setOpenExternalLinks(True)
        browser.setMarkdown(md)
        layout.addWidget(browser)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        box.accepted.connect(dlg.accept)
        layout.addWidget(box)
        dlg.exec()

    def _build_dashboard_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("DashboardPage")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(16)

        # —— 侧栏 ——
        side = QFrame()
        side.setObjectName("SideBar")
        side.setFixedWidth(232)
        _apply_soft_shadow(side, blur=18, dy=2, alpha=28)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(16, 18, 16, 18)
        sv.setSpacing(4)

        st = QLabel("工作空间")
        st.setObjectName("SideTitle")
        sv.addWidget(st)
        sub = QLabel("Macro Engine v1.0")
        sub.setObjectName("SideSubtitle")
        sv.addWidget(sub)

        self.side_group = QButtonGroup(self)
        self.side_group.setExclusive(True)
        self.side_automation = QPushButton("自动化")
        self.side_automation.setObjectName("SideItem")
        self.side_automation.setCheckable(True)
        self.side_resources = QPushButton("资源")
        self.side_resources.setObjectName("SideItem")
        self.side_resources.setCheckable(True)
        self.side_analysis = QPushButton("分析")
        self.side_analysis.setObjectName("SideItem")
        self.side_analysis.setCheckable(True)
        self.side_analysis.setEnabled(False)
        self.side_analysis.setToolTip("即将推出")
        self.side_config = QPushButton("配置")
        self.side_config.setObjectName("SideItem")
        self.side_config.setCheckable(True)
        for b in (self.side_automation, self.side_resources, self.side_analysis, self.side_config):
            self.side_group.addButton(b)
            sv.addWidget(b)

        self.side_automation.clicked.connect(lambda: self._navigate_stack(self._stack_macro_list))
        self.side_resources.clicked.connect(lambda: self._navigate_stack(self._stack_library))
        self.side_config.clicked.connect(lambda: self._navigate_stack(self._stack_settings))

        sv.addStretch(1)

        self.sidebar_run_btn = QPushButton("运行引擎")
        self.sidebar_run_btn.setObjectName("Primary")
        self.sidebar_run_btn.clicked.connect(self._play_selected)
        sv.addWidget(self.sidebar_run_btn)

        outer.addWidget(side, 0)

        # —— 宏库列 ——
        lib_card = QFrame()
        lib_card.setObjectName("DashCard")
        _apply_soft_shadow(lib_card)
        lib_l = QVBoxLayout(lib_card)
        lib_l.setContentsMargins(16, 16, 16, 16)
        lib_l.setSpacing(12)

        lib_head = QHBoxLayout()
        lib_title = QLabel("宏库")
        lib_title.setObjectName("PanelTitle")
        lib_head.addWidget(lib_title, 0)
        lib_head.addStretch(1)
        self.macro_refresh_header_btn = QPushButton()
        self.macro_refresh_header_btn.setObjectName("IconCircleBtn")
        self.macro_refresh_header_btn.setToolTip("刷新列表")
        self.macro_refresh_header_btn.clicked.connect(self.refresh_macros_and_bind)
        lib_head.addWidget(self.macro_refresh_header_btn, 0)
        self.macro_add_btn = QPushButton()
        self.macro_add_btn.setObjectName("IconCircleBtn")
        self.macro_add_btn.setToolTip("新建宏")
        self.macro_add_btn.clicked.connect(self._open_new_macro_workspace)
        lib_head.addWidget(self.macro_add_btn, 0)
        self.macro_delete_header_btn = QPushButton()
        self.macro_delete_header_btn.setObjectName("IconCircleBtn")
        self.macro_delete_header_btn.setToolTip("删除所选宏")
        self.macro_delete_header_btn.clicked.connect(self._delete_selected_macro)
        lib_head.addWidget(self.macro_delete_header_btn, 0)
        lib_l.addLayout(lib_head)

        self.macro_list = QListWidget()
        self.macro_list.setObjectName("MacroCardList")
        self.macro_list.setMinimumHeight(96)
        self.macro_list.setMinimumSize(0, 0)
        self.macro_list.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        self.macro_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.macro_list.itemSelectionChanged.connect(self._on_macro_selection_changed)
        lib_l.addWidget(self.macro_list, stretch=1)
        self.macro_delete_header_btn.setEnabled(False)

        self.new_macro_dashed_btn = QPushButton("＋ 新建宏")
        self.new_macro_dashed_btn.setObjectName("DashedAction")
        self.new_macro_dashed_btn.clicked.connect(self._open_new_macro_workspace)
        lib_l.addWidget(self.new_macro_dashed_btn)

        outer.addWidget(lib_card, 3)

        # —— 步骤预览列 ——
        mid_card = QFrame()
        mid_card.setObjectName("DashCard")
        _apply_soft_shadow(mid_card)
        mid = QVBoxLayout(mid_card)
        mid.setContentsMargins(16, 16, 16, 16)
        mid.setSpacing(12)

        mid_head = QHBoxLayout()
        sec2 = QLabel("步骤预览")
        sec2.setObjectName("PanelTitle")
        mid_head.addWidget(sec2, 0)
        mid_head.addStretch(1)
        self.macro_view_json_btn = QPushButton()
        self.macro_view_json_btn.setObjectName("IconCircleBtn")
        self.macro_view_json_btn.setToolTip("查看原始 JSON")
        self.macro_view_json_btn.clicked.connect(self._show_selected_macro_json)
        self.macro_view_json_btn.setEnabled(False)
        mid_head.addWidget(self.macro_view_json_btn, 0)
        self.steps_play_btn = QPushButton()
        self.steps_play_btn.setObjectName("IconCircleBtn")
        self.steps_play_btn.setToolTip("运行所选宏")
        self.steps_play_btn.clicked.connect(self._play_selected)
        mid_head.addWidget(self.steps_play_btn, 0)
        self.steps_trash_btn = QPushButton()
        self.steps_trash_btn.setObjectName("IconCircleBtn")
        self.steps_trash_btn.setToolTip("删除所选宏")
        self.steps_trash_btn.clicked.connect(self._delete_selected_macro)
        mid_head.addWidget(self.steps_trash_btn, 0)
        self.steps_play_btn.setEnabled(False)
        self.steps_trash_btn.setEnabled(False)
        mid.addLayout(mid_head)

        self.macro_steps_preview = StepsPreview("选中宏后，步骤将显示在此处")
        self.macro_steps_preview.setMinimumHeight(96)
        mid.addWidget(self.macro_steps_preview, stretch=1)

        self.insert_step_dashed_btn = QPushButton("点击插入新步骤")
        self.insert_step_dashed_btn.setObjectName("DashedAction")
        self.insert_step_dashed_btn.clicked.connect(self._goto_library_to_add_steps)
        mid.addWidget(self.insert_step_dashed_btn)

        outer.addWidget(mid_card, 5)

        # —— 配置列 ——
        right_card = QFrame()
        right_card.setObjectName("DashCard")
        _apply_soft_shadow(right_card)
        form = QVBoxLayout(right_card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(12)

        sec3 = QLabel("配置")
        sec3.setObjectName("PanelTitle")
        form.addWidget(sec3)

        form.addWidget(QLabel("宏名称"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如 快速循环 Alpha")
        form.addWidget(self.name_edit)

        form.addWidget(QLabel("启动热键"))
        self.trigger_hotkey_edit = QLineEdit()
        self.trigger_hotkey_edit.setObjectName("HotkeyField")
        self.trigger_hotkey_edit.setPlaceholderText("ALT + F1")
        form.addWidget(self.trigger_hotkey_edit)

        loop_row = QHBoxLayout()
        loop_row.addWidget(QLabel("循环次数"), 0)
        loop_hint = QLabel("0 = 无限")
        loop_hint.setObjectName("SideSubtitle")
        loop_row.addWidget(loop_hint, 0)
        loop_row.addStretch(1)
        form.addLayout(loop_row)
        self.loop_count_spin = QSpinBox()
        self.loop_count_spin.setRange(1, 999)
        self.loop_count_spin.setValue(5)
        form.addWidget(self.loop_count_spin)

        self.loop_enabled_check = QCheckBox("启用宏级循环")
        self.loop_enabled_check.setToolTip("勾选后，循环次数对整条序列生效。")
        form.addWidget(self.loop_enabled_check)

        self.auto_run_startup_check = QCheckBox("启动时自动运行")
        self.auto_run_startup_check.setToolTip("当前版本仅占位，不写入配置。")
        form.addWidget(self.auto_run_startup_check)

        self.config_run_engine_btn = QPushButton("运行引擎 (RUN ENGINE)")
        self.config_run_engine_btn.setObjectName("Primary")
        self.config_run_engine_btn.clicked.connect(self._play_selected)
        form.addWidget(self.config_run_engine_btn)

        self.open_workspace_btn = QPushButton("打开编辑工作空间")
        self.open_workspace_btn.clicked.connect(self._open_draft_tab_from_macros)
        form.addWidget(self.open_workspace_btn)

        form.addStretch(1)

        self.refresh_btn = QPushButton("刷新列表")
        self.refresh_btn.hide()
        self.delete_macro_btn = QPushButton("删除所选")
        self.delete_macro_btn.hide()
        self.play_btn = QPushButton("运行所选")
        self.play_btn.hide()
        self.save_btn = QPushButton("打开「编辑 / 入库」")
        self.save_btn.setObjectName("Primary")
        self.save_btn.hide()
        self.save_btn.clicked.connect(self._open_draft_tab_from_macros)
        self.play_btn.clicked.connect(self._play_selected)
        self.refresh_btn.clicked.connect(self.refresh_macros_and_bind)
        self.delete_macro_btn.clicked.connect(self._delete_selected_macro)

        outer.addWidget(right_card, 3)

        return page

    def _goto_library_to_add_steps(self) -> None:
        self._navigate_stack(self._stack_library)
        self.progress_signal.emit("请在「资源库」中使用「添加按键 / 添加等待」插入步骤。")

    def _open_new_macro_workspace(self) -> None:
        if self._recording_active:
            return
        self._draft_editing_macro_id = None
        self._draft_steps = []
        self.draft_name_edit.clear()
        self.draft_trigger_edit.clear()
        self.draft_loop_enabled.setChecked(False)
        self.draft_loop_spin.setValue(1)
        self._refresh_draft_ui()
        self._update_draft_status()
        self._navigate_stack(self._stack_library)
        self.progress_signal.emit("新建宏：在资源库中添加步骤后保存即可入库。")

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._wire_window_screen_bounds)

    def _wire_window_screen_bounds(self) -> None:
        wh = self.windowHandle()
        if wh is None:
            self._refresh_max_size_to_work_area()
            return
        if not getattr(self, "_screen_bounds_connected", False):
            try:
                wh.screenChanged.connect(self._refresh_max_size_to_work_area)
            except Exception:
                pass
            self._screen_bounds_connected = True
        self._refresh_max_size_to_work_area()

    def _refresh_max_size_to_work_area(self) -> None:
        """把客户区最大宽高限制在当前屏工作区内，避免布局误算把窗体撑得比桌面还高。"""
        wh = self.windowHandle()
        scr = wh.screen() if wh is not None else self.screen()
        if scr is None:
            return
        ag = scr.availableGeometry()
        margin = 24
        max_w = max(int(self.minimumWidth()), ag.width() - margin)
        max_h = max(int(self.minimumHeight()), ag.height() - margin)
        self.setMaximumSize(max_w, max_h)
        cw, ch = self.width(), self.height()
        nw, nh = min(cw, max_w), min(ch, max_h)
        if nw != cw or nh != ch:
            self.resize(nw, nh)

        fg = self.frameGeometry()
        dx = dy = 0
        if fg.bottom() > ag.bottom():
            dy += ag.bottom() - fg.bottom()
        if fg.top() < ag.top():
            dy += ag.top() - fg.top()
        if fg.right() > ag.right():
            dx += ag.right() - fg.right()
        if fg.left() < ag.left():
            dx += ag.left() - fg.left()
        if dx != 0 or dy != 0:
            self.move(self.x() + dx, self.y() + dy)

    def _build_record_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("RecordPage")
        h = QHBoxLayout(w)
        h.setContentsMargins(16, 16, 16, 16)
        h.setSpacing(16)

        # 左列：状态与控制
        top = self._dash_card()
        top.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        tl = QVBoxLayout()
        tl.setContentsMargins(16, 16, 16, 16)
        tl.setSpacing(12)
        top.setLayout(tl)
        sec = QLabel("状态与控制")
        sec.setObjectName("PanelTitle")
        tl.addWidget(sec)
        self.status_label = QLabel("未开始")
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("StatusStrip")
        self.status_label.setMinimumHeight(72)
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.status_label.setToolTip(self.status_label.text())
        tl.addWidget(self.status_label)
        tl.addWidget(self._hint("录制中会暂停所有宏热键并拦截本窗口快捷键；停止录制请用鼠标点红色「停止录制」按钮。"))

        row = QHBoxLayout()
        row.setSpacing(10)
        self.record_btn = QPushButton("开始录制")
        self.record_btn.setObjectName("Primary")
        self.record_btn.setCheckable(True)
        self.record_btn.clicked.connect(self._toggle_record)
        self.stop_exec_btn = QPushButton("停止执行")
        self.stop_exec_btn.setObjectName("Danger")
        self.stop_exec_btn.clicked.connect(self._stop_execution)
        row.addWidget(self.record_btn, stretch=1)
        row.addWidget(self.stop_exec_btn, 0)
        tl.addLayout(row)
        tl.addStretch(1)
        h.addWidget(top, stretch=2)

        # 中列：实时按键
        live = self._dash_card()
        live.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        ll = QVBoxLayout()
        ll.setContentsMargins(16, 16, 16, 16)
        ll.setSpacing(12)
        live.setLayout(ll)
        sec2 = QLabel("实时按键")
        sec2.setObjectName("PanelTitle")
        ll.addWidget(sec2)
        ll.addWidget(self._hint("此处按时间列出每次按下；上方「当前和弦」显示尚未松开的组合预览。"))
        self.chord_preview_label = QLabel("当前和弦：—")
        self.chord_preview_label.setObjectName("ChordPreview")
        ll.addWidget(self.chord_preview_label)
        self.live_keys_edit = QPlainTextEdit()
        self.live_keys_edit.setReadOnly(True)
        self.live_keys_edit.setPlaceholderText("录制时，这里会逐条显示按下的键…")
        self.live_keys_edit.document().setMaximumBlockCount(400)
        self.live_keys_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.live_keys_edit.setMinimumHeight(96)
        self.live_keys_edit.setMinimumSize(0, 0)
        self.live_keys_edit.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        ll.addWidget(self.live_keys_edit, stretch=1)
        h.addWidget(live, stretch=3)

        # 右列：已识别步骤
        prev = self._dash_card()
        prev.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        pl = QVBoxLayout()
        pl.setContentsMargins(16, 16, 16, 16)
        pl.setSpacing(12)
        prev.setLayout(pl)
        sec3 = QLabel("已识别步骤")
        sec3.setObjectName("PanelTitle")
        pl.addWidget(sec3)
        pl.addWidget(self._hint("实时追加识别结果；停止录制后会跳到「资源库」核对保存，也可点此查看 JSON。"))
        self.record_steps_preview = StepsPreview("录制开始后，识别的步骤会逐条出现在这里")
        self.record_steps_preview.setMinimumHeight(96)
        pl.addWidget(self.record_steps_preview, stretch=1)
        rj = QHBoxLayout()
        self.record_view_json_btn = QPushButton("查看本次录制 JSON…")
        self.record_view_json_btn.clicked.connect(self._show_current_record_json)
        self.record_view_json_btn.setEnabled(False)
        rj.addWidget(self.record_view_json_btn, 0)
        rj.addStretch(1)
        pl.addLayout(rj)
        h.addWidget(prev, stretch=4)

        return w

    def _build_draft_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("LibraryPage")
        h = QHBoxLayout(w)
        h.setContentsMargins(16, 16, 16, 16)
        h.setSpacing(16)

        # 左列：资源库元数据与保存
        left = self._dash_card()
        left.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        tl = QVBoxLayout()
        tl.setContentsMargins(16, 16, 16, 16)
        tl.setSpacing(12)
        left.setLayout(tl)

        sec = QLabel("资源库 · 编辑与入库")
        sec.setObjectName("PanelTitle")
        tl.addWidget(sec)

        self.draft_status_label = QLabel("当前草稿：可在录制结束后自动填入，或在本页手动添加步骤。")
        self.draft_status_label.setObjectName("StatusStrip")
        self.draft_status_label.setWordWrap(True)
        self.draft_status_label.setMinimumHeight(48)
        self.draft_status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.draft_status_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.draft_status_label.setToolTip(self.draft_status_label.text())
        tl.addWidget(self.draft_status_label)

        tl.addWidget(
            self._hint("录制结束会自动跳到本页并带入步骤，你可增删、排序后再保存。从库载入表示修改已有宏（保存会覆盖原文件）。")
        )

        io_top = QHBoxLayout()
        io_top.setSpacing(10)
        self.import_btn = QPushButton("导入")
        self.export_btn = QPushButton("导出")
        self.import_btn.clicked.connect(self._import_macro)
        self.export_btn.clicked.connect(self._export_selected_macro)
        io_top.addWidget(self.import_btn, 0)
        io_top.addWidget(self.export_btn, 0)
        io_top.addStretch(1)
        tl.addLayout(io_top)

        tl.addWidget(QLabel("宏名称"))
        self.draft_name_edit = QLineEdit()
        self.draft_name_edit.setPlaceholderText("将写入 JSON 的名称")
        tl.addWidget(self.draft_name_edit)

        tl.addWidget(QLabel("触发热键"))
        self.draft_trigger_edit = QLineEdit()
        self.draft_trigger_edit.setPlaceholderText("如 f9、ctrl+shift+m，可留空")
        tl.addWidget(self.draft_trigger_edit)

        loop_row = QHBoxLayout()
        loop_row.setSpacing(12)
        self.draft_loop_enabled = QCheckBox("宏级循环")
        self.draft_loop_spin = QSpinBox()
        self.draft_loop_spin.setRange(1, 999)
        self.draft_loop_spin.setValue(1)
        loop_row.addWidget(self.draft_loop_enabled, 0)
        loop_row.addWidget(self.draft_loop_spin, 0)
        loop_row.addStretch(1)
        tl.addLayout(loop_row)

        load_row = QHBoxLayout()
        load_row.setSpacing(12)
        self.draft_load_btn = QPushButton("载入库中所选宏")
        self.draft_clear_btn = QPushButton("清空草稿")
        self.draft_load_btn.clicked.connect(self._draft_load_from_library)
        self.draft_clear_btn.clicked.connect(self._draft_clear)
        load_row.addWidget(self.draft_load_btn, 1)
        load_row.addWidget(self.draft_clear_btn, 1)
        tl.addLayout(load_row)

        tl.addStretch(1)

        self.draft_save_btn = QPushButton("确认保存到宏库…")
        self.draft_save_btn.setObjectName("Primary")
        self.draft_save_btn.clicked.connect(self._confirm_save_draft)
        tl.addWidget(self.draft_save_btn)
        tl.addWidget(self._hint("保存后「宏列表」中宏库会刷新；覆盖模式仅在你点击过「载入库中所选宏」时生效。"))

        h.addWidget(left, stretch=2)

        # 中列：步骤列表与编辑
        mid = self._dash_card()
        mid.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        ml = QVBoxLayout()
        ml.setContentsMargins(16, 16, 16, 16)
        ml.setSpacing(12)
        mid.setLayout(ml)

        step_title = QLabel("步骤列表")
        step_title.setObjectName("PanelTitle")
        ml.addWidget(step_title)
        ml.addWidget(
            self._hint("选中一行后可编辑等待、重复或重新录入按键；右侧列为步骤预览。")
        )

        self.draft_step_list = QListWidget()
        self.draft_step_list.setMinimumHeight(140)
        self.draft_step_list.setMinimumSize(0, 0)
        self.draft_step_list.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        self.draft_step_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.draft_step_list.currentRowChanged.connect(self._on_draft_step_row_changed)
        ml.addWidget(self.draft_step_list, stretch=1)

        kind_row = QHBoxLayout()
        kind_row.setSpacing(10)
        kind_row.addWidget(QLabel("所选步骤"), 0)
        self.draft_step_prop_kind = QLabel("—")
        self.draft_step_prop_kind.setObjectName("StatusStrip")
        self.draft_step_prop_kind.setMinimumWidth(80)
        kind_row.addWidget(self.draft_step_prop_kind, 1)

        delay_row = QHBoxLayout()
        delay_row.setSpacing(10)
        self.draft_step_prop_delay_lbl = QLabel("等待(ms)：")
        delay_row.addWidget(self.draft_step_prop_delay_lbl, 0)
        self.draft_step_prop_duration_spin = QSpinBox()
        self.draft_step_prop_duration_spin.setRange(0, 3_600_000)
        self.draft_step_prop_duration_spin.valueChanged.connect(self._on_draft_prop_duration_changed)
        delay_row.addWidget(self.draft_step_prop_duration_spin, 0)
        self.draft_step_prop_rekey_btn = QPushButton("重新录入按键…")
        self.draft_step_prop_rekey_btn.clicked.connect(self._draft_rekey_selected_step)
        delay_row.addWidget(self.draft_step_prop_rekey_btn, 0)
        delay_row.addStretch(1)

        rep_row = QHBoxLayout()
        rep_row.setSpacing(10)
        rep_row.addWidget(QLabel("本步重复："), 0)
        self.draft_step_prop_repeat_spin = QSpinBox()
        self.draft_step_prop_repeat_spin.setRange(1, 999)
        self.draft_step_prop_repeat_spin.valueChanged.connect(self._on_draft_prop_repeat_changed)
        rep_row.addWidget(self.draft_step_prop_repeat_spin, 0)
        rep_row.addStretch(1)

        ml.addLayout(kind_row)
        ml.addLayout(delay_row)
        ml.addLayout(rep_row)

        tool = QHBoxLayout()
        tool.setSpacing(8)
        self.draft_add_key_btn = QPushButton("添加按键…")
        self.draft_add_delay_btn = QPushButton("添加等待…")
        self.draft_remove_btn = QPushButton("删除所选")
        self.draft_up_btn = QPushButton("上移")
        self.draft_down_btn = QPushButton("下移")
        self.draft_add_key_btn.clicked.connect(self._draft_add_key)
        self.draft_add_delay_btn.clicked.connect(self._draft_add_delay)
        self.draft_remove_btn.clicked.connect(self._draft_remove_selected)
        self.draft_up_btn.clicked.connect(lambda: self._draft_move_step(-1))
        self.draft_down_btn.clicked.connect(lambda: self._draft_move_step(1))
        for b in (
            self.draft_add_key_btn,
            self.draft_add_delay_btn,
            self.draft_remove_btn,
            self.draft_up_btn,
            self.draft_down_btn,
        ):
            tool.addWidget(b, 0)
        tool.addStretch(1)
        ml.addLayout(tool)

        h.addWidget(mid, stretch=3)

        # 右列：步骤预览
        right = self._dash_card()
        right.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        rl = QVBoxLayout()
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(12)
        right.setLayout(rl)

        pv_title = QLabel("步骤预览")
        pv_title.setObjectName("PanelTitle")
        rl.addWidget(pv_title)
        rl.addWidget(self._hint("与宏列表页相同的键帽样式预览，随列表选择同步。"))
        self.draft_steps_preview = StepsPreview("使用下方按钮添加步骤，或先录制后自动带入")
        self.draft_steps_preview.setMinimumHeight(120)
        self.draft_steps_preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        rl.addWidget(self.draft_steps_preview, stretch=1)

        h.addWidget(right, stretch=4)

        return w

    def _build_settings_tab(self) -> QWidget:
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setSpacing(16)

        card_store = self._dash_card()
        sl = QVBoxLayout(card_store)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(12)

        hero = QLabel("存储与紧急停止")
        hero.setObjectName("SettingsHero")
        sl.addWidget(hero)
        sl.addWidget(
            self._hint("修改目录后请保存；宏文件为 *.json，可直接在资源管理器中手动删除，也可用「删除所选」。")
        )

        sl.addWidget(QLabel("宏库存储目录"))
        self.storage_dir_edit = QLineEdit()
        self.storage_dir_edit.setText(self.settings.storage_dir)
        sl.addWidget(self.storage_dir_edit)

        self.save_settings_btn = QPushButton("保存设置并重载")
        self.save_settings_btn.setObjectName("Primary")
        self.save_settings_btn.clicked.connect(self._save_settings)
        sl.addWidget(self.save_settings_btn)

        outer.addWidget(card_store)

        card_em = self._dash_card()
        el = QVBoxLayout(card_em)
        el.setContentsMargins(16, 16, 16, 16)
        el.setSpacing(12)
        el.addWidget(QLabel("紧急停止键（执行中）"))
        self.emergency_key_edit = QLineEdit()
        self.emergency_key_edit.setText(self.settings.emergency_stop_key)
        el.addWidget(self.emergency_key_edit)

        outer.addWidget(card_em)
        outer.addStretch(1)
        return w

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if self._recording_active and event.type() in (
            QEvent.Type.KeyPress,
            QEvent.Type.KeyRelease,
            QEvent.Type.ShortcutOverride,
            QEvent.Type.Shortcut,
        ):
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:
        if self._recording_active:
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if self._recording_active:
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _open_json_dialog(self, title: str, text: str) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(640, 520)
        layout = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText(text)
        layout.addWidget(te)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        box.accepted.connect(dlg.accept)
        layout.addWidget(box)
        dlg.exec()

    def _show_selected_macro_json(self) -> None:
        if not self._selected_macro_id:
            self.progress_signal.emit("请先在左侧列表中选择一个宏。")
            return
        macro = self._find_macro_by_id(self._selected_macro_id)
        if not macro:
            self.progress_signal.emit("所选宏不存在。")
            return
        self._open_json_dialog(f"{macro.name} · 步骤 JSON", _steps_payload_json(macro.steps))

    def _show_current_record_json(self) -> None:
        if not self._draft_steps:
            self.progress_signal.emit("当前草稿无步骤，无法查看 JSON。")
            return
        self._open_json_dialog("草稿步骤 · JSON", _steps_payload_json(self._draft_steps))

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.status_label.setToolTip(text)
        self.footer_status_label.setText(f"运行引擎 v1.0 · {text}")
        self.footer_status_label.setToolTip(text)

    def _on_live_key_down(self, key: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        label = combo_pretty(key) if key else key
        self.live_keys_edit.appendPlainText(f"[{ts}]  ↓  {label}")

    def _on_chord_preview_ui(self, combo: str) -> None:
        if combo:
            self.chord_preview_label.setText(f"当前和弦：{combo_pretty(combo)}")
        else:
            self.chord_preview_label.setText("当前和弦：—")

    def _on_record_step_appended(self, step: object) -> None:
        if isinstance(step, MacroStep):
            self.record_steps_preview.append_step(step)

    def _begin_recording_session(self) -> None:
        self._recording_active = True
        self.executor.stop()
        with self._bind_lock:
            self.hotkeys.stop()
        try:
            self.grabKeyboard()
        except Exception:
            pass
        self.play_btn.setEnabled(False)
        self.refresh_btn.setEnabled(False)
        self.import_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.macro_view_json_btn.setEnabled(False)
        self.record_view_json_btn.setEnabled(False)
        self.delete_macro_btn.setEnabled(False)
        self.macro_delete_header_btn.setEnabled(False)
        self.steps_play_btn.setEnabled(False)
        self.steps_trash_btn.setEnabled(False)
        self.sidebar_run_btn.setEnabled(False)
        self.config_run_engine_btn.setEnabled(False)
        self.macro_add_btn.setEnabled(False)
        self.macro_refresh_header_btn.setEnabled(False)
        self.new_macro_dashed_btn.setEnabled(False)
        self.insert_step_dashed_btn.setEnabled(False)
        self.open_workspace_btn.setEnabled(False)
        self.macro_list.setEnabled(False)
        for i, btn in enumerate(self._nav_buttons):
            btn.setEnabled(i == self._stack_record)
        for b in (self.side_automation, self.side_resources, self.side_config):
            b.setEnabled(False)
        self._set_draft_widgets_enabled(False)

    def _end_recording_session(self) -> None:
        self.releaseKeyboard()
        self._recording_active = False
        self.play_btn.setEnabled(True)
        self.refresh_btn.setEnabled(True)
        self.import_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        sel = bool(self._selected_macro_id)
        self.macro_view_json_btn.setEnabled(sel)
        self.delete_macro_btn.setEnabled(sel)
        self.macro_delete_header_btn.setEnabled(sel)
        self.steps_play_btn.setEnabled(sel)
        self.steps_trash_btn.setEnabled(sel)
        self.sidebar_run_btn.setEnabled(True)
        self.config_run_engine_btn.setEnabled(True)
        self.macro_add_btn.setEnabled(True)
        self.macro_refresh_header_btn.setEnabled(True)
        self.new_macro_dashed_btn.setEnabled(True)
        self.insert_step_dashed_btn.setEnabled(True)
        self.open_workspace_btn.setEnabled(True)
        self.macro_list.setEnabled(True)
        for btn in self._nav_buttons:
            btn.setEnabled(True)
        self.side_automation.setEnabled(True)
        self.side_resources.setEnabled(True)
        self.side_config.setEnabled(True)
        self.side_analysis.setEnabled(False)
        self._set_draft_widgets_enabled(True)
        self.refresh_macros_and_bind()

    def _open_draft_tab_from_macros(self) -> None:
        self._stack.setCurrentIndex(self._idx_editor_tab)
        if not self._draft_steps:
            self.progress_signal.emit("草稿为空：可去「录制」生成步骤，或在「资源库」手动添加。")

    def _refresh_draft_ui(self, select_row: int | None = None) -> None:
        self.draft_steps_preview.set_steps(self._draft_steps)
        self.draft_step_list.clear()
        for i, s in enumerate(self._draft_steps, start=1):
            self.draft_step_list.addItem(_draft_row_label(i, s))
        if select_row is not None and self.draft_step_list.count() > 0:
            r = max(0, min(select_row, self.draft_step_list.count() - 1))
            self.draft_step_list.setCurrentRow(r)
        if self.draft_step_list.count() > 0 and self.draft_step_list.currentRow() < 0:
            self.draft_step_list.setCurrentRow(0)
        self._draft_sync_property_panel()

    def _on_draft_step_row_changed(self, _row: int) -> None:
        self._draft_sync_property_panel()

    def _draft_sync_property_panel(self) -> None:
        row = self.draft_step_list.currentRow()
        if row < 0 or row >= len(self._draft_steps):
            self.draft_step_prop_kind.setText("（先在左侧选择一步）")
            self.draft_step_prop_delay_lbl.setVisible(False)
            self.draft_step_prop_duration_spin.setVisible(False)
            self.draft_step_prop_rekey_btn.setVisible(False)
            self.draft_step_prop_repeat_spin.setEnabled(False)
            return
        step = self._draft_steps[row]
        self._draft_panel_block = True
        try:
            self.draft_step_prop_repeat_spin.setEnabled(True)
            self.draft_step_prop_repeat_spin.setValue(max(1, int(getattr(step, "repeat_count", 1) or 1)))
            if step.type == "delay":
                self.draft_step_prop_kind.setText("等待")
                self.draft_step_prop_delay_lbl.setVisible(True)
                self.draft_step_prop_duration_spin.setVisible(True)
                self.draft_step_prop_duration_spin.setValue(int(step.duration_ms or 0))
                self.draft_step_prop_rekey_btn.setVisible(False)
            elif step.type == "key" and isinstance(step.value, dict):
                self.draft_step_prop_kind.setText("按键")
                self.draft_step_prop_delay_lbl.setVisible(False)
                self.draft_step_prop_duration_spin.setVisible(False)
                self.draft_step_prop_rekey_btn.setVisible(True)
            else:
                self.draft_step_prop_kind.setText(step.type)
                self.draft_step_prop_delay_lbl.setVisible(False)
                self.draft_step_prop_duration_spin.setVisible(False)
                self.draft_step_prop_rekey_btn.setVisible(False)
        finally:
            self._draft_panel_block = False

    def _on_draft_prop_duration_changed(self, v: int) -> None:
        if self._draft_panel_block or self._recording_active:
            return
        row = self.draft_step_list.currentRow()
        if row < 0 or row >= len(self._draft_steps):
            return
        s = self._draft_steps[row]
        if s.type != "delay":
            return
        s.duration_ms = int(v)
        self._refresh_draft_ui(select_row=row)
        self._update_draft_status()

    def _on_draft_prop_repeat_changed(self, v: int) -> None:
        if self._draft_panel_block or self._recording_active:
            return
        row = self.draft_step_list.currentRow()
        if row < 0 or row >= len(self._draft_steps):
            return
        self._draft_steps[row].repeat_count = max(1, int(v))
        self._refresh_draft_ui(select_row=row)
        self._update_draft_status()

    def _draft_rekey_selected_step(self) -> None:
        if self._recording_active:
            return
        row = self.draft_step_list.currentRow()
        if row < 0 or row >= len(self._draft_steps):
            self.progress_signal.emit("请先在左侧步骤列表中选中一步。")
            return
        s = self._draft_steps[row]
        if s.type != "key" or not isinstance(s.value, dict):
            self.progress_signal.emit("仅「按键」步骤可重新录入。")
            return
        dlg = KeyCaptureDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        raw = (dlg.captured_combo or "").strip()
        if not raw:
            return
        combo = normalize_hotkey(raw)
        if not combo:
            self.progress_signal.emit("未能解析按键，请重试录入。")
            return
        s.value = {"combo": combo}
        s.label = combo
        self._refresh_draft_ui(select_row=row)
        self._update_draft_status()

    def _update_draft_status(self) -> None:
        n = len(self._draft_steps)
        if self._draft_editing_macro_id:
            m = self._find_macro_by_id(self._draft_editing_macro_id)
            title = m.name if m else "（未找到）"
            t = f"模式：覆盖库中「{title}」· 共 {n} 步"
        else:
            t = f"模式：新建宏 · 共 {n} 步"
        self.draft_status_label.setText(t)
        self.draft_status_label.setToolTip(t)

    def _apply_steps_to_draft(self, steps: list[MacroStep], *, sync_fields_from_macro_tab: bool) -> None:
        self._draft_steps = _copy_steps(steps)
        if sync_fields_from_macro_tab:
            self._draft_editing_macro_id = None
            self.draft_name_edit.setText((self.name_edit.text() or "").strip() or "未命名宏")
            self.draft_trigger_edit.setText((self.trigger_hotkey_edit.text() or "").strip())
            self.draft_loop_enabled.setChecked(self.loop_enabled_check.isChecked())
            self.draft_loop_spin.setValue(int(self.loop_count_spin.value()))
        self._refresh_draft_ui()
        self._update_draft_status()

    def _set_draft_widgets_enabled(self, on: bool) -> None:
        for widget in (
            self.draft_load_btn,
            self.draft_clear_btn,
            self.draft_add_key_btn,
            self.draft_add_delay_btn,
            self.draft_remove_btn,
            self.draft_up_btn,
            self.draft_down_btn,
            self.draft_save_btn,
            self.draft_name_edit,
            self.draft_trigger_edit,
            self.draft_loop_enabled,
            self.draft_loop_spin,
            self.draft_step_list,
            self.draft_step_prop_duration_spin,
            self.draft_step_prop_repeat_spin,
            self.draft_step_prop_rekey_btn,
        ):
            widget.setEnabled(on)

    def _draft_add_key(self) -> None:
        if self._recording_active:
            return
        dlg = KeyCaptureDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        raw = (dlg.captured_combo or "").strip()
        if not raw:
            return
        combo = normalize_hotkey(raw)
        if not combo:
            self.progress_signal.emit("未能解析按键，请重试录入。")
            return
        self._draft_steps.append(MacroStep(type="key", value={"combo": combo}, label=combo))
        self._refresh_draft_ui(select_row=len(self._draft_steps) - 1)
        self._update_draft_status()

    def _draft_add_delay(self) -> None:
        if self._recording_active:
            return
        ms, ok = QInputDialog.getInt(self, "添加等待", "间隔（毫秒）", 200, 0, 3_600_000)
        if not ok:
            return
        self._draft_steps.append(MacroStep(type="delay", duration_ms=int(ms)))
        self._refresh_draft_ui(select_row=len(self._draft_steps) - 1)
        self._update_draft_status()

    def _draft_remove_selected(self) -> None:
        if self._recording_active:
            return
        row = self.draft_step_list.currentRow()
        if row < 0 or row >= len(self._draft_steps):
            self.progress_signal.emit("请先在左侧步骤列表中选中一行。")
            return
        del self._draft_steps[row]
        new_sel = min(row, len(self._draft_steps) - 1) if self._draft_steps else None
        self._refresh_draft_ui(select_row=new_sel)
        self._update_draft_status()

    def _draft_move_step(self, delta: int) -> None:
        if self._recording_active:
            return
        row = self.draft_step_list.currentRow()
        if row < 0:
            return
        j = row + delta
        if j < 0 or j >= len(self._draft_steps):
            return
        self._draft_steps[row], self._draft_steps[j] = self._draft_steps[j], self._draft_steps[row]
        self._refresh_draft_ui(select_row=j)
        self._update_draft_status()

    def _draft_clear(self) -> None:
        if self._recording_active:
            return
        if self._draft_steps:
            r = QMessageBox.question(
                self,
                "清空草稿",
                "确定清空当前草稿中的全部步骤？（不会删除宏库里的文件）",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if r != QMessageBox.StandardButton.Yes:
                return
        self._draft_steps = []
        self._draft_editing_macro_id = None
        self.draft_name_edit.clear()
        self.draft_trigger_edit.clear()
        self.draft_loop_enabled.setChecked(False)
        self.draft_loop_spin.setValue(1)
        self._refresh_draft_ui()
        self._update_draft_status()
        self.progress_signal.emit("草稿已清空。")

    def _draft_load_from_library(self) -> None:
        if self._recording_active:
            return
        if not self._selected_macro_id:
            QMessageBox.information(self, "未选择宏", "请先在「宏列表」左侧宏库中选中一个宏，再载入草稿。")
            return
        macro = self._find_macro_by_id(self._selected_macro_id)
        if not macro:
            QMessageBox.warning(self, "载入失败", "选中的宏已不存在，请刷新列表。")
            return
        self._draft_editing_macro_id = macro.id
        self._draft_steps = _copy_steps(macro.steps)
        self.draft_name_edit.setText(macro.name)
        self.draft_trigger_edit.setText(macro.trigger.value if macro.trigger.type == "hotkey" else "")
        self.draft_loop_enabled.setChecked(bool(macro.loop.enabled))
        self.draft_loop_spin.setValue(int(macro.loop.count or 1))
        self._refresh_draft_ui()
        self._update_draft_status()
        self._stack.setCurrentIndex(self._idx_editor_tab)
        self.progress_signal.emit(f"已载入「{macro.name}」，保存将覆盖原宏文件。")

    def _sync_macro_tab_from_saved(self, macro: Macro) -> None:
        self.name_edit.setText(macro.name)
        self.trigger_hotkey_edit.setText(macro.trigger.value if macro.trigger.type == "hotkey" else "")
        self.loop_enabled_check.setChecked(bool(macro.loop.enabled))
        self.loop_count_spin.setValue(int(macro.loop.count or 1))
        self.macro_steps_preview.set_steps(macro.steps)
        self.macro_view_json_btn.setEnabled(True)
        self.delete_macro_btn.setEnabled(True)
        self.macro_delete_header_btn.setEnabled(True)
        self.steps_play_btn.setEnabled(True)
        self.steps_trash_btn.setEnabled(True)

    def _confirm_save_draft(self) -> None:
        if self._recording_active:
            self.progress_signal.emit("录制中无法保存。")
            return
        if not self._draft_steps:
            QMessageBox.information(self, "无法保存", "草稿中没有任何步骤，请先录制或手动添加。")
            return
        r = QMessageBox.question(
            self,
            "确认保存",
            "将按当前草稿写入宏库，左侧列表会在保存后刷新。\n\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if r != QMessageBox.StandardButton.Yes:
            return

        name = (self.draft_name_edit.text() or "").strip() or "未命名宏"
        hotkey_raw = (self.draft_trigger_edit.text() or "").strip()
        hotkey = normalize_hotkey(hotkey_raw) if hotkey_raw else ""
        loop_en = self.draft_loop_enabled.isChecked()
        loop_ct = int(self.draft_loop_spin.value())
        steps_copy = _copy_steps(self._draft_steps)
        mid = self._draft_editing_macro_id
        existing = self._find_macro_by_id(mid) if mid else None

        if existing is not None:
            existing.name = name
            existing.steps = steps_copy
            existing.trigger.type = "hotkey"
            existing.trigger.value = hotkey
            existing.trigger.enabled = bool(hotkey)
            existing.loop.enabled = loop_en
            existing.loop.count = loop_ct
            existing.touch()
            self.repo.save_macro(existing)
            saved = existing
            self._selected_macro_id = saved.id
            self._draft_editing_macro_id = saved.id
            self.progress_signal.emit(f"已更新宏：{saved.name}")
        else:
            macro = Macro(name=name, steps=steps_copy)
            macro.trigger.type = "hotkey"
            macro.trigger.value = hotkey
            macro.trigger.enabled = bool(hotkey)
            macro.loop.enabled = loop_en
            macro.loop.count = loop_ct
            self.repo.save_macro(macro)
            saved = macro
            self._selected_macro_id = saved.id
            self._draft_editing_macro_id = saved.id
            self.progress_signal.emit(f"已新建宏：{saved.name}")

        self._sync_macro_tab_from_saved(saved)
        self._update_draft_status()
        self.refresh_macros_and_bind()

    def _on_macro_selection_changed(self) -> None:
        selected = self.macro_list.currentItem()
        try:
            if not selected:
                self._selected_macro_id = None
                self.macro_steps_preview.clear()
                self.macro_view_json_btn.setEnabled(False)
                self.delete_macro_btn.setEnabled(False)
                self.macro_delete_header_btn.setEnabled(False)
                self.steps_play_btn.setEnabled(False)
                self.steps_trash_btn.setEnabled(False)
                return
            self._selected_macro_id = selected.data(Qt.ItemDataRole.UserRole)

            macro = self._find_macro_by_id(self._selected_macro_id)
            if not macro:
                self.macro_steps_preview.clear()
                self.macro_view_json_btn.setEnabled(False)
                self.delete_macro_btn.setEnabled(False)
                self.macro_delete_header_btn.setEnabled(False)
                self.steps_play_btn.setEnabled(False)
                self.steps_trash_btn.setEnabled(False)
                return

            self.trigger_hotkey_edit.setText(macro.trigger.value if macro.trigger.type == "hotkey" else "")
            self.loop_enabled_check.setChecked(bool(macro.loop.enabled))
            self.loop_count_spin.setValue(macro.loop.count if macro.loop.count else 1)
            self.name_edit.setText(macro.name)

            self.macro_steps_preview.set_steps(macro.steps)
            self.macro_view_json_btn.setEnabled(True)
            self.delete_macro_btn.setEnabled(True)
            self.macro_delete_header_btn.setEnabled(True)
            self.steps_play_btn.setEnabled(True)
            self.steps_trash_btn.setEnabled(True)
        finally:
            self._update_macro_card_selection_style()

    def _select_macro_item(self, item: QListWidgetItem) -> None:
        self.macro_list.setCurrentItem(item)

    def _select_macro_by_id(self, macro_id: str) -> None:
        for i in range(self.macro_list.count()):
            it = self.macro_list.item(i)
            if it is not None and it.data(Qt.ItemDataRole.UserRole) == macro_id:
                self.macro_list.setCurrentItem(it)
                return

    def _update_macro_card_selection_style(self) -> None:
        sel = self._selected_macro_id
        for i in range(self.macro_list.count()):
            it = self.macro_list.item(i)
            if it is None:
                continue
            w = self.macro_list.itemWidget(it)
            if isinstance(w, MacroCardWidget):
                mid = it.data(Qt.ItemDataRole.UserRole)
                w.set_selected(mid is not None and mid == sel)

    def _fill_macro_card_menu(self, menu: QMenu, macro_id: str) -> None:
        menu.clear()
        macro = self._find_macro_by_id(macro_id)
        if not macro:
            return
        menu.addAction("运行此宏", lambda m=macro: self._play_macro(m))
        menu.addAction("载入到资源库草稿", lambda mid=macro_id: self._menu_load_draft(mid))
        menu.addAction("导出 JSON…", lambda m=macro: self._menu_export_macro(m))
        menu.addAction("查看步骤 JSON…", lambda m=macro: self._menu_show_json(m))
        menu.addSeparator()
        menu.addAction("删除宏…", lambda mid=macro_id: self._menu_delete_macro(mid))

    def _menu_load_draft(self, macro_id: str) -> None:
        self._select_macro_by_id(macro_id)
        self._draft_load_from_library()

    def _menu_export_macro(self, macro: Macro) -> None:
        target = QFileDialog.getSaveFileName(self, "导出宏", f"{macro.name}.json", "JSON (*.json)")
        if not target or not target[0]:
            return
        path = Path(target[0])
        try:
            self.repo.export_macro(macro, path)
            self.progress_signal.emit(f"已导出：{path}")
        except Exception as e:
            self.progress_signal.emit(f"导出失败：{e}")

    def _menu_show_json(self, macro: Macro) -> None:
        self._open_json_dialog(f"{macro.name} · 步骤 JSON", _steps_payload_json(macro.steps))

    def _menu_delete_macro(self, macro_id: str) -> None:
        self._select_macro_by_id(macro_id)
        self._delete_selected_macro()

    def refresh_macros_and_bind(self) -> None:
        with self._bind_lock:
            self.hotkeys.stop()
            self.hotkeys.start(self._on_hotkey_trigger)
            if not self._recording_active:
                for m in self.repo.list_macros():
                    self.hotkeys.bind(m)

        self.macro_list_signal.emit()

    def _refresh_macro_list_widget(self) -> None:
        self.macro_list.clear()
        vw = self.macro_list.viewport().width()
        if vw < 80:
            vw = 280
        row_h = 80
        for macro in sorted(self.repo.list_macros(), key=lambda m: m.name):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, macro.id)
            item.setSizeHint(QSize(max(120, vw - 8), row_h))
            item.setToolTip(f"{macro.name}\n热键: {macro.trigger.value or '无'}\n使用 {macro.stats.use_count} 次")
            subtitle = f"最后运行: {_human_last_run(macro.stats.last_used_at)}"
            card = MacroCardWidget(
                title=macro.name,
                subtitle=subtitle,
                on_card_clicked=lambda i=item: self._select_macro_item(i),
                build_menu=lambda m, mid=macro.id: self._fill_macro_card_menu(m, mid),
            )
            self.macro_list.addItem(item)
            self.macro_list.setItemWidget(item, card)

        if self._selected_macro_id:
            found = False
            for i in range(self.macro_list.count()):
                it = self.macro_list.item(i)
                if it and it.data(Qt.ItemDataRole.UserRole) == self._selected_macro_id:
                    self.macro_list.setCurrentItem(it)
                    found = True
                    break
            if not found:
                self._selected_macro_id = None
                self.macro_steps_preview.clear()
                self.macro_view_json_btn.setEnabled(False)
                self.delete_macro_btn.setEnabled(False)
                self.macro_delete_header_btn.setEnabled(False)
                self.steps_play_btn.setEnabled(False)
                self.steps_trash_btn.setEnabled(False)
        self._update_macro_card_selection_style()

    def _find_macro_by_id(self, macro_id: str) -> Macro | None:
        for m in self.repo.list_macros():
            if m.id == macro_id:
                return m
        return None

    def _toggle_record(self) -> None:
        if self.record_btn.isChecked():
            self.live_keys_edit.clear()
            self.record_steps_preview.clear()
            self.chord_preview_label.setText("当前和弦：—")
            self._begin_recording_session()
            try:
                self.recorder.start()
            except Exception as e:
                self._end_recording_session()
                self.record_btn.setChecked(False)
                self._set_record_button_icon(False)
                self.progress_signal.emit(f"录制启动失败：{e}")
                self.record_btn.setText("开始录制")
                return

            self.progress_signal.emit(
                "正在录制：已拦截本窗口内所有快捷键与切页键；宏热键已暂停。请用鼠标点击「停止录制」。"
            )
            self.record_btn.setText("停止录制")
            self._set_record_button_icon(True)
            self.record_btn.setFocus(Qt.FocusReason.TabFocusReason)
        else:
            try:
                steps = self.recorder.stop()
            except Exception as e:
                self.progress_signal.emit(f"停止录制失败：{e}")
                steps = self.recorder.get_steps_snapshot()

            self.record_btn.setText("开始录制")
            self._set_record_button_icon(False)
            self._end_recording_session()
            self._apply_steps_to_draft(steps, sync_fields_from_macro_tab=True)
            self.record_steps_preview.add_notice(f"—— 录制结束 · 共 {len(steps)} 步 ——")
            self.record_view_json_btn.setEnabled(bool(steps))
            self._stack.setCurrentIndex(self._idx_editor_tab)
            self.progress_signal.emit(
                f"已填入「资源库」草稿（共 {len(steps)} 步），请核对后点「确认保存到宏库」。"
            )

    def _delete_selected_macro(self) -> None:
        if self._recording_active:
            self.progress_signal.emit("录制中无法删除宏。")
            return
        if not self._selected_macro_id:
            self.progress_signal.emit("请先在「宏库」里选中要删除的一项。")
            return
        macro = self._find_macro_by_id(self._selected_macro_id)
        if not macro:
            self.progress_signal.emit("该宏可能已被移动或删除，正在刷新列表。")
            self.refresh_macros_and_bind()
            return

        ret = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除宏「{macro.name}」吗？\n\n将从磁盘删除对应的 JSON 文件，此操作不可撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ret != QMessageBox.StandardButton.Yes:
            return

        mid = macro.id
        self.hotkeys.unbind(mid)
        ok = self.repo.delete_macro(mid)
        self._selected_macro_id = None
        self.macro_steps_preview.clear()
        self.macro_view_json_btn.setEnabled(False)
        self.delete_macro_btn.setEnabled(False)
        self.macro_delete_header_btn.setEnabled(False)
        self.steps_play_btn.setEnabled(False)
        self.steps_trash_btn.setEnabled(False)
        self.trigger_hotkey_edit.clear()
        self.name_edit.clear()
        self.loop_enabled_check.setChecked(False)
        self.loop_count_spin.setValue(5)

        if self._draft_editing_macro_id == mid:
            self._draft_editing_macro_id = None
            self._update_draft_status()

        self.refresh_macros_and_bind()
        if ok:
            self.progress_signal.emit("已删除宏文件。")
        else:
            self.progress_signal.emit("未找到对应文件（可能路径已变），列表已刷新，请在资源管理器检查宏目录。")
            QMessageBox.warning(
                self,
                "删除未完成",
                "在配置的宏目录中未找到该宏的 JSON 文件。\n请检查「设置」中的存储路径是否与文件实际位置一致。宏库路径：\n"
                + str(self.repo.storage_dir),
            )

    def _play_selected(self) -> None:
        if self._recording_active:
            self.progress_signal.emit("录制中无法运行宏。")
            return
        if not self._selected_macro_id:
            self.progress_signal.emit("请先在列表中选择一个宏。")
            return
        macro = self._find_macro_by_id(self._selected_macro_id)
        if not macro:
            self.progress_signal.emit("所选宏不存在。")
            return
        self._play_macro(macro)

    def _play_macro(self, macro: Macro) -> None:
        if self._recording_active:
            return
        self.progress_signal.emit(f"开始执行：{macro.name}")
        macro.stats.mark_used()
        self.repo.save_macro(macro)
        try:
            self.executor.run(
                macro,
                emergency_stop_key=self.settings.emergency_stop_key,
                on_progress=lambda msg: self.progress_signal.emit(msg),
            )
        except Exception as e:
            self.progress_signal.emit(f"执行失败：{e}")

    def _stop_execution(self) -> None:
        try:
            self.executor.stop()
            self.progress_signal.emit("已请求停止执行。")
        except Exception as e:
            self.progress_signal.emit(f"停止失败：{e}")

    def _on_hotkey_trigger(self, macro_id: str) -> None:
        if self._recording_active:
            return
        macro = self._find_macro_by_id(macro_id)
        if not macro:
            return
        if not macro.trigger.enabled:
            return
        self._play_macro(macro)

    def _export_selected_macro(self) -> None:
        if not self._selected_macro_id:
            self.progress_signal.emit("请先选择一个宏。")
            return
        macro = self._find_macro_by_id(self._selected_macro_id)
        if not macro:
            self.progress_signal.emit("所选宏不存在。")
            return
        target = QFileDialog.getSaveFileName(self, "导出宏", f"{macro.name}.json", "JSON (*.json)")
        if not target or not target[0]:
            return
        path = Path(target[0])
        try:
            self.repo.export_macro(macro, path)
            self.progress_signal.emit(f"已导出：{path}")
        except Exception as e:
            self.progress_signal.emit(f"导出失败：{e}")

    def _import_macro(self) -> None:
        src = QFileDialog.getOpenFileName(self, "导入宏", "", "JSON (*.json)")
        if not src or not src[0]:
            return
        path = Path(src[0])
        try:
            macro = self.repo.import_macro(path)
            self.progress_signal.emit(f"已导入：{macro.name}")
            self.refresh_macros_and_bind()
        except Exception as e:
            self.progress_signal.emit(f"导入失败：{e}")

    def _save_settings(self) -> None:
        storage_dir = (self.storage_dir_edit.text() or "").strip()
        if not storage_dir:
            self.progress_signal.emit("存储目录不能为空。")
            return
        self.settings.storage_dir = storage_dir
        self.settings.emergency_stop_key = (self.emergency_key_edit.text() or "esc").strip().lower()
        try:
            self.settings_store.save(self.settings)
        except Exception as e:
            self.progress_signal.emit(f"保存设置失败：{e}")
            return
        self.repo = MacroRepository(self.settings.storage_dir)
        self.refresh_macros_and_bind()
        self.progress_signal.emit("设置已保存。")
