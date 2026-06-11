"""OCR via Tesseract: detect scanned pages, add searchable text layer."""

import os
import shutil

import fitz

from woodpdf.config import config


def find_tesseract() -> str | None:
    configured = config.get("tesseract_path", "")
    if configured and os.path.exists(configured):
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for guess in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(guess):
            return guess
    return None


def tessdata_dir(tesseract_path: str) -> str | None:
    candidate = os.path.join(os.path.dirname(tesseract_path), "tessdata")
    return candidate if os.path.isdir(candidate) else None


def is_scanned_page(page: fitz.Page) -> bool:
    """Heuristic: page has images but (almost) no extractable text."""
    text = page.get_text("text").strip()
    if len(text) > 30:
        return False
    return bool(page.get_images(full=True))


def detect_scanned_pages(doc: fitz.Document) -> list[int]:
    return [i for i, page in enumerate(doc) if is_scanned_page(page)]


def ocr_page(doc: fitz.Document, page_idx: int, language: str = "eng",
             dpi: int = 300) -> bool:
    """OCR one page and replace it with image + invisible text layer.

    Uses PyMuPDF's built-in Tesseract integration (page.get_textpage_ocr
    needs tessdata) to produce a searchable layer while preserving the
    original page image.
    """
    tess = find_tesseract()
    if not tess:
        raise RuntimeError(
            "Tesseract OCR not found. Install from "
            "github.com/UB-Mannheim/tesseract and set the path in Settings.")
    tessdata = tessdata_dir(tess)
    if tessdata:
        os.environ.setdefault("TESSDATA_PREFIX", tessdata)

    page = doc[page_idx]
    pix = page.get_pixmap(dpi=dpi)
    try:
        ocr_pdf_bytes = pix.pdfocr_tobytes(language=language,
                                           tessdata=tessdata)
    except Exception as exc:
        raise RuntimeError(f"OCR failed on page {page_idx + 1}: {exc}")

    ocr_doc = fitz.open("pdf", ocr_pdf_bytes)
    rect = page.rect
    rotation = page.rotation
    doc.delete_page(page_idx)
    new_page = doc.new_page(pno=page_idx, width=rect.width,
                            height=rect.height)
    new_page.show_pdf_page(new_page.rect, ocr_doc, 0)
    if rotation:
        new_page.set_rotation(rotation)
    ocr_doc.close()
    return True


def ocr_pages(doc: fitz.Document, pages: list[int], language: str = "eng",
              progress=None) -> int:
    done = 0
    for n, idx in enumerate(pages):
        ocr_page(doc, idx, language=language)
        done += 1
        if progress:
            progress(n + 1, len(pages))
    return done
