"""Interactive page viewer: rendering, zoom, view modes, and edit tools.

PageView is a QScrollArea whose inner PageCanvas paints rendered pages and
translates mouse gestures into tool events. The canvas never mutates the
PDF itself — it emits signals that DocTab handles with fitz operations,
then calls refresh().
"""

from enum import Enum, auto

import fitz
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QImage, QPainter, QPen, QPixmap,
                           QGuiApplication, QCursor)
from PySide6.QtWidgets import QScrollArea, QWidget

GAP = 14
PAGE_SHADOW = 4


class Tool(Enum):
    SELECT = auto()
    PAN = auto()
    HIGHLIGHT = auto()
    UNDERLINE = auto()
    STRIKEOUT = auto()
    NOTE = auto()
    INK = auto()
    RECT = auto()
    ELLIPSE = auto()
    LINE = auto()
    ARROW = auto()
    TEXTBOX = auto()
    CALLOUT = auto()
    STAMP = auto()
    IMAGE = auto()
    SIGNATURE = auto()
    REDACT = auto()
    CROP = auto()
    FORMTEXT = auto()
    EDIT_TEXT = auto()

DRAG_TOOLS = {Tool.HIGHLIGHT, Tool.UNDERLINE, Tool.STRIKEOUT, Tool.RECT,
              Tool.ELLIPSE, Tool.LINE, Tool.ARROW, Tool.REDACT, Tool.CROP,
              Tool.SELECT, Tool.TEXTBOX, Tool.CALLOUT}
CLICK_TOOLS = {Tool.NOTE, Tool.STAMP, Tool.IMAGE, Tool.SIGNATURE,
               Tool.FORMTEXT, Tool.EDIT_TEXT}


class PageCanvas(QWidget):
    # signals: (page_index, fitz rect/point data, optional extra)
    dragCompleted = Signal(int, object, object)   # page, fitz.Rect, Tool
    clickTool = Signal(int, object, object)       # page, fitz.Point, Tool
    inkCompleted = Signal(int, object)            # page, [list of fitz.Point lists]
    annotClicked = Signal(int, object)            # page, annot xref
    widgetClicked = Signal(int, object)           # page, field name
    pageChanged = Signal(int)
    textSelected = Signal(str)
    zoomRequest = Signal(float)                   # ctrl+wheel factor

    def __init__(self, parent_view):
        super().__init__()
        self.view = parent_view
        self.doc: fitz.Document | None = None
        self.zoom = 1.0
        self.mode = "continuous"          # single | continuous | spread
        self.current_page = 0
        self.reading_bg = None            # None | QColor for sepia/white
        self.tool = Tool.SELECT
        self._layout: list[QRect] = []    # widget-space rect per page
        self._cache: dict = {}            # (page, zoom_key) -> QPixmap
        self._drag_start: QPoint | None = None
        self._drag_now: QPoint | None = None
        self._drag_page = -1
        self._ink_strokes: list[list[QPoint]] = []
        self._ink_current: list[QPoint] = []
        self._sel_rects: dict[int, list[fitz.Rect]] = {}  # text selection
        self.search_hits: dict[int, list[fitz.Rect]] = {}
        self.current_hit: tuple[int, int] | None = None   # (page, idx)
        self.selected_annot: tuple[int, int] | None = None  # (page, xref)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    # ---------- document / layout ----------

    def set_document(self, doc):
        self.doc = doc
        self.invalidate()

    def invalidate(self):
        """Drop render cache and recompute layout (call after any edit)."""
        self._cache.clear()
        self.relayout()
        self.update()

    def relayout(self):
        self._layout = []
        if not self.doc:
            self.setMinimumSize(QSize(100, 100))
            return
        viewport_w = max(self.view.viewport().width(), 200)
        y = GAP
        max_w = 0
        if self.mode == "spread":
            i = 0
            while i < self.doc.page_count:
                pages = [i] if i + 1 >= self.doc.page_count else [i, i + 1]
                rects, row_h, total_w = [], 0, GAP
                for p in pages:
                    r = self.doc[p].rect
                    w, h = int(r.width * self.zoom), int(r.height * self.zoom)
                    rects.append(QRect(0, y, w, h))
                    row_h = max(row_h, h)
                    total_w += w + GAP
                x = max((viewport_w - total_w) // 2, GAP)
                for rect in rects:
                    rect.moveLeft(x)
                    x += rect.width() + GAP
                    self._layout.append(rect)
                y += row_h + GAP
                max_w = max(max_w, total_w)
                i += len(pages)
        else:
            indices = (range(self.doc.page_count) if self.mode == "continuous"
                       else [min(self.current_page, self.doc.page_count - 1)])
            # single mode keeps layout list aligned with page numbers
            if self.mode == "single":
                self._layout = [QRect() for _ in range(self.doc.page_count)]
            for i in indices:
                r = self.doc[i].rect
                w, h = int(r.width * self.zoom), int(r.height * self.zoom)
                x = max((viewport_w - w) // 2, GAP)
                rect = QRect(x, y, w, h)
                if self.mode == "single":
                    self._layout[i] = rect
                else:
                    self._layout.append(rect)
                y += h + GAP
                max_w = max(max_w, w + 2 * GAP)
        self.setMinimumSize(QSize(max(max_w, viewport_w), y + GAP))
        self.resize(max(max_w, viewport_w), y + GAP)

    def page_rect(self, idx: int) -> QRect:
        if 0 <= idx < len(self._layout):
            return self._layout[idx]
        return QRect()

    # ---------- coordinate mapping ----------

    def widget_to_page(self, pos: QPoint) -> tuple[int, fitz.Point | None]:
        for i, rect in enumerate(self._layout):
            if rect.isNull():
                continue
            if rect.contains(pos):
                px = (pos.x() - rect.x()) / self.zoom
                py = (pos.y() - rect.y()) / self.zoom
                return i, fitz.Point(px, py)
        return -1, None

    def page_to_widget(self, idx: int, r: fitz.Rect) -> QRectF:
        base = self.page_rect(idx)
        return QRectF(base.x() + r.x0 * self.zoom, base.y() + r.y0 * self.zoom,
                      (r.x1 - r.x0) * self.zoom, (r.y1 - r.y0) * self.zoom)

    # ---------- rendering ----------

    def _pixmap_for(self, idx: int) -> QPixmap:
        key = (idx, round(self.zoom, 3))
        pm = self._cache.get(key)
        if pm is None:
            page = self.doc[idx]
            matrix = fitz.Matrix(self.zoom, self.zoom)
            pix = page.get_pixmap(matrix=matrix, annots=True,
                                  colorspace=fitz.csRGB)
            img = QImage(pix.samples, pix.width, pix.height,
                         pix.stride, QImage.Format_RGB888)
            pm = QPixmap.fromImage(img.copy())
            if self.reading_bg is not None:
                tinted = QPixmap(pm.size())
                tinted.fill(self.reading_bg)
                p = QPainter(tinted)
                p.setCompositionMode(QPainter.CompositionMode_Multiply)
                p.drawPixmap(0, 0, pm)
                p.end()
                pm = tinted
            # keep cache bounded
            if len(self._cache) > 40:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = pm
        return pm

    def visible_pages(self) -> list[int]:
        vp = self.view.viewport().rect()
        top_left = self.mapFromParent(QPoint(0, 0))
        visible = QRect(-self.pos().x(), -self.pos().y(),
                        vp.width(), vp.height())
        result = []
        for i, rect in enumerate(self._layout):
            if not rect.isNull() and rect.intersects(visible):
                result.append(i)
        return result

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(event.rect(), self.palette().window())
        if not self.doc:
            return
        shadow = QColor(0, 0, 0, 70)
        for i in self.visible_pages():
            rect = self._layout[i]
            if not rect.intersects(event.rect()):
                continue
            painter.fillRect(rect.adjusted(PAGE_SHADOW, PAGE_SHADOW,
                                           PAGE_SHADOW, PAGE_SHADOW), shadow)
            painter.drawPixmap(rect.topLeft(), self._pixmap_for(i))
            self._paint_overlays(painter, i)
        self._paint_drag(painter)
        painter.end()

    def _paint_overlays(self, painter: QPainter, idx: int):
        # search hits
        for n, r in enumerate(self.search_hits.get(idx, [])):
            wr = self.page_to_widget(idx, r)
            current = self.current_hit == (idx, n)
            painter.fillRect(wr, QColor(255, 150, 0, 130) if current
                             else QColor(255, 220, 0, 90))
        # text selection
        for r in self._sel_rects.get(idx, []):
            painter.fillRect(self.page_to_widget(idx, r),
                             QColor(80, 140, 255, 80))
        # selected annotation outline
        if self.selected_annot and self.selected_annot[0] == idx:
            try:
                page = self.doc[idx]
                annot = page.load_annot(self.selected_annot[1])
                if annot:
                    pen = QPen(QColor("#c98a4b"), 2, Qt.DashLine)
                    painter.setPen(pen)
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRect(self.page_to_widget(idx, annot.rect))
            except Exception:
                pass

    def _paint_drag(self, painter: QPainter):
        if self.tool == Tool.INK and (self._ink_strokes or self._ink_current):
            pen = QPen(self.view.ink_color, max(self.view.ink_width * self.zoom, 1))
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            for stroke in self._ink_strokes + (
                    [self._ink_current] if self._ink_current else []):
                for a, b in zip(stroke, stroke[1:]):
                    painter.drawLine(a, b)
            return
        if self._drag_start is None or self._drag_now is None:
            return
        rect = QRect(self._drag_start, self._drag_now).normalized()
        color = {
            Tool.HIGHLIGHT: QColor(255, 220, 0, 90),
            Tool.UNDERLINE: QColor(60, 160, 60, 60),
            Tool.STRIKEOUT: QColor(200, 60, 60, 60),
            Tool.REDACT: QColor(0, 0, 0, 110),
            Tool.SELECT: QColor(80, 140, 255, 50),
            Tool.CROP: QColor(201, 138, 75, 50),
        }.get(self.tool, QColor(201, 138, 75, 50))
        if self.tool in (Tool.LINE, Tool.ARROW):
            painter.setPen(QPen(self.view.shape_color, 2))
            painter.drawLine(self._drag_start, self._drag_now)
        elif self.tool == Tool.ELLIPSE:
            painter.setPen(QPen(self.view.shape_color, 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(rect)
        else:
            painter.fillRect(rect, color)
            painter.setPen(QPen(QColor("#c98a4b"), 1, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect)

    # ---------- mouse handling ----------

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.position().toPoint()
        page, pt = self.widget_to_page(pos)
        if self.tool == Tool.PAN:
            self._drag_start = pos
            self.setCursor(Qt.ClosedHandCursor)
            return
        if page < 0:
            return
        self._drag_page = page
        if self.tool == Tool.INK:
            self._ink_current = [pos]
        elif self.tool in DRAG_TOOLS:
            self._drag_start = pos
            self._drag_now = pos
            if self.tool == Tool.SELECT:
                self._sel_rects.clear()
                # check annot / widget under cursor first
                if self._hit_annot_or_widget(page, pt):
                    self._drag_start = None
                    return
        elif self.tool in CLICK_TOOLS:
            self.clickTool.emit(page, pt, self.tool)
        self.update()

    def _hit_annot_or_widget(self, page_idx: int, pt: fitz.Point) -> bool:
        page = self.doc[page_idx]
        for w in page.widgets() or []:
            if w.rect.contains(pt):
                self.widgetClicked.emit(page_idx, w.field_name)
                return True
        for a in page.annots() or []:
            if a.rect.contains(pt):
                self.selected_annot = (page_idx, a.xref)
                self.annotClicked.emit(page_idx, a.xref)
                self.update()
                return True
        if self.selected_annot:
            self.selected_annot = None
            self.update()
        return False

    def mouseMoveEvent(self, ev):
        pos = ev.position().toPoint()
        if self.tool == Tool.PAN and self._drag_start is not None:
            delta = pos - self._drag_start
            bars = (self.view.horizontalScrollBar(),
                    self.view.verticalScrollBar())
            bars[0].setValue(bars[0].value() - delta.x())
            bars[1].setValue(bars[1].value() - delta.y())
            return
        if self.tool == Tool.INK and self._ink_current:
            self._ink_current.append(pos)
            self.update()
            return
        if self._drag_start is not None:
            self._drag_now = pos
            if self.tool == Tool.SELECT:
                self._update_text_selection()
            self.update()
        # track current page for status bar
        page, _ = self.widget_to_page(pos)
        if page >= 0 and page != self.current_page and self.mode != "single":
            self.current_page = page
            self.pageChanged.emit(page)

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        if self.tool == Tool.PAN:
            self._drag_start = None
            self.setCursor(Qt.OpenHandCursor)
            return
        if self.tool == Tool.INK and self._ink_current:
            if len(self._ink_current) > 1:
                self._ink_strokes.append(self._ink_current)
            self._ink_current = []
            self.update()
            return
        if self._drag_start is None:
            return
        start, end = self._drag_start, ev.position().toPoint()
        self._drag_start = self._drag_now = None
        page = self._drag_page
        if page < 0:
            self.update()
            return
        base = self.page_rect(page)
        if base.isNull():
            self.update()
            return
        r = QRect(start, end).normalized()
        fr = fitz.Rect((r.left() - base.x()) / self.zoom,
                       (r.top() - base.y()) / self.zoom,
                       (r.right() - base.x()) / self.zoom,
                       (r.bottom() - base.y()) / self.zoom)
        page_r = self.doc[page].rect
        fr = fr & fitz.Rect(0, 0, page_r.width, page_r.height)
        if self.tool == Tool.SELECT:
            self._finish_text_selection(page, fr)
        elif fr.width > 2 or fr.height > 2 or self.tool in (Tool.LINE, Tool.ARROW):
            if self.tool in (Tool.LINE, Tool.ARROW):
                p1 = fitz.Point((start.x() - base.x()) / self.zoom,
                                (start.y() - base.y()) / self.zoom)
                p2 = fitz.Point((end.x() - base.x()) / self.zoom,
                                (end.y() - base.y()) / self.zoom)
                self.dragCompleted.emit(page, (p1, p2), self.tool)
            else:
                self.dragCompleted.emit(page, fr, self.tool)
        self.update()

    def mouseDoubleClickEvent(self, ev):
        pos = ev.position().toPoint()
        page, pt = self.widget_to_page(pos)
        if page < 0:
            return
        if self.tool == Tool.SELECT:
            # select word under cursor
            words = self.doc[page].get_text("words")
            for w in words:
                r = fitz.Rect(w[:4])
                if r.contains(pt):
                    self._sel_rects = {page: [r]}
                    self.textSelected.emit(w[4])
                    self.update()
                    return

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.ControlModifier:
            factor = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
            self.zoomRequest.emit(factor)
            ev.accept()
            return
        if self.mode == "single":
            step = -1 if ev.angleDelta().y() > 0 else 1
            new = max(0, min(self.doc.page_count - 1,
                             self.current_page + step))
            if new != self.current_page:
                self.current_page = new
                self.pageChanged.emit(new)
                self.invalidate()
            ev.accept()
            return
        ev.ignore()  # let the scroll area handle it

    def keyPressEvent(self, ev):
        super().keyPressEvent(ev)

    # ---------- text selection ----------

    def _update_text_selection(self):
        if self._drag_page < 0 or self._drag_start is None:
            return
        base = self.page_rect(self._drag_page)
        r = QRect(self._drag_start, self._drag_now).normalized()
        fr = fitz.Rect((r.left() - base.x()) / self.zoom,
                       (r.top() - base.y()) / self.zoom,
                       (r.right() - base.x()) / self.zoom,
                       (r.bottom() - base.y()) / self.zoom)
        words = self.doc[self._drag_page].get_text("words")
        rects = [fitz.Rect(w[:4]) for w in words
                 if fitz.Rect(w[:4]).intersects(fr)]
        self._sel_rects = {self._drag_page: rects}

    def _finish_text_selection(self, page: int, fr: fitz.Rect):
        words = self.doc[page].get_text("words")
        selected = [w for w in words if fitz.Rect(w[:4]).intersects(fr)]
        text = " ".join(w[4] for w in sorted(
            selected, key=lambda w: (w[5], w[6], w[7])))
        if text:
            self.textSelected.emit(text)

    def selection_quads(self) -> tuple[int, list[fitz.Rect]]:
        for page, rects in self._sel_rects.items():
            if rects:
                return page, rects
        return -1, []

    def clear_selection(self):
        self._sel_rects.clear()
        self.update()

    def take_ink_strokes(self) -> tuple[int, list[list[fitz.Point]]]:
        """Convert collected widget-space strokes to page-space for the
        page containing the first stroke point."""
        if not self._ink_strokes:
            return -1, []
        first = self._ink_strokes[0][0]
        page, _ = self.widget_to_page(first)
        if page < 0:
            self._ink_strokes = []
            return -1, []
        base = self.page_rect(page)
        result = []
        for stroke in self._ink_strokes:
            pts = [fitz.Point((p.x() - base.x()) / self.zoom,
                              (p.y() - base.y()) / self.zoom)
                   for p in stroke]
            result.append(pts)
        self._ink_strokes = []
        self.update()
        return page, result

    @property
    def has_ink(self):
        return bool(self._ink_strokes)


class PageView(QScrollArea):
    """Scroll container; public API used by DocTab/MainWindow."""

    def __init__(self):
        super().__init__()
        self.canvas = PageCanvas(self)
        self.setWidget(self.canvas)
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.ink_color = QColor(200, 30, 30)
        self.ink_width = 2.0
        self.shape_color = QColor(200, 30, 30)
        self.verticalScrollBar().valueChanged.connect(self._track_page)

    def _track_page(self, _):
        if not self.canvas.doc or self.canvas.mode == "single":
            return
        center = QPoint(self.viewport().width() // 2,
                        self.viewport().height() // 3)
        pos = self.canvas.mapFrom(self.viewport(), center)
        for i, rect in enumerate(self.canvas._layout):
            if not rect.isNull() and rect.top() <= pos.y() <= rect.bottom() + GAP:
                if i != self.canvas.current_page:
                    self.canvas.current_page = i
                    self.canvas.pageChanged.emit(i)
                break

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.canvas.relayout()

    def set_zoom(self, zoom: float, anchor_ratio: float | None = None):
        bar = self.verticalScrollBar()
        ratio = (bar.value() / bar.maximum()) if bar.maximum() else 0
        self.canvas.zoom = max(0.1, min(zoom, 8.0))
        self.canvas.invalidate()
        if anchor_ratio is None:
            anchor_ratio = ratio
        bar.setValue(int(anchor_ratio * bar.maximum()))

    def fit_width(self):
        if not self.canvas.doc or not self.canvas.doc.page_count:
            return
        page_w = self.canvas.doc[self.canvas.current_page].rect.width
        avail = self.viewport().width() - 2 * GAP - 20
        self.set_zoom(avail / page_w)

    def fit_page(self):
        if not self.canvas.doc or not self.canvas.doc.page_count:
            return
        r = self.canvas.doc[self.canvas.current_page].rect
        avail_w = self.viewport().width() - 2 * GAP - 20
        avail_h = self.viewport().height() - 2 * GAP
        self.set_zoom(min(avail_w / r.width, avail_h / r.height))

    def goto_page(self, idx: int):
        if not self.canvas.doc:
            return
        idx = max(0, min(idx, self.canvas.doc.page_count - 1))
        self.canvas.current_page = idx
        if self.canvas.mode == "single":
            self.canvas.invalidate()
        else:
            rect = self.canvas.page_rect(idx)
            self.verticalScrollBar().setValue(max(rect.top() - GAP, 0))
        self.canvas.pageChanged.emit(idx)

    def set_mode(self, mode: str):
        self.canvas.mode = mode
        self.canvas.invalidate()
        self.goto_page(self.canvas.current_page)

    def set_tool(self, tool: Tool):
        self.canvas.tool = tool
        cursors = {Tool.PAN: Qt.OpenHandCursor, Tool.SELECT: Qt.ArrowCursor,
                   Tool.INK: Qt.CrossCursor}
        self.canvas.setCursor(cursors.get(tool, Qt.CrossCursor))

    def refresh(self):
        self.canvas.invalidate()
