"""Giao diện TT Khung Bảng (PySide6)."""
from __future__ import annotations

import json
import os
import time
import traceback

import numpy as np
import pymupdf as fitz
from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGraphicsPixmapItem,
                               QGraphicsRectItem, QGraphicsScene, QGraphicsView, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QTextBrowser, QToolButton, QVBoxLayout,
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
    zoomChanged = Signal(float)     # phần trăm so với ảnh dựng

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
            self.zoomChanged.emit(self.transform().m11() * 100)

    def zoom_by(self, f: float):
        if self.pix.pixmap().isNull():
            return
        cur = self.transform().m11()
        f = max(0.02 / cur, min(8.0 / cur, f))
        self.scale(f, f)
        self.zoomChanged.emit(self.transform().m11() * 100)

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
        self.zoom_by(1.2 if e.angleDelta().y() > 0 else 1 / 1.2)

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


class ViewBar(QFrame):
    """Thanh điều khiển xem: các nhóm nút xếp một hàng khi đủ rộng, tự xuống hàng khi màn hình hẹp."""

    def __init__(self):
        super().__init__()
        self.v = QVBoxLayout(self); self.v.setContentsMargins(8, 4, 8, 4); self.v.setSpacing(4)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.groups: list[QWidget] = []
        self._rows_key = None

    def set_groups(self, *groups: QWidget):
        self.groups = list(groups)
        self.setMinimumWidth(max(g.sizeHint().width() for g in groups) + 16)
        self._arrange(10_000)

    def _arrange(self, width: int):
        rows, cur, used = [], [], 0
        for g in self.groups:
            w = g.sizeHint().width()
            if cur and used + 12 + w > width - 16:
                rows.append(cur); cur, used = [], 0
            cur.append(g); used += w + (12 if used else 0)
        rows.append(cur)
        key = tuple(len(r) for r in rows)
        if key == self._rows_key:
            return
        self._rows_key = key
        while self.v.count():
            it = self.v.takeAt(0)
            if it.layout():
                while it.layout().count():
                    it.layout().takeAt(0)
        for r in rows:
            h = QHBoxLayout(); h.setSpacing(12)
            for i, g in enumerate(r):
                if i == len(r) - 1 and len(r) > 1:
                    h.addStretch(1)
                h.addWidget(g)
            if len(r) == 1:
                h.addStretch(1)
            self.v.addLayout(h)
        hgt = sum(max(g.sizeHint().height() for g in r) for r in rows) + 4 * (len(rows) - 1) + 8
        self.setFixedHeight(hgt)

    def resizeEvent(self, e):
        self._arrange(e.size().width())
        super().resizeEvent(e)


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
        root = QWidget(); rl = QVBoxLayout(root); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(0)

        # ---- thanh trên: tên phần mềm, mẫu đang mở, trạng thái kết nối
        top = QFrame(); top.setObjectName("topbar"); tl = QHBoxLayout(top); tl.setContentsMargins(14, 6, 10, 6)
        brand = QLabel(f"TT Khung Bảng <span style='color:#9FB6D3;font-weight:400'>{__version__}</span>")
        brand.setObjectName("brand"); tl.addWidget(brand)
        sep = QFrame(); sep.setObjectName("topsep"); sep.setFixedSize(1, 20); tl.addSpacing(10); tl.addWidget(sep)
        tl.addSpacing(10)
        self.lbl_mau = QLabel("Chưa mở mẫu"); self.lbl_mau.setObjectName("topmau"); tl.addWidget(self.lbl_mau, 1)
        self.lbl_conn = QLabel(); tl.addWidget(self.lbl_conn)
        self.btn_conn = QPushButton("Kết nối AI…"); self.btn_conn.setObjectName("topbtn")
        self.btn_conn.clicked.connect(self.reconnect); tl.addWidget(self.btn_conn)
        self.btn_ai_show = QPushButton("Kĩ Thuật AI «"); self.btn_ai_show.setObjectName("topbtn")
        self.btn_ai_show.setToolTip("Mở khung Kĩ Thuật AI bên phải"); self.btn_ai_show.clicked.connect(lambda: self.toggle_ai(True))
        tl.addWidget(self.btn_ai_show)
        rl.addWidget(top)

        # ---- thanh bước làm việc
        bar = QFrame(); bar.setObjectName("stepbar"); bl = QHBoxLayout(bar); bl.setContentsMargins(10, 6, 10, 6)
        bl.setSpacing(6)
        self._step_btns: list[QToolButton] = []

        def step(n, text, fn, ico, tip):
            a = QAction(text, self); a.triggered.connect(fn); a.setToolTip(tip)
            b = QToolButton(); b.setDefaultAction(a); b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setProperty("step", n); b.setObjectName("stepbtn"); b.setIconSize(QSize(18, 18))
            b.setMinimumHeight(34)
            a.setIcon(theme.icon(ico, theme.TEXT, 18)); a.setData(ico)
            self._step_btns.append(b); bl.addWidget(b)
            return a
        self.a_open = step(1, "1  Mở mẫu PDF", self.open_pdf, "open", "Mở PDF tài liệu mẫu (Ctrl+O)")
        self.a_open.setShortcut("Ctrl+O")
        self.a_analyze = step(2, "2  Phân tích mẫu", self.analyze, "ai", "Claude đọc PDF và tự điền phương án")
        self.a_order = step(3, "3  Lập lệnh tách", self.make_order, "check",
                            "Kiểm thông số và lập danh sách bảng sẽ tách")
        self.a_preview = step(4, "4  Tách bảng", self.preview, "plates", "Tách và xem từng bảng phim (F5)")
        self.a_preview.setShortcut("F5")
        self.a_export = step(5, "5  Xuất PDF RIP", self.export, "export",
                             "Xuất PDF phim cho RIP: mỗi bảng một trang, có dấu canh (Ctrl+S)")
        self.a_export.setShortcut("Ctrl+S")
        bl.addSpacing(8)
        self.lbl_next = QLabel(""); self.lbl_next.setObjectName("nexthint"); self.lbl_next.setWordWrap(True)
        bl.addWidget(self.lbl_next, 1)
        rl.addWidget(bar)

        # ---- banner kết quả xuất
        self.banner = QFrame(); self.banner.setObjectName("banner"); bn = QHBoxLayout(self.banner)
        bn.setContentsMargins(14, 6, 10, 6)
        self.lbl_banner = QLabel(""); self.lbl_banner.setWordWrap(True); bn.addWidget(self.lbl_banner, 1)
        self.btn_folder = QPushButton("Mở thư mục kết quả"); self.btn_folder.clicked.connect(self.open_result_dir)
        bn.addWidget(self.btn_folder)
        b = QToolButton(); b.setText("✕"); b.setAutoRaise(True); b.clicked.connect(self.banner.hide); bn.addWidget(b)
        self.banner.hide()
        rl.addWidget(self.banner)

        # ---- cột trái: file đầu vào, thông số khổ, bảng màu
        panel = QWidget(); pl = QVBoxLayout(panel); pl.setContentsMargins(10, 10, 6, 10); pl.setSpacing(10)

        def card(title: str, ico: str | None = None, hint: str = ""):
            f = QFrame(); f.setObjectName("card")
            lay = QVBoxLayout(f); lay.setContentsMargins(12, 10, 12, 12); lay.setSpacing(8)
            head = QHBoxLayout(); head.setSpacing(6)
            if ico:
                il = QLabel(); il.setPixmap(theme.icon(ico, theme.ACCENT, 16).pixmap(16, 16)); head.addWidget(il)
            t = QLabel(title); t.setObjectName("cardTitle"); head.addWidget(t)
            head.addStretch()
            lay.addLayout(head)
            if hint:
                h = QLabel(hint); h.setObjectName("cardHint"); h.setWordWrap(True); lay.addWidget(h)
            pl.addWidget(f)
            return f, lay, head

        def field(text):
            lb = QLabel(text); lb.setObjectName("fieldLabel"); return lb

        # File đầu vào
        _, lay, _ = card("File đầu vào", "open")
        g = QGridLayout(); g.setHorizontalSpacing(8); g.setVerticalSpacing(6)
        self.lbl_pdf = QLabel("Chưa chọn"); self.lbl_pdf.setObjectName("fileName")
        b = QPushButton("Chọn…"); b.clicked.connect(lambda: self.open_pdf()); self.btn_pick_pdf = b
        self.lbl_pdf.setWordWrap(True)
        g.addWidget(field("Mẫu PDF"), 0, 0); g.addWidget(self.lbl_pdf, 0, 1); g.addWidget(b, 0, 2)
        self.lbl_ref = QLabel("Không có"); self.lbl_ref.setObjectName("fileName")
        self.a_ref = QAction("Chọn...", self); self.a_ref.triggered.connect(lambda: self.open_ref())
        self.a_ref.setToolTip("Phim thợ / bản RIP đã duyệt, để Claude đọc nhãn bảng và đối chiếu (không bắt buộc)")
        b = QToolButton(); b.setDefaultAction(self.a_ref); b.setObjectName("plainbtn")
        self.lbl_ref.setWordWrap(True)
        g.addWidget(field("Phim tham\nchiếu"), 1, 0); g.addWidget(self.lbl_ref, 1, 1); g.addWidget(b, 1, 2)
        self.sp_trang = QSpinBox(); self.sp_trang.setRange(1, 1); self.sp_trang.setFixedWidth(70)
        self.sp_trang.valueChanged.connect(self._page_changed)
        g.addWidget(field("Trang"), 2, 0); g.addWidget(self.sp_trang, 2, 1, Qt.AlignLeft)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)

        # Thông số khổ
        _, lay, _ = card("Thông số khổ", "measure")
        g = QGridLayout(); g.setHorizontalSpacing(8); g.setVerticalSpacing(6)
        self.ed_ma = QLineEdit()
        self.cb_size = QComboBox(); self.cb_size.currentIndexChanged.connect(self._size_chosen)
        self.cb_size.setPlaceholderText("Chưa có size"); self.cb_size.setMinimumContentsLength(10)
        self.cb_size.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        g.addWidget(field("Mã mẫu"), 0, 0); g.addWidget(self.ed_ma, 0, 1)
        g.addWidget(field("Size"), 1, 0); g.addWidget(self.cb_size, 1, 1)
        self.sp_w = self._dspin(0, 3000); self.sp_h = self._dspin(0, 3000)
        self.sp_w.valueChanged.connect(lambda v: self._ratio("w"))
        self.sp_h.valueChanged.connect(lambda v: self._ratio("h"))
        g.addWidget(field("Rộng hình"), 2, 0); g.addWidget(self.sp_w, 2, 1)
        g.addWidget(field("Cao hình"), 3, 0); g.addWidget(self.sp_h, 3, 1)
        self.ck_ratio = QCheckBox("Giữ tỷ lệ khi đổi Rộng/Cao"); self.ck_ratio.setChecked(True)
        g.addWidget(self.ck_ratio, 4, 1)
        self.sp_bw = self._dspin(-50, 50); self.sp_bh = self._dspin(-50, 50)
        g.addWidget(field("Bù ngang"), 5, 0); g.addWidget(self.sp_bw, 5, 1)
        g.addWidget(field("Bù dọc"), 6, 0); g.addWidget(self.sp_bh, 6, 1)
        hint = QLabel("Phần bù cộng vào khổ phim, chỉ nhập khi lệnh có ghi."); hint.setObjectName("hint")
        hint.setWordWrap(True); g.addWidget(hint, 7, 1)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)

        lay.addWidget(field("Vùng hình trên PDF (mm, tính từ góc trên-trái)"))
        self.sp_v = [self._dspin(-5000, 5000, 3) for _ in range(4)]
        r = QGridLayout(); r.setContentsMargins(0, 0, 0, 0); r.setHorizontalSpacing(8); r.setVerticalSpacing(6)
        for i, (labv, s) in enumerate(zip(("x0", "y0", "x1", "y1"), self.sp_v)):
            r.addWidget(field(labv), i // 2, (i % 2) * 2); r.addWidget(s, i // 2, (i % 2) * 2 + 1)
            s.setMinimumWidth(0); s.setSuffix("")
            s.valueChanged.connect(self._vung_changed)
        r.setColumnStretch(1, 1); r.setColumnStretch(3, 1)
        self.w_vung = QWidget(); self.w_vung.setLayout(r); lay.addWidget(self.w_vung)
        self.lbl_vung = QLabel(""); self.lbl_vung.setObjectName("hint"); self.lbl_vung.setWordWrap(True)
        lay.addWidget(self.lbl_vung)
        r = QHBoxLayout(); r.setSpacing(6)
        self.cb_drag = QComboBox(); self.cb_drag.addItems(["Kéo chuột: di chuyển ảnh", "Kéo chuột: chọn vùng hình",
                                                           "Kéo chuột: thêm vùng loại trừ"])
        self.cb_drag.currentIndexChanged.connect(self._drag_mode)
        self.a_redetect = QAction("Đo lại", self); self.a_redetect.triggered.connect(self.redetect)
        self.a_redetect.setToolTip("Đo lại vùng hình tự động trên PDF")
        b = QToolButton(); b.setDefaultAction(self.a_redetect); b.setObjectName("plainbtn")
        r.addWidget(self.cb_drag, 1); r.addWidget(b); lay.addLayout(r)

        g = QGridLayout(); g.setHorizontalSpacing(8); g.setVerticalSpacing(6)
        self.ed_nen = QLineEdit(); self.ed_nen.setMaximumWidth(100)
        self.sw_nen = QLabel(); self.sw_nen.setFixedSize(22, 22)
        self.ed_nen.textChanged.connect(lambda t: self._swatch(self.sw_nen, t))
        rr = QHBoxLayout(); rr.addWidget(self.ed_nen); rr.addWidget(self.sw_nen); rr.addStretch()
        g.addWidget(field("Nền (màu đo)"), 0, 0); g.addLayout(rr, 0, 1, 1, 3)
        self.cb_kieu = QComboBox(); self.cb_kieu.addItems(["K liên tục cho RIP", "Nét đen trắng (1 bit)"])
        self.cb_dpi = QComboBox(); self.cb_dpi.addItems(["150", "300", "600"]); self.cb_dpi.setCurrentText("300")
        g.addWidget(field("Kiểu phim"), 1, 0); g.addWidget(self.cb_kieu, 1, 1, 1, 3)
        g.addWidget(field("Độ phân giải"), 2, 0); g.addWidget(self.cb_dpi, 2, 1); g.addWidget(field("dpi"), 2, 2)
        self.ck_ann = QCheckBox("Bỏ mũi tên / chú thích"); self.ck_ann.setChecked(True)
        g.addWidget(self.ck_ann, 3, 1, 1, 3)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)

        # Bảng màu
        _, lay, head = card("Bảng màu", "plates", "Bấm đúp một ô màu đo được để thêm vào bảng đang chọn.")
        b = QToolButton(); b.setIcon(theme.icon("plus", theme.TEXT, 16)); b.setToolTip("Thêm bảng")
        b.clicked.connect(self.add_plate); b.setObjectName("plainbtn"); head.addWidget(b)
        b = QToolButton(); b.setIcon(theme.icon("trash", theme.TEXT, 16)); b.setToolTip("Xoá bảng đang chọn")
        b.clicked.connect(self.del_plate); b.setObjectName("plainbtn"); head.addWidget(b)
        self.tbl = QTableWidget(0, len(PLATE_COLS)); self.tbl.setHorizontalHeaderLabels(PLATE_COLS)
        hh = self.tbl.horizontalHeader(); hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True); hh.setHighlightSections(False)
        for c, w in enumerate((44, 150, 140, 150, 64, 100, 76)):
            self.tbl.setColumnWidth(c, w)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.verticalHeader().setDefaultSectionSize(30)
        self.tbl.setAlternatingRowColors(True); self.tbl.setShowGrid(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setMinimumHeight(160)
        lay.addWidget(self.tbl)
        lay.addWidget(field("Màu đo được trong vùng hình"))
        self.lst_colors = QListWidget(); self.lst_colors.setViewMode(QListWidget.IconMode)
        self.lst_colors.setFlow(QListWidget.LeftToRight); self.lst_colors.setWrapping(True)
        self.lst_colors.setSpacing(2); self.lst_colors.setMovement(QListWidget.Static)
        self.lst_colors.setResizeMode(QListWidget.Adjust)
        self.lst_colors.setMinimumHeight(70); self.lst_colors.setMaximumHeight(140); self.lst_colors.setIconSize(QSize(26, 26))
        self.lst_colors.setFrameShape(QFrame.NoFrame)
        self.lst_colors.itemDoubleClicked.connect(self._color_to_plate)
        lay.addWidget(self.lst_colors)

        # Cần xác nhận
        self.card_issue, lay, _ = card("Cần xác nhận / còn thiếu", "warn")
        self.card_issue.findChild(QLabel, "cardTitle").setObjectName("issueTitle")
        self.lst_issue = QListWidget(); self.lst_issue.setMinimumHeight(60); self.lst_issue.setMaximumHeight(150)
        self.lst_issue.setWordWrap(True); self.lst_issue.setFrameShape(QFrame.NoFrame)
        lay.addWidget(self.lst_issue)
        pl.addStretch()

        left = QScrollArea(); left.setWidget(panel); left.setWidgetResizable(True)
        left.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left.setMinimumWidth(max(300, panel.minimumSizeHint().width() + 14)); left.setMaximumWidth(520)

        # ---- vùng giữa: xem PDF
        center = QWidget(); cl = QVBoxLayout(center); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(0)
        vb = ViewBar(); vb.setObjectName("viewbar")
        ga = QWidget(); vl = QHBoxLayout(ga); vl.setContentsMargins(0, 0, 0, 0); vl.setSpacing(4)
        self.view_btns = {}
        for key, text in (("goc", "Mẫu gốc"), ("bang", "Bảng tách"), ("ca_hai", "Song song")):
            b = QToolButton(); b.setText(text); b.setCheckable(True); b.setObjectName("seg")
            b.clicked.connect(lambda _=False, k=key: self.set_view_mode(k)); vl.addWidget(b)
            self.view_btns[key] = b
        gn = QWidget(); vl = QHBoxLayout(gn); vl.setContentsMargins(0, 0, 0, 0); vl.setSpacing(4)
        self.a_prev = QAction(theme.icon("prev", "#E8EAED", 18), "Bảng trước", self)
        self.a_prev.triggered.connect(lambda: self.show_film(self.film_idx - 1)); self.a_prev.setShortcut("PgUp")
        self.a_prev.setToolTip("Bảng trước (Page Up)")
        self.a_next = QAction(theme.icon("next", "#E8EAED", 18), "Bảng sau", self)
        self.a_next.triggered.connect(lambda: self.show_film(self.film_idx + 1)); self.a_next.setShortcut("PgDown")
        self.a_next.setToolTip("Bảng sau (Page Down)")
        b = QToolButton(); b.setDefaultAction(self.a_prev); b.setObjectName("viewtool"); vl.addWidget(b)
        self.cb_film = QComboBox(); self.cb_film.setMinimumWidth(90); self.cb_film.setObjectName("filmcombo")
        self.cb_film.setPlaceholderText("Chưa tách bảng")
        self.cb_film.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_film.setMinimumContentsLength(6)
        self.cb_film.currentIndexChanged.connect(lambda i: self.show_film(i) if i >= 0 else None)
        vl.addWidget(self.cb_film)
        b = QToolButton(); b.setDefaultAction(self.a_next); b.setObjectName("viewtool"); vl.addWidget(b)
        gb = QWidget(); vl = QHBoxLayout(gb); vl.setContentsMargins(0, 0, 0, 0); vl.setSpacing(4)
        for text, fn, tip in (("Vừa khung", self.zoom_fit, "Vừa khung (Ctrl+0)"), ("−", lambda: self.zoom(1 / 1.25), "Thu nhỏ (Ctrl+-)"),
                              ("+", lambda: self.zoom(1.25), "Phóng to (Ctrl++)")):
            b = QToolButton(); b.setText(text); b.setToolTip(tip); b.setObjectName("viewtool"); b.clicked.connect(fn)
            vl.addWidget(b)
        self.lbl_zoom = QLabel("—"); self.lbl_zoom.setObjectName("zoom"); self.lbl_zoom.setFixedWidth(44)
        self.lbl_zoom.setAlignment(Qt.AlignCenter); vl.addWidget(self.lbl_zoom)
        for seq, fn in (("Ctrl+0", self.zoom_fit), ("Ctrl+-", lambda: self.zoom(1 / 1.25)),
                        ("Ctrl+=", lambda: self.zoom(1.25)), ("Ctrl++", lambda: self.zoom(1.25))):
            a = QAction(self); a.setShortcut(seq); a.triggered.connect(fn); self.addAction(a)
        vb.set_groups(ga, gn, gb)
        cl.addWidget(vb)

        self.view_src = ImageView(); self.view_film = ImageView()
        self.view_src.rectSelected.connect(self._on_rect)
        for v in (self.view_src, self.view_film):
            v.zoomChanged.connect(self._zoom_label)

        def pane(lbl: QLabel, view):
            w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
            lbl.setObjectName("paneTitle"); lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            view.setMinimumWidth(120); lay.addWidget(lbl); lay.addWidget(view)
            return w
        self.lbl_src = QLabel("Mẫu gốc — chưa mở PDF. Bấm “1  Mở mẫu PDF”.")
        self.lbl_film = QLabel("Bảng tách — chưa tách. Bấm “4  Tách bảng”.")
        self.pane_src = pane(self.lbl_src, self.view_src); self.pane_film = pane(self.lbl_film, self.view_film)
        self.view_split = QSplitter(Qt.Horizontal); self.view_split.setHandleWidth(2)
        self.view_split.addWidget(self.pane_src); self.view_split.addWidget(self.pane_film)
        cl.addWidget(self.view_split, 1)

        # ---- bên phải: Kĩ Thuật AI (thu gọn được)
        self.ai_panel = QFrame(); self.ai_panel.setObjectName("aipanel")
        al = QVBoxLayout(self.ai_panel); al.setContentsMargins(10, 8, 10, 10); al.setSpacing(8)
        head = QHBoxLayout()
        il = QLabel(); il.setPixmap(theme.icon("ai", theme.ACCENT, 16).pixmap(16, 16)); head.addWidget(il)
        t = QLabel("Kĩ Thuật AI"); t.setObjectName("cardTitle"); head.addWidget(t); head.addStretch()
        b = QToolButton(); b.setText("»"); b.setToolTip("Thu gọn khung Kĩ Thuật AI"); b.setObjectName("plainbtn")
        b.clicked.connect(lambda: self.toggle_ai(False)); head.addWidget(b)
        al.addLayout(head)
        self.lbl_ai_state = QLabel(""); self.lbl_ai_state.setObjectName("hint"); self.lbl_ai_state.setWordWrap(True)
        al.addWidget(self.lbl_ai_state)
        self.chat_view = QTextBrowser(); self.chat_view.setMinimumHeight(120)
        al.addWidget(self.chat_view, 1)
        self.chat_in = QLineEdit(); self.chat_in.setPlaceholderText("Ví dụ: đổi khổ ngang xuống 200 mm, giữ tỷ lệ")
        self.chat_in.returnPressed.connect(self.send_chat)
        al.addWidget(self.chat_in)
        r = QHBoxLayout()
        self.btn_send = QPushButton(theme.icon("send", theme.TEXT, 16), "Gửi Kĩ Thuật AI")
        self.btn_send.clicked.connect(self.send_chat)
        self.btn_apply = QPushButton(theme.icon("check", "#FFFFFF", 16), "Áp dụng đề xuất")
        self.btn_apply.setObjectName("primary"); self.btn_apply.clicked.connect(self.apply_proposal)
        r.addWidget(self.btn_send, 1); al.addLayout(r); al.addWidget(self.btn_apply)
        self.txt_result = QPlainTextEdit(); self.txt_result.setReadOnly(True); self.txt_result.setMinimumHeight(160)
        self.col_result = Collapsible("Kết quả phân tích, thời gian và token", self.txt_result, expanded=False)
        al.addWidget(self.col_result)
        self.ai_panel.setMinimumWidth(280); self.ai_panel.setMaximumWidth(460)

        self.main_split = QSplitter(Qt.Horizontal); self.main_split.setHandleWidth(1)
        self.main_split.addWidget(left); self.main_split.addWidget(center); self.main_split.addWidget(self.ai_panel)
        self.main_split.setStretchFactor(0, 0); self.main_split.setStretchFactor(1, 1); self.main_split.setStretchFactor(2, 0)
        self.main_split.setCollapsible(1, False)
        rl.addWidget(self.main_split, 1)
        self.setCentralWidget(root)

        self.lbl_status = QLabel("Sẵn sàng."); self.lbl_busy = QLabel(""); self.lbl_busy.setObjectName("busy")
        self.progress = QProgressBar(); self.progress.setRange(0, 0); self.progress.setFixedWidth(140)
        self.progress.setFixedHeight(10); self.progress.setTextVisible(False); self.progress.hide()
        self.statusBar().addWidget(self.lbl_status, 1)
        self.statusBar().addPermanentWidget(self.lbl_busy); self.statusBar().addPermanentWidget(self.progress)
        self.order_snapshot: str | None = None
        self.last_export_dir = ""
        self._update_conn()
        self.set_view_mode("goc")
        scr = QApplication.primaryScreen()
        self.toggle_ai(scr is None or scr.availableGeometry().width() >= 1400)

    # ------------------------------------------------------------ bố cục / xem
    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_shown_once", False):
            self._shown_once = True
            w = self.width()
            left = 330 if w < 1500 else 410
            ai = 360 if self.ai_panel.isVisible() else 0
            self.main_split.setSizes([left, max(300, w - left - ai), ai])

    def toggle_ai(self, show: bool):
        self.ai_panel.setVisible(show)
        self.btn_ai_show.setVisible(not show)
        if show and self.isVisible():
            s = self.main_split.sizes()
            if s[2] < 260:
                take = 300 - s[2]
                self.main_split.setSizes([s[0], max(380, s[1] - take), 300])

    def set_view_mode(self, key: str):
        if key == "bang" and not self.films and self.doc is not None and not self._loading:
            pass
        self.view_mode = key
        for k, b in self.view_btns.items():
            b.setChecked(k == key)
        self.pane_src.setVisible(key in ("goc", "ca_hai"))
        self.pane_film.setVisible(key in ("bang", "ca_hai"))
        QTimer.singleShot(0, self.zoom_fit)

    def _views(self):
        return [v for v, p in ((self.view_src, self.pane_src), (self.view_film, self.pane_film)) if p.isVisible()]

    def zoom(self, f: float):
        for v in self._views():
            v.zoom_by(f)

    def zoom_fit(self):
        for v in self._views():
            v.fit()

    def _zoom_label(self, pct: float):
        self.lbl_zoom.setText(f"{pct:.0f}%")

    def _update_conn(self):
        if self.service:
            self.lbl_conn.setText("●  Đã kết nối AI"); self.lbl_conn.setObjectName("badgeOn")
            self.lbl_conn.setToolTip(f"Model: {self.service.model}. Key chỉ giữ trong phiên này.")
            self.btn_conn.hide()
            self.lbl_ai_state.setText(f"Đang dùng {self.service.model}. Hỏi để chỉnh thông số; "
                                      "đề xuất chỉ áp dụng khi bấm Áp dụng đề xuất.")
        else:
            self.lbl_conn.setText("○  Đang dùng offline"); self.lbl_conn.setObjectName("badgeOff")
            self.lbl_conn.setToolTip("Tách phim cục bộ, không gọi Claude.")
            self.btn_conn.show()
            self.lbl_ai_state.setText("Đang dùng offline: Kĩ Thuật AI và Phân tích mẫu cần kết nối AI. "
                                      "Bấm Kết nối AI… ở thanh trên để nhập key.")
        self.lbl_conn.style().unpolish(self.lbl_conn); self.lbl_conn.style().polish(self.lbl_conn)

    def reconnect(self):
        dlg = KeyDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.service is not None:
            self.service = dlg.service
            self.chat = None
            self._update_conn(); self.refresh_buttons()
            self.lbl_status.setText("Đã kết nối AI.")
        dlg.key.clear()

    def open_result_dir(self):
        d = self.last_export_dir
        if d and os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def _dspin(self, lo, hi, dec=2):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(0.5); s.setKeyboardTracking(False)
        s.setSuffix(" mm"); s.setMinimumWidth(92); s.setAlignment(Qt.AlignRight)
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
        self.progress.show()
        self.refresh_buttons(busy=True)

    def _busy_tick(self):
        self.lbl_busy.setText(f"{self._busy_text}… {time.time() - self._busy_t0:.1f} giây")

    def done(self, key: str | None = None, msg: str = "") -> float:
        dt = time.time() - self._busy_t0
        self._busy_timer.stop(); self.lbl_busy.setText(""); self.progress.hide()
        if key:
            self.timings[key] = dt
            logutil.log(f"Thời gian {key}: {dt:.2f} s")
        if msg:
            self.lbl_status.setText(msg)
        self.refresh_buttons()
        self._show_result_text()
        return dt

    @staticmethod
    def _how_to_fix(m: str) -> str:
        low = m.lower()
        if "permission denied" in low or "errno 13" in low or "being used" in low:
            return "Tệp đang mở ở chương trình khác (Acrobat, RIP…) hoặc thư mục không cho ghi. Đóng tệp đó hoặc chọn thư mục khác rồi bấm lại."
        if "no space" in low or "errno 28" in low:
            return "Ổ đĩa hết chỗ. Xoá bớt tệp hoặc xuất sang ổ khác."
        if "memory" in low:
            return "Máy thiếu bộ nhớ. Hạ dpi (ví dụ 300) hoặc đóng bớt chương trình rồi thử lại."
        if "key" in low or "401" in low or "403" in low:
            return "Kiểm tra lại API key bằng nút Kết nối AI… ở thanh trên, hoặc tiếp tục ở chế độ offline."
        if "kết nối" in low or "connection" in low or "timeout" in low or "429" in low or "529" in low:
            return "Kiểm tra mạng rồi bấm lại sau ít phút. Thông số đã nhập vẫn giữ nguyên."
        return "Thông số đã nhập vẫn giữ nguyên. Sửa mục được nêu ở trên rồi bấm lại."

    def run(self, fn, ok, text: str, key: str | None, *a):
        self.busy(text)
        job = Job(fn, *a)

        def _ok(r):
            self._jobs.remove(job)
            dt = self.done(key)
            ok(r, dt)

        def _fail(m):
            self._jobs.remove(job)
            self.done(None, "Lỗi: " + m.split("\n")[0])
            logutil.log(f"Lỗi khi {text.lower()}: {m}")
            QMessageBox.warning(self, "Chưa làm được", f"{text} không thành công.\n\n{m}\n\nCách xử lý: {self._how_to_fix(m)}")
        job.sig.ok.connect(_ok); job.sig.fail.connect(_fail)
        self._jobs.append(job)
        self.pool.start(job)

    def _plan_key(self) -> str:
        try:
            return json.dumps(self.read_form().to_dict(), ensure_ascii=False, sort_keys=True)
        except Exception:  # noqa: BLE001
            return ""

    def current_step(self) -> int:
        if self.doc is None:
            return 1
        if self.service is not None and not self.analysis_raw and not self.plan.bang:
            return 2
        if not self.plan.bang or self.order_snapshot is None:
            return 3
        if not self.films:
            return 4
        return 5

    def refresh_buttons(self, busy=False):
        has = self.doc is not None
        nf = len(self.films)
        need_pdf = "Mở mẫu PDF trước."
        states = {
            self.a_open: (not busy, "Đang xử lý, chờ xong." if busy else "Mở PDF tài liệu mẫu (Ctrl+O)"),
            self.a_analyze: (has and self.service is not None and not busy,
                             need_pdf if not has else "Cần kết nối AI (đang offline). Bấm Kết nối AI… ở thanh trên."
                             if self.service is None else "Claude đọc PDF và tự điền phương án"),
            self.a_order: (has and not busy, need_pdf if not has else "Kiểm thông số và lập danh sách bảng sẽ tách"),
            self.a_preview: (has and not busy, need_pdf if not has else "Tách và xem từng bảng phim (F5)"),
            self.a_export: (has and not busy, need_pdf if not has else
                            "Xuất PDF phim cho RIP: mỗi bảng một trang, có dấu canh (Ctrl+S)"),
            self.a_redetect: (has and not busy, need_pdf if not has else "Đo lại vùng hình tự động trên PDF"),
            self.a_ref: (has and not busy, need_pdf if not has else
                         "Phim thợ / bản RIP đã duyệt, để Claude đọc nhãn bảng và đối chiếu (không bắt buộc)"),
        }
        for a, (en, tip) in states.items():
            a.setEnabled(en); a.setToolTip(tip)
        self.btn_pick_pdf.setEnabled(not busy)
        self.a_prev.setEnabled(nf > 1 and not busy); self.a_next.setEnabled(nf > 1 and not busy)
        self.cb_film.setEnabled(nf > 0 and not busy)
        self.btn_send.setEnabled(has and self.service is not None and not busy)
        self.btn_send.setToolTip(need_pdf if not has else "Cần kết nối AI." if self.service is None else "Gửi (Enter)")
        self.btn_apply.setEnabled(self.pending_proposal is not None and not busy)
        self.btn_apply.setToolTip("Chưa có đề xuất nào." if self.pending_proposal is None else "Xem và áp dụng đề xuất")
        # nút chính theo bước
        st = self.current_step()
        for b in self._step_btns:
            prim = b.property("step") == st and b.isEnabled()
            if bool(b.property("primary")) != prim:
                b.setProperty("primary", prim); b.style().unpolish(b); b.style().polish(b)
                a = b.defaultAction()
                a.setIcon(theme.icon(a.data(), "#FFFFFF" if prim else theme.TEXT, 18))
        hints = {1: "Bước tiếp: bấm “Mở mẫu PDF” và chọn tài liệu mẫu.",
                 2: "Bước tiếp: “Phân tích mẫu” để Claude tự điền size, màu, danh sách bảng.",
                 3: ("Bước tiếp: kiểm thông số bên trái, thêm bảng màu nếu thiếu, rồi “Lập lệnh tách”."
                     if self.service is None else "Bước tiếp: kiểm thông số bên trái rồi bấm “Lập lệnh tách”."),
                 4: "Bước tiếp: “Tách bảng” để xem từng bảng phim.",
                 5: "Xem lại từng bảng (Page Up/Down). Đúng rồi thì “Xuất PDF RIP”."}
        self.lbl_next.setText("Đang xử lý, các nút tạm khoá." if busy else hints[st])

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
            QMessageBox.warning(self, "Chưa mở được", f"Không mở được PDF: {e}\n\n"
                                "Cách xử lý: kiểm tra tệp có đúng PDF, không bị khoá mật khẩu và không đang ghi dở."); return
        self.doc, self.pdf_path = doc, path
        self.films = []; self.cb_film.clear(); self.view_film.set_image(None)
        self.chat = None; self.pending_proposal = None; self.chat_view.clear()
        self.plan = Plan(trang=1)
        self.timings = {}
        self.analysis_raw = ""; self.order_snapshot = None; self.banner.hide()
        self._last_chk = None; self._export_msg = ""
        self.lbl_pdf.setText(os.path.basename(path)); self.lbl_pdf.setToolTip(path)
        self.lbl_film.setText("Bảng tách — chưa tách. Bấm “4  Tách bảng”.")
        self.set_view_mode("goc")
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
        try:
            self.ref_doc = fitz.open(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Chưa mở được", f"Không mở được phim tham chiếu: {e}\n\n"
                                "Cách xử lý: kiểm tra tệp có đúng PDF và không bị khoá."); return
        self.ref_path = path
        self.lbl_ref.setText(os.path.basename(path)); self.lbl_ref.setToolTip(path)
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
        self.order_snapshot = None
        self._update_title()
        self.refresh_buttons()

    def _update_title(self):
        if not self.doc:
            self.lbl_mau.setText("Chưa mở mẫu"); return
        ma = self.plan.ma_mau or "(chưa có mã mẫu)"
        size = f" · size {self.plan.size}" if self.plan.size else ""
        self.lbl_mau.setText(f"Mẫu: <b>{ma}</b>{size} <span style='color:#9FB6D3'>— "
                             f"{os.path.basename(self.pdf_path)}</span>")
        self.setWindowTitle(f"{ma} — {APP_TITLE}")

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
            self._last_chk = chk
        chk = chk or getattr(self, "_last_chk", None)
        if chk is not None:
            for i, errs in enumerate(chk.loi_theo_phuong_an):
                lines.append(f"Phương án {i + 1}: " + ("ĐẠT kiểm tra" if not errs else "chưa đạt — " + "; ".join(errs)))
            lines.append("")
        ul = getattr(self.service, "usage_log", None) if self.service else None
        if ul:
            lines.append("TOKEN THẬT CỦA PHIÊN NÀY (số đếm từ Claude trả về)")
            tv = tr = 0
            for u in ul:
                vao = u["vao"] + u["cache_ghi"] + u["cache_doc"]
                tv += vao; tr += u["ra"]
                lines.append(f"  {u['buoc']}: vào {vao:,} (cache ghi {u['cache_ghi']:,}, cache đọc {u['cache_doc']:,}), ra {u['ra']:,}")
            lines.append(f"  Cộng: vào {tv:,}, ra {tr:,}")
            lines.append("")
        if self.analysis_raw:
            lines.append("DỮ LIỆU CLAUDE TRẢ VỀ")
            lines.append(self.analysis_raw)
        if getattr(self, "_export_msg", ""):
            lines += ["", "XUẤT PDF RIP", self._export_msg]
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
            QMessageBox.warning(self, "Thông số chưa hợp lệ", f"{e}\n\nCách xử lý: sửa ô đó trong bảng màu rồi bấm lại.")
            return False
        errs = S.validate_for_separation(self.plan)
        if self.plan.rong_mm <= 0 or self.plan.cao_mm <= 0:
            errs.insert(0, "Chưa có khổ hình: nhập Rộng và Cao (mm) ở Thông số khổ.")
        if len(self.plan.vung_cat_mm) != 4:
            errs.insert(0, "Chưa có vùng hình: bấm Đo lại, hoặc chọn “Kéo chuột: chọn vùng hình” rồi khoanh trên mẫu gốc.")
        if errs:
            self._highlight_missing()
            QMessageBox.warning(self, "Thiếu thông số", "Cần bổ sung trước khi tách:\n\n• " + "\n• ".join(errs))
            return False
        return True

    def order_text(self) -> str:
        p = self.plan
        lines = [f"Mẫu {p.ma_mau or '(chưa có mã)'} — size {p.size or '(tự nhập)'}",
                 f"Khổ thiết kế {p.rong_mm:g} x {p.cao_mm:g} mm; khổ phim có bù {p.film_w_mm:g} x {p.film_h_mm:g} mm",
                 f"Phim: {'K liên tục cho RIP' if p.kieu_phim == 'lien_tuc' else 'nét 1 bit'}, {p.dpi} dpi; "
                 f"{'bỏ' if p.loai_chu_thich else 'giữ'} mũi tên/chú thích", "", f"{len(p.bang)} bảng theo thứ tự:"]
        for k, pl in enumerate(p.plates_sorted(), 1):
            what = (", ".join(pl.mau_nguon) if pl.che_do == "mau" else CHE_DO.get(pl.che_do, pl.che_do))
            if pl.tru_bang:
                what += " trừ " + ", ".join(pl.tru_bang)
            lines.append(f"  {k}. {pl.ten} — {what}")
        return "\n".join(lines)

    def make_order(self):
        if not self.doc or not self._check_ready():
            return
        self.order_snapshot = self._plan_key()
        txt = self.order_text()
        self.lbl_status.setText(f"Đã lập lệnh tách: {len(self.plan.bang)} bảng, phim "
                                f"{self.plan.film_w_mm:g} x {self.plan.film_h_mm:g} mm. Bấm “4  Tách bảng”.")
        logutil.log("Lập lệnh tách:\n" + txt)
        self.refresh_buttons()
        if not getattr(self, "_quiet_order", False):
            QMessageBox.information(self, "Lệnh tách", txt + "\n\nBấm “4  Tách bảng” để xem từng bảng.")

    def preview(self):
        if not self.doc or not self._check_ready():
            return
        self.order_snapshot = self._plan_key()
        plan = self.plan.clone()
        dpi = min(plan.dpi, 100)

        def work():
            art = S.render_art(self.doc, plan, dpi)
            return S.separate(art)
        self.run(work, self._previewed, "Đang tách bảng xem trước", "xem_truoc_phim")

    def _previewed(self, films, dt):
        self.films = films
        self.cb_film.blockSignals(True); self.cb_film.clear()
        n = len(films)
        for k, (p, _) in enumerate(films, 1):
            self.cb_film.addItem(f"{k}/{n}  {p.ten}")
        self.cb_film.blockSignals(False)
        if self.view_mode == "goc":
            self.set_view_mode("bang")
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
        self.lbl_film.setText(f"Bảng {i + 1}/{n}:  {p.ten}   —   phim {self.plan.film_w_mm:g} x {self.plan.film_h_mm:g} mm")
        if self.cb_film.currentIndex() != i:
            self.cb_film.blockSignals(True); self.cb_film.setCurrentIndex(i); self.cb_film.blockSignals(False)

    def export(self, path: str | None = None, quiet: bool = False):
        if not self.doc or not self._check_ready():
            return
        if not path:
            name = f"{self.plan.ma_mau or 'phim'}_{self.plan.size or ''}_{len(self.plan.bang)}_bang.pdf".replace(" ", "_")
            path, _ = QFileDialog.getSaveFileName(self, "Xuất PDF RIP", os.path.join(
                self.last_export_dir or os.path.dirname(self.pdf_path), name), "PDF (*.pdf)")
            if not path:
                return
        plan = self.plan.clone()

        def work():
            art = S.render_art(self.doc, plan)
            films = S.separate(art)
            S.export_pdf(path, plan, films)
            return verify_export(path, plan)
        self._quiet = quiet
        self.run(work, self._exported, "Đang xuất PDF RIP", "xuat_pdf")

    def _exported(self, rep: dict, dt):
        self.last_export = rep
        self.last_export_dir = os.path.dirname(os.path.abspath(rep["path"]))
        msg = (f"Đã xuất {rep['so_trang']} trang ({dt:.1f} giây): {rep['path']}\n"
               f"Kiểm lại tệp: {'ĐẠT' if rep['dat'] else 'KHÔNG ĐẠT'}\n" + "\n".join(rep["chi_tiet"]))
        self.lbl_status.setText(msg.split("\n")[0] + ("  — kiểm lại ĐẠT" if rep["dat"] else "  — kiểm lại KHÔNG ĐẠT"))
        logutil.log(msg)
        ok = rep["dat"]
        self.banner.setProperty("bad", not ok); self.banner.style().unpolish(self.banner); self.banner.style().polish(self.banner)
        self.lbl_banner.setText(
            f"<b>{'Đã xuất xong' if ok else 'Đã xuất nhưng kiểm lại KHÔNG ĐẠT'}:</b> {os.path.basename(rep['path'])} "
            f"— {rep['so_trang']} bảng, {dt:.1f} giây. "
            + ("Đã mở lại tệp kiểm số trang, tên bảng, khổ phim, dấu canh." if ok else
               "Xem chi tiết ở Kết quả phân tích, thời gian và token."))
        self.lbl_banner.setToolTip("\n".join(rep["chi_tiet"]))
        self.banner.show()
        self._export_msg = msg
        self._show_result_text()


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
    scr = app.primaryScreen().availableGeometry()
    if scr.width() < 1600 or scr.height() < 950:
        win.showMaximized()
    else:
        win.show()
    return app.exec()
