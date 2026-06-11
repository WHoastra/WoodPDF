"""Dialogs: watermark, passwords, metadata, header/footer, OCR, signature
creation/management, stamps, compare, page-range helpers."""

import os

import fitz
from PySide6.QtCore import Qt, QPoint, QBuffer
from PySide6.QtGui import (QColor, QImage, QPainter, QPen, QPixmap, QFont,
                           QFontDatabase)
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QPushButton, QSlider, QSpinBox,
    QTabWidget, QTextEdit, QVBoxLayout, QWidget, QScrollArea, QGridLayout)

from woodpdf.core import signatures as sigstore


def parse_page_range(text: str, page_count: int) -> list[int]:
    """'1-3,5,9-' → zero-based indices. Empty → all pages."""
    text = text.strip()
    if not text:
        return list(range(page_count))
    pages = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            start = int(a) if a.strip() else 1
            end = int(b) if b.strip() else page_count
            pages.update(range(start - 1, min(end, page_count)))
        else:
            n = int(part) - 1
            if 0 <= n < page_count:
                pages.add(n)
    return sorted(pages)


class ColorButton(QPushButton):
    def __init__(self, color=QColor(200, 30, 30)):
        super().__init__()
        self.color = color
        self.setFixedSize(48, 26)
        self.clicked.connect(self.pick)
        self._update()

    def _update(self):
        self.setStyleSheet(
            f"background: {self.color.name()}; border: 1px solid #888;"
            "border-radius: 4px;")

    def pick(self):
        c = QColorDialog.getColor(self.color, self)
        if c.isValid():
            self.color = c
            self._update()

    def rgb01(self):
        return (self.color.redF(), self.color.greenF(), self.color.blueF())


class WatermarkDialog(QDialog):
    def __init__(self, page_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Watermark")
        self.page_count = page_count
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # text tab
        text_tab = QWidget()
        form = QFormLayout(text_tab)
        self.text = QLineEdit("CONFIDENTIAL")
        self.fontsize = QSpinBox()
        self.fontsize.setRange(8, 200)
        self.fontsize.setValue(48)
        self.color = ColorButton(QColor(150, 150, 150))
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(5, 100)
        self.opacity.setValue(25)
        self.rotation = QSpinBox()
        self.rotation.setRange(-180, 180)
        self.rotation.setValue(45)
        form.addRow("Text:", self.text)
        form.addRow("Font size:", self.fontsize)
        form.addRow("Color:", self.color)
        form.addRow("Opacity %:", self.opacity)
        form.addRow("Rotation °:", self.rotation)
        self.tabs.addTab(text_tab, "Text")

        # image tab
        img_tab = QWidget()
        iform = QFormLayout(img_tab)
        pick_row = QHBoxLayout()
        self.image_path = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        pick_row.addWidget(self.image_path)
        pick_row.addWidget(browse)
        self.img_opacity = QSlider(Qt.Horizontal)
        self.img_opacity.setRange(5, 100)
        self.img_opacity.setValue(30)
        self.img_scale = QSlider(Qt.Horizontal)
        self.img_scale.setRange(10, 100)
        self.img_scale.setValue(50)
        iform.addRow("Image:", pick_row)
        iform.addRow("Opacity %:", self.img_opacity)
        iform.addRow("Scale %:", self.img_scale)
        self.tabs.addTab(img_tab, "Image")

        # page range
        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText(
            f"e.g. 1-{page_count} or 2,4,7 — empty = all pages")
        self.range_combo = QComboBox()
        self.range_combo.addItems(["All pages", "Odd pages", "Even pages",
                                   "Custom range"])
        rng = QFormLayout()
        rng.addRow("Apply to:", self.range_combo)
        rng.addRow("Range:", self.range_edit)
        layout.addLayout(rng)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Watermark image", "", "Images (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.image_path.setText(path)

    def pages(self) -> list[int]:
        sel = self.range_combo.currentText()
        if sel == "Odd pages":
            return list(range(0, self.page_count, 2))
        if sel == "Even pages":
            return list(range(1, self.page_count, 2))
        if sel == "Custom range":
            return parse_page_range(self.range_edit.text(), self.page_count)
        return list(range(self.page_count))


class PasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Protect PDF")
        form = QFormLayout(self)
        self.user_pw = QLineEdit()
        self.user_pw.setEchoMode(QLineEdit.Password)
        self.owner_pw = QLineEdit()
        self.owner_pw.setEchoMode(QLineEdit.Password)
        self.allow_print = QCheckBox("Allow printing")
        self.allow_print.setChecked(True)
        self.allow_copy = QCheckBox("Allow copying text/images")
        self.allow_copy.setChecked(True)
        self.allow_modify = QCheckBox("Allow editing and annotation")
        form.addRow("Open password:", self.user_pw)
        form.addRow("Permissions password:", self.owner_pw)
        form.addRow(self.allow_print)
        form.addRow(self.allow_copy)
        form.addRow(self.allow_modify)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class MetadataDialog(QDialog):
    def __init__(self, meta: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Document Properties")
        form = QFormLayout(self)
        self.edits = {}
        for key, label in [("title", "Title"), ("author", "Author"),
                           ("subject", "Subject"), ("keywords", "Keywords"),
                           ("creator", "Creator"), ("producer", "Producer")]:
            edit = QLineEdit(meta.get(key) or "")
            self.edits[key] = edit
            form.addRow(label + ":", edit)
        for key, label in [("creationDate", "Created"),
                           ("modDate", "Modified")]:
            form.addRow(label + ":", QLabel(meta.get(key) or "—"))
        strip = QPushButton("Strip ALL metadata")
        strip.clicked.connect(self._strip)
        self.stripped = False
        form.addRow(strip)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _strip(self):
        for e in self.edits.values():
            e.clear()
        self.stripped = True
        self.accept()

    def result_meta(self):
        return {k: e.text() for k, e in self.edits.items()}


class HeaderFooterDialog(QDialog):
    def __init__(self, page_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Header / Footer / Page Numbers")
        self.page_count = page_count
        form = QFormLayout(self)
        self.header = QLineEdit()
        self.footer = QLineEdit()
        self.numbers = QCheckBox("Add page numbers")
        self.numbers.setChecked(True)
        self.fmt = QLineEdit("{n} / {total}")
        self.fontsize = QSpinBox()
        self.fontsize.setRange(6, 24)
        self.fontsize.setValue(9)
        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText("empty = all pages")
        form.addRow("Header text:", self.header)
        form.addRow("Footer text:", self.footer)
        form.addRow(self.numbers)
        form.addRow("Number format:", self.fmt)
        form.addRow("Font size:", self.fontsize)
        form.addRow("Page range:", self.range_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def pages(self):
        return parse_page_range(self.range_edit.text(), self.page_count)


class OcrDialog(QDialog):
    LANGS = [("eng", "English"), ("deu", "German"), ("fra", "French"),
             ("spa", "Spanish"), ("ita", "Italian"), ("por", "Portuguese"),
             ("nld", "Dutch"), ("rus", "Russian"), ("chi_sim", "Chinese (simplified)"),
             ("jpn", "Japanese"), ("kor", "Korean"), ("ara", "Arabic")]

    def __init__(self, page_count: int, scanned: list[int], parent=None):
        super().__init__(parent)
        self.setWindowTitle("OCR — Recognize Text")
        self.page_count = page_count
        form = QFormLayout(self)
        info = (f"{len(scanned)} scanned page(s) detected"
                if scanned else "No obviously scanned pages detected")
        form.addRow(QLabel(info))
        self.lang = QComboBox()
        for code, label in self.LANGS:
            self.lang.addItem(label, code)
        self.scope = QComboBox()
        self.scope.addItems(["Scanned pages only", "All pages", "Custom range"])
        if not scanned:
            self.scope.setCurrentIndex(1)
        self.range_edit = QLineEdit()
        form.addRow("Language:", self.lang)
        form.addRow("Pages:", self.scope)
        form.addRow("Custom range:", self.range_edit)
        self.scanned = scanned
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def pages(self):
        sel = self.scope.currentText()
        if sel == "Scanned pages only":
            return self.scanned
        if sel == "Custom range":
            return parse_page_range(self.range_edit.text(), self.page_count)
        return list(range(self.page_count))

    def language(self):
        return self.lang.currentData()


# ---------- signatures ----------

class DrawPad(QWidget):
    """Freehand signature capture surface."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(480, 180)
        self.image = QImage(self.size(), QImage.Format_ARGB32)
        self.image.fill(Qt.transparent)
        self._last = None
        self.pen = QPen(QColor(20, 20, 80), 2.4, Qt.SolidLine,
                        Qt.RoundCap, Qt.RoundJoin)
        self.setStyleSheet("background: white; border: 1px dashed #999;")

    def clear(self):
        self.image.fill(Qt.transparent)
        self.update()

    def mousePressEvent(self, ev):
        self._last = ev.position()

    def mouseMoveEvent(self, ev):
        if self._last is None:
            return
        painter = QPainter(self.image)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(self.pen)
        painter.drawLine(self._last, ev.position())
        painter.end()
        self._last = ev.position()
        self.update()

    def mouseReleaseEvent(self, _):
        self._last = None

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.white)
        painter.drawImage(0, 0, self.image)
        painter.setPen(QPen(QColor(180, 180, 180), 1, Qt.DashLine))
        painter.drawLine(30, 140, 450, 140)
        painter.end()

    def png_bytes(self) -> bytes:
        buf = QBuffer()
        buf.open(QBuffer.WriteOnly)
        self.image.save(buf, "PNG")
        return bytes(buf.data())

    def is_empty(self) -> bool:
        img = self.image
        for y in range(0, img.height(), 6):
            for x in range(0, img.width(), 6):
                if img.pixelColor(x, y).alpha() > 0:
                    return False
        return True


class SignatureDialog(QDialog):
    """Create or pick a signature. result: (name, png_bytes) or None."""

    def __init__(self, parent=None, title="Signature"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.result_png: bytes | None = None
        self.result_name = ""
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # saved
        saved_tab = QWidget()
        sv = QVBoxLayout(saved_tab)
        self.saved_list = QListWidget()
        for name in sigstore.list_signatures():
            self.saved_list.addItem(name)
        delete_btn = QPushButton("Delete selected")
        delete_btn.clicked.connect(self._delete_saved)
        sv.addWidget(self.saved_list)
        sv.addWidget(delete_btn)
        self.tabs.addTab(saved_tab, "Saved")

        # draw
        draw_tab = QWidget()
        dv = QVBoxLayout(draw_tab)
        self.pad = DrawPad()
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.pad.clear)
        color_row = QHBoxLayout()
        self.draw_color = ColorButton(QColor(20, 20, 80))
        color_row.addWidget(QLabel("Ink color:"))
        color_row.addWidget(self.draw_color)
        color_row.addStretch()
        color_row.addWidget(clear_btn)
        dv.addWidget(self.pad)
        dv.addLayout(color_row)
        self.tabs.addTab(draw_tab, "Draw")
        self.draw_color.clicked.connect(self._sync_pen)

        # type
        type_tab = QWidget()
        tv = QFormLayout(type_tab)
        self.type_text = QLineEdit()
        self.type_font = QComboBox()
        available = set(QFontDatabase.families())
        for fam in sigstore.SCRIPT_FONTS:
            if fam in available:
                self.type_font.addItem(fam)
        if not self.type_font.count():
            self.type_font.addItem("Segoe Script")
        self.preview = QLabel(" ")
        self.preview.setMinimumHeight(80)
        self.preview.setStyleSheet("background: white; border: 1px solid #999;")
        self.type_text.textChanged.connect(self._update_preview)
        self.type_font.currentTextChanged.connect(self._update_preview)
        tv.addRow("Name:", self.type_text)
        tv.addRow("Style:", self.type_font)
        tv.addRow(self.preview)
        self.tabs.addTab(type_tab, "Type")

        # image
        img_tab = QWidget()
        iv = QFormLayout(img_tab)
        row = QHBoxLayout()
        self.img_path = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_img)
        row.addWidget(self.img_path)
        row.addWidget(browse)
        iv.addRow("Image file:", row)
        self.tabs.addTab(img_tab, "Image")

        # save name
        self.save_name = QLineEdit()
        self.save_name.setPlaceholderText("Save as (optional name)")
        layout.addWidget(self.save_name)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _sync_pen(self):
        self.pad.pen.setColor(self.draw_color.color)

    def _update_preview(self):
        font = QFont(self.type_font.currentText(), 28)
        self.preview.setFont(font)
        self.preview.setText(self.type_text.text())
        self.preview.setStyleSheet(
            "background: white; color: #14143c; border: 1px solid #999;")

    def _browse_img(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Signature image", "", "Images (*.png *.jpg *.jpeg *.svg)")
        if path:
            self.img_path.setText(path)

    def _delete_saved(self):
        item = self.saved_list.currentItem()
        if item:
            sigstore.delete_signature(item.text())
            self.saved_list.takeItem(self.saved_list.row(item))

    def _accept(self):
        idx = self.tabs.currentIndex()
        if idx == 0:
            item = self.saved_list.currentItem()
            if not item:
                return
            self.result_png = sigstore.load_signature(item.text())
            self.result_name = item.text()
        elif idx == 1:
            if self.pad.is_empty():
                return
            self.result_png = self.pad.png_bytes()
        elif idx == 2:
            text = self.type_text.text().strip()
            if not text:
                return
            c = QColor(20, 20, 60)
            self.result_png = sigstore.render_typed_signature(
                text, self.type_font.currentText(),
                (c.red(), c.green(), c.blue()))
        else:
            path = self.img_path.text().strip()
            if not path or not os.path.exists(path):
                return
            if path.lower().endswith(".svg"):
                pm = QPixmap(path)
                buf = QBuffer()
                buf.open(QBuffer.WriteOnly)
                pm.save(buf, "PNG")
                self.result_png = bytes(buf.data())
            else:
                self.result_png = open(path, "rb").read()
        if self.result_png and self.save_name.text().strip():
            self.result_name = sigstore.save_signature(
                self.save_name.text().strip(), self.result_png)
        self.accept()


STAMPS = ["APPROVED", "DRAFT", "CONFIDENTIAL", "FINAL", "REVIEWED",
          "VOID", "SIGN HERE", "URGENT"]


class StampDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose Stamp")
        self.choice = None
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        for n, stamp in enumerate(STAMPS):
            btn = QPushButton(stamp)
            btn.setStyleSheet(
                "QPushButton { color: #c0392b; border: 2px solid #c0392b;"
                "border-radius: 4px; font-weight: bold; padding: 8px; "
                "background: transparent; }")
            btn.clicked.connect(lambda _, s=stamp: self._pick(s))
            grid.addWidget(btn, n // 2, n % 2)
        layout.addLayout(grid)
        custom_row = QHBoxLayout()
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("Custom stamp text…")
        use = QPushButton("Use")
        use.clicked.connect(lambda: self._pick(self.custom.text().strip()))
        custom_row.addWidget(self.custom)
        custom_row.addWidget(use)
        layout.addLayout(custom_row)

    def _pick(self, stamp):
        if stamp:
            self.choice = stamp
            self.accept()


class TextDialog(QDialog):
    """Multi-line text input with font size + color (for text boxes)."""

    def __init__(self, parent=None, title="Add Text", text="",
                 fontsize=12):
        super().__init__(parent)
        self.setWindowTitle(title)
        layout = QVBoxLayout(self)
        self.edit = QTextEdit()
        self.edit.setPlainText(text)
        layout.addWidget(self.edit)
        row = QHBoxLayout()
        row.addWidget(QLabel("Size:"))
        self.fontsize = QSpinBox()
        self.fontsize.setRange(6, 96)
        self.fontsize.setValue(fontsize)
        row.addWidget(self.fontsize)
        row.addWidget(QLabel("Color:"))
        self.color = ColorButton(QColor(20, 20, 20))
        row.addWidget(self.color)
        self.bold = QCheckBox("Bold")
        self.italic = QCheckBox("Italic")
        row.addWidget(self.bold)
        row.addWidget(self.italic)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def fontname(self):
        if self.bold.isChecked() and self.italic.isChecked():
            return "hebi"
        if self.bold.isChecked():
            return "hebo"
        if self.italic.isChecked():
            return "heit"
        return "helv"


class CompareDialog(QDialog):
    def __init__(self, parent=None, current_path: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Compare PDFs")
        form = QFormLayout(self)
        self.path_a = QLineEdit(current_path)
        self.path_b = QLineEdit()
        for edit, label in ((self.path_a, "Original (A):"),
                            (self.path_b, "Revised (B):")):
            row = QHBoxLayout()
            row.addWidget(edit)
            btn = QPushButton("…")
            btn.setFixedWidth(30)
            btn.clicked.connect(lambda _, e=edit: self._browse(e))
            row.addWidget(btn)
            form.addRow(label, row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _browse(self, edit):
        path, _ = QFileDialog.getOpenFileName(self, "Choose PDF", "",
                                              "PDF files (*.pdf)")
        if path:
            edit.setText(path)
