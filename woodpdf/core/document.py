"""Document model: wraps a fitz.Document with undo/redo and save handling.

Undo/redo is snapshot-based: before every mutating operation the full PDF
byte stream is pushed onto a bounded stack. Simple and bulletproof for a
desktop editor; memory is capped by MAX_UNDO.
"""

import os
import time
import fitz

from woodpdf.config import AUTOSAVE_DIR

MAX_UNDO = 20


class Document:
    def __init__(self, path: str | None = None, password: str | None = None):
        self.path = path
        self.password_used = password
        if path:
            self.doc = fitz.open(path)
            if self.doc.needs_pass:
                if not password or not self.doc.authenticate(password):
                    raise PermissionError("password required")
        else:
            self.doc = fitz.open()
            self.doc.new_page()
        self.dirty = False
        self._undo: list[bytes] = []
        self._redo: list[bytes] = []
        self._last_autosave = time.time()

    # ---------- naming ----------
    @property
    def name(self) -> str:
        return os.path.basename(self.path) if self.path else "Untitled.pdf"

    @property
    def page_count(self) -> int:
        return self.doc.page_count

    # ---------- undo / redo ----------
    def snapshot(self):
        """Call BEFORE any mutating operation."""
        try:
            data = self.doc.tobytes(garbage=0, deflate=False)
        except Exception:
            data = self.doc.tobytes()
        self._undo.append(data)
        if len(self._undo) > MAX_UNDO:
            self._undo.pop(0)
        self._redo.clear()
        self.dirty = True

    def _swap(self, data: bytes) -> bytes:
        current = self.doc.tobytes(garbage=0, deflate=False)
        new_doc = fitz.open("pdf", data)
        self.doc.close()
        self.doc = new_doc
        return current

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._swap(self._undo.pop()))
        self.dirty = True
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._swap(self._redo.pop()))
        self.dirty = True
        return True

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    # ---------- saving ----------
    def save(self):
        if not self.path:
            raise ValueError("no path — use save_as")
        if self.doc.can_save_incrementally():
            self.doc.save(self.path, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
        else:
            tmp = self.path + ".woodpdf.tmp"
            self.doc.save(tmp, garbage=3, deflate=True)
            self.doc.close()
            os.replace(tmp, self.path)
            self.doc = fitz.open(self.path)
            if self.doc.needs_pass and self.password_used:
                self.doc.authenticate(self.password_used)
        self.dirty = False

    def save_as(self, path: str):
        self.doc.save(path, garbage=3, deflate=True)
        self.path = path
        self.dirty = False

    def autosave_if_due(self, minutes: int):
        if not self.dirty or minutes <= 0:
            return
        if time.time() - self._last_autosave < minutes * 60:
            return
        try:
            target = AUTOSAVE_DIR / (self.name + ".autosave.pdf")
            self.doc.save(str(target), garbage=1, deflate=True)
            self._last_autosave = time.time()
        except Exception:
            pass

    def close(self):
        try:
            self.doc.close()
        except Exception:
            pass
