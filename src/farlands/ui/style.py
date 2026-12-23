"""Styling after the launcher used until Minecraft 1.5: dark stone and dirt, plain light controls."""

from farlands.ui.textures import TEXTURES

_ICONS = TEXTURES.as_posix()  # Qt style sheets need file paths

GREEN = "#4f8a2b"
GREEN_LIGHT = "#6fae3d"
LINK = "#aaaaff"
TEXT = "#e0d0d0"  # the old launcher's warm off-white

STYLESHEET = f"""
QWidget#root {{ background: #1b1b1b; }}

QTextBrowser#noticeText {{
    background: transparent; color: {TEXT}; border: none; font-size: 11pt;
}}
QScrollBar:vertical {{ background: rgba(0, 0, 0, 90); width: 10px; margin: 0; border: none; }}
QScrollBar:horizontal {{ background: rgba(0, 0, 0, 90); height: 10px; margin: 0; border: none; }}
QScrollBar::handle {{ background: rgba(255, 255, 255, 70); border: none; }}
QScrollBar::handle:vertical {{ min-height: 24px; }}
QScrollBar::handle:horizontal {{ min-width: 24px; }}
QScrollBar::handle:hover {{ background: rgba(255, 255, 255, 110); }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QLabel#sidebar {{ color: {TEXT}; font-size: 10pt; }}

QWidget#bottomBar QLabel {{ color: {TEXT}; }}
QLabel#fieldLabel {{ color: {TEXT}; }}

QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:0.5 #f6f6f6, stop:1 #dedede);
    color: #111111; padding: 4px 14px;
    border: 1px solid #8c8c8c; border-bottom-color: #4a4a4a; border-radius: 4px;
}}
QPushButton:hover {{ background: #e6e9ff; }}
QPushButton:pressed {{ background: #c9c9d6; }}
QPushButton:disabled {{ color: #6f6f6f; background: #a9a9a9; border-color: #777777; }}
QPushButton:focus {{ border-color: {LINK}; }}
QPushButton#playButton {{ font-weight: bold; }}

QPushButton#linkButton {{
    background: transparent; border: none; padding: 0; color: {LINK}; text-decoration: underline;
}}
QPushButton#linkButton:hover, QPushButton#linkButton:focus {{ color: #ffffff; }}
QPushButton#linkButton:disabled {{ color: #7a7486; }}

QFrame#accountField {{ background: #ffffff; border: 1px solid #777777; }}
QFrame#accountField QLabel#accountName {{ color: #111111; font-weight: normal; }}
QFrame#accountField QLabel#accountDetail {{ color: #666666; font-size: 9pt; }}

QComboBox {{
    background: #ffffff; color: #111111; border: 1px solid #777777;
    padding: 3px 6px; border-radius: 0;
}}
QComboBox::drop-down {{ width: 20px; border: none; }}
QComboBox::down-arrow {{ image: url("{_ICONS}/arrow_down.png"); width: 7px; height: 4px; }}
QComboBox:disabled {{ color: #777777; background: #dddddd; }}
QComboBox QAbstractItemView {{ background: #ffffff; color: #111; selection-background-color: {GREEN}; selection-color: #fff; }}

QWidget#statusStrip {{ background: #141414; border-top: 1px solid #000; }}
QWidget#statusStrip QLabel {{ color: #b8b8b8; font-size: 9pt; }}
QWidget#statusStrip QLabel#disclaimer {{ color: #8f8f8f; font-size: 7pt; }}
QProgressBar {{
    background: #2e2e2e; border: 1px solid #000; border-radius: 0; max-height: 10px;
}}
QProgressBar::chunk {{ background: {GREEN}; }}

/* Dialogs: the same stone, light text and controls as the main window. */
QDialog {{ background: #262626; }}
QDialog QLabel, QDialog QCheckBox, QDialog QRadioButton {{ color: {TEXT}; background: transparent; }}
QDialog QLabel:disabled, QDialog QCheckBox:disabled, QDialog QRadioButton:disabled {{ color: #a0a0a0; }}
QDialogButtonBox {{ dialogbuttonbox-buttons-have-icons: 0; }}
QDialog QPushButton:default {{ border: 2px solid {LINK}; padding: 3px 13px; }}
QDialog QPushButton:default:disabled {{ border-color: #777777; }}

QLineEdit, QSpinBox {{
    background: #ffffff; color: #111111; border: 1px solid #777777; border-radius: 0; padding: 3px 5px;
    selection-background-color: {GREEN}; selection-color: #ffffff;
}}
QLineEdit:focus, QSpinBox:focus {{ border-color: {GREEN_LIGHT}; }}
QLineEdit:disabled, QLineEdit:read-only {{ background: #c4c4c4; color: #444444; }}

QSpinBox {{ padding-right: 20px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 18px; border: none; background: #e8e8e8; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: #cfcfcf; }}
QSpinBox::up-arrow {{ image: url("{_ICONS}/arrow_up.png"); width: 7px; height: 4px; }}
QSpinBox::down-arrow {{ image: url("{_ICONS}/arrow_down.png"); width: 7px; height: 4px; }}

QCheckBox, QRadioButton {{ spacing: 7px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 12px; height: 12px; background: #ffffff; border: 2px solid #8a8a8a;
}}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {GREEN_LIGHT}; }}
QCheckBox::indicator:checked {{ image: url("{_ICONS}/check.png"); }}
QRadioButton::indicator:checked {{
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {GREEN}, stop:0.55 {GREEN}, stop:0.65 #ffffff, stop:1 #ffffff);
}}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: #8a8a8a; border-color: #555555; }}

QScrollArea#sidebarScroll, QScrollArea#sidebarScroll > QWidget > QWidget {{ background: transparent; border: none; }}

QGroupBox {{
    background: rgba(0, 0, 0, 80); border: 2px solid #111; border-radius: 0;
    margin-top: 22px; padding: 8px 6px 6px 6px; color: #ffffff; font-weight: bold;
}}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; padding: 0 0 4px 0; color: #ffffff; }}

QTabWidget::pane {{ border: 2px solid #111; background: rgba(0, 0, 0, 60); top: -2px; }}
QTabBar::tab {{
    background: #3a3a3a; color: #cfcfcf; border: 2px solid #111; padding: 5px 14px; margin-right: 2px;
}}
QTabBar::tab:selected {{ background: #e8e8e8; color: #111111; }}
QTabBar::tab:hover:!selected {{ background: #4a4a4a; }}

QListWidget, QPlainTextEdit {{
    background: rgba(0, 0, 0, 130); color: {TEXT}; border: 2px solid #111; border-radius: 0;
    selection-background-color: {GREEN}; selection-color: #ffffff; outline: none;
}}
QListWidget::item {{ padding: 4px 6px; }}
QListWidget::item:hover:!selected {{ background: rgba(255, 255, 255, 25); }}
QListWidget::item:selected {{ background: {GREEN}; color: #ffffff; }}
QListWidget::item:disabled {{ color: #7d7d7d; }}

QToolTip {{ background: #1e1e1e; color: #f0f0f0; border: 1px solid #555; }}
"""
