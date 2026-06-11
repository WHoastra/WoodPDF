"""Left sidebar: page thumbnails (drag-to-reorder), bookmarks, form fields."""

import fitz
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QImage, QPixmap, QIcon
from PySide6.QtWidgets import (QListWidget, QListWidgetItem, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QMenu,
                               QInputDialog, QAbstractItemView)

THUMB_W = 140


class ThumbnailList(QListWidget):
    pageActivated = Signal(int)
    pagesReordered = Signal(int, int)      # from, to
    deleteRequested = Signal(list)
    rotateRequested = Signal(list, int)
    extractRequested = Signal(list)

    def __init__(self):
        super().__init__()
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(THUMB_W, int(THUMB_W * 1.4)))
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Snap)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSpacing(8)
        self.setUniformItemSizes(True)
        self.itemClicked.connect(
            lambda it: self.pageActivated.emit(self.row(it)))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.model().rowsMoved.connect(self._rows_moved)

    def _rows_moved(self, _p, start, _end, _dest, row):
        to = row if row < start else row - 1
        if to != start:
            self.pagesReordered.emit(start, to)

    def _menu(self, pos):
        rows = sorted({self.row(i) for i in self.selectedItems()})
        if not rows:
            return
        menu = QMenu(self)
        menu.addAction("Rotate 90° CW",
                       lambda: self.rotateRequested.emit(rows, 90))
        menu.addAction("Rotate 90° CCW",
                       lambda: self.rotateRequested.emit(rows, -90))
        menu.addAction("Rotate 180°",
                       lambda: self.rotateRequested.emit(rows, 180))
        menu.addSeparator()
        menu.addAction("Extract to new PDF…",
                       lambda: self.extractRequested.emit(rows))
        menu.addSeparator()
        menu.addAction(f"Delete page{'s' if len(rows) > 1 else ''}",
                       lambda: self.deleteRequested.emit(rows))
        menu.exec(self.mapToGlobal(pos))

    def rebuild(self, doc: fitz.Document):
        self.blockSignals(True)
        self.clear()
        for i in range(doc.page_count):
            pix = doc[i].get_pixmap(
                matrix=fitz.Matrix(THUMB_W / doc[i].rect.width,
                                   THUMB_W / doc[i].rect.width),
                colorspace=fitz.csRGB)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                         QImage.Format_RGB888)
            item = QListWidgetItem(QIcon(QPixmap.fromImage(img.copy())),
                                   str(i + 1))
            item.setTextAlignment(Qt.AlignCenter)
            self.addItem(item)
        self.blockSignals(False)

    def set_current(self, idx: int):
        if 0 <= idx < self.count():
            self.blockSignals(True)
            self.setCurrentRow(idx)
            self.blockSignals(False)


class OutlineTree(QTreeWidget):
    navigate = Signal(int)
    addBookmarkRequested = Signal()

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.itemClicked.connect(self._clicked)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def _menu(self, pos):
        menu = QMenu(self)
        menu.addAction("Add bookmark for current page…",
                       self.addBookmarkRequested.emit)
        menu.exec(self.mapToGlobal(pos))

    def _clicked(self, item, _col):
        page = item.data(0, Qt.UserRole)
        if page is not None and page >= 0:
            self.navigate.emit(page)

    def rebuild(self, doc: fitz.Document):
        self.clear()
        toc = doc.get_toc(simple=True) or []
        stack = [(0, self.invisibleRootItem())]
        for level, title, page in toc:
            item = QTreeWidgetItem([title])
            item.setData(0, Qt.UserRole, page - 1)
            while stack and stack[-1][0] >= level:
                stack.pop()
            parent = stack[-1][1] if stack else self.invisibleRootItem()
            parent.addChild(item)
            stack.append((level, item))
        self.expandAll()


class FieldList(QListWidget):
    fieldActivated = Signal(int, str)   # page, name

    def rebuild(self, fields: list[dict]):
        self.clear()
        for f in fields:
            label = f"{f['name'] or '(unnamed)'}  [{f['type']}]  p.{f['page'] + 1}"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, (f["page"], f["name"]))
            self.addItem(item)
        self.itemClicked.connect(self._clicked)

    def _clicked(self, item):
        page, name = item.data(Qt.UserRole)
        self.fieldActivated.emit(page, name)


class Sidebar(QTabWidget):
    def __init__(self):
        super().__init__()
        self.thumbs = ThumbnailList()
        self.outline = OutlineTree()
        self.fields = FieldList()
        self.addTab(self.thumbs, "Pages")
        self.addTab(self.outline, "Bookmarks")
        self.addTab(self.fields, "Fields")
        self.setMaximumWidth(260)
