"""Giao diện: bảng màu, QSS và bộ biểu tượng nét vẽ (SVG nội tuyến, không cần tệp ngoài)."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ACCENT = "#1D5FA8"
ACCENT_HOVER = "#174E8A"
ACCENT_SOFT = "#E6EEF8"
TEXT = "#1F2329"
MUTED = "#5F6773"
BORDER = "#D5D9DF"
SURFACE = "#FFFFFF"
WINDOW = "#F3F4F6"
CANVAS = "#3A3F47"
DANGER = "#B42318"
DANGER_SOFT = "#FDECEA"
OK = "#1E7A3E"

QSS = f"""
* {{ color: {TEXT}; }}
QMainWindow, QDialog {{ background: {WINDOW}; }}
QToolTip {{ background: {TEXT}; color: white; border: none; padding: 4px 6px; }}

QToolBar {{ background: {SURFACE}; border: none; border-bottom: 1px solid {BORDER}; padding: 4px 6px; spacing: 2px; }}
QToolBar::separator {{ background: {BORDER}; width: 1px; margin: 6px 8px; }}
QToolButton {{ border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; }}
QToolButton:hover {{ background: {ACCENT_SOFT}; }}
QToolButton:pressed {{ background: #D3E0F1; }}
QToolButton:disabled {{ color: #A3A9B2; }}
QToolButton#primary {{ background: {ACCENT}; color: white; font-weight: 600; }}
QToolButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QToolButton#primary:disabled {{ background: #9DB5D3; color: #EEF2F7; }}

QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; }}
QLabel#cardTitle {{ font-weight: 600; font-size: 10.5pt; color: {TEXT}; }}
QLabel#cardHint, QLabel#hint {{ color: {MUTED}; }}
QLabel#fieldLabel {{ color: {MUTED}; }}
QLabel#paneTitle {{ color: #E8EAED; font-weight: 600; padding: 5px 10px; background: #343A42; font-size: 10pt; }}
QLabel#issueTitle {{ color: {DANGER}; font-weight: 600; font-size: 10.5pt; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextBrowser, QListWidget, QTableWidget {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 5px; selection-background-color: {ACCENT}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ padding: 3px 6px; min-height: 20px; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QLineEdit:disabled, QDoubleSpinBox:disabled {{ background: {WINDOW}; color: #9AA0A8; }}
*[missing="true"] {{ background: {DANGER_SOFT}; border: 1px solid #E8A39B; }}

QPushButton {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton:disabled {{ color: #A3A9B2; border-color: #E3E6EA; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border-color: {ACCENT}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; color: white; }}
QPushButton#primary:disabled {{ background: #9DB5D3; border-color: #9DB5D3; color: #EEF2F7; }}

QHeaderView::section {{ background: #F7F8FA; border: none; border-bottom: 1px solid {BORDER};
    border-right: 1px solid #ECEEF1; padding: 5px 6px; font-weight: 600; color: {MUTED}; }}
QTableWidget {{ gridline-color: #ECEEF1; alternate-background-color: #FAFBFC; }}
QTableWidget::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}

QSplitter::handle {{ background: {BORDER}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QScrollArea {{ border: none; background: {WINDOW}; }}
QScrollArea > QWidget > QWidget {{ background: {WINDOW}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C4C9D0; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C4C9D0; border-radius: 4px; min-width: 30px; }}

QStatusBar {{ background: {SURFACE}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}
QLabel#badgeOn {{ background: #E4F3EA; color: {OK}; border-radius: 9px; padding: 2px 10px; font-weight: 600; }}
QLabel#badgeOff {{ background: #F0F1F3; color: {MUTED}; border-radius: 9px; padding: 2px 10px; font-weight: 600; }}
QLabel#busy {{ color: {ACCENT}; font-weight: 600; }}

QCheckBox {{ spacing: 6px; }}

QFrame#topbar {{ background: #1B2A3D; }}
QLabel#brand {{ color: white; font-size: 12pt; font-weight: 700; }}
QLabel#topmau {{ color: #E8EEF6; font-size: 10pt; }}
QFrame#topsep {{ background: #3A4B62; }}
QPushButton#topbtn {{ background: transparent; color: #E8EEF6; border: 1px solid #4A5D78; padding: 3px 12px; }}
QPushButton#topbtn:hover {{ background: #2A3D55; color: white; }}

QFrame#stepbar {{ background: {SURFACE}; border-bottom: 1px solid {BORDER}; }}
QToolButton#stepbtn {{ border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 12px; background: {SURFACE};
    font-weight: 600; }}
QToolButton#stepbtn:hover {{ border-color: {ACCENT}; background: {ACCENT_SOFT}; }}
QToolButton#stepbtn:disabled {{ color: #A3A9B2; border-color: #E6E8EC; background: #FAFAFB; }}
QToolButton#stepbtn[primary="true"] {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QToolButton#stepbtn[primary="true"]:hover {{ background: {ACCENT_HOVER}; }}
QLabel#nexthint {{ color: {MUTED}; }}

QFrame#banner {{ background: #E4F3EA; border-bottom: 1px solid #B9DEC6; }}
QFrame#banner[bad="true"] {{ background: {DANGER_SOFT}; border-bottom: 1px solid #E8A39B; }}

QFrame#viewbar {{ background: #2A2F36; }}
QToolButton#seg {{ color: #C9CED6; border: 1px solid #4A515B; border-radius: 0; padding: 4px 9px; background: #2F353D; }}
QToolButton#seg:checked {{ background: #E8EAED; color: #1F2329; border-color: #E8EAED; font-weight: 600; }}
QToolButton#seg:hover:!checked {{ background: #3A414B; }}
QToolButton#viewtool {{ color: #E8EAED; border: 1px solid transparent; border-radius: 5px; padding: 3px 7px; font-weight: 600; }}
QToolButton#viewtool:hover {{ background: #3A414B; }}
QToolButton#viewtool:disabled {{ color: #6B727C; }}
QComboBox#filmcombo {{ background: #3A414B; color: #F1F3F5; border: 1px solid #4A515B; font-weight: 600; }}
QComboBox#filmcombo:disabled {{ color: #8A919A; }}
QLabel#zoom {{ color: #C9CED6; }}
QToolButton#plainbtn {{ border: 1px solid {BORDER}; border-radius: 5px; padding: 3px 8px; background: {SURFACE}; }}
QToolButton#plainbtn:hover {{ border-color: {ACCENT}; background: {ACCENT_SOFT}; }}
QToolButton#plainbtn:disabled {{ color: #A3A9B2; border-color: #E6E8EC; }}
QFrame#aipanel {{ background: {SURFACE}; border-left: 1px solid {BORDER}; }}
QLabel#fileName {{ font-weight: 600; }}
QGraphicsView {{ border: none; background: {CANVAS}; }}
"""

# Biểu tượng nét vẽ 24x24 (phong cách đường mảnh), màu thay bằng {c}
_ICONS = {
    "open": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "ref": '<rect x="4" y="3" width="13" height="17" rx="2"/><path d="M8 3v17M20 7v13a1 1 0 0 1-1 1H8"/>',
    "ai": '<path d="M12 3l1.8 4.6L18 9l-4.2 1.4L12 15l-1.8-4.6L6 9l4.2-1.4z"/><path d="M18 15l.8 2.2L21 18l-2.2.8L18 21l-.8-2.2L15 18l2.2-.8z"/>',
    "preview": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "prev": '<path d="M15 6l-6 6 6 6"/>',
    "next": '<path d="M9 6l6 6-6 6"/>',
    "export": '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M5 19h14"/>',
    "measure": '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "send": '<path d="M4 12l16-8-6 16-2-7z"/>',
    "check": '<path d="M5 12l5 5 9-10"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/>',
    "plates": '<rect x="3" y="6" width="13" height="13" rx="1.5"/><path d="M7 3h12a2 2 0 0 1 2 2v12"/>',
    "warn": '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17v.5"/>',
}


def icon(name: str, color: str = TEXT, size: int = 20) -> QIcon:
    body = _ICONS[name]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    ico = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size * scale, size * scale)); p.end()
        pm.setDevicePixelRatio(scale)
        ico.addPixmap(pm)
    dis = svg.replace(f'stroke="{color}"', 'stroke="#A3A9B2"')
    pm = QPixmap(size * 2, size * 2); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(dis.encode())).render(p, QRectF(0, 0, size * 2, size * 2)); p.end()
    pm.setDevicePixelRatio(2)
    ico.addPixmap(pm, QIcon.Disabled)
    return ico


def _arrow_files() -> dict[str, str]:
    """Mũi tên nhỏ cho ô chọn / ô số (QSS chỉ nhận đường dẫn tệp)."""
    import os
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "ttkhungbang_ui")
    os.makedirs(d, exist_ok=True)
    out = {}
    for name, path in (("down", '<path d="M6 9l6 6 6-6"/>'), ("up", '<path d="M6 15l6-6 6 6"/>')):
        _ICONS["_" + name] = path
        f = os.path.join(d, f"{name}.png")
        icon("_" + name, MUTED, 12).pixmap(QSize(24, 24)).save(f)
        out[name] = f.replace("\\", "/")
    return out


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    f = QFont("Segoe UI", 9); f.setStyleHint(QFont.SansSerif)
    app.setFont(f)
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor(WINDOW)); pal.setColor(QPalette.Base, QColor(SURFACE))
    pal.setColor(QPalette.Highlight, QColor(ACCENT)); pal.setColor(QPalette.Text, QColor(TEXT))
    pal.setColor(QPalette.WindowText, QColor(TEXT)); pal.setColor(QPalette.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.Button, QColor(SURFACE))
    app.setPalette(pal)
    try:
        a = _arrow_files()
        extra = f"""
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({a['down']}); width: 12px; height: 12px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ border: none; width: 18px; background: transparent; }}
QAbstractSpinBox::up-arrow {{ image: url({a['up']}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({a['down']}); width: 10px; height: 10px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {ACCENT_SOFT}; }}
"""
    except Exception:          # không tạo được tệp tạm: dùng mũi tên mặc định
        extra = ""
    app.setStyleSheet(QSS + extra)
