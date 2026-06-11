"""WoodPDF main window: tabbed documents, menus, toolbar, status bar."""

import os

import fitz
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import (QAction, QActionGroup, QColor, QGuiApplication,
                           QIcon, QImage, QKeySequence, QPainter, QPixmap)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QInputDialog, QLabel, QMainWindow,
    QMenu, QMessageBox, QTabWidget, QToolBar, QWidget, QVBoxLayout,
    QPushButton, QListWidget, QHBoxLayout, QPlainTextEdit, QComboBox,
    QDialogButtonBox, QFormLayout, QLineEdit, QSpinBox, QProgressDialog)

from woodpdf import APP_NAME, __version__
from woodpdf.config import config
from woodpdf.core import convert, forms as form_ops, ocr as ocr_core
from woodpdf.core import pdf_ops, security, signatures as sigstore, compare
from woodpdf.core.document import Document
from woodpdf.theme import stylesheet, READING_BG
from woodpdf.ui.dialogs import (CompareDialog, HeaderFooterDialog,
                                MetadataDialog, OcrDialog, PasswordDialog,
                                SignatureDialog, WatermarkDialog,
                                parse_page_range)
from woodpdf.ui.doc_tab import DocTab
from woodpdf.ui.page_view import Tool


class StartScreen(QWidget):
    """Shown when no documents are open: branding + recent files."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        title = QLabel("WoodPDF")
        title.setStyleSheet(
            "font-size: 42px; font-weight: 700; color: #c98a4b;")
        title.setAlignment(Qt.AlignCenter)
        sub = QLabel("by Whoastra Labs")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet("color: #888; margin-bottom: 18px;")
        open_btn = QPushButton("Open PDF…")
        open_btn.setDefault(True)
        open_btn.setFixedWidth(220)
        open_btn.clicked.connect(window.open_file_dialog)
        new_btn = QPushButton("New blank PDF")
        new_btn.setFixedWidth(220)
        new_btn.clicked.connect(window.new_document)
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addWidget(open_btn, alignment=Qt.AlignCenter)
        layout.addWidget(new_btn, alignment=Qt.AlignCenter)
        recents_label = QLabel("Recent files")
        recents_label.setStyleSheet("margin-top: 24px; color: #888;")
        recents_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(recents_label)
        self.recent_list = QListWidget()
        self.recent_list.setFixedSize(QSize(480, 180))
        self.recent_list.itemActivated.connect(
            lambda it: window.open_path(it.text()))
        self.recent_list.itemClicked.connect(
            lambda it: window.open_path(it.text()))
        layout.addWidget(self.recent_list, alignment=Qt.AlignCenter)
        self.refresh()

    def refresh(self):
        self.recent_list.clear()
        for p in config.get("recent_files", []):
            if os.path.exists(p):
                self.recent_list.addItem(p)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}")
        self.resize(1280, 860)
        self.setAcceptDrops(True)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.start_screen = StartScreen(self)
        self.setCentralWidget(self.start_screen)
        self._tabs_attached = False

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_statusbar()
        self.apply_theme(config.get("theme", "dark"))

        geo = config.get("window_geometry")
        if geo:
            try:
                from PySide6.QtCore import QByteArray
                self.restoreGeometry(QByteArray.fromHex(geo.encode()))
            except Exception:
                pass

    # ================= construction =================

    def _act(self, text, slot, shortcut=None, checkable=False, group=None):
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(slot)
        action.setCheckable(checkable)
        if group:
            group.addAction(action)
        self.addAction(action)
        return action

    def _build_actions(self):
        self.tool_group = QActionGroup(self)
        self.tool_actions = {}

        def tool_action(label, tool, shortcut=None):
            a = self._act(label, lambda: self.set_tool(tool), shortcut,
                          checkable=True, group=self.tool_group)
            self.tool_actions[tool] = a
            return a

        # file
        self.a_new = self._act("&New", self.new_document, "Ctrl+N")
        self.a_open = self._act("&Open…", self.open_file_dialog, "Ctrl+O")
        self.a_save = self._act("&Save", self.save_current, "Ctrl+S")
        self.a_save_as = self._act("Save &As…", self.save_as_current,
                                   "Ctrl+Shift+S")
        self.a_print = self._act("&Print…", self.print_current, "Ctrl+P")
        self.a_close = self._act("&Close tab", self.close_current, "Ctrl+W")
        self.a_exit = self._act("E&xit", self.close, "Alt+F4")

        # edit
        self.a_undo = self._act("&Undo", self.undo, "Ctrl+Z")
        self.a_redo = self._act("&Redo", self.redo, "Ctrl+Y")
        self.a_copy = self._act("&Copy text", self.copy_text, "Ctrl+C")
        self.a_find = self._act("&Find…", self.show_find, "Ctrl+F")
        self.a_replace = self._act("Find && Re&place…",
                                   lambda: self._with_tab(
                                       lambda t: t.find_and_replace()),
                                   "Ctrl+H")
        self.a_goto = self._act("&Go to page…", self.goto_page, "Ctrl+G")

        # view
        self.a_zoom_in = self._act("Zoom &in", lambda: self.zoom_by(1.2),
                                   "Ctrl+=")
        self.a_zoom_out = self._act("Zoom &out", lambda: self.zoom_by(1/1.2),
                                    "Ctrl+-")
        self.a_fit_width = self._act("Fit &width",
                                     lambda: self._with_tab(
                                         lambda t: t.view.fit_width()),
                                     "Ctrl+1")
        self.a_fit_page = self._act("Fit &page",
                                    lambda: self._with_tab(
                                        lambda t: t.view.fit_page()),
                                    "Ctrl+2")
        self.a_sidebar = self._act("Toggle &sidebar", self.toggle_sidebar,
                                   "F9")

        # tools
        tool_action("Select", Tool.SELECT, "V")
        tool_action("Pan", Tool.PAN, "Space")
        tool_action("Highlight", Tool.HIGHLIGHT, "H")
        tool_action("Underline", Tool.UNDERLINE, "U")
        tool_action("Strikethrough", Tool.STRIKEOUT)
        tool_action("Sticky note", Tool.NOTE, "N")
        tool_action("Draw (ink)", Tool.INK, "D")
        tool_action("Rectangle", Tool.RECT)
        tool_action("Ellipse", Tool.ELLIPSE)
        tool_action("Line", Tool.LINE)
        tool_action("Arrow", Tool.ARROW)
        tool_action("Text box", Tool.TEXTBOX, "T")
        tool_action("Callout", Tool.CALLOUT)
        tool_action("Stamp", Tool.STAMP)
        tool_action("Insert image", Tool.IMAGE)
        tool_action("Place signature", Tool.SIGNATURE)
        tool_action("Mark redaction", Tool.REDACT)
        tool_action("Crop page", Tool.CROP)
        tool_action("Overlay form text", Tool.FORMTEXT)
        tool_action("Edit text", Tool.EDIT_TEXT, "E")
        self.tool_actions[Tool.SELECT].setChecked(True)

        self.a_commit_ink = self._act("Commit ink strokes",
                                      lambda: self._with_tab(
                                          lambda t: t.commit_ink()),
                                      "Return")
        self.a_delete_annot = self._act(
            "Delete selected annotation",
            lambda: self._with_tab(lambda t: t.delete_selected_annot()),
            "Delete")

    def _build_menus(self):
        bar = self.menuBar()

        m_file = bar.addMenu("&File")
        for a in (self.a_new, self.a_open):
            m_file.addAction(a)
        self.recent_menu = m_file.addMenu("Open &Recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        m_file.addSeparator()
        for a in (self.a_save, self.a_save_as):
            m_file.addAction(a)
        m_export = m_file.addMenu("&Export")
        m_export.addAction("Pages as images (PNG/JPG/TIFF)…",
                           self.export_images)
        m_export.addAction("Plain text…", self.export_text)
        m_export.addAction("PDF/A (archival)…", self.export_pdfa)
        m_convert = m_file.addMenu("Con&vert")
        m_convert.addAction("Images → PDF…", self.images_to_pdf)
        m_convert.addAction("Word (.docx) → PDF…", self.docx_to_pdf)
        m_convert.addAction("HTML → PDF…", self.html_to_pdf)
        m_file.addSeparator()
        m_file.addAction(self.a_print)
        m_file.addSeparator()
        m_file.addAction(self.a_close)
        m_file.addAction(self.a_exit)

        m_edit = bar.addMenu("&Edit")
        for a in (self.a_undo, self.a_redo):
            m_edit.addAction(a)
        m_edit.addSeparator()
        m_edit.addAction(self.a_copy)
        m_edit.addSeparator()
        for a in (self.a_find, self.a_replace, self.a_goto):
            m_edit.addAction(a)
        m_edit.addSeparator()
        m_edit.addAction(self.tool_actions[Tool.EDIT_TEXT])
        m_edit.addAction(self.tool_actions[Tool.TEXTBOX])
        m_edit.addAction(self.tool_actions[Tool.IMAGE])
        m_edit.addSeparator()
        m_edit.addAction("Settings…", self.show_settings)

        m_view = bar.addMenu("&View")
        for a in (self.a_zoom_in, self.a_zoom_out, self.a_fit_width,
                  self.a_fit_page):
            m_view.addAction(a)
        m_view.addSeparator()
        mode_menu = m_view.addMenu("Page &layout")
        self.mode_group = QActionGroup(self)
        for label, mode in [("Single page", "single"),
                            ("Continuous", "continuous"),
                            ("Two-page spread", "spread")]:
            a = self._act(label, lambda _=False, m=mode: self.set_view_mode(m),
                          checkable=True, group=self.mode_group)
            a.setChecked(mode == config.get("view_mode", "continuous"))
            mode_menu.addAction(a)
        read_menu = m_view.addMenu("&Reading mode")
        self.read_group = QActionGroup(self)
        for label, mode in [("Normal", "normal"), ("Sepia", "sepia"),
                            ("White", "white")]:
            a = self._act(label, lambda _=False, m=mode: self.set_reading_mode(m),
                          checkable=True, group=self.read_group)
            a.setChecked(mode == config.get("reading_mode", "normal"))
            read_menu.addAction(a)
        theme_menu = m_view.addMenu("&Theme")
        self.theme_group = QActionGroup(self)
        for label, theme in [("Dark", "dark"), ("Light", "light"),
                             ("Follow system", "system")]:
            a = self._act(label, lambda _=False, t=theme: self.apply_theme(t),
                          checkable=True, group=self.theme_group)
            a.setChecked(theme == config.get("theme", "dark"))
            theme_menu.addAction(a)
        m_view.addSeparator()
        m_view.addAction(self.a_sidebar)

        m_annot = bar.addMenu("&Annotate")
        for tool in (Tool.HIGHLIGHT, Tool.UNDERLINE, Tool.STRIKEOUT,
                     Tool.NOTE, Tool.INK, Tool.RECT, Tool.ELLIPSE,
                     Tool.LINE, Tool.ARROW, Tool.CALLOUT, Tool.STAMP):
            m_annot.addAction(self.tool_actions[tool])
        m_annot.addAction(self.a_commit_ink)
        m_annot.addSeparator()
        m_annot.addAction(self.a_delete_annot)
        m_annot.addAction("Flatten all annotations", self.flatten_annots)
        m_annot.addSeparator()
        m_annot.addAction("Export annotations (XFDF)…", self.export_xfdf_annots)

        m_forms = bar.addMenu("F&orms")
        m_forms.addAction(self.tool_actions[Tool.FORMTEXT])
        m_forms.addSeparator()
        m_forms.addAction("Export form data (XFDF)…",
                          lambda: self.export_form_data("xfdf"))
        m_forms.addAction("Export form data (FDF)…",
                          lambda: self.export_form_data("fdf"))
        m_forms.addAction("Export form data (CSV)…",
                          lambda: self.export_form_data("csv"))
        m_forms.addAction("Import form data…", self.import_form_data)
        m_forms.addSeparator()
        m_forms.addAction("Flatten form fields", self.flatten_form)

        m_sign = bar.addMenu("&Sign")
        m_sign.addAction(self.tool_actions[Tool.SIGNATURE])
        m_sign.addAction("Manage signatures…", self.manage_signatures)
        m_sign.addSeparator()
        m_sign.addAction("Certificate sign (PKCS#12)…", self.certificate_sign)
        m_sign.addAction("Verify signatures", self.verify_signatures)

        m_pages = bar.addMenu("&Pages")
        m_pages.addAction("Insert blank page…", self.insert_blank)
        m_pages.addAction("Insert pages from PDF…", self.insert_from_pdf)
        m_pages.addSeparator()
        m_pages.addAction("Rotate current 90° CW",
                          lambda: self._rotate_current(90))
        m_pages.addAction("Rotate current 90° CCW",
                          lambda: self._rotate_current(-90))
        m_pages.addAction("Delete current page", self._delete_current_page)
        m_pages.addAction(self.tool_actions[Tool.CROP])
        m_pages.addSeparator()
        m_pages.addAction("Merge PDFs…", self.merge_pdfs)
        m_pages.addAction("Split into single pages…", self.split_pdf)
        m_pages.addAction("Extract page range…", self.extract_range)
        m_pages.addSeparator()
        m_pages.addAction("Header / footer / page numbers…",
                          self.header_footer)

        m_tools = bar.addMenu("&Tools")
        m_tools.addAction("OCR — recognize text…", self.run_ocr)
        m_tools.addAction("Add watermark…", self.add_watermark)
        m_tools.addAction("Compare two PDFs…", self.compare_pdfs)
        m_tools.addSeparator()
        m_tools.addAction("Document properties / metadata…", self.edit_metadata)

        m_protect = bar.addMenu("P&rotect")
        m_protect.addAction("Set passwords / permissions…", self.set_password)
        m_protect.addAction("Remove password…", self.remove_password)
        m_protect.addSeparator()
        m_protect.addAction(self.tool_actions[Tool.REDACT])
        m_protect.addAction("Apply redactions (permanent)", self.apply_redactions)
        m_protect.addSeparator()
        m_protect.addAction("Strip all metadata", self.strip_metadata)

        m_help = bar.addMenu("&Help")
        m_help.addAction("About WoodPDF", self.about)

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        tb.addAction(self.a_open)
        tb.addAction(self.a_save)
        tb.addSeparator()
        tb.addAction(self.a_undo)
        tb.addAction(self.a_redo)
        tb.addSeparator()
        for tool in (Tool.SELECT, Tool.PAN, Tool.HIGHLIGHT, Tool.UNDERLINE,
                     Tool.STRIKEOUT, Tool.NOTE, Tool.INK, Tool.RECT,
                     Tool.ARROW, Tool.TEXTBOX, Tool.STAMP, Tool.SIGNATURE,
                     Tool.EDIT_TEXT):
            tb.addAction(self.tool_actions[tool])
        tb.addSeparator()
        tb.addAction(self.a_zoom_out)
        tb.addAction(self.a_zoom_in)
        tb.addAction(self.a_fit_width)

    def _build_statusbar(self):
        self.page_label = QLabel("—")
        self.zoom_label = QLabel("100%")
        self.size_label = QLabel("")
        sb = self.statusBar()
        sb.addPermanentWidget(self.size_label)
        sb.addPermanentWidget(self.zoom_label)
        sb.addPermanentWidget(self.page_label)

    # ================= helpers =================

    def current_tab(self) -> DocTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, DocTab) else None

    def _with_tab(self, fn):
        tab = self.current_tab()
        if tab:
            return fn(tab)
        self.status("Open a document first")

    def status(self, msg: str, ms: int = 4000):
        self.statusBar().showMessage(msg, ms)

    def _update_status_widgets(self):
        tab = self.current_tab()
        if not tab:
            self.page_label.setText("—")
            self.size_label.setText("")
            return
        doc = tab.document
        self.page_label.setText(
            f"Page {tab.current_page_index() + 1} / {doc.page_count}")
        self.zoom_label.setText(f"{int(tab.view.canvas.zoom * 100)}%")
        if doc.path and os.path.exists(doc.path):
            kb = os.path.getsize(doc.path) / 1024
            self.size_label.setText(
                f"{kb / 1024:.1f} MB" if kb > 1024 else f"{kb:.0f} KB")
        else:
            self.size_label.setText("unsaved")
        idx = self.tabs.currentIndex()
        title = doc.name + (" •" if doc.dirty else "")
        self.tabs.setTabText(idx, title)
        self.setWindowTitle(f"{doc.name} — {APP_NAME}")

    # ================= document lifecycle =================

    def _attach_tabs(self):
        if not self._tabs_attached:
            self.takeCentralWidget()
            self.setCentralWidget(self.tabs)
            self._tabs_attached = True

    def _detach_tabs_if_empty(self):
        if self.tabs.count() == 0 and self._tabs_attached:
            self.takeCentralWidget()
            self.start_screen = StartScreen(self)
            self.setCentralWidget(self.start_screen)
            self._tabs_attached = False
            self.setWindowTitle(APP_NAME)

    def new_document(self):
        self._add_tab(Document())

    def open_file_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Open PDF", config.get("last_dir", ""),
            "PDF files (*.pdf);;All files (*.*)")
        for p in paths:
            self.open_path(p)

    def open_path(self, path: str):
        if not os.path.exists(path):
            self.status(f"File not found: {path}")
            return
        # already open?
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, DocTab) and w.document.path == path:
                self.tabs.setCurrentIndex(i)
                return
        password = None
        while True:
            try:
                doc = Document(path, password)
                break
            except PermissionError:
                password, ok = QInputDialog.getText(
                    self, "Password required",
                    f"Password for {os.path.basename(path)}:",
                    QLineEdit.Password)
                if not ok:
                    return
            except Exception as exc:
                QMessageBox.critical(self, "Cannot open", str(exc))
                return
        config.set("last_dir", os.path.dirname(path))
        config.add_recent(path)
        self._add_tab(doc)

    def _add_tab(self, document: Document):
        self._attach_tabs()
        tab = DocTab(document, self)
        tab.stateChanged.connect(self._update_status_widgets)
        idx = self.tabs.addTab(tab, document.name)
        self.tabs.setCurrentIndex(idx)
        mode = config.get("view_mode", "continuous")
        tab.view.set_mode(mode)
        self.set_reading_mode(config.get("reading_mode", "normal"),
                              save=False)
        tab.view.fit_width()
        self._update_status_widgets()

    def close_tab(self, idx: int):
        w = self.tabs.widget(idx)
        if isinstance(w, DocTab) and w.document.dirty:
            r = QMessageBox.question(
                self, "Unsaved changes",
                f"Save changes to {w.document.name}?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                return
            if r == QMessageBox.Save:
                self.tabs.setCurrentIndex(idx)
                if not self.save_current():
                    return
        if isinstance(w, DocTab):
            w.document.close()
        self.tabs.removeTab(idx)
        self._detach_tabs_if_empty()

    def close_current(self):
        if self.tabs.count():
            self.close_tab(self.tabs.currentIndex())

    def _tab_changed(self, _idx):
        self._update_status_widgets()

    def closeEvent(self, ev):
        for i in range(self.tabs.count() - 1, -1, -1):
            w = self.tabs.widget(i)
            if isinstance(w, DocTab) and w.document.dirty:
                self.tabs.setCurrentIndex(i)
                r = QMessageBox.question(
                    self, "Unsaved changes",
                    f"Save changes to {w.document.name}?",
                    QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
                if r == QMessageBox.Cancel:
                    ev.ignore()
                    return
                if r == QMessageBox.Save and not self.save_current():
                    ev.ignore()
                    return
        config.set("window_geometry",
                   bytes(self.saveGeometry().toHex()).decode())
        ev.accept()

    # ================= file ops =================

    def save_current(self) -> bool:
        tab = self.current_tab()
        if not tab:
            return False
        if not tab.document.path:
            return self.save_as_current()
        try:
            tab.document.save()
        except Exception as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return False
        self._update_status_widgets()
        self.status("Saved")
        return True

    def save_as_current(self) -> bool:
        tab = self.current_tab()
        if not tab:
            return False
        path, _ = QFileDialog.getSaveFileName(
            self, "Save PDF as", config.get("last_dir", ""),
            "PDF files (*.pdf)")
        if not path:
            return False
        try:
            tab.document.save_as(path)
        except Exception as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return False
        config.set("last_dir", os.path.dirname(path))
        config.add_recent(path)
        self._update_status_widgets()
        self.status("Saved")
        return True

    def _fill_recent_menu(self):
        self.recent_menu.clear()
        for p in config.get("recent_files", []):
            if os.path.exists(p):
                self.recent_menu.addAction(
                    p, lambda _=False, path=p: self.open_path(path))

    # ================= edit =================

    def undo(self):
        self._with_tab(lambda t: (t.document.undo() and True,
                                  t.refresh())[1])

    def redo(self):
        self._with_tab(lambda t: (t.document.redo() and True,
                                  t.refresh())[1])

    def copy_text(self):
        self._with_tab(lambda t: t.copy_selection())

    def show_find(self):
        self._with_tab(lambda t: t.search_bar.show_bar())

    def goto_page(self):
        tab = self.current_tab()
        if not tab:
            return
        n, ok = QInputDialog.getInt(
            self, "Go to page", f"Page (1–{tab.document.page_count}):",
            tab.current_page_index() + 1, 1, tab.document.page_count)
        if ok:
            tab.view.goto_page(n - 1)

    # ================= view =================

    def zoom_by(self, factor: float):
        tab = self.current_tab()
        if tab:
            tab.view.set_zoom(tab.view.canvas.zoom * factor)
            self._update_status_widgets()

    def set_view_mode(self, mode: str):
        config.set("view_mode", mode)
        self._with_tab(lambda t: t.view.set_mode(mode))

    def set_reading_mode(self, mode: str, save=True):
        if save:
            config.set("reading_mode", mode)
        bg = READING_BG.get(mode)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, DocTab):
                w.view.canvas.reading_bg = QColor(bg) if bg else None
                w.view.refresh()

    def apply_theme(self, theme: str):
        config.set("theme", theme)
        QApplication.instance().setStyleSheet(stylesheet(theme))

    def toggle_sidebar(self):
        tab = self.current_tab()
        if tab:
            tab.sidebar.setVisible(not tab.sidebar.isVisible())

    def set_tool(self, tool: Tool):
        self._with_tab(lambda t: t.view.set_tool(tool))

    # ================= annotations =================

    def show_annot_properties(self, tab, page_idx: int, xref: int):
        page = tab.document.doc[page_idx]
        annot = None
        for a in page.annots() or []:
            if a.xref == xref:
                annot = a
                break
        if not annot:
            return
        info = annot.info
        kind = annot.type[1]
        content = info.get("content", "")
        if kind in ("Text", "FreeText"):
            text, ok = QInputDialog.getMultiLineText(
                self, f"{kind} annotation", "Content:", content)
            if ok and text != content:
                tab.document.snapshot()
                annot.set_info(content=text)
                annot.update()
                tab.refresh(panels=False)
        else:
            self.status(f"{kind} annotation — press Delete to remove")

    def flatten_annots(self):
        tab = self.current_tab()
        if not tab:
            return
        if QMessageBox.question(
                self, "Flatten annotations",
                "Permanently burn all annotations into the pages?") \
                != QMessageBox.Yes:
            return
        tab.document.snapshot()
        try:
            tab.document.doc.bake(annots=True, widgets=False)
        except Exception as exc:
            QMessageBox.warning(self, "Flatten failed", str(exc))
            return
        tab.refresh()
        self.status("Annotations flattened")

    def export_xfdf_annots(self):
        tab = self.current_tab()
        if not tab:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export annotations", "", "XFDF files (*.xfdf)")
        if not path:
            return
        xml = pdf_ops.export_annotations_xfdf(tab.document.doc)
        open(path, "w", encoding="utf-8").write(xml)
        self.status("Annotations exported")

    # ================= forms =================

    def export_form_data(self, fmt: str):
        tab = self.current_tab()
        if not tab:
            return
        if not form_ops.has_form(tab.document.doc):
            self.status("This document has no interactive form fields")
            return
        filters = {"xfdf": "XFDF (*.xfdf)", "fdf": "FDF (*.fdf)",
                   "csv": "CSV (*.csv)"}
        path, _ = QFileDialog.getSaveFileName(self, "Export form data", "",
                                              filters[fmt])
        if not path:
            return
        if fmt == "xfdf":
            data = form_ops.export_xfdf(tab.document.doc, tab.document.name)
            open(path, "w", encoding="utf-8").write(data)
        elif fmt == "csv":
            open(path, "w", encoding="utf-8", newline="").write(
                form_ops.export_csv(tab.document.doc))
        else:
            open(path, "wb").write(
                form_ops.export_fdf(tab.document.doc, tab.document.name))
        self.status("Form data exported")

    def import_form_data(self):
        tab = self.current_tab()
        if not tab:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import form data", "",
            "Form data (*.xfdf *.fdf *.csv)")
        if not path:
            return
        tab.document.snapshot()
        try:
            if path.lower().endswith(".xfdf"):
                count = form_ops.import_xfdf(
                    tab.document.doc, open(path, encoding="utf-8").read())
            elif path.lower().endswith(".csv"):
                count = form_ops.import_csv(
                    tab.document.doc, open(path, encoding="utf-8").read())
            else:
                count = form_ops.import_fdf(tab.document.doc,
                                            open(path, "rb").read())
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
            return
        tab.refresh()
        self.status(f"Filled {count} field(s)")

    def flatten_form(self):
        tab = self.current_tab()
        if not tab:
            return
        tab.document.snapshot()
        try:
            form_ops.flatten_form(tab.document.doc)
        except Exception as exc:
            QMessageBox.warning(self, "Flatten failed", str(exc))
            return
        tab.refresh()
        self.status("Form fields flattened")

    # ================= signatures =================

    def manage_signatures(self):
        dlg = SignatureDialog(self, "Manage / Create Signatures")
        dlg.exec()

    def certificate_sign(self):
        tab = self.current_tab()
        if not tab:
            return
        if not sigstore.pyhanko_available():
            QMessageBox.information(
                self, "pyHanko required",
                "Cryptographic signing requires the optional pyHanko "
                "package.\n\nInstall with:  pip install pyHanko")
            return
        if tab.document.dirty or not tab.document.path:
            QMessageBox.information(self, "Save first",
                                    "Save the document before signing.")
            return
        pfx, _ = QFileDialog.getOpenFileName(
            self, "Choose certificate", "", "PKCS#12 (*.pfx *.p12)")
        if not pfx:
            return
        pw, ok = QInputDialog.getText(self, "Certificate password",
                                      "Passphrase:", QLineEdit.Password)
        if not ok:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save signed PDF as", "",
                                             "PDF files (*.pdf)")
        if not out:
            return
        try:
            sigstore.sign_with_pfx(tab.document.path, out, pfx, pw)
        except Exception as exc:
            QMessageBox.critical(self, "Signing failed", str(exc))
            return
        self.status("Signed PDF written")
        self.open_path(out)

    def verify_signatures(self):
        tab = self.current_tab()
        if not tab or not tab.document.path:
            self.status("Open a saved document first")
            return
        results = sigstore.verify_signatures(tab.document.path)
        if not results:
            QMessageBox.information(self, "Signatures",
                                    "No signature fields found.")
            return
        lines = []
        for r in results:
            mark = {True: "✔ VALID", False: "✘ INVALID",
                    None: "? UNKNOWN"}[r["valid"]]
            lines.append(f"{mark} — {r['field']}\n{r['summary']}\n")
        QMessageBox.information(self, "Signature verification",
                                "\n".join(lines)[:2000])

    # ================= pages =================

    def insert_blank(self):
        tab = self.current_tab()
        if not tab:
            return
        at = tab.current_page_index() + 1
        tab.document.snapshot()
        tab.document.doc.new_page(pno=at, width=595, height=842)
        tab.refresh()
        self.status(f"Blank page inserted at position {at + 1}")

    def insert_from_pdf(self):
        tab = self.current_tab()
        if not tab:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Insert pages from", config.get("last_dir", ""),
            "PDF files (*.pdf)")
        if not path:
            return
        tab.document.snapshot()
        try:
            pdf_ops.insert_pdf_at(tab.document.doc, path,
                                  tab.current_page_index() + 1)
        except Exception as exc:
            QMessageBox.warning(self, "Insert failed", str(exc))
            return
        tab.refresh()

    def _rotate_current(self, deg: int):
        self._with_tab(
            lambda t: t.rotate_pages([t.current_page_index()], deg))

    def _delete_current_page(self):
        self._with_tab(lambda t: t.delete_pages([t.current_page_index()]))

    def merge_pdfs(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "PDFs to merge (in order)", config.get("last_dir", ""),
            "PDF files (*.pdf)")
        if len(paths) < 2:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save merged PDF", "",
                                             "PDF files (*.pdf)")
        if not out:
            return
        try:
            pdf_ops.merge_pdfs(paths, out)
        except Exception as exc:
            QMessageBox.critical(self, "Merge failed", str(exc))
            return
        self.open_path(out)

    def split_pdf(self):
        tab = self.current_tab()
        if not tab:
            return
        out_dir = QFileDialog.getExistingDirectory(self, "Output folder")
        if not out_dir:
            return
        base = os.path.splitext(tab.document.name)[0]
        paths = pdf_ops.split_every_page(tab.document.doc, out_dir, base)
        self.status(f"Wrote {len(paths)} single-page PDFs")

    def extract_range(self):
        tab = self.current_tab()
        if not tab:
            return
        text, ok = QInputDialog.getText(
            self, "Extract pages",
            f"Page range (e.g. 2-5,8) of 1–{tab.document.page_count}:")
        if not ok or not text.strip():
            return
        try:
            pages = parse_page_range(text, tab.document.page_count)
        except ValueError:
            QMessageBox.warning(self, "Invalid range", "Could not parse range.")
            return
        if pages:
            tab.extract_pages(pages)

    def header_footer(self):
        tab = self.current_tab()
        if not tab:
            return
        dlg = HeaderFooterDialog(tab.document.page_count, self)
        if dlg.exec() != QDialog.Accepted:
            return
        tab.document.snapshot()
        pdf_ops.add_header_footer(
            tab.document.doc, header=dlg.header.text(),
            footer=dlg.footer.text(), page_numbers=dlg.numbers.isChecked(),
            fmt=dlg.fmt.text() or "{n} / {total}",
            fontsize=dlg.fontsize.value(), pages=dlg.pages())
        tab.refresh()

    # ================= tools =================

    def run_ocr(self):
        tab = self.current_tab()
        if not tab:
            return
        if not ocr_core.find_tesseract():
            QMessageBox.information(
                self, "Tesseract not found",
                "Install Tesseract OCR (e.g. from the UB-Mannheim build at\n"
                "github.com/UB-Mannheim/tesseract) and set its path under\n"
                "Edit ▸ Settings if it is not on PATH.")
            return
        scanned = ocr_core.detect_scanned_pages(tab.document.doc)
        dlg = OcrDialog(tab.document.page_count, scanned, self)
        if dlg.exec() != QDialog.Accepted:
            return
        pages = dlg.pages()
        if not pages:
            return
        tab.document.snapshot()
        progress = QProgressDialog("Running OCR…", "Cancel", 0,
                                   len(pages), self)
        progress.setWindowModality(Qt.WindowModal)
        try:
            for n, idx in enumerate(pages):
                if progress.wasCanceled():
                    break
                ocr_core.ocr_page(tab.document.doc, idx,
                                  language=dlg.language())
                progress.setValue(n + 1)
        except Exception as exc:
            progress.close()
            QMessageBox.critical(self, "OCR failed", str(exc))
            tab.document.undo()
        finally:
            progress.close()
        tab.refresh()
        self.status("OCR complete — text layer added")

    def add_watermark(self):
        tab = self.current_tab()
        if not tab:
            return
        dlg = WatermarkDialog(tab.document.page_count, self)
        if dlg.exec() != QDialog.Accepted:
            return
        tab.document.snapshot()
        try:
            if dlg.tabs.currentIndex() == 0:
                c = dlg.color.color
                pdf_ops.add_text_watermark(
                    tab.document.doc, dlg.text.text(),
                    fontsize=dlg.fontsize.value(),
                    color=(c.redF(), c.greenF(), c.blueF()),
                    opacity=dlg.opacity.value() / 100,
                    rotate=dlg.rotation.value(), pages=dlg.pages())
            else:
                path = dlg.image_path.text().strip()
                if not path:
                    return
                pdf_ops.add_image_watermark(
                    tab.document.doc, path,
                    opacity=dlg.img_opacity.value() / 100,
                    scale=dlg.img_scale.value() / 100, pages=dlg.pages())
        except Exception as exc:
            QMessageBox.warning(self, "Watermark failed", str(exc))
            tab.document.undo()
            return
        tab.refresh()

    def compare_pdfs(self):
        tab = self.current_tab()
        dlg = CompareDialog(self, tab.document.path if tab and
                            tab.document.path else "")
        if dlg.exec() != QDialog.Accepted:
            return
        a, b = dlg.path_a.text().strip(), dlg.path_b.text().strip()
        if not (os.path.exists(a) and os.path.exists(b)):
            self.status("Both files must exist")
            return
        from woodpdf.ui.compare_window import CompareWindow
        self._compare_win = CompareWindow(a, b)
        self._compare_win.show()

    def edit_metadata(self):
        tab = self.current_tab()
        if not tab:
            return
        dlg = MetadataDialog(security.get_metadata(tab.document.doc), self)
        if dlg.exec() != QDialog.Accepted:
            return
        tab.document.snapshot()
        if dlg.stripped:
            security.strip_metadata(tab.document.doc)
            self.status("All metadata removed")
        else:
            security.set_metadata(tab.document.doc, dlg.result_meta())
        self._update_status_widgets()

    def strip_metadata(self):
        tab = self.current_tab()
        if not tab:
            return
        tab.document.snapshot()
        security.strip_metadata(tab.document.doc)
        self.status("All metadata removed (save to persist)")

    # ================= protect =================

    def set_password(self):
        tab = self.current_tab()
        if not tab:
            return
        dlg = PasswordDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        out, _ = QFileDialog.getSaveFileName(
            self, "Save protected PDF as", "", "PDF files (*.pdf)")
        if not out:
            return
        try:
            security.encrypt_to(
                tab.document.doc, out,
                user_pw=dlg.user_pw.text(), owner_pw=dlg.owner_pw.text(),
                allow_print=dlg.allow_print.isChecked(),
                allow_copy=dlg.allow_copy.isChecked(),
                allow_modify=dlg.allow_modify.isChecked())
        except Exception as exc:
            QMessageBox.critical(self, "Encryption failed", str(exc))
            return
        self.status(f"Protected PDF saved: {os.path.basename(out)}")

    def remove_password(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose protected PDF", config.get("last_dir", ""),
            "PDF files (*.pdf)")
        if not path:
            return
        pw, ok = QInputDialog.getText(self, "Password",
                                      "Current password:", QLineEdit.Password)
        if not ok:
            return
        out, _ = QFileDialog.getSaveFileName(
            self, "Save unprotected copy as", "", "PDF files (*.pdf)")
        if not out:
            return
        try:
            security.remove_password(path, pw, out)
        except Exception as exc:
            QMessageBox.critical(self, "Failed", str(exc))
            return
        self.open_path(out)

    def apply_redactions(self):
        tab = self.current_tab()
        if not tab:
            return
        if QMessageBox.warning(
                self, "Apply redactions",
                "This PERMANENTLY removes the content under every "
                "redaction mark. Continue?",
                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        tab.document.snapshot()
        count = security.apply_redactions(tab.document.doc)
        tab.refresh()
        self.status(f"{count} redaction(s) applied permanently")

    # ================= convert / export =================

    def export_images(self):
        tab = self.current_tab()
        if not tab:
            return
        fmt, ok = QInputDialog.getItem(self, "Export images", "Format:",
                                       ["png", "jpg", "tiff"], 0, False)
        if not ok:
            return
        dpi, ok = QInputDialog.getInt(self, "Export images", "DPI:",
                                      150, 36, 1200)
        if not ok:
            return
        out_dir = QFileDialog.getExistingDirectory(self, "Output folder")
        if not out_dir:
            return
        base = os.path.splitext(tab.document.name)[0]
        paths = convert.pdf_to_images(tab.document.doc, out_dir, base,
                                      fmt=fmt, dpi=dpi)
        self.status(f"Exported {len(paths)} image(s)")

    def export_text(self):
        tab = self.current_tab()
        if not tab:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export text", "",
                                              "Text files (*.txt)")
        if not path:
            return
        open(path, "w", encoding="utf-8").write(
            convert.pdf_to_text(tab.document.doc))
        self.status("Text exported")

    def export_pdfa(self):
        tab = self.current_tab()
        if not tab:
            return
        if tab.document.dirty or not tab.document.path:
            QMessageBox.information(self, "Save first",
                                    "Save the document before exporting.")
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save PDF/A as", "",
                                             "PDF files (*.pdf)")
        if not out:
            return
        try:
            convert.pdf_to_pdfa(tab.document.path, out)
        except Exception as exc:
            QMessageBox.warning(self, "PDF/A conversion", str(exc))
            return
        self.status("PDF/A written")

    def images_to_pdf(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose images (in order)", config.get("last_dir", ""),
            "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)")
        if not paths:
            return
        size, ok = QInputDialog.getItem(
            self, "Page size", "Page size:", ["auto", "A4", "Letter"],
            0, False)
        if not ok:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save PDF as", "",
                                             "PDF files (*.pdf)")
        if not out:
            return
        try:
            convert.images_to_pdf(paths, out, page_size=size)
        except Exception as exc:
            QMessageBox.critical(self, "Conversion failed", str(exc))
            return
        self.open_path(out)

    def docx_to_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Word document", config.get("last_dir", ""),
            "Word documents (*.docx *.doc)")
        if not path:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save PDF as", "",
                                             "PDF files (*.pdf)")
        if not out:
            return
        try:
            convert.docx_to_pdf(path, out)
        except Exception as exc:
            QMessageBox.warning(self, "Conversion failed", str(exc))
            return
        self.open_path(out)

    def html_to_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose HTML file", config.get("last_dir", ""),
            "HTML files (*.html *.htm)")
        if not path:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save PDF as", "",
                                             "PDF files (*.pdf)")
        if not out:
            return
        try:
            convert.html_to_pdf(open(path, encoding="utf-8").read(), out)
        except Exception as exc:
            QMessageBox.warning(self, "Conversion failed", str(exc))
            return
        self.open_path(out)

    # ================= print =================

    def print_current(self):
        tab = self.current_tab()
        if not tab:
            return
        printer = QPrinter(QPrinter.HighResolution)
        dlg = QPrintDialog(printer, self)
        dlg.setWindowTitle("Print — " + tab.document.name)
        if dlg.exec() != QDialog.Accepted:
            return
        annots, _ = QInputDialog.getItem(
            self, "Print options", "Annotations:",
            ["Print annotations", "Hide annotations"], 0, False)
        with_annots = annots == "Print annotations"
        doc = tab.document.doc
        first = printer.fromPage() or 1
        last = printer.toPage() or doc.page_count
        first = max(1, first)
        last = min(doc.page_count, last)
        painter = QPainter(printer)
        try:
            for n, pno in enumerate(range(first - 1, last)):
                if n:
                    printer.newPage()
                page = doc[pno]
                zoom = 300 / 72
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                      annots=with_annots,
                                      colorspace=fitz.csRGB)
                img = QImage(pix.samples, pix.width, pix.height,
                             pix.stride, QImage.Format_RGB888)
                rect = painter.viewport()
                scaled = img.size().scaled(rect.size(), Qt.KeepAspectRatio)
                painter.drawImage(
                    (rect.width() - scaled.width()) // 2,
                    (rect.height() - scaled.height()) // 2,
                    img.scaled(scaled, Qt.KeepAspectRatio,
                               Qt.SmoothTransformation))
        finally:
            painter.end()
        self.status("Sent to printer")

    # ================= settings / about =================

    def show_settings(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Settings")
        form = QFormLayout(dlg)
        autosave = QSpinBox()
        autosave.setRange(0, 60)
        autosave.setValue(config.get("autosave_minutes", 3))
        autosave.setSuffix(" min (0 = off)")
        tess = QLineEdit(config.get("tesseract_path", ""))
        tess.setPlaceholderText("auto-detect")
        form.addRow("Auto-save every:", autosave)
        form.addRow("Tesseract path:", tess)
        buttons = QDialogButtonBox(QDialogButtonBox.Save |
                                   QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() == QDialog.Accepted:
            config.set("autosave_minutes", autosave.value())
            config.set("tesseract_path", tess.text().strip())

    def about(self):
        QMessageBox.about(
            self, "About WoodPDF",
            f"<h2 style='color:#c98a4b'>WoodPDF {__version__}</h2>"
            "<p>Fast, self-contained PDF editing for Windows.</p>"
            "<p>© Whoastra Labs LLC. Built with PySide6 and PyMuPDF.</p>")

    # ================= drag & drop =================

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        for url in ev.mimeData().urls():
            path = url.toLocalFile()
            low = path.lower()
            if low.endswith(".pdf"):
                self.open_path(path)
            elif low.endswith((".png", ".jpg", ".jpeg", ".bmp", ".svg")):
                tab = self.current_tab()
                if tab:
                    tab.pending_image_path = path
                    self.set_tool(Tool.IMAGE)
                    self.tool_actions[Tool.IMAGE].setChecked(True)
                    self.status("Click on a page to place the image")
            elif low.endswith((".docx", ".doc")):
                self.status("Use File ▸ Convert ▸ Word → PDF for Word files")
