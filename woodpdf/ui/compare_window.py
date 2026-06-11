"""Side-by-side + overlay diff comparison of two PDFs."""

import fitz
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMainWindow,
                               QPlainTextEdit, QScrollArea, QSpinBox,
                               QTabWidget, QToolBar, QVBoxLayout, QWidget)

from woodpdf.core import compare


def _label_from_rgb(w, h, data) -> QLabel:
    img = QImage(data, w, h, w * 3, QImage.Format_RGB888)
    label = QLabel()
    label.setPixmap(QPixmap.fromImage(img.copy()))
    label.setAlignment(Qt.AlignCenter)
    return label


class CompareWindow(QMainWindow):
    def __init__(self, path_a: str, path_b: str):
        super().__init__()
        self.setWindowTitle("Compare PDFs — WoodPDF")
        self.resize(1200, 800)
        self.path_a, self.path_b = path_a, path_b
        doc_a, doc_b = fitz.open(path_a), fitz.open(path_b)
        self.page_count = max(doc_a.page_count, doc_b.page_count)
        doc_a.close(), doc_b.close()

        toolbar = QToolBar()
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        toolbar.addWidget(QLabel(" Page: "))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, self.page_count)
        self.page_spin.valueChanged.connect(self.refresh)
        toolbar.addWidget(self.page_spin)
        toolbar.addWidget(QLabel(
            "   red = removed (only in A)   green = added (only in B)"))

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self.side_scroll = QScrollArea()
        self.side_scroll.setWidgetResizable(True)
        self.tabs.addTab(self.side_scroll, "Side by side")

        self.overlay_scroll = QScrollArea()
        self.overlay_scroll.setWidgetResizable(True)
        self.tabs.addTab(self.overlay_scroll, "Overlay diff")

        self.text_report = QPlainTextEdit()
        self.text_report.setReadOnly(True)
        self.text_report.setPlainText(
            compare.text_diff_report(path_a, path_b))
        self.tabs.addTab(self.text_report, "Text diff")

        self.refresh(1)

    def refresh(self, page_num: int):
        idx = page_num - 1
        container = QWidget()
        row = QHBoxLayout(container)
        for path, title in ((self.path_a, "A — original"),
                            (self.path_b, "B — revised")):
            col = QVBoxLayout()
            head = QLabel(title)
            head.setAlignment(Qt.AlignCenter)
            col.addWidget(head)
            rendered = compare.render_page(path, idx)
            col.addWidget(_label_from_rgb(*rendered) if rendered
                          else QLabel("(no such page)"))
            col.addStretch()
            row.addLayout(col)
        self.side_scroll.setWidget(container)

        diff = compare.overlay_diff(self.path_a, self.path_b, idx)
        self.overlay_scroll.setWidget(
            _label_from_rgb(*diff) if diff else QLabel("(no such page)"))
