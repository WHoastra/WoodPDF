"""DocTab: one open document — sidebar + page view + search bar, plus all
edit-tool handlers that mutate the PDF via fitz."""

import os

import fitz
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLineEdit, QLabel,
                               QMessageBox, QPushButton, QSplitter,
                               QToolButton, QVBoxLayout, QWidget, QFileDialog,
                               QDialog, QMenu)

from woodpdf.config import config
from woodpdf.core import forms as form_ops
from woodpdf.core.document import Document
from woodpdf.ui.dialogs import SignatureDialog, StampDialog, TextDialog
from woodpdf.ui.page_view import PageView, Tool
from woodpdf.ui.sidebar import Sidebar


class SearchBar(QWidget):
    def __init__(self, tab):
        super().__init__()
        self.tab = tab
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 3, 6, 3)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Find in document…  (Enter = next)")
        self.edit.returnPressed.connect(lambda: tab.find_next(1))
        self.count_label = QLabel("")
        prev_btn = QToolButton()
        prev_btn.setText("▲")
        prev_btn.clicked.connect(lambda: tab.find_next(-1))
        next_btn = QToolButton()
        next_btn.setText("▼")
        next_btn.clicked.connect(lambda: tab.find_next(1))
        close_btn = QToolButton()
        close_btn.setText("✕")
        close_btn.clicked.connect(self.hide_bar)
        row.addWidget(self.edit, 1)
        row.addWidget(self.count_label)
        row.addWidget(prev_btn)
        row.addWidget(next_btn)
        row.addWidget(close_btn)
        self.hide()

    def show_bar(self):
        self.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def hide_bar(self):
        self.hide()
        self.tab.clear_search()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            self.hide_bar()
        super().keyPressEvent(ev)


class DocTab(QWidget):
    stateChanged = Signal()       # title/dirty/page info changed

    def __init__(self, document: Document, window):
        super().__init__()
        self.document = document
        self.window = window
        self._search_term = ""
        self._hits: list[tuple[int, fitz.Rect]] = []
        self._hit_idx = -1
        self.pending_image_path: str | None = None
        self.pending_signature: bytes | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.search_bar = SearchBar(self)
        layout.addWidget(self.search_bar)

        self.splitter = QSplitter(Qt.Horizontal)
        self.sidebar = Sidebar()
        self.view = PageView()
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.view)
        self.splitter.setStretchFactor(1, 1)
        layout.addWidget(self.splitter, 1)

        canvas = self.view.canvas
        canvas.set_document(document.doc)
        canvas.dragCompleted.connect(self.on_drag_tool)
        canvas.clickTool.connect(self.on_click_tool)
        canvas.annotClicked.connect(self.on_annot_clicked)
        canvas.widgetClicked.connect(self.on_widget_clicked)
        canvas.pageChanged.connect(self.on_page_changed)
        canvas.textSelected.connect(self.on_text_selected)
        canvas.zoomRequest.connect(
            lambda f: self.window.zoom_by(f) if self.window else None)

        self.sidebar.thumbs.pageActivated.connect(self.view.goto_page)
        self.sidebar.thumbs.pagesReordered.connect(self.reorder_pages)
        self.sidebar.thumbs.deleteRequested.connect(self.delete_pages)
        self.sidebar.thumbs.rotateRequested.connect(self.rotate_pages)
        self.sidebar.thumbs.extractRequested.connect(self.extract_pages)
        self.sidebar.outline.navigate.connect(self.view.goto_page)
        self.sidebar.outline.addBookmarkRequested.connect(self.add_bookmark)
        self.sidebar.fields.fieldActivated.connect(self.focus_field)

        self.selected_text = ""
        QTimer.singleShot(50, self.rebuild_panels)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(
            lambda: self.document.autosave_if_due(
                config.get("autosave_minutes", 3)))
        self.autosave_timer.start(60_000)

    # ---------- shared helpers ----------

    def refresh(self, panels=True):
        self.view.canvas.set_document(self.document.doc)
        self.view.refresh()
        if panels:
            self.rebuild_panels()
        self.stateChanged.emit()

    def rebuild_panels(self):
        self.sidebar.thumbs.rebuild(self.document.doc)
        self.sidebar.outline.rebuild(self.document.doc)
        self.sidebar.fields.rebuild(form_ops.list_fields(self.document.doc))

    def current_page_index(self) -> int:
        return self.view.canvas.current_page

    def on_page_changed(self, idx: int):
        self.sidebar.thumbs.set_current(idx)
        self.stateChanged.emit()

    def on_text_selected(self, text: str):
        self.selected_text = text

    def copy_selection(self):
        if self.selected_text:
            QGuiApplication.clipboard().setText(self.selected_text)
            self.window.status(f"Copied {len(self.selected_text)} characters")

    # ---------- search ----------

    def find(self, term: str):
        self._search_term = term
        self._hits = []
        hits_by_page = {}
        for i in range(self.document.page_count):
            quads = self.document.doc[i].search_for(term)
            if quads:
                hits_by_page[i] = quads
                for q in quads:
                    self._hits.append((i, q))
        self.view.canvas.search_hits = hits_by_page
        self._hit_idx = -1
        self.view.canvas.update()
        return len(self._hits)

    def find_next(self, direction: int = 1):
        term = self.search_bar.edit.text().strip()
        if not term:
            return
        if term != self._search_term:
            count = self.find(term)
            self.search_bar.count_label.setText(f"{count} matches")
            if not count:
                return
        if not self._hits:
            self.search_bar.count_label.setText("0 matches")
            return
        self._hit_idx = (self._hit_idx + direction) % len(self._hits)
        page, rect = self._hits[self._hit_idx]
        self.view.canvas.current_hit = (
            page, [r for p, r in self._hits if p == page].index(rect)
            if False else self._sub_index(page, rect))
        self.view.goto_page(page)
        self.search_bar.count_label.setText(
            f"{self._hit_idx + 1} / {len(self._hits)}")
        self.view.canvas.update()

    def _sub_index(self, page, rect):
        rects = self.view.canvas.search_hits.get(page, [])
        for n, r in enumerate(rects):
            if r == rect:
                return n
        return 0

    def clear_search(self):
        self._search_term = ""
        self._hits = []
        self.view.canvas.search_hits = {}
        self.view.canvas.current_hit = None
        self.view.canvas.update()

    def find_and_replace(self):
        term, ok = QInputDialog.getText(self, "Find & Replace", "Find:")
        if not ok or not term:
            return
        repl, ok = QInputDialog.getText(self, "Find & Replace",
                                        f"Replace '{term}' with:")
        if not ok:
            return
        self.document.snapshot()
        count = 0
        for page in self.document.doc:
            rects = page.search_for(term)
            for r in rects:
                page.add_redact_annot(r, text=repl, fontsize=10,
                                      align=fitz.TEXT_ALIGN_LEFT)
                count += 1
            if rects:
                page.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_NONE)
        self.refresh()
        self.window.status(f"Replaced {count} occurrence(s)")

    # ---------- tool handlers ----------

    def on_drag_tool(self, page_idx: int, payload, tool: Tool):
        doc = self.document.doc
        page = doc[page_idx]
        if tool in (Tool.HIGHLIGHT, Tool.UNDERLINE, Tool.STRIKEOUT):
            words = page.get_text("words")
            rects = [fitz.Rect(w[:4]) for w in words
                     if fitz.Rect(w[:4]).intersects(payload)]
            if not rects:
                return
            self.document.snapshot()
            add = {Tool.HIGHLIGHT: page.add_highlight_annot,
                   Tool.UNDERLINE: page.add_underline_annot,
                   Tool.STRIKEOUT: page.add_strikeout_annot}[tool]
            annot = add(rects)
            if tool == Tool.HIGHLIGHT:
                annot.set_colors(stroke=(1, 0.86, 0))
            annot.update()
        elif tool == Tool.RECT:
            self.document.snapshot()
            annot = page.add_rect_annot(payload)
            annot.set_colors(stroke=self.view.shape_color.getRgbF()[:3])
            annot.set_border(width=2)
            annot.update()
        elif tool == Tool.ELLIPSE:
            self.document.snapshot()
            annot = page.add_circle_annot(payload)
            annot.set_colors(stroke=self.view.shape_color.getRgbF()[:3])
            annot.set_border(width=2)
            annot.update()
        elif tool in (Tool.LINE, Tool.ARROW):
            p1, p2 = payload
            self.document.snapshot()
            annot = page.add_line_annot(p1, p2)
            annot.set_colors(stroke=self.view.shape_color.getRgbF()[:3])
            annot.set_border(width=2)
            if tool == Tool.ARROW:
                annot.set_line_ends(fitz.PDF_ANNOT_LE_NONE,
                                    fitz.PDF_ANNOT_LE_CLOSED_ARROW)
            annot.update()
        elif tool == Tool.REDACT:
            self.document.snapshot()
            annot = page.add_redact_annot(payload, fill=(0, 0, 0))
            annot.update()
            self.window.status(
                "Redaction marked — use Protect ▸ Apply Redactions to make permanent")
        elif tool == Tool.CROP:
            if QMessageBox.question(
                    self, "Crop page",
                    f"Crop page {page_idx + 1} to the selected area?") \
                    != QMessageBox.Yes:
                return
            self.document.snapshot()
            cb = page.cropbox
            target = fitz.Rect(cb.x0 + payload.x0, cb.y0 + payload.y0,
                               cb.x0 + payload.x1, cb.y0 + payload.y1)
            try:
                page.set_cropbox(target & page.mediabox)
            except Exception as exc:
                QMessageBox.warning(self, "Crop failed", str(exc))
                return
        elif tool in (Tool.TEXTBOX, Tool.CALLOUT):
            dlg = TextDialog(self, "Add Text Box")
            if dlg.exec() != QDialog.Accepted:
                return
            text = dlg.edit.toPlainText()
            if not text.strip():
                return
            self.document.snapshot()
            if tool == Tool.CALLOUT:
                annot = page.add_freetext_annot(
                    payload, text, fontsize=dlg.fontsize.value(),
                    text_color=dlg.color.rgb01(),
                    fill_color=(1, 1, 0.85), border_color=(0.6, 0.5, 0.2))
                annot.update()
            else:
                rc = page.insert_textbox(
                    payload, text, fontsize=dlg.fontsize.value(),
                    fontname=dlg.fontname(), color=dlg.color.rgb01())
                if rc < 0:
                    # box too small — grow it downward
                    bigger = fitz.Rect(payload.x0, payload.y0, payload.x1,
                                       payload.y0 + abs(rc) + payload.height + 20)
                    page.insert_textbox(bigger, text,
                                        fontsize=dlg.fontsize.value(),
                                        fontname=dlg.fontname(),
                                        color=dlg.color.rgb01())
        else:
            return
        self.refresh(panels=False)

    def on_click_tool(self, page_idx: int, pt: fitz.Point, tool: Tool):
        doc = self.document.doc
        page = doc[page_idx]
        if tool == Tool.NOTE:
            text, ok = QInputDialog.getMultiLineText(
                self, "Sticky Note", "Comment:")
            if not ok or not text.strip():
                return
            self.document.snapshot()
            annot = page.add_text_annot(pt, text, icon="Comment")
            annot.set_colors(stroke=(1, 0.8, 0.1))
            annot.update()
        elif tool == Tool.STAMP:
            dlg = StampDialog(self)
            if dlg.exec() != QDialog.Accepted or not dlg.choice:
                return
            self.document.snapshot()
            text = dlg.choice
            fontsize = 22
            w = fitz.get_text_length(text, fontname="hebo",
                                     fontsize=fontsize) + 24
            rect = fitz.Rect(pt.x, pt.y, pt.x + w, pt.y + 40)
            annot = page.add_freetext_annot(
                rect, text, fontsize=fontsize, fontname="hebo",
                text_color=(0.75, 0.22, 0.17),
                border_color=(0.75, 0.22, 0.17), align=fitz.TEXT_ALIGN_CENTER)
            annot.set_border(width=2)
            annot.update()
        elif tool == Tool.IMAGE:
            path = self.pending_image_path
            if not path:
                path, _ = QFileDialog.getOpenFileName(
                    self, "Insert image", config.get("last_dir", ""),
                    "Images (*.png *.jpg *.jpeg *.bmp *.svg)")
            if not path:
                return
            self.document.snapshot()
            self._insert_image(page, pt, path)
            self.pending_image_path = None
        elif tool == Tool.SIGNATURE:
            png = self.pending_signature
            if not png:
                dlg = SignatureDialog(self)
                if dlg.exec() != QDialog.Accepted or not dlg.result_png:
                    return
                png = dlg.result_png
            self.document.snapshot()
            import tempfile
            # use stream insert
            w, h = 180, 70
            rect = fitz.Rect(pt.x, pt.y, pt.x + w, pt.y + h)
            page.insert_image(rect, stream=png, keep_proportion=True)
            self.pending_signature = None
            self.window.status("Signature placed")
        elif tool == Tool.FORMTEXT:
            text, ok = QInputDialog.getText(
                self, "Overlay Text", "Text to place:")
            if not ok or not text:
                return
            self.document.snapshot()
            page.insert_text(pt, text, fontsize=11, color=(0.1, 0.1, 0.35))
        elif tool == Tool.EDIT_TEXT:
            self._edit_text_at(page_idx, pt)
            return
        else:
            return
        self.refresh(panels=False)

    def _insert_image(self, page, pt, path):
        if path.lower().endswith(".svg"):
            from PySide6.QtGui import QPixmap
            from PySide6.QtCore import QBuffer
            pm = QPixmap(path)
            buf = QBuffer()
            buf.open(QBuffer.WriteOnly)
            pm.save(buf, "PNG")
            stream = bytes(buf.data())
            w, h = pm.width(), pm.height()
            scale = min(250 / max(w, 1), 250 / max(h, 1), 1.0)
            rect = fitz.Rect(pt.x, pt.y, pt.x + w * scale, pt.y + h * scale)
            page.insert_image(rect, stream=stream, keep_proportion=True)
        else:
            from PIL import Image
            with Image.open(path) as img:
                w, h = img.size
            scale = min(250 / w, 250 / h, 1.0)
            rect = fitz.Rect(pt.x, pt.y, pt.x + w * scale, pt.y + h * scale)
            page.insert_image(rect, filename=path, keep_proportion=True)

    def _edit_text_at(self, page_idx: int, pt: fitz.Point):
        """Basic inline text edit: pick the text block under the cursor,
        let the user rewrite it; original is redacted and replaced."""
        page = self.document.doc[page_idx]
        blocks = page.get_text("dict")["blocks"]
        target = None
        for b in blocks:
            if b.get("type") != 0:
                continue
            if fitz.Rect(b["bbox"]).contains(pt):
                target = b
                break
        if target is None:
            self.window.status("No editable text at that position")
            return
        old_text = "\n".join(
            "".join(s["text"] for s in line["spans"])
            for line in target["lines"])
        first_span = target["lines"][0]["spans"][0]
        size = round(first_span["size"])
        dlg = TextDialog(self, "Edit Text", old_text, size)
        if dlg.exec() != QDialog.Accepted:
            return
        new_text = dlg.edit.toPlainText()
        if new_text == old_text:
            return
        self.document.snapshot()
        rect = fitz.Rect(target["bbox"])
        page.add_redact_annot(rect)
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
        if new_text.strip():
            rc = page.insert_textbox(
                rect, new_text, fontsize=dlg.fontsize.value(),
                fontname=dlg.fontname(), color=dlg.color.rgb01())
            if rc < 0:
                grown = fitz.Rect(rect.x0, rect.y0, rect.x1,
                                  rect.y1 + abs(rc) + 10)
                page.insert_textbox(grown, new_text,
                                    fontsize=dlg.fontsize.value(),
                                    fontname=dlg.fontname(),
                                    color=dlg.color.rgb01())
        self.refresh(panels=False)
        self.window.status("Text updated")

    # ---------- ink ----------

    def commit_ink(self):
        page_idx, strokes = self.view.canvas.take_ink_strokes()
        if page_idx < 0 or not strokes:
            return
        self.document.snapshot()
        page = self.document.doc[page_idx]
        annot = page.add_ink_annot([[(p.x, p.y) for p in s] for s in strokes])
        color = self.view.ink_color
        annot.set_colors(stroke=(color.redF(), color.greenF(), color.blueF()))
        annot.set_border(width=self.view.ink_width)
        annot.update()
        self.refresh(panels=False)

    # ---------- annotations ----------

    def on_annot_clicked(self, page_idx: int, xref: int):
        self.window.show_annot_properties(self, page_idx, xref)

    def delete_selected_annot(self):
        sel = self.view.canvas.selected_annot
        if not sel:
            return
        page_idx, xref = sel
        self.document.snapshot()
        page = self.document.doc[page_idx]
        for a in page.annots() or []:
            if a.xref == xref:
                page.delete_annot(a)
                break
        self.view.canvas.selected_annot = None
        self.refresh(panels=False)

    # ---------- forms ----------

    def on_widget_clicked(self, page_idx: int, field_name: str):
        doc = self.document.doc
        page = doc[page_idx]
        widget = None
        for w in page.widgets() or []:
            if w.field_name == field_name:
                widget = w
                break
        if widget is None:
            return
        ftype = widget.field_type
        if ftype == fitz.PDF_WIDGET_TYPE_CHECKBOX:
            self.document.snapshot()
            widget.field_value = not bool(widget.field_value)
            widget.update()
        elif ftype == fitz.PDF_WIDGET_TYPE_RADIOBUTTON:
            self.document.snapshot()
            widget.field_value = widget.on_state() or True
            widget.update()
        elif ftype in (fitz.PDF_WIDGET_TYPE_COMBOBOX,
                       fitz.PDF_WIDGET_TYPE_LISTBOX):
            options = [str(o if not isinstance(o, (list, tuple)) else o[0])
                       for o in (widget.choice_values or [])]
            current = str(widget.field_value or "")
            value, ok = QInputDialog.getItem(
                self, field_name or "Choose", "Value:", options,
                options.index(current) if current in options else 0, False)
            if ok:
                self.document.snapshot()
                widget.field_value = value
                widget.update()
        else:
            value, ok = QInputDialog.getText(
                self, field_name or "Field", "Value:",
                QLineEdit.Normal, str(widget.field_value or ""))
            if ok:
                self.document.snapshot()
                widget.field_value = value
                widget.update()
        self.refresh(panels=False)

    def focus_field(self, page_idx: int, _name: str):
        self.view.goto_page(page_idx)

    # ---------- page management ----------

    def reorder_pages(self, from_idx: int, to_idx: int):
        self.document.snapshot()
        self.document.doc.move_page(from_idx, to_idx)
        self.refresh()

    def delete_pages(self, pages: list[int]):
        if self.document.page_count - len(pages) < 1:
            QMessageBox.warning(self, "Cannot delete",
                                "A document must keep at least one page.")
            return
        if QMessageBox.question(
                self, "Delete pages",
                f"Delete {len(pages)} page(s)?") != QMessageBox.Yes:
            return
        self.document.snapshot()
        self.document.doc.delete_pages(pages)
        self.refresh()

    def rotate_pages(self, pages: list[int], degrees: int):
        self.document.snapshot()
        for p in pages:
            page = self.document.doc[p]
            page.set_rotation((page.rotation + degrees) % 360)
        self.refresh()

    def extract_pages(self, pages: list[int]):
        path, _ = QFileDialog.getSaveFileName(
            self, "Extract pages to", config.get("last_dir", ""),
            "PDF files (*.pdf)")
        if not path:
            return
        out = fitz.open()
        for p in pages:
            out.insert_pdf(self.document.doc, from_page=p, to_page=p)
        out.save(path, garbage=3, deflate=True)
        out.close()
        self.window.status(f"Extracted {len(pages)} page(s) → {os.path.basename(path)}")

    def add_bookmark(self):
        title, ok = QInputDialog.getText(self, "Add Bookmark", "Title:")
        if not ok or not title.strip():
            return
        self.document.snapshot()
        toc = self.document.doc.get_toc(simple=True) or []
        toc.append([1, title.strip(), self.current_page_index() + 1])
        toc.sort(key=lambda e: e[2])
        self.document.doc.set_toc(toc)
        self.refresh()
