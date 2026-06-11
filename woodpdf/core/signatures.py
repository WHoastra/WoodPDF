"""Saved signatures/initials, stored encrypted with Windows DPAPI.

Each signature is a PNG image encrypted per-user via CryptProtectData and
stored in %APPDATA%/WoodPDF/signatures/. Type-to-sign rendering and
optional PKCS#12 cryptographic signing (pyHanko, if installed) live here.
"""

import ctypes
import ctypes.wintypes as wt
import os
from pathlib import Path

from woodpdf.config import SIGNATURE_DIR


# ---------- DPAPI ----------

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob_to_bytes(blob) -> bytes:
    data = ctypes.string_at(blob.pbData, blob.cbData)
    ctypes.windll.kernel32.LocalFree(blob.pbData)
    return data


def _dpapi(data: bytes, protect: bool) -> bytes:
    blob_in = _DATA_BLOB(len(data), ctypes.cast(
        ctypes.create_string_buffer(data, len(data)),
        ctypes.POINTER(ctypes.c_char)))
    blob_out = _DATA_BLOB()
    fn = (ctypes.windll.crypt32.CryptProtectData if protect
          else ctypes.windll.crypt32.CryptUnprotectData)
    if not fn(ctypes.byref(blob_in), None, None, None, None, 0,
              ctypes.byref(blob_out)):
        raise OSError("DPAPI operation failed")
    return _blob_to_bytes(blob_out)


def protect(data: bytes) -> bytes:
    try:
        return _dpapi(data, True)
    except Exception:
        return data


def unprotect(data: bytes) -> bytes:
    try:
        return _dpapi(data, False)
    except Exception:
        return data


# ---------- signature store ----------

def list_signatures() -> list[str]:
    return sorted(p.stem for p in Path(SIGNATURE_DIR).glob("*.sig"))


def save_signature(name: str, png_bytes: bytes):
    safe = "".join(c for c in name if c.isalnum() or c in " -_").strip() or "signature"
    (Path(SIGNATURE_DIR) / f"{safe}.sig").write_bytes(protect(png_bytes))
    return safe


def load_signature(name: str) -> bytes | None:
    path = Path(SIGNATURE_DIR) / f"{name}.sig"
    if not path.exists():
        return None
    return unprotect(path.read_bytes())


def delete_signature(name: str):
    path = Path(SIGNATURE_DIR) / f"{name}.sig"
    if path.exists():
        path.unlink()


# ---------- type-to-sign ----------

SCRIPT_FONTS = ["Segoe Script", "Brush Script MT", "Lucida Handwriting",
                "Freestyle Script", "Edwardian Script ITC"]


def render_typed_signature(text: str, font_family: str,
                           color=(20, 20, 60), pt: int = 64) -> bytes:
    """Render typed text to a transparent PNG using Qt font rendering."""
    from PySide6.QtGui import QFont, QFontMetrics, QImage, QPainter, QColor
    from PySide6.QtCore import Qt, QBuffer
    font = QFont(font_family, pt)
    metrics = QFontMetrics(font)
    w = max(metrics.horizontalAdvance(text) + 40, 10)
    h = metrics.height() + 30
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    painter.setFont(font)
    painter.setPen(QColor(*color))
    painter.drawText(20, metrics.ascent() + 15, text)
    painter.end()
    buf = QBuffer()
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


# ---------- cryptographic signing (optional) ----------

def pyhanko_available() -> bool:
    try:
        import pyhanko  # noqa: F401
        return True
    except ImportError:
        return False


def sign_with_pfx(in_path: str, out_path: str, pfx_path: str,
                  passphrase: str, field_name: str = "WoodPDFSignature"):
    """Cryptographically sign with a PKCS#12 certificate (needs pyHanko)."""
    if not pyhanko_available():
        raise RuntimeError(
            "Certificate signing requires the optional 'pyHanko' package.\n"
            "Install it with: pip install pyHanko")
    from pyhanko.sign import signers
    from pyhanko.sign.fields import SigFieldSpec, append_signature_field
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter

    signer = signers.SimpleSigner.load_pkcs12(
        pfx_file=pfx_path, passphrase=passphrase.encode())
    with open(in_path, "rb") as inf:
        writer = IncrementalPdfFileWriter(inf)
        try:
            append_signature_field(writer, SigFieldSpec(sig_field_name=field_name))
        except Exception:
            pass  # field may already exist
        meta = signers.PdfSignatureMetadata(field_name=field_name)
        with open(out_path, "wb") as outf:
            signers.sign_pdf(writer, meta, signer=signer, output=outf)


def verify_signatures(path: str) -> list[dict]:
    """Best-effort signature verification. Returns list of result dicts."""
    results = []
    if pyhanko_available():
        try:
            from pyhanko.pdf_utils.reader import PdfFileReader
            from pyhanko.sign.validation import validate_pdf_signature
            from pyhanko_certvalidator import ValidationContext
            with open(path, "rb") as f:
                reader = PdfFileReader(f)
                vc = ValidationContext(allow_fetching=False)
                for sig in reader.embedded_signatures:
                    try:
                        status = validate_pdf_signature(sig, vc)
                        results.append({
                            "field": sig.field_name,
                            "valid": bool(status.intact and status.valid),
                            "intact": bool(status.intact),
                            "summary": status.pretty_print_details()[:500],
                        })
                    except Exception as exc:
                        results.append({"field": sig.field_name,
                                        "valid": None,
                                        "summary": f"unknown: {exc}"})
            return results
        except Exception:
            pass
    # fallback: just detect signature fields with fitz
    import fitz
    doc = fitz.open(path)
    for page in doc:
        for w in page.widgets() or []:
            if w.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE:
                signed = bool(w.field_value)
                results.append({
                    "field": w.field_name,
                    "valid": None,
                    "summary": ("Signed (install pyHanko to verify "
                                "cryptographically)") if signed else "Unsigned field",
                })
    doc.close()
    return results
