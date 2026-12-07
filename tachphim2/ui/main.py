"""Giao diện TT Tách Phim 2.0: 3 bước — Mở mẫu → Tách màu → Xuất PDF. Không cần mạng, không cần key."""
from __future__ import annotations

import copy
import os
import sys
import traceback
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QObject, QRectF, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QImage, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGraphicsPixmapItem,
                               QGraphicsRectItem, QGraphicsScene, QGraphicsView, QGridLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                               QSlider, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTextEdit, QToolBar, QVBoxLayout, QWidget)

from .. import __version__
from ..core import analyze as A
from ..core import export as E
from ..core import loader as LD
from ..core import project as PJ
from ..core import separate as S
from ..core.color import rgb2hex, hex2rgb
from ..core.models import FABRICS, ROLES, SIZES_DEFAULT, STATUS, Ink, Library, SizeSpec, Workshop

APP = f'TT Tách Phim {__version__}'


# ----------------------------------------------------------------- tiện ích

class _Sig(QObject):
    ok = Signal(object)
    fail = Signal(str)
    prog = Signal(float)


class Job(QRunnable):
    def __init__(self, fn, *a, **kw):
        super().__init__()
        self.fn, self.a, self.kw = fn, a, kw
        self.sig = _Sig()

    def run(self):
        try:
            r = self.fn(*self.a, progress=self.sig.prog.emit, **self.kw)
            self.sig.ok.emit(r)
        except Exception as e:  # noqa
            traceback.print_exc()
            self.sig.fail.emit(f'{type(e).__name__}: {e}')


def qimg(a: np.ndarray) -> QImage:
    a = np.ascontiguousarray(a)
    if a.ndim == 2:
        return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_Grayscale8).copy()
    return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888).copy()


class View(QGraphicsView):
    """Xem ảnh: lăn chuột để zoom, kéo để di chuyển, nhấp đúp = 100% (kiểm tra chi tiết)."""
    rect_drawn = Signal(QRectF)
    pick = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.item = QGraphicsPixmapItem(); self.scene_.addItem(self.item)
        self.item.setTransformationMode(Qt.SmoothTransformation)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setBackgroundBrush(QColor(60, 60, 64))
        self.rect_mode = False
        self._rect = None; self._start = None
        self.overlay = QGraphicsRectItem(); self.overlay.setPen(QPen(QColor(0, 200, 255), 0)); self.scene_.addItem(self.overlay)
        self.overlay.hide()
        self.linked: list[View] = []
        self._auto = True

    def set(self, a: np.ndarray | None, fit=False):
        if a is None:
            self.item.setPixmap(QPixmap()); return
        first = self.item.pixmap().isNull() or self.item.pixmap().size() != QPixmap.fromImage(qimg(a)).size()
        self.item.setPixmap(QPixmap.fromImage(qimg(a)))
        self.scene_.setSceneRect(self.item.boundingRect())
        if fit or first or self._auto:
            self.fit()

    def fit(self):
        self._auto = True
        self.fitInView(self.item, Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._auto and not self.item.pixmap().isNull():
            self.fitInView(self.item, Qt.KeepAspectRatio)

    def show_rect(self, r: QRectF | None):
        if r is None:
            self.overlay.hide()
        else:
            self.overlay.setRect(r); self.overlay.show()

    def wheelEvent(self, e):
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        self.scale(f, f); self._auto = False
        for v in self.linked:
            v._auto = False
            v.setTransform(self.transform()); v.centerOn(self.mapToScene(self.viewport().rect().center()))

    def mouseDoubleClickEvent(self, e):
        if not self._auto:
            self.fit(); return
        self._auto = False
        self.resetTransform()
        self.centerOn(self.mapToScene(e.position().toPoint()))

    def mousePressEvent(self, e):
        if self.rect_mode and e.button() == Qt.LeftButton:
            self._start = self.mapToScene(e.position().toPoint()); return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.rect_mode and self._start is not None:
            p = self.mapToScene(e.position().toPoint())
            self.show_rect(QRectF(self._start, p).normalized()); return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.rect_mode and self._start is not None:
            p = self.mapToScene(e.position().toPoint())
            r = QRectF(self._start, p).normalized(); self._start = None
            if r.width() > 5 and r.height() > 5:
                self.rect_drawn.emit(r)
            return
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        p = self.mapToScene(e.pos())
        m = QMenu(self)
        a = m.addAction('Thêm mực theo màu tại điểm này')
        if m.exec(e.globalPos()) == a:
            self.pick.emit(p.x(), p.y())


class Swatch(QPushButton):
    def __init__(self, rgb):
        super().__init__(); self.setFixedSize(28, 22); self.set(rgb)

    def set(self, rgb):
        self.rgb = tuple(rgb)
        self.setStyleSheet(f'background:{rgb2hex(rgb)}; border:1px solid #333;')


class LayerRow(QWidget):
    changed = Signal()
    edited = Signal()   # thay đổi cần ghi hoàn tác

    def __init__(self, idx, ink: Ink, spot: bool):
        super().__init__()
        self.ink = ink
        h = QHBoxLayout(self); h.setContentsMargins(4, 2, 4, 2)
        self.chk = QCheckBox(); self.chk.setChecked(ink.visible); self.chk.setToolTip('Bật/tắt khung này trong mô phỏng')
        self.sw = Swatch(ink.rgb); self.sw.setToolTip('Bấm để đổi màu mực')
        v = QVBoxLayout(); v.setSpacing(0)
        self.name = QLineEdit(ink.name); self.name.setFrame(False)
        self.role = QLabel(f'{idx + 1}. {ROLES.get(ink.role, ink.role)}' + ('' if ink.measured else ' · ước lượng'))
        self.role.setStyleSheet('color:#666; font-size:11px')
        v.addWidget(self.name); v.addWidget(self.role)
        self.sl = QSlider(Qt.Horizontal); self.sl.setRange(0, 150); self.sl.setValue(int(round(ink.gain * 100)))
        self.sl.setFixedWidth(90); self.sl.setToolTip('Sắc độ khung (100% = như tách)')
        self.val = QLabel(f'{self.sl.value()}%'); self.val.setFixedWidth(36)
        h.addWidget(self.chk); h.addWidget(self.sw); h.addLayout(v, 1)
        if not spot:
            h.addWidget(self.sl); h.addWidget(self.val)
        self.chk.toggled.connect(self._vis)
        self.sl.valueChanged.connect(self._gain)
        self.sl.sliderReleased.connect(self.edited.emit)
        self.sw.clicked.connect(self._color)
        self.name.editingFinished.connect(self._name)

    def _vis(self, v):
        self.edited.emit(); self.ink.visible = v; self.changed.emit()

    def _gain(self, v):
        self.ink.gain = v / 100; self.val.setText(f'{v}%'); self.changed.emit()

    def _color(self):
        c = QColorDialog.getColor(QColor(*self.ink.rgb), self, 'Màu mực (sRGB đo hoặc ước lượng)')
        if c.isValid():
            self.edited.emit(); self.ink.rgb = (c.red(), c.green(), c.blue()); self.sw.set(self.ink.rgb)
            self.ink.measured = False; self.changed.emit()

    def _name(self):
        if self.name.text() != self.ink.name:
            self.edited.emit(); self.ink.name = self.name.text()


# ----------------------------------------------------------------- hộp thoại thư viện xưởng

class LibraryDialog(QDialog):
    def __init__(self, lib: Library, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Thư viện xưởng: thông số và mực'); self.resize(860, 620)
        self.lib = copy.deepcopy(lib)
        v = QVBoxLayout(self)
        note = QLabel('Thông số mặc định là ĐỀ XUẤT. Khi xưởng đã in thử và chốt, nhập số thật và tick "Đã nghiệm thu". '
                      'Màu mực: nhập sRGB đo bằng máy đo màu trên vải thật và tick "Đã đo".')
        note.setWordWrap(True); v.addWidget(note)
        ws = self.lib.workshop
        f = QFormLayout(); g = QGroupBox('Thông số tram, lưới, phim'); g.setLayout(f); v.addWidget(g)
        self.w = {}
        def dsp(name, lo, hi, dec, val, suf=''):
            s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(val); s.setSuffix(suf); self.w[name] = s; return s
        f.addRow('LPI (tần số tram, RIP)', dsp('lpi', 20, 120, 1, ws.lpi, ' lpi'))
        f.addRow('Góc tram', dsp('angle', 0, 90, 1, ws.angle, '°'))
        self.w['dot'] = QLineEdit(ws.dot); f.addRow('Hình điểm tram', self.w['dot'])
        for k, lab in (('mesh_default', 'Lưới mặc định'), ('mesh_underbase', 'Lưới lót trắng'), ('mesh_highlight', 'Lưới trắng sáng')):
            self.w[k] = QLineEdit(getattr(ws, k)); f.addRow(lab, self.w[k])
        sp = QSpinBox(); sp.setRange(150, 2400); sp.setValue(ws.film_ppi); sp.setSuffix(' ppi'); self.w['film_ppi'] = sp
        f.addRow('Độ phân giải phim chưa tram', sp)
        f.addRow('Lề phim', dsp('margin_mm', 5, 60, 1, ws.margin_mm, ' mm'))
        f.addRow('Co lớp lót (choke)', dsp('choke_mm', 0, 2, 2, ws.choke_mm, ' mm'))
        f.addRow('Bù chồng màu spot (trap)', dsp('trap_mm', 0, 2, 2, ws.trap_mm, ' mm'))
        f.addRow('Điểm nhỏ nhất giữ được', dsp('min_dot', 0, 0.2, 3, ws.min_dot))
        f.addRow('Điểm lớn hơn thành đặc', dsp('max_dot', 0.8, 1, 3, ws.max_dot))
        self.acc = QCheckBox('Đã nghiệm thu (xưởng đã in thử và chốt bộ thông số này)'); self.acc.setChecked(ws.accepted)
        f.addRow(self.acc)
        g2 = QGroupBox('Mực có sẵn của xưởng (phần mềm ưu tiên dùng khi màu gần đúng)'); v2 = QVBoxLayout(g2); v.addWidget(g2, 1)
        self.t = QTableWidget(0, 6)
        self.t.setHorizontalHeaderLabels(['Tên mực', 'sRGB (#RRGGBB)', 'Vai trò', 'Độ che phủ', 'Đã đo', 'Lưới'])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for ink in self.lib.inks:
            self._add(ink)
        v2.addWidget(self.t)
        hb = QHBoxLayout(); b1 = QPushButton('Thêm mực'); b2 = QPushButton('Xóa dòng chọn')
        b3 = QPushButton('Dùng file thư viện chung (mạng nội bộ)…')
        hb.addWidget(b1); hb.addWidget(b2); hb.addStretch(1); hb.addWidget(b3); v2.addLayout(hb)
        b1.clicked.connect(lambda: self._add(Ink('Mực mới', (128, 128, 128))))
        b2.clicked.connect(lambda: self.t.removeRow(self.t.currentRow()))
        b3.clicked.connect(self._shared)
        self.lbl_path = QLabel(f'File thư viện: {Library.path()}'); self.lbl_path.setStyleSheet('color:#555')
        v.addWidget(self.lbl_path)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)

    def _add(self, ink):
        r = self.t.rowCount(); self.t.insertRow(r)
        self.t.setItem(r, 0, QTableWidgetItem(ink.name))
        self.t.setItem(r, 1, QTableWidgetItem(rgb2hex(ink.rgb)))
        cb = QComboBox(); [cb.addItem(v, k) for k, v in ROLES.items()]; cb.setCurrentIndex(list(ROLES).index(ink.role))
        self.t.setCellWidget(r, 2, cb)
        self.t.setItem(r, 3, QTableWidgetItem(f'{ink.opacity:.2f}'))
        ch = QCheckBox(); ch.setChecked(ink.measured); self.t.setCellWidget(r, 4, ch)
        self.t.setItem(r, 5, QTableWidgetItem(ink.mesh))

    def _shared(self):
        p, _ = QFileDialog.getSaveFileName(self, 'Chọn/tạo file thư viện dùng chung', str(Library.path()),
                                           'Thư viện (*.json)', options=QFileDialog.DontConfirmOverwrite)
        if p:
            Library.set_shared_path(p)
            self.lbl_path.setText(f'File thư viện: {p}')
            if os.path.exists(p):
                self.lib = Library.load()
                self.t.setRowCount(0); [self._add(i) for i in self.lib.inks]

    def result_lib(self) -> Library:
        ws = self.lib.workshop
        for k, w in self.w.items():
            setattr(ws, k, w.value() if hasattr(w, 'value') else w.text())
        ws.film_ppi = int(ws.film_ppi); ws.accepted = self.acc.isChecked()
        inks = []
        for r in range(self.t.rowCount()):
            try:
                inks.append(Ink(self.t.item(r, 0).text(), hex2rgb(self.t.item(r, 1).text()),
                                self.t.cellWidget(r, 2).currentData(), float(self.t.item(r, 3).text()),
                                self.t.cellWidget(r, 4).isChecked(), self.t.item(r, 5).text() if self.t.item(r, 5) else ''))
            except Exception:
                pass
        self.lib.inks = inks
        return self.lib


# ----------------------------------------------------------------- cửa sổ chính

class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP); self.resize(1500, 900); self.setAcceptDrops(True)
        self.lib = Library.load()
        self.src: LD.Source | None = None
        self.res: S.Result | None = None
        self.analysis: A.Analysis | None = None
        self.compare_rows = None
        self.undo: list = []; self.redo: list = []
        self.pool = QThreadPool.globalInstance()
        self.fabric = FABRICS['Đen']
        self._build()
        self._refresh()

    # ---------- dựng giao diện
    def _build(self):
        tb = QToolBar(); tb.setMovable(False); tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        tb.setStyleSheet('QToolButton{padding:8px 14px; font-size:14px} QToolButton:disabled{color:#aaa}')
        self.addToolBar(tb)

        def act(text, fn, key=None, tip=''):
            a = QAction(text, self); a.triggered.connect(fn); a.setToolTip(tip or text)
            if key:
                a.setShortcut(QKeySequence(key))
            tb.addAction(a); return a
        self.a_open = act('① Mở mẫu', self.open_file, 'Ctrl+O', 'Mở PDF, PNG, JPG, TIFF, PSD (hoặc kéo thả file vào cửa sổ)')
        self.a_sep = act('② Tách màu', self.run_sep, 'F5', 'Tách theo phương án đang chọn')
        self.a_exp = act('③ Xuất PDF', self.export, 'Ctrl+E', 'Xuất MỘT file PDF: tổng hợp + bố trí + phim 1:1 từng size')
        tb.addSeparator()
        self.a_cmp = act('So sánh phương án', self.compare, None, 'Tách nhanh 4/6/8/10/12 khung và so ΔE mô phỏng')
        self.a_undo = act('Hoàn tác', self.do_undo, 'Ctrl+Z'); self.a_redo = act('Làm lại', self.do_redo, 'Ctrl+Y')
        tb.addSeparator()
        act('Lưu dự án', self.save_project, 'Ctrl+S'); act('Mở dự án', self.open_project)
        act('Thư viện xưởng', self.edit_library)
        act('Hướng dẫn', self.help)

        # cột trái
        left = QWidget(); lv = QVBoxLayout(left); left.setFixedWidth(340)
        g = QGroupBox('Thông tin mẫu'); f = QFormLayout(g); lv.addWidget(g)
        self.e_code = QLineEdit(); self.e_code.setPlaceholderText('VD: ABC123456')
        self.e_ver = QLineEdit('v0.1')
        self.c_status = QComboBox(); self.c_status.addItems(STATUS); self.c_status.setCurrentIndex(1)
        self.e_note = QLineEdit(); self.e_note.setPlaceholderText('Ghi chú cho kỹ thuật (tùy chọn)')
        f.addRow('Mã hàng', self.e_code); f.addRow('Phiên bản', self.e_ver); f.addRow('Phân loại', self.c_status)
        f.addRow('Ghi chú', self.e_note)
        g = QGroupBox('Phương án tách'); f = QFormLayout(g); lv.addWidget(g)
        hb = QHBoxLayout(); self.c_fab = QComboBox(); self.c_fab.addItems(list(FABRICS) + ['Màu khác…'])
        self.sw_fab = Swatch(self.fabric); hb.addWidget(self.c_fab, 1); hb.addWidget(self.sw_fab)
        f.addRow('Màu vải', hb)
        self.c_meth = QComboBox(); self.c_meth.addItems(['Tự động (theo phân tích)', 'Simulated Process (ảnh chuyển tông)',
                                                         'Spot (màu phẳng)'])
        f.addRow('Phương pháp', self.c_meth)
        self.sp_n = QSpinBox(); self.sp_n.setRange(2, 14); self.sp_n.setValue(8)
        f.addRow('Số khung', self.sp_n)
        self.c_q = QComboBox(); self.c_q.addItems(['Nhanh', 'Chuẩn', 'Kỹ (chậm)']); self.c_q.setCurrentIndex(1)
        f.addRow('Chất lượng tối ưu', self.c_q)
        self.chk_keep = QCheckBox('Giữ bộ mực đang có khi tách lại'); f.addRow(self.chk_keep)
        g = QGroupBox('Size áo (chiều ngang hình)'); gv = QVBoxLayout(g); lv.addWidget(g)
        hb = QHBoxLayout(); hb.addWidget(QLabel('Đơn vị')); self.c_unit = QComboBox(); self.c_unit.addItems(['mm', 'cm'])
        hb.addWidget(self.c_unit); hb.addStretch(1); gv.addLayout(hb)
        self.t_size = QTableWidget(len(SIZES_DEFAULT) + 1, 3)
        self.t_size.setHorizontalHeaderLabels(['Xuất', 'Size', 'Ngang'])
        self.t_size.verticalHeader().hide(); self.t_size.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t_size.setFixedHeight(250)
        for r, name in enumerate(['Gốc'] + SIZES_DEFAULT):
            it = QTableWidgetItem(); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked if r == 0 else Qt.Unchecked); self.t_size.setItem(r, 0, it)
            self.t_size.setItem(r, 1, QTableWidgetItem(name)); self.t_size.setItem(r, 2, QTableWidgetItem(''))
        gv.addWidget(self.t_size)
        self.l_hint = QLabel('Cao tự tính theo tỷ lệ hình. Mỗi size được dựng lại từ dữ liệu chưa tram.')
        self.l_hint.setWordWrap(True); self.l_hint.setStyleSheet('color:#555'); gv.addWidget(self.l_hint)
        self.chk_tiff = QCheckBox('Kèm thư mục TIFF từng khung cho RIP'); lv.addWidget(self.chk_tiff)
        lv.addStretch(1)
        sc = QScrollArea(); sc.setWidget(left); sc.setWidgetResizable(True); sc.setFixedWidth(360)

        # giữa
        self.tabs = QTabWidget()
        self.v_src = View(); self.v_cmp_a = View(); self.v_cmp_b = View(); self.v_plate = View()
        self.v_cmp_a.linked = [self.v_cmp_b]; self.v_cmp_b.linked = [self.v_cmp_a]
        srcw = QWidget(); sv = QVBoxLayout(srcw); sv.setContentsMargins(0, 0, 0, 0)
        hb = QHBoxLayout(); self.b_region = QPushButton('Khoanh lại vùng hình trên trang PDF'); self.b_region.setCheckable(True)
        self.b_embed = QPushButton('Dùng ảnh nhúng trong PDF'); hb.addWidget(self.b_region); hb.addWidget(self.b_embed); hb.addStretch(1)
        self.l_src = QLabel(''); hb.addWidget(self.l_src); sv.addLayout(hb); sv.addWidget(self.v_src)
        self.tabs.addTab(srcw, 'Mẫu gốc')
        cmpw = QWidget(); ch = QVBoxLayout(cmpw); ch.setContentsMargins(0, 0, 0, 0)
        hb = QHBoxLayout(); hb.addWidget(QLabel('Xem mô phỏng trên:')); self.c_prev = QComboBox()
        self.c_prev.addItems(['Vải đã chọn', 'Vải đen', 'Vải trắng']); hb.addWidget(self.c_prev)
        self.chk_de = QCheckBox('Bản đồ sai màu ΔE00 (trắng = ≥10)'); hb.addWidget(self.chk_de)
        hb.addStretch(1); self.l_de = QLabel(''); self.l_de.setStyleSheet('font-weight:bold'); hb.addWidget(self.l_de)
        ch.addLayout(hb)
        sp = QSplitter(); sp.addWidget(self._titled('Gốc trên vải', self.v_cmp_a)); sp.addWidget(self._titled('Mô phỏng sau in (tái tổ hợp từ các khung)', self.v_cmp_b))
        sp.setSizes([500, 500]); sp.setChildrenCollapsible(False)
        ch.addWidget(sp, 1)
        self.tabs.addTab(cmpw, 'Trước / Sau')
        self.tabs.addTab(self.v_plate, 'Khung đang chọn (phim)')
        self.t_cmp = QTableWidget(0, 5); self.t_cmp.setHorizontalHeaderLabels(['Số khung', 'ΔE00 TB', 'P95', '% ΔE<3', 'Bộ mực gợi ý'])
        self.t_cmp.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        cw = QWidget(); cv = QVBoxLayout(cw)
        lab = QLabel('So sánh nhanh (ảnh thu nhỏ, mực ước lượng) — chỉ để chọn hướng; KHÔNG thay cho in thử. '
                     'Nhấp đúp một dòng để dùng số khung đó.'); lab.setWordWrap(True); cv.addWidget(lab); cv.addWidget(self.t_cmp)
        self.tabs.addTab(cw, 'So sánh phương án')

        # phải: lớp mực
        right = QWidget(); rv = QVBoxLayout(right); right.setFixedWidth(400)
        rv.addWidget(QLabel('<b>Các khung theo thứ tự in</b> (bật/tắt, đổi màu, chỉnh sắc độ)'))
        self.lst = QListWidget(); rv.addWidget(self.lst, 1)
        hb = QHBoxLayout()
        for text, fn in (('▲', lambda: self.move(-1)), ('▼', lambda: self.move(1)), ('＋ Mực', self.add_ink), ('－ Xóa', self.del_ink)):
            b = QPushButton(text); b.clicked.connect(fn); hb.addWidget(b)
        rv.addLayout(hb)
        b = QPushButton('Tách lại với bộ mực này'); b.clicked.connect(lambda: self.run_sep(keep=True)); rv.addWidget(b)
        rv.addWidget(QLabel('<b>Phân tích mẫu</b>'))
        self.txt = QTextEdit(); self.txt.setReadOnly(True); rv.addWidget(self.txt, 1)

        mid = QSplitter(); mid.addWidget(sc); mid.addWidget(self.tabs); mid.addWidget(right); mid.setStretchFactor(1, 1)
        self.setCentralWidget(mid)
        self.prog = QProgressBar(); self.prog.setFixedWidth(260); self.prog.hide()
        self.statusBar().addPermanentWidget(self.prog)
        self.statusBar().showMessage('Bắt đầu: bấm ① Mở mẫu hoặc kéo thả file PDF/ảnh vào cửa sổ.')

        self.c_fab.currentIndexChanged.connect(self._fab_changed)
        self.c_prev.currentIndexChanged.connect(self.render_sim)
        self.chk_de.toggled.connect(self.render_sim)
        self.lst.currentRowChanged.connect(self.show_plate)
        self.b_region.toggled.connect(self._region_mode)
        self.v_src.rect_drawn.connect(self._region_drawn)
        self.b_embed.clicked.connect(self._use_embedded)
        self.v_src.pick.connect(self._pick); self.v_cmp_a.pick.connect(self._pick)
        self.t_cmp.cellDoubleClicked.connect(lambda r, c: (self.sp_n.setValue(int(self.t_cmp.item(r, 0).text())),
                                                           self.c_meth.setCurrentIndex(1), self.run_sep()))
        self.c_unit.currentIndexChanged.connect(self._unit_changed)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(120)
        self.timer.timeout.connect(self.render_sim)

    @staticmethod
    def _titled(t, w):
        box = QWidget(); v = QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 0); v.addWidget(QLabel(t)); v.addWidget(w); return box

    def _refresh(self):
        has_src, has_res = self.src is not None, self.res is not None
        self.a_sep.setEnabled(has_src); self.a_cmp.setEnabled(has_src); self.a_exp.setEnabled(has_res)
        self.a_undo.setEnabled(bool(self.undo)); self.a_redo.setEnabled(bool(self.redo))
        pdf = has_src and self.src.path.lower().endswith('.pdf')
        self.b_region.setVisible(pdf); self.b_embed.setVisible(pdf and bool(self.src.candidates))

    # ---------- chạy nền
    def run_job(self, fn, ok, msg, *a, **kw):
        self.statusBar().showMessage(msg + '…'); self.prog.setValue(0); self.prog.show()
        for x in (self.a_open, self.a_sep, self.a_exp, self.a_cmp):
            x.setEnabled(False)
        j = Job(fn, *a, **kw)
        j.sig.prog.connect(lambda f: self.prog.setValue(int(f * 100)))

        def _ok(r):
            self.prog.hide(); self.a_open.setEnabled(True); self._refresh(); ok(r)

        def _fail(m):
            self.prog.hide(); self.a_open.setEnabled(True); self._refresh()
            self.statusBar().showMessage('Lỗi: ' + m)
            QMessageBox.warning(self, APP, m)
        j.sig.ok.connect(_ok); j.sig.fail.connect(_fail)
        self._job = j
        self.pool.start(j)

    # ---------- bước 1: mở mẫu
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls:
            p = urls[0].toLocalFile()
            if p.lower().endswith('.ttp'):
                self.open_project(p)
            else:
                self.open_file(p)

    def open_file(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, 'Mở file mẫu', '',
                                                  'Mẫu (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.psd *.bmp);;Tất cả (*)')
        if not path:
            return
        if not self.e_code.text():
            self.e_code.setText(os.path.splitext(os.path.basename(path))[0][:30])
        self.run_job(lambda path, progress: LD.open_any(path), self._loaded, 'Đang mở mẫu', path)

    def _loaded(self, src):
        self.src = src; self.res = None; self.compare_rows = None; self.undo.clear(); self.redo.clear()
        self.lst.clear(); self.v_cmp_b.set(None); self.v_plate.set(None); self.l_de.setText('')
        self._show_src()
        for r in range(self.t_size.rowCount()):
            if not self.t_size.item(r, 2).text():
                self.t_size.item(r, 2).setText(self._fmt_len(src.width_mm))
        self.t_size.item(0, 2).setText(self._fmt_len(src.width_mm))
        self.run_analysis()
        self._refresh()

    def _show_src(self):
        s = self.src
        if s.page_preview is not None and self.b_region.isChecked():
            self.v_src.set(s.page_preview, fit=True)
            if s.region_mm:
                k = s.page_preview.shape[1] / s.page_size_mm[0]
                x0, y0, x1, y1 = s.region_mm
                self.v_src.show_rect(QRectF(x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k))
        else:
            self.v_src.show_rect(None)
            a = s.alpha[..., None]
            chk = ((np.indices(s.alpha.shape).sum(0) // 16) % 2 * 40 + 200).astype(np.float32)[..., None]
            img = (s.rgb * a + chk * (1 - a)).astype(np.uint8)
            self.v_src.set(img, fit=True)
        self.l_src.setText(f'{s.width_mm:.1f} × {s.height_mm:.1f} mm · {s.rgb.shape[1]}×{s.rgb.shape[0]} px')
        self.tabs.setCurrentIndex(0)

    def _region_mode(self, on):
        self.v_src.rect_mode = on
        self.v_src.setDragMode(QGraphicsView.NoDrag if on else QGraphicsView.ScrollHandDrag)
        if self.src:
            self._show_src()
        if on:
            self.statusBar().showMessage('Kéo chuột trên trang để khoanh vùng hình (nền tham khảo sẽ tự bỏ).')

    def _region_drawn(self, r: QRectF):
        s = self.src
        k = s.page_size_mm[0] / s.page_preview.shape[1]
        reg = (r.left() * k, r.top() * k, r.right() * k, r.bottom() * k)
        self.b_region.setChecked(False)
        self.run_job(lambda p, reg, progress: LD.open_pdf_region(p, reg), self._loaded, 'Đang dựng vùng đã khoanh', s.path, reg)

    def _use_embedded(self):
        s = self.src
        self.run_job(lambda p, c, progress: LD.open_pdf_image(p, c), self._loaded, 'Đang lấy ảnh nhúng', s.path, s.candidates[0])

    def _fab_changed(self, i):
        name = self.c_fab.currentText()
        if name in FABRICS:
            self.fabric = FABRICS[name]
        else:
            c = QColorDialog.getColor(QColor(*self.fabric), self, 'Màu vải')
            if c.isValid():
                self.fabric = (c.red(), c.green(), c.blue())
        self.sw_fab.set(self.fabric)
        if self.res is not None:
            self.res.fabric = self.fabric
            self.render_sim()
        if self.src is not None:
            self.run_analysis()

    def run_analysis(self):
        self.analysis = A.analyze(self.src, self.fabric)
        self.sp_n.setValue(self.analysis.screens)
        self.txt.setPlainText('\n\n'.join(self.analysis.lines) + f'\n\n{self.src.note}')

    # ---------- bước 2: tách
    def _method(self):
        i = self.c_meth.currentIndex()
        return self.analysis.method if i == 0 else ('sim' if i == 1 else 'spot')

    def run_sep(self, keep=None):
        if self.src is None:
            return
        keep = self.chk_keep.isChecked() if keep is None else keep
        method = self._method(); n = self.sp_n.value(); ws = self.lib.workshop
        src, fab, lib = self.src, self.fabric, self.lib.inks
        q = ['nhanh', 'chuan', 'ky'][self.c_q.currentIndex()]
        inks = [replace(i, visible=True, gain=1.0) for i in self.res.inks] if (keep and self.res) else None

        def work(progress):
            if method == 'spot':
                ii = inks or S.spot_inks_from_palette(A.flat_palette(*A._small(src))[0][:max(1, n)], fab, ws, lib)
                r = S.separate_spot(src, fab, ii, ws, progress)
            else:
                ii = inks or S.choose_sim_inks(src, fab, n, lib, ws)
                r = S.separate_sim(src, fab, ii, ws, q, progress)
            r.stats, _ = S.evaluate(r, src)
            return r
        self.run_job(work, self._separated, 'Đang tách màu (có thể mất 10–60 giây)')

    def _separated(self, r):
        if self.res is not None:
            self._push_undo()
        self.res = r
        self.fill_layers()
        self.render_sim(); self.tabs.setCurrentIndex(1)
        st = r.stats
        self.statusBar().showMessage(f'Đã tách {len(r.inks)} khung. ΔE00 mô phỏng TB {st["de_mean"]:.2f} — '
                                     f'đây là MÔ PHỎNG với mực ước lượng, cần in thử để xác nhận.')
        self._refresh()

    def fill_layers(self):
        cur = max(0, self.lst.currentRow())
        self.lst.clear()
        for k, ink in enumerate(self.res.inks):
            it = QListWidgetItem(); row = LayerRow(k, ink, self.res.method == 'spot')
            row.changed.connect(self.timer.start); row.edited.connect(self._push_undo)
            it.setSizeHint(row.sizeHint()); self.lst.addItem(it); self.lst.setItemWidget(it, row)
        self.lst.setCurrentRow(min(cur, self.lst.count() - 1))

    def render_sim(self):
        if self.src is None:
            return
        fab = [self.fabric, (24, 24, 26), (244, 244, 242)][self.c_prev.currentIndex()]
        from ..core.color import l2u8, s2l
        s = max(1, int(np.ceil(np.sqrt(self.src.alpha.size / 1_000_000))))
        a = self.src.alpha[::s, ::s, None].astype(np.float32)
        self.v_cmp_a.set(l2u8(a * s2l(self.src.rgb[::s, ::s]).astype(np.float32) + (1 - a) * s2l(fab).astype(np.float32)))
        if self.res is None:
            return
        if self.chk_de.isChecked():
            st, de = S.evaluate(self.res, self.src, 1_000_000, use_view=True)
            self.v_cmp_b.set((np.clip(de / 10, 0, 1) * 255).astype(np.uint8))
        else:
            sim, _ = S.simulate(self.res, 1_000_000, fabric=fab)
            self.v_cmp_b.set(sim)
            st, _ = S.evaluate(self.res, self.src, 300_000, use_view=True)
        self.l_de.setText(f'ΔE00 mô phỏng: TB {st["de_mean"]:.2f} · P95 {st["de_p95"]:.1f} · '
                          f'{st["de_lt3"] * 100:.0f}% < 3   (mực ước lượng)')
        self.show_plate(self.lst.currentRow())

    def show_plate(self, k):
        if self.res is None or k < 0 or k >= len(self.res.inks):
            return
        ch = self.res.channels[..., k]
        s = max(1, int(np.ceil(np.sqrt(ch.size / 4_000_000))))
        v = np.clip(ch[::s, ::s].astype(np.float32) * self.res.inks[k].gain, 0, 255)
        self.v_plate.set((255 - v).astype(np.uint8))

    # ---------- chỉnh sửa lớp + hoàn tác
    def _snap(self):
        return (copy.deepcopy(self.res.inks), self.res.channels) if self.res else None

    def _push_undo(self):
        if self.res is not None:
            self.undo.append(self._snap()); self.undo = self.undo[-50:]; self.redo.clear(); self._refresh()

    def _restore(self, snap):
        self.res.inks, ch = snap
        if ch.shape[-1] != self.res.channels.shape[-1] or ch is not self.res.channels:
            self.res.channels = ch
        self.fill_layers(); self.render_sim(); self._refresh()

    def do_undo(self):
        if self.undo and self.res:
            self.redo.append(self._snap()); self._restore(self.undo.pop())

    def do_redo(self):
        if self.redo and self.res:
            self.undo.append(self._snap()); self._restore(self.redo.pop())

    def move(self, d):
        k = self.lst.currentRow()
        if self.res is None or not (0 <= k + d < len(self.res.inks)):
            return
        self._push_undo()
        order = list(range(len(self.res.inks))); order[k], order[k + d] = order[k + d], order[k]
        self.res.inks = [self.res.inks[i] for i in order]
        self.res.channels = self.res.channels[..., order]
        self.fill_layers(); self.lst.setCurrentRow(k + d); self.render_sim()

    def del_ink(self):
        k = self.lst.currentRow()
        if self.res is None or k < 0 or len(self.res.inks) <= 1:
            return
        self._push_undo()
        keep = [i for i in range(len(self.res.inks)) if i != k]
        self.res.inks = [self.res.inks[i] for i in keep]; self.res.channels = self.res.channels[..., keep]
        self.fill_layers(); self.render_sim()
        self.statusBar().showMessage('Đã xóa khung. Bấm "Tách lại với bộ mực này" để các khung còn lại bù phần thiếu.')

    def add_ink(self, rgb=None):
        if self.src is None:
            return
        if rgb is None:
            c = QColorDialog.getColor(QColor(128, 128, 128), self, 'Màu mực mới')
            if not c.isValid():
                return
            rgb = (c.red(), c.green(), c.blue())
        name = S.color_name(rgb)
        if self.res is None:
            QMessageBox.information(self, APP, 'Hãy tách một lần trước, sau đó thêm mực và bấm "Tách lại với bộ mực này".')
            return
        self._push_undo()
        role = 'spot' if self.res.method == 'spot' else 'color'
        pos = len(self.res.inks) - sum(1 for i in self.res.inks if i.role in ('black', 'highlight'))
        self.res.inks.insert(pos, Ink(name, rgb, role, 0.85 if role == 'color' else 0.95, mesh=self.lib.workshop.mesh_default))
        self.res.channels = np.insert(self.res.channels, pos, 0, axis=-1)
        self.fill_layers(); self.lst.setCurrentRow(pos)
        self.statusBar().showMessage(f'Đã thêm mực {name}. Bấm "Tách lại với bộ mực này" để tính lại các khung.')

    def _pick(self, x, y):
        if self.src is None:
            return
        v = self.sender()
        s = self.src
        if v is self.v_src and s.page_preview is not None and self.b_region.isChecked():
            return
        h, w = s.alpha.shape
        pix = v.item.pixmap()
        xi, yi = int(x * w / pix.width()), int(y * h / pix.height())
        if 0 <= xi < w and 0 <= yi < h:
            y0, y1, x0, x1 = max(0, yi - 2), yi + 3, max(0, xi - 2), xi + 3
            rgb = tuple(int(c) for c in s.rgb[y0:y1, x0:x1].reshape(-1, 3).mean(0))
            self.add_ink(rgb)

    # ---------- size
    def _fmt_len(self, mm):
        return f'{mm / 10:.1f}' if self.c_unit.currentText() == 'cm' else f'{mm:.1f}'

    def _unit_changed(self):
        f = 0.1 if self.c_unit.currentText() == 'cm' else 10
        for r in range(self.t_size.rowCount()):
            try:
                self.t_size.item(r, 2).setText(f'{float(self.t_size.item(r, 2).text().replace(",", ".")) * f:.1f}')
            except ValueError:
                pass

    def sizes(self):
        out = []
        k = 10 if self.c_unit.currentText() == 'cm' else 1
        for r in range(self.t_size.rowCount()):
            if self.t_size.item(r, 0).checkState() == Qt.Checked:
                try:
                    w = float(self.t_size.item(r, 2).text().replace(',', '.')) * k
                except ValueError:
                    continue
                if w > 5:
                    out.append(SizeSpec(self.t_size.item(r, 1).text(), w))
        return out

    # ---------- bước 3: xuất
    def export(self):
        if self.res is None:
            return
        sizes = self.sizes()
        if not sizes:
            QMessageBox.warning(self, APP, 'Chưa tick size nào để xuất (cột "Xuất" trong bảng Size).'); return
        code = self.e_code.text().strip() or 'MAU'
        ver = self.e_ver.text().strip() or 'v0.1'
        default = os.path.join(os.path.dirname(self.src.path), f'{code}_tach_mau_{len(self.res.inks)}khung_{ver}.pdf')
        path, _ = QFileDialog.getSaveFileName(self, 'Xuất PDF', default, 'PDF (*.pdf)')
        if not path:
            return
        tiff = os.path.splitext(path)[0] + '_TIFF_RIP' if self.chk_tiff.isChecked() else None
        job = dict(ma_hang=code, phien_ban=ver, trang_thai=self.c_status.currentText(), ghi_chu=self.e_note.text(),
                   phan_tich=self.analysis.lines if self.analysis else [])
        res = S.Result(self.res.method, [i for i in self.res.inks if i.visible],
                       self.res.channels[..., [k for k, i in enumerate(self.res.inks) if i.visible]],
                       self.res.width_mm, self.res.fabric, self.res.stats)

        def work(progress):
            res.stats, _ = S.evaluate(res, self.src, use_view=True)
            return E.export_pdf(path, res, self.src, job, sizes, self.lib.workshop, self.compare_rows, progress, tiff)

        def done(p):
            mb = os.path.getsize(p) / 1e6
            m = QMessageBox(self); m.setWindowTitle(APP)
            m.setText(f'Đã xuất {p}\n({mb:.1f} MB, {len(res.inks)} khung × {len(sizes)} size)'
                      + (f'\nTIFF cho RIP: {tiff}' if tiff else ''))
            b = m.addButton('Mở thư mục', QMessageBox.ActionRole); m.addButton(QMessageBox.Ok); m.exec()
            if m.clickedButton() is b:
                _open_folder(os.path.dirname(p))
            self.statusBar().showMessage(f'Đã xuất {os.path.basename(p)}')
        self.run_job(work, done, 'Đang xuất PDF')

    # ---------- so sánh phương án
    def compare(self):
        src, fab, ws, lib = self.src, self.fabric, self.lib.workshop, self.lib.inks

        def done(rows):
            self.compare_rows = rows
            self.t_cmp.setRowCount(len(rows))
            for r, x in enumerate(rows):
                for c, v in enumerate([str(x['n']), f'{x["de_mean"]:.2f}', f'{x["de_p95"]:.1f}',
                                       f'{x["de_lt3"] * 100:.0f}%', ', '.join(x['names'])]):
                    self.t_cmp.setItem(r, c, QTableWidgetItem(v))
            self.tabs.setCurrentIndex(3)
            self.statusBar().showMessage('So sánh xong. Chênh ΔE dưới ~0,5 thường không nhìn thấy: chọn ít khung hơn nếu tương đương.')
        self.run_job(lambda progress: S.compare_options(src, fab, ws, lib, progress=progress), done,
                     'Đang so sánh 4/6/8/10/12 khung')

    # ---------- dự án, thư viện, hướng dẫn
    def _state(self):
        return dict(ma_hang=self.e_code.text(), phien_ban=self.e_ver.text(), trang_thai=self.c_status.currentIndex(),
                    ghi_chu=self.e_note.text(), fabric=list(self.fabric), method=self.c_meth.currentIndex(),
                    n=self.sp_n.value(), sizes=self.sizes(), unit=self.c_unit.currentText())

    def save_project(self):
        if self.src is None:
            return
        code = self.e_code.text().strip() or 'MAU'
        path, _ = QFileDialog.getSaveFileName(self, 'Lưu dự án', f'{code}_{self.e_ver.text()}.ttp', 'Dự án TT (*.ttp)')
        if path:
            PJ.save(path, self.src, self.res, self._state())
            self.statusBar().showMessage(f'Đã lưu dự án {path}')

    def open_project(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, 'Mở dự án', '', 'Dự án TT (*.ttp)')
        if not path:
            return
        src, res, d = PJ.load(path)
        self._loaded(src)
        self.e_code.setText(d.get('ma_hang', '')); self.e_ver.setText(d.get('phien_ban', 'v0.1'))
        self.c_status.setCurrentIndex(d.get('trang_thai', 1)); self.e_note.setText(d.get('ghi_chu', ''))
        self.fabric = tuple(d.get('fabric', self.fabric)); self.sw_fab.set(self.fabric)
        self.c_meth.setCurrentIndex(d.get('method', 0)); self.sp_n.setValue(d.get('n', 8))
        self.c_unit.blockSignals(True); self.c_unit.setCurrentText(d.get('unit', 'mm')); self.c_unit.blockSignals(False)
        names = {s.name: s for s in d['sizes']}
        k = 0.1 if d.get('unit') == 'cm' else 1
        for r in range(self.t_size.rowCount()):
            n = self.t_size.item(r, 1).text()
            self.t_size.item(r, 0).setCheckState(Qt.Checked if n in names else Qt.Unchecked)
            if n in names:
                self.t_size.item(r, 2).setText(f'{names[n].width_mm * k:.1f}')
        if res is not None:
            self._separated(res)

    def edit_library(self):
        d = LibraryDialog(self.lib, self)
        if d.exec():
            self.lib = d.result_lib()
            try:
                self.lib.save(); self.statusBar().showMessage(f'Đã lưu thư viện xưởng: {Library.path()}')
            except Exception as e:
                QMessageBox.warning(self, APP, f'Không lưu được thư viện: {e}')

    def help(self):
        QMessageBox.information(self, 'Hướng dẫn nhanh', HELP)


HELP = """3 BƯỚC:
① Mở mẫu (hoặc kéo thả): PDF, PNG, JPG, TIFF, PSD. Với PDF tài liệu khách, phần mềm tự lấy ảnh nhúng hoặc tự khoanh vùng hình và bỏ nền tham khảo. Sai vùng thì bấm "Khoanh lại vùng hình" và kéo chuột.
   Chọn màu vải. Phần mềm tự phân tích và đề xuất phương pháp + số khung.
② Tách màu (F5). Xem tab Trước/Sau. Bên phải: bật/tắt từng khung, đổi màu mực, kéo sắc độ. Chuột phải lên ảnh gốc để thêm mực theo màu đó. Ctrl+Z hoàn tác.
   "So sánh phương án" tính nhanh 4/6/8/10/12 khung để chọn.
③ Xuất PDF: tick size cần xuất, nhập chiều ngang. Ra MỘT file PDF: trang tổng hợp duyệt, trang bố trí khung hàng ngang, rồi phim 1:1 từng khung từng size (có dấu canh, nhãn). Phim Sim Process là CHƯA TRAM, đưa vào RIP xưởng; phim Spot là nét đặc.

LƯU Ý: Màu mực mặc định là ước lượng. Nhập màu đo thật và thông số xưởng trong "Thư viện xưởng" để mô phỏng sát hơn. Mọi kết quả là bản kỹ thuật chờ kiểm tra cho tới khi in thử.
Xem ảnh: lăn chuột để zoom, nhấp đúp để xem 100% kiểm tra chi tiết."""


def _open_folder(p):
    if sys.platform.startswith('win'):
        os.startfile(p)  # noqa
    elif sys.platform == 'darwin':
        os.system(f'open "{p}"')
    else:
        os.system(f'xdg-open "{p}"')


def run():
    if sys.stdout is None or sys.stderr is None:   # exe không có cửa sổ console: ghi nhật ký ra file
        from ..core.models import app_dir
        f = open(app_dir() / 'nhat_ky.txt', 'a', encoding='utf-8', buffering=1)
        sys.stdout = sys.stdout or f; sys.stderr = sys.stderr or f
    if '--tu-kiem' in sys.argv:
        from ..selftest import main as st
        sys.exit(st(sys.argv[sys.argv.index('--tu-kiem') + 1:]))
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setStyle('Fusion')
    w = Main(); w.show()
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        (w.open_project if sys.argv[1].lower().endswith('.ttp') else w.open_file)(sys.argv[1])
    sys.exit(app.exec())
