from __future__ import annotations

"""Google Material 3 风格 + 可选半透明卡片（毛玻璃层次）；主色 KeyFlow 蓝。"""

PRIMARY = "#1A73E8"
PRIMARY_DARK = "#1557B0"
# 设计稿主色（顶栏 Logo、下划线 Tab）
ACCENT_UI = "#1d66d5"
ACCENT_UI_DARK = "#1557b0"
SURFACE = "#F5FAFF"
SURFACE_CARD = "#FFFFFF"
OUTLINE = "#D2E3FC"
TEXT_PRIMARY = "#202124"
TEXT_SECONDARY = "#5F6368"
SIDEBAR_BG = "#F7F9FC"
FOOTER_BG = "#F0F4FA"


def material_stylesheet(*, glass: bool = False) -> str:
    if glass:
        root_bg = "rgba(245, 248, 252, 0.35)"
        card_bg = "rgba(255, 255, 255, 0.82)"
        tab_pane_bg = "rgba(255, 255, 255, 0.70)"
        outline = "rgba(198, 214, 238, 0.92)"
        status_bg = "rgba(232, 241, 254, 0.88)"
        list_bg = "rgba(255, 255, 255, 0.80)"
        scroll_bg = "rgba(255, 255, 255, 0.76)"
        steps_inner = "rgba(255, 255, 255, 0.55)"
        step_row_bg = "rgba(248, 250, 255, 0.88)"
        chip_bg = "rgba(232, 241, 254, 0.95)"
        input_bg = "rgba(255, 255, 255, 0.92)"
    else:
        root_bg = SURFACE
        card_bg = SURFACE_CARD
        tab_pane_bg = SURFACE_CARD
        outline = OUTLINE
        status_bg = "#E8F1FE"
        list_bg = SURFACE_CARD
        scroll_bg = SURFACE_CARD
        steps_inner = SURFACE_CARD
        step_row_bg = "#F8FAFF"
        chip_bg = "#E8F1FE"
        input_bg = SURFACE_CARD

    return f"""
    QWidget {{
        background-color: {root_bg};
        color: {TEXT_PRIMARY};
        font-family: "Segoe UI", "Roboto", "Google Sans", "Microsoft YaHei UI", sans-serif;
        font-size: 13px;
    }}
    QMainWindow, QWidget#Root {{
        background-color: {root_bg};
    }}
    QFrame#Card {{
        background-color: {card_bg};
        border: 1px solid {outline};
        border-radius: 16px;
    }}
    QLabel#Title {{
        font-size: 22px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
        letter-spacing: -0.3px;
    }}
    QLabel#Subtitle {{
        font-size: 13px;
        color: {TEXT_SECONDARY};
        line-height: 1.4;
    }}
    QLabel#Section {{
        font-size: 11px;
        font-weight: 600;
        color: {PRIMARY_DARK};
        letter-spacing: 0.8px;
        text-transform: uppercase;
    }}
    QLabel#StatusStrip {{
        background-color: {status_bg};
        border: 1px solid {outline};
        border-radius: 12px;
        padding: 10px 14px;
        font-size: 13px;
        color: {TEXT_PRIMARY};
    }}
    QLabel#TipHint {{
        font-size: 12px;
        color: {TEXT_SECONDARY};
        line-height: 1.45;
    }}
    QLabel#ChordPreview {{
        color: {TEXT_SECONDARY};
        font-weight: 600;
        font-size: 13px;
        padding: 4px 0;
    }}
    QTabWidget::pane {{
        border: 1px solid {outline};
        border-radius: 16px;
        top: -1px;
        background: {tab_pane_bg};
        padding: 10px;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {TEXT_SECONDARY};
        padding: 10px 20px;
        margin: 6px 4px 8px 4px;
        border-radius: 999px;
        min-width: 76px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        background-color: rgba(26, 115, 232, 0.14);
        color: {PRIMARY_DARK};
        font-weight: 600;
    }}
    QTabBar::tab:hover:!selected {{
        background-color: rgba(26, 115, 232, 0.08);
    }}
    QPushButton {{
        background-color: {input_bg};
        border: 1px solid {outline};
        border-radius: 999px;
        padding: 8px 18px;
        min-height: 22px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: rgba(26, 115, 232, 0.10);
        border-color: rgba(26, 115, 232, 0.35);
    }}
    QPushButton:pressed {{
        background-color: rgba(26, 115, 232, 0.16);
    }}
    QPushButton#Primary {{
        background-color: {PRIMARY};
        color: #FFFFFF;
        border: none;
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{
        background-color: {PRIMARY_DARK};
    }}
    QPushButton#Primary:pressed {{
        background-color: #124AA3;
    }}
    QPushButton#Primary:checked {{
        background-color: #C5221F;
    }}
    QPushButton#Primary:checked:hover {{
        background-color: #A50E0B;
    }}
    QPushButton#Danger {{
        background-color: rgba(252, 232, 230, 0.95);
        color: #C5221F;
        border: 1px solid rgba(249, 222, 220, 0.95);
        font-weight: 600;
    }}
    QPushButton#Danger:hover {{
        background-color: #FAD2CF;
    }}
    QLineEdit, QSpinBox {{
        background-color: {input_bg};
        border: 1px solid {outline};
        border-radius: 12px;
        padding: 8px 12px;
        selection-background-color: {PRIMARY};
        selection-color: #FFFFFF;
        min-height: 18px;
    }}
    QLineEdit:focus, QSpinBox:focus {{
        border: 2px solid {PRIMARY};
        padding: 7px 11px;
    }}
    QCheckBox {{
        spacing: 10px;
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 5px;
        border: 2px solid {outline};
        background: {input_bg};
    }}
    QCheckBox::indicator:checked {{
        background: {PRIMARY};
        border-color: {PRIMARY};
    }}
    QListWidget {{
        background-color: {list_bg};
        border: 1px solid {outline};
        border-radius: 14px;
        padding: 8px;
        outline: none;
    }}
    QListWidget::item {{
        padding: 10px 12px;
        border-radius: 10px;
    }}
    QListWidget::item:selected {{
        background-color: rgba(26, 115, 232, 0.14);
        color: {PRIMARY_DARK};
    }}
    QListWidget::item:hover:!selected {{
        background-color: rgba(26, 115, 232, 0.06);
    }}
    QTextEdit, QPlainTextEdit {{
        background-color: {input_bg};
        border: 1px solid {outline};
        border-radius: 14px;
        padding: 12px;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 4px 2px 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(26, 115, 232, 0.22);
        border-radius: 5px;
        min-height: 36px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(26, 115, 232, 0.35);
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 0 2px 4px 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: rgba(26, 115, 232, 0.22);
        border-radius: 5px;
        min-width: 36px;
    }}
    QLabel#StepsEmptyHint {{
        color: {TEXT_SECONDARY};
        padding: 28px 16px;
        font-size: 13px;
    }}
    QScrollArea#StepsScroll {{
        border: 1px solid {outline};
        border-radius: 14px;
        background-color: {scroll_bg};
    }}
    QWidget#StepsInner {{
        background-color: {steps_inner};
    }}
    QFrame#StepRow {{
        background-color: {step_row_bg};
        border: 1px solid {outline};
        border-radius: 12px;
    }}
    QLabel#StepIndex {{
        color: {TEXT_SECONDARY};
        font-weight: 700;
        font-size: 14px;
        padding-top: 2px;
    }}
    QLabel#KeyChip {{
        background-color: {chip_bg};
        border: 1px solid #AECBFA;
        color: {PRIMARY_DARK};
        border-radius: 8px;
        padding: 6px 12px;
        font-weight: 600;
        font-size: 13px;
        min-height: 20px;
    }}
    QLabel#StepRepeatBadge {{
        color: {PRIMARY_DARK};
        font-weight: 700;
        font-size: 12px;
        padding: 2px 8px;
        background: rgba(26, 115, 232, 0.12);
        border-radius: 8px;
    }}
    QLabel#DelayBadge {{
        background-color: rgba(230, 244, 234, 0.95);
        color: #137333;
        border: 1px solid #B7DFC3;
        border-radius: 999px;
        padding: 5px 12px;
        font-weight: 600;
        font-size: 11px;
    }}
    QLabel#DelayValue {{
        font-size: 16px;
        font-weight: 700;
        color: {TEXT_PRIMARY};
    }}
    QLabel#StepsNotice {{
        color: {TEXT_SECONDARY};
        font-size: 12px;
        padding: 6px 10px 2px 10px;
    }}
    QDialog {{
        background-color: {tab_pane_bg};
    }}
    QDialogButtonBox QPushButton {{
        min-width: 88px;
    }}

    /* —— KeyFlow 设计稿壳层 —— */
    QFrame#TopBar {{
        background-color: {SURFACE_CARD};
        border: none;
        border-bottom: 1px solid {outline};
        min-height: 52px;
    }}
    QLabel#NavLogo {{
        font-size: 20px;
        font-weight: 700;
        color: {ACCENT_UI};
        letter-spacing: -0.5px;
        padding: 0 8px 0 4px;
    }}
    QPushButton#NavTab {{
        background: transparent;
        border: none;
        border-bottom: 2px solid transparent;
        border-radius: 0;
        color: {TEXT_SECONDARY};
        font-weight: 500;
        font-size: 14px;
        padding: 14px 18px 12px 18px;
        margin: 0 2px;
    }}
    QPushButton#NavTab:hover {{
        color: {TEXT_PRIMARY};
        background-color: rgba(29, 102, 213, 0.06);
    }}
    QPushButton#NavTab:checked {{
        color: {ACCENT_UI};
        font-weight: 600;
        border-bottom: 2px solid {ACCENT_UI};
    }}
    QToolButton#NavIconBtn {{
        background: transparent;
        border: none;
        border-radius: 999px;
        padding: 8px;
        min-width: 36px;
        min-height: 36px;
    }}
    QToolButton#NavIconBtn:hover {{
        background-color: rgba(0, 0, 0, 0.05);
    }}
    QPushButton#NavAvatar {{
        background-color: #E8EDF5;
        border: 1px solid {outline};
        border-radius: 999px;
        min-width: 36px;
        min-height: 36px;
        padding: 0;
    }}
    QPushButton#NavAvatar:hover {{
        background-color: #DCE4F0;
    }}

    QFrame#SideBar {{
        background-color: {SIDEBAR_BG};
        border: 1px solid {outline};
        border-radius: 12px;
    }}
    QLabel#SideTitle {{
        font-size: 15px;
        font-weight: 700;
        color: {TEXT_PRIMARY};
    }}
    QLabel#SideSubtitle {{
        font-size: 11px;
        color: {TEXT_SECONDARY};
        padding-bottom: 8px;
    }}
    QPushButton#SideItem {{
        text-align: left;
        padding: 12px 14px;
        border: none;
        border-radius: 10px;
        background: transparent;
        color: {TEXT_SECONDARY};
        font-weight: 500;
    }}
    QPushButton#SideItem:hover {{
        background-color: rgba(29, 102, 213, 0.06);
        color: {TEXT_PRIMARY};
    }}
    QPushButton#SideItem:checked {{
        background-color: rgba(29, 102, 213, 0.12);
        color: {ACCENT_UI};
        font-weight: 600;
    }}

    QFrame#DashCard {{
        background-color: {card_bg};
        border: 1px solid {outline};
        border-radius: 12px;
    }}
    QLabel#PanelTitle {{
        font-size: 15px;
        font-weight: 700;
        color: {TEXT_PRIMARY};
    }}
    QPushButton#IconCircleBtn {{
        background-color: rgba(29, 102, 213, 0.12);
        border: none;
        border-radius: 999px;
        min-width: 32px;
        min-height: 32px;
        padding: 0;
    }}
    QPushButton#IconCircleBtn:hover {{
        background-color: rgba(29, 102, 213, 0.22);
    }}

    QListWidget#MacroCardList {{
        background-color: transparent;
        border: none;
        padding: 0 2px 0 0;
        outline: none;
    }}
    QListWidget#MacroCardList::item {{
        background: transparent;
        border: none;
        border-radius: 0;
        margin-bottom: 10px;
        padding: 0;
        min-height: 76px;
    }}
    QListWidget#MacroCardList::item:selected {{
        background: transparent;
        border: none;
    }}
    QListWidget#MacroCardList::item:hover:!selected {{
        background: transparent;
    }}

    QFrame#MacroCardRow {{
        background-color: {list_bg};
        border: 1px solid {outline};
        border-radius: 10px;
    }}
    QFrame#MacroCardRow:hover {{
        border-color: rgba(29, 102, 213, 0.28);
    }}
    QFrame#MacroCardRow[selected="true"] {{
        border: 1px solid rgba(29, 102, 213, 0.45);
        border-left: 4px solid {ACCENT_UI};
    }}
    QLabel#MacroCardTitle {{
        font-size: 14px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
    }}
    QLabel#MacroCardSubtitle {{
        font-size: 12px;
        color: {TEXT_SECONDARY};
    }}
    QToolButton#MacroCardMenuBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        font-size: 17px;
        font-weight: 700;
        color: {TEXT_SECONDARY};
        padding: 0 4px;
        min-width: 28px;
        min-height: 28px;
    }}
    QToolButton#MacroCardMenuBtn:hover {{
        background-color: rgba(0, 0, 0, 0.07);
    }}

    QPushButton#DashedAction {{
        background-color: transparent;
        border: 2px dashed {outline};
        border-radius: 10px;
        color: {TEXT_SECONDARY};
        font-weight: 500;
        padding: 14px 16px;
        min-height: 20px;
    }}
    QPushButton#DashedAction:hover {{
        border-color: {ACCENT_UI};
        color: {ACCENT_UI};
        background-color: rgba(29, 102, 213, 0.04);
    }}

    QFrame#FooterBar {{
        background-color: {FOOTER_BG};
        border-top: 1px solid {outline};
        min-height: 40px;
    }}
    QLabel#FooterStatus {{
        font-size: 12px;
        color: {TEXT_SECONDARY};
        padding: 0 4px;
    }}
    QPushButton#FooterLink {{
        background: transparent;
        border: none;
        color: {ACCENT_UI};
        font-size: 12px;
        font-weight: 500;
        padding: 6px 10px;
        text-decoration: none;
    }}
    QPushButton#FooterLink:hover {{
        text-decoration: underline;
        color: {ACCENT_UI_DARK};
    }}

    QLineEdit#HotkeyField {{
        color: {ACCENT_UI};
        font-weight: 600;
    }}

    QLabel#SettingsHero {{
        font-size: 16px;
        font-weight: 700;
        color: {ACCENT_UI};
        letter-spacing: -0.2px;
    }}

    QStackedWidget#MainStack {{
        background-color: {root_bg};
    }}
    QWidget#DashboardPage {{
        background-color: {root_bg};
    }}
    QWidget#RecordPage, QWidget#LibraryPage {{
        background-color: {root_bg};
    }}
    QWidget#StackPage {{
        background-color: {root_bg};
    }}

    QLabel#StepIndexCircle {{
        min-width: 28px;
        max-width: 28px;
        min-height: 28px;
        max-height: 28px;
        border-radius: 14px;
        background-color: rgba(29, 102, 213, 0.15);
        color: {ACCENT_UI};
        font-weight: 700;
        font-size: 13px;
    }}
    QLabel#StepMainLine {{
        font-size: 14px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
    }}
    QLabel#StepSubLine {{
        font-size: 11px;
        font-weight: 600;
        color: {TEXT_SECONDARY};
        letter-spacing: 0.6px;
    }}
    QLabel#DelayMsOrange {{
        color: #ea8600;
        font-weight: 700;
    }}
    QFrame#StepDesignRow {{
        background-color: {SURFACE_CARD};
        border: 1px solid {outline};
        border-radius: 10px;
    }}
    QLabel#StepGrip {{
        color: #B0B8C4;
        font-size: 16px;
        padding: 4px;
    }}
    """
