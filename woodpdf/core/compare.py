"""PDF comparison: pixel overlay diff + text diff report."""

import difflib

import fitz


def text_diff_report(path_a: str, path_b: str) -> str:
    doc_a, doc_b = fitz.open(path_a), fitz.open(path_b)
    text_a = [doc_a[i].get_text("text") for i in range(doc_a.page_count)]
    text_b = [doc_b[i].get_text("text") for i in range(doc_b.page_count)]
    doc_a.close(), doc_b.close()
    lines_a = "\n".join(text_a).splitlines(keepends=True)
    lines_b = "\n".join(text_b).splitlines(keepends=True)
    diff = difflib.unified_diff(lines_a, lines_b,
                                fromfile=path_a, tofile=path_b, lineterm="")
    return "".join(line if line.endswith("\n") else line + "\n"
                   for line in diff) or "No text differences found.\n"


def render_page(path: str, page_idx: int, dpi: int = 110):
    """Render page to (width, height, rgb_bytes) or None if out of range."""
    doc = fitz.open(path)
    if page_idx >= doc.page_count:
        doc.close()
        return None
    zoom = dpi / 72.0
    pix = doc[page_idx].get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                   colorspace=fitz.csRGB)
    result = (pix.width, pix.height, bytes(pix.samples))
    doc.close()
    return result


def overlay_diff(path_a: str, path_b: str, page_idx: int, dpi: int = 110):
    """Return (w, h, rgb_bytes) where removals are red and additions green.

    Pixels present (dark) only in A → red tint; only in B → green tint.
    """
    a = render_page(path_a, page_idx, dpi)
    b = render_page(path_b, page_idx, dpi)
    if a is None and b is None:
        return None
    from PIL import Image, ImageChops
    blank = Image.new("RGB", (1, 1), "white")
    img_a = (Image.frombytes("RGB", (a[0], a[1]), a[2]) if a else blank)
    img_b = (Image.frombytes("RGB", (b[0], b[1]), b[2]) if b else blank)
    w = max(img_a.width, img_b.width)
    h = max(img_a.height, img_b.height)
    canvas_a = Image.new("RGB", (w, h), "white")
    canvas_b = Image.new("RGB", (w, h), "white")
    canvas_a.paste(img_a, (0, 0))
    canvas_b.paste(img_b, (0, 0))
    gray_a = canvas_a.convert("L").point(lambda v: 0 if v < 200 else 255)
    gray_b = canvas_b.convert("L").point(lambda v: 0 if v < 200 else 255)

    out = Image.new("RGB", (w, h), "white")
    px_a, px_b, px_o = gray_a.load(), gray_b.load(), out.load()
    base = canvas_b.load()
    for y in range(h):
        for x in range(w):
            in_a = px_a[x, y] == 0
            in_b = px_b[x, y] == 0
            if in_a and in_b:
                px_o[x, y] = base[x, y]
            elif in_a:
                px_o[x, y] = (220, 40, 40)      # deletion: red
            elif in_b:
                px_o[x, y] = (30, 160, 60)      # addition: green
    return (w, h, out.tobytes())
