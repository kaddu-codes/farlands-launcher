"""Classic, flat, hard-edged styling. No gradients, no big radii."""

GREEN = "#4f8a2b"
GREEN_LIGHT = "#6fae3d"
GREEN_DARK = "#1f3a10"

STYLESHEET = f"""
QWidget#root {{ background: #2e2e2e; }}

QWidget#header {{ background: #1e1e1e; border-bottom: 2px solid #111; }}
QLabel#subtitle {{ color: #a0a0a0; font-weight: bold; }}

QFrame#noticeBoard {{
    background: #ece6d6; border: 2px solid #111; margin: 10px;
}}
QLabel#noticeTitle {{
    background: #d8d0bb; color: #2a2a2a; font-weight: bold;
    padding: 4px 8px; border-bottom: 1px solid #b4ab93;
}}
QTextBrowser#noticeText {{
    background: #ece6d6; color: #2a2a2a; border: none; padding: 6px;
}}

QWidget#bottomBar {{ background: #3a3a3a; border-top: 2px solid #111; }}
QWidget#bottomBar QLabel {{ color: #dcdcdc; }}
QLabel#fieldLabel {{ color: #a0a0a0; font-size: 9pt; }}
QLabel#accountName {{ color: #ffffff; font-weight: bold; }}
QLabel#accountDetail {{ color: #a0a0a0; font-size: 9pt; }}

QPushButton {{
    background: #5a5a5a; color: #f0f0f0; padding: 4px 12px;
    border: 2px solid #111; border-top-color: #7a7a7a; border-left-color: #7a7a7a;
    border-radius: 0;
}}
QPushButton:hover {{ background: #676767; }}
QPushButton:pressed {{ border-top-color: #111; border-left-color: #111; }}
QPushButton:disabled {{ color: #8a8a8a; background: #4a4a4a; border-top-color: #5a5a5a; border-left-color: #5a5a5a; }}

QPushButton#playButton {{
    background: {GREEN}; color: #ffffff; font-size: 15pt; font-weight: bold;
    padding: 8px 40px; border: 2px solid {GREEN_DARK};
    border-top-color: {GREEN_LIGHT}; border-left-color: {GREEN_LIGHT};
}}
QPushButton#playButton:hover {{ background: #5a9a32; }}
QPushButton#playButton:pressed {{ border-top-color: {GREEN_DARK}; border-left-color: {GREEN_DARK}; }}
QPushButton#playButton:disabled {{
    background: #46533c; color: #9aa58f; border-color: #2b3324;
}}

QComboBox {{
    background: #232323; color: #f0f0f0; border: 2px solid #111;
    padding: 3px 6px; border-radius: 0; min-width: 220px;
}}
QComboBox:disabled {{ color: #8a8a8a; }}
QComboBox QAbstractItemView {{ background: #232323; color: #f0f0f0; selection-background-color: {GREEN}; }}

QWidget#statusStrip {{ background: #1e1e1e; border-top: 1px solid #111; }}
QWidget#statusStrip QLabel {{ color: #b8b8b8; font-size: 9pt; }}
QProgressBar {{
    background: #2e2e2e; border: 1px solid #111; border-radius: 0; max-height: 10px;
}}
QProgressBar::chunk {{ background: {GREEN}; }}

QToolTip {{ background: #1e1e1e; color: #f0f0f0; border: 1px solid #555; }}
"""
