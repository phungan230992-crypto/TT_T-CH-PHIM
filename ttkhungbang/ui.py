"""Giao diện TT Khung Bảng (PySide6)."""
from __future__ import annotations

import json
import os
import time
import traceback

import numpy as np
import pymupdf as fitz
from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGraphicsPixmapItem,
                               QGraphicsRectItem, QGraphicsScene, QGraphicsView, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QTextBrowser, QToolBar, QToolButton, QVBoxLayout,
                               QWidget)

from . import __version__, analysis, logutil, theme
from . import pdftools as T
from . import separation as S
from .claude_client import DEFAULT_MODEL, ChatSession, ClaudeError, ClaudeService
from .models import CHE_DO, Plan, Plate, hex_to_rgb

APP_TITLE = f"TT Khung Bảng {__version__}"


# ================================================================ chạy nền

class _Sig(QObject):
    ok = Signal(object)
    fail = Signal(str)


class Job(QRunnable):
    def __init__(self, fn, *a, **kw):
        super().__init__()
        self.fn, self.a, self.kw = fn, a, kw
        self.sig = _Sig()
        self.setAutoDelete(False)

    def run(self):
        try:
            r = self.fn(*self.a, **self.kw)
        except (ClaudeError, S.SeparationError) as e:
            self.sig.fail.emit(str(e))
        except Exception as e:  # noqa: BLE001
            logutil.log("Lỗi: " + "".join(traceback.format_exception(e))[-2000:])
            self.sig.fail.emit(f"{type(e).__name__}: {e}")
        else:
            self.sig.ok.emit(r)


def np_to_qimage(a: np.ndarray) -> QImage:
    a = np.ascontiguousarray(a)
    if a.ndim == 2:
        return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_Grayscale8).copy()
    return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888).copy()


# ================================================================ màn hình key

class KeyDialog(QDialog):
    """Nhập Claude API key mỗi lần mở phần mềm. Key chỉ giữ trong bộ nhớ của phiên chạy."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Kết nối Claude")
        self.setMinimumWidth(520)
        self.service: ClaudeService | None = None
        self.offline = False
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 22, 24, 20); lay.setSpacing(12)
        head = QHBoxLayout()
        ic = QLabel(); ic.setPixmap(theme.icon("key", theme.ACCENT, 28).pixmap(28, 28)); head.addWidget(ic)
        t = QLabel(f"<span style='font-size:13pt;font-weight:600'>{APP_TITLE}</span><br>"
                   f"<span style='color:{theme.MUTED}'>Kết nối Claude cho phiên làm việc này</span>")
        head.addWidget(t, 1); lay.addLayout(head)
        note = QLabel("Key chỉ giữ trong bộ nhớ khi phần mềm đang mở: không lưu, không ghi log. "
                      "Không có key vẫn tách phim được ở chế độ offline.")
        note.setWordWrap(True); note.setObjectName("hint"); lay.addWidget(note)
        form = QFormLayout(); form.setHorizontalSpacing(12); form.setVerticalSpacing(10)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("sk-ant-...")
        self.key.setObjectName("key")
        self.show_key = QCheckBox("Hiện")
        self.show_key.toggled.connect(lambda v: self.key.setEchoMode(QLineEdit.Normal if v else QLineEdit.Password))
        row = QHBoxLayout(); row.addWidget(self.key); row.addWidget(self.show_key)
        form.addRow("API key:", row)
        self.model = QComboBox(); self.model.setEditable(True)
        self.model.addItems([DEFAULT_MODEL, "claude-sonnet-5-5", "claude-fable-5-2"])
        form.addRow("Model:", self.model)
        lay.addLayout(form)
        self.status = QLabel("Chưa kiểm tra.")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        btns = QHBoxLayout()
        self.btn_test = QPushButton("Kiểm tra kết nối")
        self.btn_go = QPushButton("Vào phần mềm"); self.btn_go.setEnabled(False); self.btn_go.setObjectName("primary")
        self.btn_off = QPushButton("Dùng offline")
        btns.addWidget(self.btn_off); btns.addStretch(); btns.addWidget(self.btn_test); btns.addWidget(self.btn_go)
        lay.addLayout(btns)
        self.btn_test.clicked.connect(self.test)
        self.btn_go.clicked.connect(self.accept)
        self.btn_off.clicked.connect(self.go_offline)
        self.key.textChanged.connect(lambda: (self.btn_go.setEnabled(False), self.status.setText("Chưa kiểm tra.")))
        self.pool = QThreadPool.globalInstance()
        self._t0 = 0.0
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick)

    def _tick(self):
        self.status.setText(f"Đang kiểm tra… {time.time() - self._t0:.0f} giây")

    def test(self):
        k = self.key.text().strip()
        if not k:
            self.status.setText("<span style='color:#b00'>Chưa nhập API key. Nhập key hoặc bấm Dùng offline.</span>")
            return
        svc = ClaudeService(k, self.model.currentText())
        self.btn_test.setEnabled(False)
        self._t0 = time.time(); self._timer.start(250); self._tick()
        job = Job(svc.test_connection)

        def ok(model):
            self._timer.stop(); self.btn_test.setEnabled(True)
            self.service = svc
            self.status.setText(f"<span style='color:#070'>Kết nối được. Model trả lời: {model} "
                                f"({time.time() - self._t0:.1f} giây).</span>")
            self.btn_go.setEnabled(True)
            logutil.log(f"Kiểm tra kết nối Claude: đạt, model {model}")

        def fail(msg):
            self._timer.stop(); self.btn_test.setEnabled(True)
            self.service = None
            self.status.setText(f"<span style='color:#b00'>Không kết nối được: {msg}</span>")
            logutil.log(f"Kiểm tra kết nối Claude: lỗi ({msg})")

        job.sig.ok.connect(ok); job.sig.fail.connect(fail)
        self._job = job
        self.pool.start(job)

    def go_offline(self):
        self.offline = True
        self.service = None
        self.key.clear()
        self.accept()


# ================================================================ khung xem ảnh

class ImageView(QGraphicsView):
    rectSelected = Signal(QRectF)   # toạ độ điểm ảnh

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setBackgroundBrush(QColor(theme.CANVAS))
        self.pix = QGraphicsPixmapItem(); self.scene().addItem(self.pix)
        self.overlays: list[QGraphicsRectItem] = []
        self.select_mode = False
        self._start = None
        self._rub: QGraphicsRectItem | None = None

    def set_image(self, img: QImage | None, fit=True):
        self.pix.setPixmap(QPixmap.fromImage(img) if img is not None else QPixmap())
        self.scene().setSceneRect(self.pix.boundingRect())
        if fit:
            self.fit()

    def fit(self):
        if not self.pix.pixmap().isNull():
            self.fitInView(self.pix, Qt.KeepAspectRatio)

    def set_overlays(self, rects: list[tuple[QRectF, str]]):
        for o in self.overlays:
            self.scene().removeItem(o)
        self.overlays = []
        for r, color in rects:
            it = QGraphicsRectItem(r)
            pen = QPen(QColor(color)); pen.setWidthF(2); pen.setCosmetic(True)
            it.setPen(pen)
            c = QColor(color); c.setAlpha(30); it.setBrush(QBrush(c))
            self.scene().addItem(it)
            self.overlays.append(it)

    def wheelEvent(self, e):
        f = 1.2 if e.angleDelta().y() > 0 else 1 / 1.2
        self.scale(f, f)

    def mousePressEvent(self, e):
        if self.select_mode and e.button() == Qt.LeftButton:
            self._start = self.mapToScene(e.position().toPoint())
            self._rub = QGraphicsRectItem(QRectF(self._start, self._start))
            pen = QPen(QColor("#ff8800")); pen.setCosmetic(True); pen.setWidth(2); pen.setStyle(Qt.DashLine)
            self._rub.setPen(pen); self.scene().addItem(self._rub)
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._rub is not None:
            self._rub.setRect(QRectF(self._start, self.mapToScene(e.position().toPoint())).normalized())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._rub is not None:
            r = self._rub.rect(); self.scene().removeItem(self._rub); self._rub = None
            if r.width() > 4 and r.height() > 4:
                self.rectSelected.emit(r.intersected(self.pix.boundingRect()))
            return
        super().mouseReleaseEvent(e)


class Collapsible(QWidget):
    def __init__(self, title: str, body: QWidget, expanded=False):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.btn = QToolButton(); self.btn.setText(title); self.btn.setCheckable(True)
        self.btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn.setArrowType(Qt.RightArrow)
        self.btn.setStyleSheet("QToolButton{border:none;font-weight:600;padding:4px 0;color:%s}" % theme.MUTED)
        self.body = body
        lay.addWidget(self.btn); lay.addWidget(body)
        self.btn.toggled.connect(self._toggle)
        self.btn.setChecked(expanded); self._toggle(expanded)

    def _toggle(self, v):
        self.body.setVisible(v)
        self.btn.setArrowType(Qt.DownArrow if v else Qt.RightArrow)


# ================================================================ cửa sổ chính

PLATE_COLS = ["Thứ tự", "Tên bảng", "Chế độ", "Màu nguồn (hex)", "Dung sai", "Trừ bảng", "Bù mép mm", "Căn cứ"]


class MainWindow(QMainWindow):
    def __init__(self, service: ClaudeService | None):
        super().__init__()
        self.service = service
        self.setWindowTitle(APP_TITLE + ("" if service else "  —  OFFLINE"))
        self.resize(1500, 920)
        self.pool = QThreadPool.globalInstance()
        self.doc: fitz.Document | None = None
        self.pdf_path = ""
        self.ref_path = ""
        self.ref_doc: fitz.Document | None = None
        self.info: S.PageInfo | None = None
        self.plan = Plan()
        self.page_img_scale = 1.0          # điểm ảnh trên point của ảnh gốc
        self.films: list[tuple[Plate, np.ndarray]] = []
        self.film_idx = 0
        self.chat: ChatSession | None = None
        self.pending_proposal: dict | None = None
        self.timings: dict[str, float] = {}
        self.analysis_raw = ""
        self._jobs: list[Job] = []
        self._busy_t0 = 0.0
        self._busy_text = ""
        self._loading = False
        self._build()
        self._busy_timer = QTimer(self); self._busy_timer.timeout.connect(self._busy_tick)
        self.refresh_buttons()

    # ------------------------------------------------------------ dựng giao diện
    def _build(self):
        tb = QToolBar(); tb.setMovable(False); tb.setIconSize(QSize(20, 20))
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); self.addToolBar(tb)

        def act(text, fn, tip="", ico=None, primary=False):
            a = QAction(text, self); a.triggered.connect(fn); a.setToolTip(tip or text)
            if ico:
                a.setIcon(theme.icon(ico, "#FFFFFF" if primary else theme.TEXT))
            tb.addAction(a)
            if primary:
                tb.widgetForAction(a).setObjectName("primary")
            return a
        self.a_open = act("Mở PDF", self.open_pdf, "Mở PDF tài liệu mẫu (Ctrl+O)", "open")
        self.a_open.setShortcut("Ctrl+O")
        self.a_ref = act("Phim tham chiếu", self.open_ref,
                         "Mở phim thợ / bản RIP đã duyệt để Claude đọc nhãn bảng và đối chiếu", "ref")
        self.a_analyze = act("Phân tích", self.analyze, "Phân tích bằng Claude", "ai")
        tb.addSeparator()
        self.a_preview = act("Xem trước phim", self.preview, "Tách và xem trước từng bảng phim (F5)", "preview")
        self.a_preview.setShortcut("F5")
        self.a_prev = act("", lambda: self.show_film(self.film_idx - 1), "Bảng trước (Page Up)", "prev")
        self.a_prev.setShortcut("PgUp")
        self.cb_film = QComboBox(); self.cb_film.setMinimumWidth(260); tb.addWidget(self.cb_film)
        self.cb_film.setPlaceholderText("Chưa có bảng phim")
        self.cb_film.currentIndexChanged.connect(lambda i: self.show_film(i) if i >= 0 else None)
        self.a_next = act("", lambda: self.show_film(self.film_idx + 1), "Bảng sau (Page Down)", "next")
        self.a_next.setShortcut("PgDown")
        tb.addSeparator()
        lab = QLabel("Kéo chuột trên ảnh gốc:"); lab.setObjectName("hint"); tb.addWidget(lab)
        self.cb_drag = QComboBox(); self.cb_drag.addItems(["Di chuyển ảnh", "Chọn vùng hình", "Thêm vùng loại trừ"])
        self.cb_drag.currentIndexChanged.connect(self._drag_mode)
        tb.addWidget(self.cb_drag)
        self.a_redetect = act("Đo lại vùng hình", self.redetect, "Đo lại vùng hình tự động trên PDF", "measure")
        sp = QWidget(); sp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred); tb.addWidget(sp)
        self.a_export = act("Xuất PDF", self.export, "Xuất PDF phim và kiểm tra lại tệp (Ctrl+S)", "export", primary=True)
        self.a_export.setShortcut("Ctrl+S")

        # trung tâm: ảnh gốc | ảnh phim, mỗi khung có thanh tiêu đề
        self.view_src = ImageView(); self.view_film = ImageView()
        self.view_src.rectSelected.connect(self._on_rect)

        def pane(lbl: QLabel, view):
            w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
            lbl.setObjectName("paneTitle"); lay.addWidget(lbl); lay.addWidget(view)
            return w
        self.lbl_src = QLabel("Ảnh gốc — chưa mở PDF")
        self.lbl_film = QLabel("Ảnh phim — bấm Xem trước phim")
        split = QSplitter(Qt.Horizontal); split.setHandleWidth(2)
        split.addWidget(pane(self.lbl_src, self.view_src)); split.addWidget(pane(self.lbl_film, self.view_film))
        split.setStretchFactor(0, 2); split.setStretchFactor(1, 3)

        # cột phải: các thẻ thông số
        panel = QWidget(); pl = QVBoxLayout(panel); pl.setContentsMargins(12, 12, 12, 12); pl.setSpacing(10)

        def card(title: str, hint: str = "", ico: str | None = None):
            f = QFrame(); f.setObjectName("card")
            lay = QVBoxLayout(f); lay.setContentsMargins(14, 10, 14, 12); lay.setSpacing(8)
            head = QHBoxLayout(); head.setSpacing(6)
            if ico:
                il = QLabel(); il.setPixmap(theme.icon(ico, theme.ACCENT, 16).pixmap(16, 16)); head.addWidget(il)
            t = QLabel(title); t.setObjectName("cardTitle"); head.addWidget(t)
            if hint:
                h = QLabel(hint); h.setObjectName("cardHint"); head.addWidget(h)
            head.addStretch()
            lay.addLayout(head)
            pl.addWidget(f)
            return f, lay, head

        def field(text):
            lb = QLabel(text); lb.setObjectName("fieldLabel"); return lb

        # Thẻ 1: mẫu
        _, lay, _ = card("Thông tin mẫu", ico="open")
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        self.ed_ma = QLineEdit()
        self.sp_trang = QSpinBox(); self.sp_trang.setRange(1, 1); self.sp_trang.setFixedWidth(80)
        self.sp_trang.valueChanged.connect(self._page_changed)
        self.cb_size = QComboBox(); self.cb_size.currentIndexChanged.connect(self._size_chosen)
        self.cb_size.setPlaceholderText("Chưa có size")
        g.addWidget(field("Mã mẫu"), 0, 0); g.addWidget(self.ed_ma, 0, 1); g.addWidget(field("Trang"), 0, 2)
        g.addWidget(self.sp_trang, 0, 3)
        g.addWidget(field("Size"), 1, 0); g.addWidget(self.cb_size, 1, 1, 1, 3)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)

        # Thẻ 2: khổ và vùng hình
        _, lay, _ = card("Khổ hình và vùng in", "đơn vị mm", "measure")
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        self.sp_w = self._dspin(0, 3000); self.sp_h = self._dspin(0, 3000)
        self.ck_ratio = QCheckBox("Giữ tỷ lệ"); self.ck_ratio.setChecked(True)
        self.sp_w.valueChanged.connect(lambda v: self._ratio("w"))
        self.sp_h.valueChanged.connect(lambda v: self._ratio("h"))
        g.addWidget(field("Khổ thiết kế"), 0, 0); g.addWidget(field("Rộng"), 0, 1); g.addWidget(self.sp_w, 0, 2)
        g.addWidget(field("Cao"), 0, 3); g.addWidget(self.sp_h, 0, 4); g.addWidget(self.ck_ratio, 0, 5)
        self.sp_bw = self._dspin(-50, 50); self.sp_bh = self._dspin(-50, 50)
        g.addWidget(field("Phần bù khổ phim"), 1, 0); g.addWidget(field("+ngang"), 1, 1); g.addWidget(self.sp_bw, 1, 2)
        g.addWidget(field("+dọc"), 1, 3); g.addWidget(self.sp_bh, 1, 4)
        self.sp_v = [self._dspin(-5000, 5000, 3) for _ in range(4)]
        r = QGridLayout(); r.setContentsMargins(0, 0, 0, 0); r.setHorizontalSpacing(10)
        for i, (labv, s) in enumerate(zip(("x0", "y0", "x1", "y1"), self.sp_v)):
            r.addWidget(field(labv), i // 2, (i % 2) * 2); r.addWidget(s, i // 2, (i % 2) * 2 + 1)
            s.valueChanged.connect(self._vung_changed)
        r.setColumnStretch(4, 1)
        self.w_vung = QWidget(); self.w_vung.setLayout(r)
        g.addWidget(field("Vùng hình trên PDF"), 2, 0, Qt.AlignTop); g.addWidget(self.w_vung, 2, 1, 1, 5)
        self.lbl_vung = QLabel(""); self.lbl_vung.setObjectName("hint"); self.lbl_vung.setWordWrap(True)
        g.addWidget(self.lbl_vung, 3, 1, 1, 5)
        g.setColumnStretch(6, 1)
        lay.addLayout(g)

        # Thẻ 3: phim
        _, lay, _ = card("Phim xuất", ico="export")
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        self.ed_nen = QLineEdit(); self.ed_nen.setFixedWidth(100)
        self.sw_nen = QLabel(); self.sw_nen.setFixedSize(24, 24)
        self.ed_nen.textChanged.connect(lambda t: self._swatch(self.sw_nen, t))
        self.cb_kieu = QComboBox(); self.cb_kieu.addItems(["K liên tục cho RIP", "Nét đen trắng (1 bit)"])
        self.cb_dpi = QComboBox(); self.cb_dpi.addItems(["150", "300", "600"]); self.cb_dpi.setCurrentText("300")
        self.cb_dpi.setFixedWidth(80)
        self.ck_ann = QCheckBox("Bỏ mũi tên / chú thích"); self.ck_ann.setChecked(True)
        g.addWidget(field("Nền (màu đo)"), 0, 0); g.addWidget(self.ed_nen, 0, 1); g.addWidget(self.sw_nen, 0, 2)
        g.addWidget(self.ck_ann, 0, 3, 1, 2)
        g.addWidget(field("Kiểu phim"), 1, 0); g.addWidget(self.cb_kieu, 1, 1, 1, 2)
        g.addWidget(field("dpi"), 1, 3, Qt.AlignRight); g.addWidget(self.cb_dpi, 1, 4)
        g.setColumnStretch(5, 1)
        lay.addLayout(g)

        # Thẻ 4: bảng phim
        _, lay, head = card("Bảng phim", "bấm đúp ô màu bên dưới để thêm vào bảng đang chọn", "plates")
        b = QPushButton(theme.icon("plus", theme.TEXT, 16), "Thêm"); b.clicked.connect(self.add_plate); head.addWidget(b)
        b = QPushButton(theme.icon("trash", theme.TEXT, 16), "Xoá"); b.clicked.connect(self.del_plate); head.addWidget(b)
        self.tbl = QTableWidget(0, len(PLATE_COLS)); self.tbl.setHorizontalHeaderLabels(PLATE_COLS)
        hh = self.tbl.horizontalHeader(); hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True); hh.setHighlightSections(False)
        for c, w in enumerate((56, 170, 150, 170, 70, 110, 80)):
            self.tbl.setColumnWidth(c, w)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.verticalHeader().setDefaultSectionSize(30)
        self.tbl.setAlternatingRowColors(True); self.tbl.setShowGrid(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setMinimumHeight(170)
        lay.addWidget(self.tbl)
        lay.addWidget(field("Màu đo được trong vùng hình"))
        self.lst_colors = QListWidget(); self.lst_colors.setViewMode(QListWidget.IconMode)
        self.lst_colors.setFlow(QListWidget.LeftToRight); self.lst_colors.setWrapping(True)
        self.lst_colors.setSpacing(4); self.lst_colors.setMovement(QListWidget.Static)
        self.lst_colors.setMaximumHeight(84); self.lst_colors.setIconSize(QSize(30, 30))
        self.lst_colors.setFrameShape(QFrame.NoFrame)
        self.lst_colors.itemDoubleClicked.connect(self._color_to_plate)
        lay.addWidget(self.lst_colors)

        # Thẻ 5: cần xác nhận
        self.card_issue, lay, _ = card("Mục cần xác nhận / còn thiếu", ico="warn")
        self.card_issue.findChild(QLabel, "cardTitle").setObjectName("issueTitle")
        self.lst_issue = QListWidget(); self.lst_issue.setMaximumHeight(120); self.lst_issue.setWordWrap(True)
        self.lst_issue.setFrameShape(QFrame.NoFrame)
        lay.addWidget(self.lst_issue)
        self.txt_result = QPlainTextEdit(); self.txt_result.setReadOnly(True); self.txt_result.setMinimumHeight(200)
        self.txt_result.setMaximumHeight(260)
        self.col_result = Collapsible("Kết quả phân tích và thời gian", self.txt_result, expanded=False)
        lay.addWidget(self.col_result)
        pl.addStretch()

        scroll = QScrollArea(); scroll.setWidget(panel); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        # Kĩ Thuật AI: luôn hiện dưới cột thông số
        chat = QFrame(); chat.setObjectName("card")
        cl = QVBoxLayout(chat); cl.setContentsMargins(14, 10, 14, 12); cl.setSpacing(8)
        head = QHBoxLayout()
        il = QLabel(); il.setPixmap(theme.icon("ai", theme.ACCENT, 16).pixmap(16, 16)); head.addWidget(il)
        t = QLabel("Kĩ Thuật AI"); t.setObjectName("cardTitle"); head.addWidget(t)
        h = QLabel("chat góp ý, nhớ thông số hiện tại"); h.setObjectName("cardHint"); head.addWidget(h)
        head.addStretch(); cl.addLayout(head)
        self.chat_view = QTextBrowser(); self.chat_view.setMinimumHeight(120); self.chat_view.setOpenExternalLinks(False)
        self.chat_in = QLineEdit(); self.chat_in.setPlaceholderText("Ví dụ: đổi khổ ngang xuống 200 mm, giữ tỷ lệ")
        self.chat_in.returnPressed.connect(self.send_chat)
        self.btn_send = QPushButton(theme.icon("send", theme.TEXT, 16), "Gửi"); self.btn_send.clicked.connect(self.send_chat)
        self.btn_apply = QPushButton(theme.icon("check", "#FFFFFF", 16), "Áp dụng đề xuất")
        self.btn_apply.setObjectName("primary"); self.btn_apply.clicked.connect(self.apply_proposal)
        cl.addWidget(self.chat_view)
        r = QHBoxLayout(); r.addWidget(self.chat_in, 1); r.addWidget(self.btn_send); r.addWidget(self.btn_apply)
        cl.addLayout(r)
        chat_wrap = QWidget(); cw = QVBoxLayout(chat_wrap); cw.setContentsMargins(12, 0, 12, 12); cw.addWidget(chat)

        side = QSplitter(Qt.Vertical); side.addWidget(scroll); side.addWidget(chat_wrap)
        side.setStretchFactor(0, 3); side.setStretchFactor(1, 1); side.setChildrenCollapsible(False)
        side.setSizes([640, 300])
        side.setMinimumWidth(600)
        main = QSplitter(Qt.Horizontal); main.addWidget(split); main.addWidget(side)
        main.setStretchFactor(0, 3); main.setStretchFactor(1, 2); main.setHandleWidth(1)
        self.setCentralWidget(main)

        self.lbl_status = QLabel("Sẵn sàng."); self.lbl_busy = QLabel(""); self.lbl_busy.setObjectName("busy")
        self.lbl_conn = QLabel()
        if self.service:
            self.lbl_conn.setText(f"●  Claude: {self.service.model}"); self.lbl_conn.setObjectName("badgeOn")
        else:
            self.lbl_conn.setText("○  Offline: tách cục bộ"); self.lbl_conn.setObjectName("badgeOff")
        self.statusBar().addWidget(self.lbl_status, 1); self.statusBar().addPermanentWidget(self.lbl_busy)
        self.statusBar().addPermanentWidget(self.lbl_conn)

    def _dspin(self, lo, hi, dec=2):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(0.5); s.setKeyboardTracking(False)
        s.setMinimumWidth(96); s.setMaximumWidth(120); s.setAlignment(Qt.AlignRight)
        return s

    @staticmethod
    def _swatch(lbl: QLabel, hx: str):
        try:
            r, g, b = hex_to_rgb(hx)
            lbl.setStyleSheet(f"background:rgb({r},{g},{b});border:1px solid #9AA0A8;border-radius:4px")
        except ValueError:
            lbl.setStyleSheet("background:transparent;border:1px dashed #B42318;border-radius:4px")

    # ------------------------------------------------------------ bận / thời gian
    def busy(self, text: str):
        self._busy_text = text; self._busy_t0 = time.time(); self._busy_timer.start(200); self._busy_tick()
        self.refresh_buttons(busy=True)

    def _busy_tick(self):
        self.lbl_busy.setText(f"⏳ {self._busy_text} {time.time() - self._busy_t0:.1f} giây")

    def done(self, key: str | None = None, msg: str = "") -> float:
        dt = time.time() - self._busy_t0
        self._busy_timer.stop(); self.lbl_busy.setText("")
        if key:
            self.timings[key] = dt
            logutil.log(f"Thời gian {key}: {dt:.2f} s")
        if msg:
            self.lbl_status.setText(msg)
        self.refresh_buttons()
        self._show_result_text()
        return dt

    def run(self, fn, ok, text: str, key: str | None, *a):
        self.busy(text)
        job = Job(fn, *a)

        def _ok(r):
            self._jobs.remove(job)
            dt = self.done(key)
            ok(r, dt)

        def _fail(m):
            self._jobs.remove(job)
            self.done(None, "Lỗi: " + m)
            QMessageBox.warning(self, "Lỗi", m)
        job.sig.ok.connect(_ok); job.sig.fail.connect(_fail)
        self._jobs.append(job)
        self.pool.start(job)

    def refresh_buttons(self, busy=False):
        has = self.doc is not None
        self.a_analyze.setEnabled(has and self.service is not None and not busy)
        self.a_analyze.setToolTip("Chế độ offline: nhập thông số tay" if self.service is None else "Phân tích bằng Claude")
        for a in (self.a_preview, self.a_export, self.a_redetect, self.a_ref):
            a.setEnabled(has and not busy)
        self.a_open.setEnabled(not busy)
        nf = len(self.films)
        self.a_prev.setEnabled(nf > 1 and not busy); self.a_next.setEnabled(nf > 1 and not busy)
        self.btn_send.setEnabled(has and self.service is not None and not busy)
        self.btn_apply.setEnabled(self.pending_proposal is not None and not busy)

    # ------------------------------------------------------------ mở PDF
    def open_pdf(self, path: str | None = None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Mở PDF mẫu", "", "PDF (*.pdf)")
            if not path:
                return
        t0 = time.time()
        try:
            doc = T.open_pdf(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Lỗi", f"Không mở được PDF: {e}"); return
        self.doc, self.pdf_path = doc, path
        self.films = []; self.cb_film.clear(); self.view_film.set_image(None)
        self.chat = None; self.pending_proposal = None; self.chat_view.clear()
        self.plan = Plan(trang=1)
        self.timings = {}
        self._loading = True
        self.sp_trang.setRange(1, doc.page_count); self.sp_trang.setValue(1)
        self._loading = False
        self.show_page()
        self.timings["mo_anh_goc"] = time.time() - t0
        logutil.log(f"Mở PDF {os.path.basename(path)}: {doc.page_count} trang, ảnh gốc {self.timings['mo_anh_goc']:.2f} s")
        self.lbl_status.setText(f"Đã mở {os.path.basename(path)} ({doc.page_count} trang). Đang đo vùng hình…")
        self.redetect()

    def open_ref(self, path: str | None = None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Mở phim tham chiếu (phim thợ / RIP)", "", "PDF (*.pdf)")
            if not path:
                return
        self.ref_path = path
        self.ref_doc = fitz.open(path)
        self.lbl_status.setText(f"Phim tham chiếu: {os.path.basename(path)} — Claude sẽ đọc nhãn bảng từ tệp này.")

    def show_page(self):
        if not self.doc:
            return
        page = self.doc[self.plan.trang - 1]
        scale = min(2200 / page.rect.width, 2200 / page.rect.height, 4.0)
        self.page_img_scale = scale
        rgb = T.render_rgb(page, page.rect, scale)
        self.view_src.set_image(np_to_qimage(rgb))
        self.lbl_src.setText(f"Ảnh gốc — {os.path.basename(self.pdf_path)} — trang {self.plan.trang}")
        self._draw_overlays()

    def _page_changed(self, v):
        if self._loading or not self.doc:
            return
        self.plan.trang = v
        self.show_page(); self.redetect()

    def redetect(self):
        if not self.doc:
            return
        idx = self.plan.trang - 1
        self.run(S.detect_page, self._detected, "Đang đo vùng hình và màu", "do_vung_hinh", self.doc, idx)

    def _detected(self, info: S.PageInfo, dt: float):
        self.info = info
        self.read_form()
        if info.art_rect is not None and (not self.plan.vung_cat_mm or self.plan.vung_cat_nguon == "đo tự động trên PDF"):
            self.plan.vung_cat_mm = T.rect_pt_to_mm(info.art_rect)
            self.plan.vung_cat_nguon = "đo tự động trên PDF"
        if info.ground_hex:
            self.plan.nen = info.ground_hex
        if self.plan.rong_mm <= 0 and info.art_rect is not None:
            pass  # khổ in là thông số lệnh, không lấy từ khổ hình trên tài liệu
        self.fill_form()
        self._fill_colors()
        self.lbl_status.setText(info.summary().replace("\n", "  |  "))

    def _fill_colors(self):
        self.lst_colors.clear()
        for c in (self.info.colors if self.info else []):
            pm = QPixmap(28, 28); pm.fill(QColor(c["hex"]))
            it = QListWidgetItem(QIcon(pm), f"{c['hex']}\n{c['ty_le']}%")
            it.setData(Qt.UserRole, c["hex"]); it.setToolTip(f"{c['hex']} — {c['nguon']}, {c['ty_le']}% diện tích")
            self.lst_colors.addItem(it)

    def _color_to_plate(self, it: QListWidgetItem):
        row = self.tbl.currentRow()
        if row < 0:
            QMessageBox.information(self, "Màu", "Chọn một dòng bảng trước."); return
        cell = self.tbl.item(row, 3)
        cur = [x.strip() for x in (cell.text() if cell else "").split(",") if x.strip()]
        hx = it.data(Qt.UserRole)
        if hx not in cur:
            cur.append(hx)
        self.tbl.setItem(row, 3, QTableWidgetItem(", ".join(cur)))

    # ------------------------------------------------------------ vùng chọn
    def _drag_mode(self, i):
        self.view_src.select_mode = i > 0
        self.view_src.setDragMode(QGraphicsView.NoDrag if i > 0 else QGraphicsView.ScrollHandDrag)

    def _on_rect(self, r: QRectF):
        s = self.page_img_scale
        mm = [round(v / s * T.PT2MM, 3) for v in (r.left(), r.top(), r.right(), r.bottom())]
        self.read_form()
        if self.cb_drag.currentIndex() == 1:
            # đo lại biên hình bên trong vùng người dùng khoanh
            page = self.doc[self.plan.trang - 1]
            box = T.rect_mm_to_pt(mm)
            ghex = self.info.ground_hex if self.info else None
            art = T.measure_art_bbox_raster(page, box, ghex or self.plan.nen, dpi=300)
            if art is not None:
                self.plan.vung_cat_mm = T.rect_pt_to_mm(art)
                self.plan.vung_cat_nguon = "đo trong vùng người dùng khoanh"
            else:
                self.plan.vung_cat_mm = mm
                self.plan.vung_cat_nguon = "người dùng khoanh"
            self.info = self.info and S.PageInfo(self.info.page_index, self.info.ground, self.info.ground_hex,
                                                 T.rect_mm_to_pt(self.plan.vung_cat_mm), self.info.removed,
                                                 T.measure_colors(page, T.rect_mm_to_pt(self.plan.vung_cat_mm)))
            self._fill_colors()
        else:
            self.plan.vung_loai_tru_mm.append(mm)
        self.fill_form()
        self.films = []

    def _vung_changed(self):
        if self._loading:
            return
        self.plan.vung_cat_mm = [round(s.value(), 3) for s in self.sp_v]
        self.plan.vung_cat_nguon = "nhập tay"
        self._draw_overlays()

    def _draw_overlays(self):
        s = self.page_img_scale / T.PT2MM
        rs = []
        if len(self.plan.vung_cat_mm) == 4:
            x0, y0, x1, y1 = (v * s for v in self.plan.vung_cat_mm)
            rs.append((QRectF(QPointF(x0, y0), QPointF(x1, y1)), "#00a000"))
        for r in self.plan.vung_loai_tru_mm:
            x0, y0, x1, y1 = (v * s for v in r)
            rs.append((QRectF(QPointF(x0, y0), QPointF(x1, y1)), "#d00000"))
        self.view_src.set_overlays(rs)

    # ------------------------------------------------------------ form <-> plan
    def _ratio(self, which):
        if self._loading:
            return
        if not self.ck_ratio.isChecked():
            self.plan.rong_mm, self.plan.cao_mm = self.sp_w.value(), self.sp_h.value()
            return
        ow, oh = self.plan.rong_mm, self.plan.cao_mm
        if ow <= 0 or oh <= 0:
            self.plan.rong_mm, self.plan.cao_mm = self.sp_w.value(), self.sp_h.value()
            return
        self._loading = True
        if which == "w":
            self.sp_h.setValue(round(self.sp_w.value() * oh / ow, 2))
        else:
            self.sp_w.setValue(round(self.sp_h.value() * ow / oh, 2))
        self._loading = False
        self.plan.rong_mm, self.plan.cao_mm = self.sp_w.value(), self.sp_h.value()

    def _size_chosen(self, i):
        if self._loading or i < 0 or i >= len(self.plan.sizes):
            return
        s = self.plan.sizes[i]
        self._loading = True
        self.plan.size = s.ten
        self.sp_w.setValue(s.rong_mm); self.sp_h.setValue(s.cao_mm)
        self.sp_bw.setValue(s.bu_ngang_mm); self.sp_bh.setValue(s.bu_doc_mm)
        self._loading = False
        self.plan.rong_mm, self.plan.cao_mm = s.rong_mm, s.cao_mm
        self.films = []
        self.lbl_status.setText(f"Đổi sang size {s.ten}: {s.rong_mm:g} x {s.cao_mm:g} mm (+{s.bu_ngang_mm:g},+{s.bu_doc_mm:g}). Nguồn: {s.nguon}")

    def fill_form(self):
        p = self.plan
        self._loading = True
        self.ed_ma.setText(p.ma_mau)
        self.sp_trang.setValue(p.trang)
        self.cb_size.clear()
        for s in p.sizes:
            self.cb_size.addItem(f"{s.ten}  ({s.rong_mm:g} x {s.cao_mm:g} mm)")
        idx = next((i for i, s in enumerate(p.sizes) if s.ten == p.size), -1)
        self.cb_size.setCurrentIndex(idx)
        self.sp_w.setValue(p.rong_mm); self.sp_h.setValue(p.cao_mm)
        self.sp_bw.setValue(p.bu_ngang_mm); self.sp_bh.setValue(p.bu_doc_mm)
        for i, sp in enumerate(self.sp_v):
            sp.setValue(p.vung_cat_mm[i] if len(p.vung_cat_mm) == 4 else 0)
        if len(p.vung_cat_mm) == 4:
            w = p.vung_cat_mm[2] - p.vung_cat_mm[0]; h = p.vung_cat_mm[3] - p.vung_cat_mm[1]
            self.lbl_vung.setText(f"Khổ hình trên tài liệu {w:.2f} x {h:.2f} mm — {p.vung_cat_nguon}"
                                  + (f"; {len(p.vung_loai_tru_mm)} vùng loại trừ" if p.vung_loai_tru_mm else ""))
        else:
            self.lbl_vung.setText("Chưa có vùng hình")
        self.ed_nen.setText(p.nen)
        self.cb_kieu.setCurrentIndex(0 if p.kieu_phim == "lien_tuc" else 1)
        self.cb_dpi.setCurrentText(str(p.dpi))
        self.ck_ann.setChecked(p.loai_chu_thich)
        self.tbl.setRowCount(0)
        for pl in p.plates_sorted():
            self._add_row(pl)
        self.lst_issue.clear()
        for x in p.can_xac_nhan:
            self.lst_issue.addItem(x)
        self._loading = False
        self._highlight_missing()
        self._draw_overlays()

    def _add_row(self, pl: Plate):
        r = self.tbl.rowCount(); self.tbl.insertRow(r)
        vals = [str(pl.thu_tu), pl.ten, None, ", ".join(pl.mau_nguon), str(pl.dung_sai), ", ".join(pl.tru_bang),
                f"{pl.bu_mm:g}", pl.can_cu]
        for c, v in enumerate(vals):
            if c == 2:
                cb = QComboBox()
                for k, lab in CHE_DO.items():
                    cb.addItem(lab, k)
                i = cb.findData(pl.che_do); cb.setCurrentIndex(i if i >= 0 else 0)
                self.tbl.setCellWidget(r, 2, cb)
            else:
                self.tbl.setItem(r, c, QTableWidgetItem(v))
        if pl.che_do == "mau" and not pl.mau_nguon:
            it = self.tbl.item(r, 3); it.setBackground(QColor("#ffd6d6")); it.setToolTip("Còn thiếu màu nguồn")

    def add_plate(self):
        self.read_form()
        n = len(self.plan.bang) + 1
        self.plan.bang.append(Plate(f"Bảng {n}", n))
        self.fill_form()

    def del_plate(self):
        r = self.tbl.currentRow()
        if r < 0:
            return
        self.read_form()
        name = self.tbl.item(r, 1).text()
        self.plan.bang = [p for p in self.plan.bang if p.ten != name]
        self.fill_form()

    def read_form(self) -> Plan:
        p = self.plan
        p.ma_mau = self.ed_ma.text().strip()
        p.trang = self.sp_trang.value()
        p.rong_mm, p.cao_mm = self.sp_w.value(), self.sp_h.value()
        p.bu_ngang_mm, p.bu_doc_mm = self.sp_bw.value(), self.sp_bh.value()
        v = [round(s.value(), 3) for s in self.sp_v]
        if v[2] > v[0] and v[3] > v[1]:
            p.vung_cat_mm = v
        p.nen = self.ed_nen.text().strip() or "#FFFFFF"
        p.kieu_phim = "lien_tuc" if self.cb_kieu.currentIndex() == 0 else "net"
        p.dpi = int(self.cb_dpi.currentText())
        p.loai_chu_thich = self.ck_ann.isChecked()
        bang = []
        for r in range(self.tbl.rowCount()):
            def t(c):
                it = self.tbl.item(r, c); return it.text().strip() if it else ""
            cb = self.tbl.cellWidget(r, 2)
            try:
                bang.append(Plate(
                    ten=t(1) or f"Bảng {r + 1}", thu_tu=int(t(0) or r + 1), che_do=cb.currentData() if cb else "mau",
                    mau_nguon=[x.strip().upper() for x in t(3).split(",") if x.strip()],
                    dung_sai=int(float(t(4) or 40)), tru_bang=[x.strip() for x in t(5).split(",") if x.strip()],
                    bu_mm=float(t(6) or 0), can_cu=t(7)))
            except ValueError as e:
                raise S.SeparationError(f"Dòng {r + 1} của bảng phim có số không hợp lệ: {e}") from None
        p.bang = bang
        return p

    def _highlight_missing(self):
        txt = " ".join(self.plan.can_xac_nhan).lower()

        def mark(w, on):
            w.setProperty("missing", bool(on)); w.style().unpolish(w); w.style().polish(w)
        for w in (self.sp_w, self.sp_h):
            mark(w, "kích thước" in txt or w.value() <= 0)
        for w in self.sp_v:
            mark(w, len(self.plan.vung_cat_mm) != 4)

    # ------------------------------------------------------------ Claude: phân tích
    def analyze(self):
        if not (self.doc and self.service):
            return
        try:
            self.read_form()
        except S.SeparationError as e:
            QMessageBox.warning(self, "Lỗi", str(e)); return
        info = self.info
        measured = info.colors if info else []
        page_info = (f"Tệp: {os.path.basename(self.pdf_path)}; {self.doc.page_count} trang; đang xét trang {self.plan.trang}.\n"
                     + (info.summary() if info else "Chưa đo được vùng hình."))
        pdf = T.pdf_bytes_for_claude(self.doc, self.plan.trang - 1)
        ref = T.pdf_bytes_for_claude(self.ref_doc, 0) if self.ref_doc else None
        ref_text = T.text_summary(self.ref_doc, 4000) if self.ref_doc else ""
        text = T.text_summary(self.doc)

        def work():
            t0 = time.time()
            r = self.service.analyze(pdf, measured, text, page_info, ref, ref_text)
            return r, time.time() - t0
        self.run(work, self._analyzed, "Đang chờ Claude phân tích", "cho_claude_phan_tich")

    def _analyzed(self, res, dt):
        result, _ = res
        self.analysis_raw = json.dumps(result, ensure_ascii=False, indent=2)
        info = self.info
        chk = analysis.build_plan(result, info.colors if info else [],
                                  T.rect_pt_to_mm(info.art_rect) if info and info.art_rect else None,
                                  info.ground_hex if info else None, base=self.plan)
        self.plan = chk.plan
        self.films = []; self.cb_film.clear(); self.view_film.set_image(None)
        self.fill_form()
        if chk.phuong_an_dat is not None:
            pa = result["phuong_an"][chk.phuong_an_dat]
            msg = (f"Claude phân tích xong ({dt:.1f} giây). Đã nạp phương án {chk.phuong_an_dat + 1}: "
                   f"{pa.get('ten_phuong_an', '')} — {len(self.plan.bang)} bảng.")
        else:
            msg = (f"Claude phân tích xong ({dt:.1f} giây) nhưng chưa phương án nào đạt kiểm tra. "
                   f"Đã điền phần xác minh được; ô còn thiếu tô đỏ và liệt kê ở Mục cần xác nhận.")
        self.lbl_status.setText(msg)
        self.chat = ChatSession(self.service, None, result.get("tom_tat", "") + "\n" + self.analysis_raw[:6000])
        self._chat_append("Claude", result.get("tom_tat", ""))
        self._show_result_text(chk)
        logutil.log(msg)

    def _show_result_text(self, chk: analysis.CheckResult | None = None):
        lines = []
        if self.timings:
            names = {"mo_anh_goc": "Mở PDF và hiện ảnh gốc", "do_vung_hinh": "Đo vùng hình và màu",
                     "cho_claude_phan_tich": "Chờ Claude phân tích", "cho_claude_chat": "Chờ Claude trả lời chat",
                     "xem_truoc_phim": "Xem trước phim", "xuat_pdf": "Xuất PDF"}
            lines.append("THỜI GIAN ĐO ĐƯỢC")
            for k, v in self.timings.items():
                lines.append(f"  {names.get(k, k)}: {v:.2f} giây")
            lines.append("")
        if chk is not None:
            for i, errs in enumerate(chk.loi_theo_phuong_an):
                lines.append(f"Phương án {i + 1}: " + ("ĐẠT kiểm tra" if not errs else "chưa đạt — " + "; ".join(errs)))
            lines.append("")
        if self.analysis_raw:
            lines.append("DỮ LIỆU CLAUDE TRẢ VỀ")
            lines.append(self.analysis_raw)
        keep = self.txt_result.toPlainText() if chk is None and "Phương án" in self.txt_result.toPlainText() else None
        if keep:
            head = "\n".join(lines[:len(self.timings) + 2]) if self.timings else ""
            rest = keep.split("Phương án", 1)
            self.txt_result.setPlainText(head + "Phương án" + rest[1] if len(rest) > 1 else "\n".join(lines))
        else:
            self.txt_result.setPlainText("\n".join(lines))

    # ------------------------------------------------------------ Claude: chat
    def _chat_append(self, who, text):
        who = "Kĩ Thuật AI" if who == "Claude" else who
        ai = who == "Kĩ Thuật AI"
        bg, col = ("#EEF3FA", theme.ACCENT) if ai else ("#F4F5F7", theme.TEXT)
        body = text.replace("&", "&amp;").replace("<", "&lt;").replace(chr(10), "<br>")
        self.chat_view.append(f"<table width='100%' cellpadding='8' style='margin:4px 0'><tr><td style='background:{bg}'>"
                              f"<b style='color:{col}'>{who}</b><br>{body}</td></tr></table>")

    def send_chat(self):
        q = self.chat_in.text().strip()
        if not q or not self.service or not self.doc:
            return
        try:
            self.read_form()
        except S.SeparationError as e:
            QMessageBox.warning(self, "Lỗi", str(e)); return
        if self.chat is None:
            self.chat = ChatSession(self.service, None, "Chưa phân tích; thông số đang nhập tay.")
        self._chat_append("Bạn", q); self.chat_in.clear()
        cur = self.plan.to_dict()
        measured = self.info.colors if self.info else []
        self.run(self.chat.ask, self._chat_done, "Đang chờ Claude trả lời", "cho_claude_chat", q, cur, measured)

    def _chat_done(self, out: dict, dt):
        self._chat_append("Claude", out.get("tra_loi", ""))
        if out.get("co_de_xuat"):
            self.pending_proposal = out
            ch = "<br>".join("• " + c for c in out.get("giai_thich_thay_doi", []))
            self.chat_view.append(f"<p style='color:#7a4f00'><i>Có đề xuất thay đổi:</i><br>{ch}<br>"
                                  "Bấm <b>Áp dụng đề xuất</b> để xem và cập nhật.</p>")
        self.refresh_buttons()

    def apply_proposal(self, _=None, auto_confirm: bool = False):
        if not self.pending_proposal:
            return
        self.read_form()
        measured = self.info.colors if self.info else []
        new, changes, errs = analysis.apply_proposal(self.plan, self.pending_proposal["de_xuat"], measured)
        text = "Thay đổi:\n" + ("\n".join("• " + c for c in changes) or "(không có)")
        if errs:
            text += "\n\nCảnh báo kiểm tra:\n" + "\n".join("• " + e for e in errs)
        if not auto_confirm:
            r = QMessageBox.question(self, "Áp dụng đề xuất", text + "\n\nÁp dụng?")
            if r != QMessageBox.Yes:
                return
        new.can_xac_nhan = [e for e in errs] + [x for x in self.plan.can_xac_nhan if x not in errs]
        self.plan = new
        self.pending_proposal = None
        self.films = []; self.cb_film.clear(); self.view_film.set_image(None)
        self.fill_form()
        self._chat_append("Phần mềm", "Đã áp dụng: " + "; ".join(changes))
        self.refresh_buttons()
        logutil.log("Áp dụng đề xuất chat: " + "; ".join(changes))

    # ------------------------------------------------------------ phim
    def _check_ready(self) -> bool:
        try:
            self.read_form()
        except S.SeparationError as e:
            QMessageBox.warning(self, "Lỗi", str(e)); return False
        errs = S.validate_for_separation(self.plan)
        if self.plan.rong_mm <= 0 or self.plan.cao_mm <= 0:
            errs.insert(0, "Chưa có khổ hình (Rộng/Cao mm).")
        if len(self.plan.vung_cat_mm) != 4:
            errs.insert(0, "Chưa có vùng hình.")
        if errs:
            self._highlight_missing()
            QMessageBox.warning(self, "Thiếu thông số", "\n".join(errs))
            return False
        return True

    def preview(self):
        if not self.doc or not self._check_ready():
            return
        plan = self.plan.clone()
        dpi = min(plan.dpi, 100)

        def work():
            art = S.render_art(self.doc, plan, dpi)
            return S.separate(art)
        self.run(work, self._previewed, "Đang tách phim xem trước", "xem_truoc_phim")

    def _previewed(self, films, dt):
        self.films = films
        self.cb_film.blockSignals(True); self.cb_film.clear()
        n = len(films)
        for k, (p, _) in enumerate(films, 1):
            self.cb_film.addItem(f"{k}/{n}  {p.ten}")
        self.cb_film.blockSignals(False)
        self.show_film(0)
        self.lbl_status.setText(f"Đã tách {n} bảng xem trước trong {dt:.1f} giây "
                                f"(xem trước {min(self.plan.dpi, 100)} dpi; xuất PDF dùng {self.plan.dpi} dpi).")
        self.refresh_buttons()

    def show_film(self, i: int):
        if not self.films:
            return
        i = max(0, min(len(self.films) - 1, i))
        self.film_idx = i
        p, img = self.films[i]
        self.view_film.set_image(np_to_qimage(img))
        n = len(self.films)
        self.lbl_film.setText(f"Bảng {i + 1}/{n}: {p.ten}  —  phim {self.plan.film_w_mm:g} x {self.plan.film_h_mm:g} mm")
        if self.cb_film.currentIndex() != i:
            self.cb_film.blockSignals(True); self.cb_film.setCurrentIndex(i); self.cb_film.blockSignals(False)

    def export(self, path: str | None = None, quiet: bool = False):
        if not self.doc or not self._check_ready():
            return
        if not path:
            name = f"{self.plan.ma_mau or 'phim'}_{self.plan.size or ''}_{len(self.plan.bang)}_bang.pdf".replace(" ", "_")
            path, _ = QFileDialog.getSaveFileName(self, "Xuất PDF phim", os.path.join(
                os.path.dirname(self.pdf_path), name), "PDF (*.pdf)")
            if not path:
                return
        plan = self.plan.clone()

        def work():
            art = S.render_art(self.doc, plan)
            films = S.separate(art)
            S.export_pdf(path, plan, films)
            return verify_export(path, plan)
        self._quiet = quiet
        self.run(work, self._exported, "Đang xuất PDF phim", "xuat_pdf")

    def _exported(self, rep: dict, dt):
        self.last_export = rep
        msg = (f"Đã xuất {rep['so_trang']} trang ({dt:.1f} giây): {rep['path']}\n"
               f"Kiểm lại tệp: {'ĐẠT' if rep['dat'] else 'KHÔNG ĐẠT'}\n" + "\n".join(rep["chi_tiet"]))
        self.lbl_status.setText(msg.split("\n")[0] + ("  — kiểm lại ĐẠT" if rep["dat"] else "  — kiểm lại KHÔNG ĐẠT"))
        logutil.log(msg)
        if not getattr(self, "_quiet", False):
            QMessageBox.information(self, "Xuất PDF", msg)


def verify_export(path: str, plan: Plan) -> dict:
    """Mở lại chính tệp vừa xuất: đếm trang, tên bảng, khổ vùng phim."""
    d = fitz.open(path)
    toc = d.get_toc()
    expected = [p.ten for p in plan.plates_sorted()]
    names = [t[1].split(" ", 1)[1] if " " in t[1] else t[1] for t in toc]
    det, ok = [], True
    if d.page_count != len(expected):
        ok = False; det.append(f"Số trang {d.page_count} ≠ số bảng {len(expected)}")
    if names != expected:
        ok = False; det.append(f"Tên bảng trong tệp {names} ≠ {expected}")
    for i, page in enumerate(d):
        imgs = page.get_image_info()
        if not imgs:
            ok = False; det.append(f"Trang {i + 1}: không có ảnh phim"); continue
        bb = fitz.Rect(imgs[0]["bbox"])
        w, h = bb.width * T.PT2MM, bb.height * T.PT2MM
        good = abs(w - plan.film_w_mm) < 0.05 and abs(h - plan.film_h_mm) < 0.05
        ok &= good
        label = page.get_text().strip().split("\n")[0]
        # đo lại biên hình thật trên tệp xuất (chỉ trong vùng ảnh phim, không tính dấu canh và nhãn)
        sc = 100 / 72
        pix = page.get_pixmap(matrix=fitz.Matrix(sc, sc), clip=bb, colorspace=fitz.csGRAY)
        g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width] < 128
        ys, xs = np.where(g.any(1))[0], np.where(g.any(0))[0]
        ink = (f"biên hình đo lại {(xs[-1] - xs[0] + 1) / sc * T.PT2MM:.1f} x {(ys[-1] - ys[0] + 1) / sc * T.PT2MM:.1f} mm"
               if len(xs) else "bảng trống")
        # dấu canh: 4 dấu, tâm cách mép vùng phim 8 mm, nằm giữa cạnh
        cx = []
        for dr in page.get_drawings():
            ls = [it for it in dr["items"] if it[0] == "l"]
            hz = [it for it in ls if abs(it[1].y - it[2].y) < 0.01 and abs(it[1].x - it[2].x) < 25]
            vt = [it for it in ls if abs(it[1].x - it[2].x) < 0.01 and abs(it[1].y - it[2].y) < 25]
            if hz and vt and any(it[0] == "c" for it in dr["items"]):
                cx.append(((hz[0][1].x + hz[0][2].x) / 2, hz[0][1].y))
        want = [(bb.x0 + bb.width / 2, bb.y0 - S.MARK_OFFSET_MM * T.MM), (bb.x0 + bb.width / 2, bb.y1 + S.MARK_OFFSET_MM * T.MM),
                (bb.x0 - S.MARK_OFFSET_MM * T.MM, bb.y0 + bb.height / 2), (bb.x1 + S.MARK_OFFSET_MM * T.MM, bb.y0 + bb.height / 2)]
        mk = all(any(abs(a - x) < 0.5 and abs(b - y) < 0.5 for x, y in cx) for a, b in want)
        ok &= mk
        det.append(f"Trang {i + 1}: {label} — vùng phim {w:.2f} x {h:.2f} mm {'✓' if good else '✗'}; {ink}; "
                   f"dấu canh 4/4 {'✓' if mk else '✗'}")
    d.close()
    return {"path": path, "so_trang": len(expected), "dat": ok, "chi_tiet": det}


def main_gui(argv=None):
    import sys
    app = QApplication(argv or sys.argv)
    app.setApplicationName("TT Khung Bang")
    theme.apply(app)
    dlg = KeyDialog()
    if dlg.exec() != QDialog.Accepted:
        return 0
    win = MainWindow(dlg.service)
    dlg.key.clear()
    win.show()
    return app.exec()
