"""Classic launcher styling: textured panels, flat hard-edged controls, no gradients."""

GREEN = "#4f8a2b"
GREEN_LIGHT = "#6fae3d"
GREEN_DARK = "#1f3a10"
LINK = "#a9b8ff"

STYLESHEET = f"""
QWidget#root {{ background: #1b1b1b; }}

QTextBrowser#noticeText {{
    background: transparent; color: #dedede; border: none; font-size: 11pt;
}}
QTextBrowser#noticeText QScrollBar:vertical {{
    background: rgba(0, 0, 0, 90); width: 10px; margin: 0; border: none;
}}
QTextBrowser#noticeText QScrollBar::handle:vertical {{
    background: rgba(255, 255, 255, 70); min-height: 24px; border: none;
}}
QTextBrowser#noticeText QScrollBar::handle:vertical:hover {{ background: rgba(255, 255, 255, 110); }}
QTextBrowser#noticeText QScrollBar::add-line:vertical, QTextBrowser#noticeText QScrollBar::sub-line:vertical {{
    height: 0; border: none; background: none;
}}
QTextBrowser#noticeText QScrollBar::add-page:vertical, QTextBrowser#noticeText QScrollBar::sub-page:vertical {{
    background: none;
}}
QLabel#sidebar {{ color: #dedede; font-size: 10pt; }}

QWidget#bottomBar QLabel {{ color: #eeeeee; }}
QLabel#fieldLabel {{ color: #eeeeee; }}
QLabel#accountName {{ color: #ffffff; font-weight: bold; }}
QLabel#accountDetail {{ color: #d6cbbd; font-size: 9pt; }}

QPushButton {{
    background: #e8e8e8; color: #111111; padding: 4px 14px;
    border: 2px solid #111; border-top-color: #ffffff; border-left-color: #ffffff;
    border-radius: 0;
}}
QPushButton:hover {{ background: #f4f4f4; }}
QPushButton:pressed {{ background: #d0d0d0; border-top-color: #111; border-left-color: #111; }}
QPushButton:disabled {{ color: #8a8a8a; background: #bdbdbd; border-top-color: #d6d6d6; border-left-color: #d6d6d6; }}

QPushButton#playButton {{
    background: {GREEN}; color: #ffffff; font-size: 14pt; font-weight: bold;
    padding: 6px 14px; border: 2px solid {GREEN_DARK};
    border-top-color: {GREEN_LIGHT}; border-left-color: {GREEN_LIGHT};
}}
QPushButton#playButton:hover {{ background: #5a9a32; }}
QPushButton#playButton:pressed {{ border-top-color: {GREEN_DARK}; border-left-color: {GREEN_DARK}; }}
QPushButton#playButton:disabled {{
    background: #55624a; color: #a7b09c; border-color: #2b3324;
}}

QComboBox {{
    background: #ffffff; color: #111111; border: 2px solid #111;
    padding: 3px 6px; border-radius: 0; min-width: 140px;
}}
QComboBox:disabled {{ color: #777777; background: #dddddd; }}
QComboBox QAbstractItemView {{ background: #ffffff; color: #111; selection-background-color: {GREEN}; selection-color: #fff; }}

QWidget#statusStrip {{ background: #141414; border-top: 1px solid #000; }}
QWidget#statusStrip QLabel {{ color: #b8b8b8; font-size: 9pt; }}
QLabel#disclaimer {{ color: #e0c060; font-size: 8pt; font-weight: bold; }}
QProgressBar {{
    background: #2e2e2e; border: 1px solid #000; border-radius: 0; max-height: 10px;
}}
QProgressBar::chunk {{ background: {GREEN}; }}

QToolTip {{ background: #1e1e1e; color: #f0f0f0; border: 1px solid #555; }}
"""
