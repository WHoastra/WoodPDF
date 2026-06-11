"""Format conversion: PDF<->image, text extraction, HTML/DOCX->PDF, PDF/A."""

import os
import shutil
import subprocess

import fitz


def pdf_to_images(doc: fitz.Document, out_dir: str, base: str,
                  fmt: str = "png", dpi: int = 150,
                  pages: list[int] | None = None) -> list[str]:
    targets = pages if pages is not None else range(doc.page_count)
    zoom = dpi / 72.0
    paths = []
    for i in targets:
        pix = doc[i].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        path = os.path.join(out_dir, f"{base}_page{i + 1}.{fmt}")
        if fmt.lower() in ("jpg", "jpeg"):
            pix.save(path, jpg_quality=92)
        elif fmt.lower() in ("tif", "tiff"):
            from PIL import Image
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            img.save(path, compression="tiff_lzw")
        else:
            pix.save(path)
        paths.append(path)
    return paths


def images_to_pdf(image_paths: list[str], out_path: str,
                  page_size: str = "auto", landscape: bool = False):
    """page_size: auto (match image), A4, Letter."""
    sizes = {"A4": (595, 842), "Letter": (612, 792)}
    out = fitz.open()
    for p in image_paths:
        img = fitz.open(p)
        rect = img[0].rect
        pdf_bytes = img.convert_to_pdf()
        img.close()
        src = fitz.open("pdf", pdf_bytes)
        if page_size == "auto":
            w, h = rect.width, rect.height
        else:
            w, h = sizes.get(page_size, (595, 842))
            if landscape:
                w, h = h, w
        page = out.new_page(width=w, height=h)
        # fit image inside the page preserving aspect
        scale = min(w / rect.width, h / rect.height)
        iw, ih = rect.width * scale, rect.height * scale
        x0, y0 = (w - iw) / 2, (h - ih) / 2
        page.show_pdf_page(fitz.Rect(x0, y0, x0 + iw, y0 + ih), src, 0)
        src.close()
    out.save(out_path, garbage=3, deflate=True)
    out.close()


def pdf_to_text(doc: fitz.Document) -> str:
    return "\n\f\n".join(page.get_text("text") for page in doc)


def html_to_pdf(html: str, out_path: str, page_size=(595, 842)):
    """Render HTML via fitz.Story (CSS subset supported)."""
    story = fitz.Story(html=html)
    writer = fitz.DocumentWriter(out_path)
    rect = fitz.Rect(36, 36, page_size[0] - 36, page_size[1] - 36)
    more = True
    while more:
        dev = writer.begin_page(fitz.Rect(0, 0, *page_size))
        more, _ = story.place(rect)
        story.draw(dev)
        writer.end_page()
    writer.close()


def docx_to_pdf(docx_path: str, out_path: str):
    """Convert via installed Microsoft Word (COM). Raises if unavailable."""
    try:
        import win32com.client  # type: ignore
    except ImportError:
        win32com = None
    try:
        import comtypes.client  # type: ignore
        word = comtypes.client.CreateObject("Word.Application")
    except Exception:
        # Fallback: PowerShell COM one-shot
        script = (
            f'$w = New-Object -ComObject Word.Application; '
            f'$w.Visible = $false; '
            f'$d = $w.Documents.Open("{docx_path}"); '
            f'$d.SaveAs([ref]"{out_path}", [ref]17); '
            f'$d.Close(); $w.Quit()')
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=120)
        if result.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError(
                "DOCX conversion requires Microsoft Word to be installed.\n"
                + (result.stderr or ""))
        return
    word.Visible = False
    doc = word.Documents.Open(os.path.abspath(docx_path))
    doc.SaveAs(os.path.abspath(out_path), FileFormat=17)
    doc.Close()
    word.Quit()


def find_ghostscript() -> str | None:
    for name in ("gswin64c", "gswin32c", "gs"):
        path = shutil.which(name)
        if path:
            return path
    return None


def pdf_to_pdfa(in_path: str, out_path: str):
    """PDF/A-2b conversion via Ghostscript (must be installed)."""
    gs = find_ghostscript()
    if not gs:
        raise RuntimeError(
            "PDF/A conversion requires Ghostscript. "
            "Install it from ghostscript.com and retry.")
    cmd = [gs, "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dNOOUTERSAVE",
           "-sColorConversionStrategy=UseDeviceIndependentColor",
           "-sDEVICE=pdfwrite", "-dPDFACompatibilityPolicy=1",
           f"-sOutputFile={out_path}", in_path]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError("Ghostscript failed:\n" + result.stderr[-2000:])
