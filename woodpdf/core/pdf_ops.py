"""Page-level and document-level PDF operations (PyMuPDF based)."""

import fitz


# ---------- page management ----------

def merge_pdfs(paths: list[str], out_path: str):
    out = fitz.open()
    for p in paths:
        src = fitz.open(p)
        out.insert_pdf(src)
        src.close()
    out.save(out_path, garbage=3, deflate=True)
    out.close()


def split_every_page(doc: fitz.Document, out_dir: str, base: str):
    import os
    paths = []
    for i in range(doc.page_count):
        single = fitz.open()
        single.insert_pdf(doc, from_page=i, to_page=i)
        p = os.path.join(out_dir, f"{base}_page{i + 1}.pdf")
        single.save(p)
        single.close()
        paths.append(p)
    return paths


def extract_pages(doc: fitz.Document, pages: list[int], out_path: str):
    out = fitz.open()
    for p in pages:
        out.insert_pdf(doc, from_page=p, to_page=p)
    out.save(out_path, garbage=3, deflate=True)
    out.close()


def rotate_pages(doc: fitz.Document, pages: list[int], degrees: int):
    for p in pages:
        page = doc[p]
        page.set_rotation((page.rotation + degrees) % 360)


def delete_pages(doc: fitz.Document, pages: list[int]):
    doc.delete_pages(sorted(pages))


def move_page(doc: fitz.Document, from_idx: int, to_idx: int):
    doc.move_page(from_idx, to_idx)


def insert_blank_page(doc: fitz.Document, at: int, width=595, height=842):
    doc.new_page(pno=at, width=width, height=height)


def insert_pdf_at(doc: fitz.Document, src_path: str, at: int,
                  password: str | None = None):
    src = fitz.open(src_path)
    if src.needs_pass and password:
        src.authenticate(password)
    doc.insert_pdf(src, start_at=at)
    src.close()


def crop_page(doc: fitz.Document, page_idx: int, rect: fitz.Rect):
    doc[page_idx].set_cropbox(rect)


# ---------- headers / footers / page numbers ----------

def add_header_footer(doc: fitz.Document, header: str = "", footer: str = "",
                      page_numbers: bool = False, fmt: str = "{n} / {total}",
                      fontsize: float = 9, color=(0.4, 0.4, 0.4),
                      pages: list[int] | None = None, margin: float = 24):
    targets = pages if pages is not None else range(doc.page_count)
    total = doc.page_count
    for i in targets:
        page = doc[i]
        rect = page.rect
        if header:
            page.insert_text((margin, margin), header,
                             fontsize=fontsize, color=color)
        if footer:
            page.insert_text((margin, rect.height - margin / 2), footer,
                             fontsize=fontsize, color=color)
        if page_numbers:
            text = fmt.format(n=i + 1, total=total)
            w = fitz.get_text_length(text, fontsize=fontsize)
            page.insert_text((rect.width - margin - w,
                              rect.height - margin / 2),
                             text, fontsize=fontsize, color=color)


# ---------- watermarks ----------

def add_text_watermark(doc: fitz.Document, text: str, fontsize: float = 48,
                       color=(0.6, 0.6, 0.6), opacity: float = 0.25,
                       rotate: int = 45, pages: list[int] | None = None):
    targets = pages if pages is not None else range(doc.page_count)
    for i in targets:
        page = doc[i]
        rect = page.rect
        # render via insert_textbox on an overlay with transparency
        tw = fitz.TextWriter(rect, opacity=opacity, color=color)
        font = fitz.Font("helv")
        text_len = font.text_length(text, fontsize=fontsize)
        center = fitz.Point(rect.width / 2, rect.height / 2)
        start = fitz.Point(center.x - text_len / 2,
                           center.y + fontsize / 3)
        tw.append(start, text, font=font, fontsize=fontsize)
        tw.write_text(page, morph=(center, fitz.Matrix(rotate)))


def add_image_watermark(doc: fitz.Document, image_path: str,
                        opacity: float = 0.3, scale: float = 0.5,
                        pages: list[int] | None = None):
    targets = pages if pages is not None else range(doc.page_count)
    for i in targets:
        page = doc[i]
        rect = page.rect
        w = rect.width * scale
        h = rect.height * scale
        x0 = (rect.width - w) / 2
        y0 = (rect.height - h) / 2
        target = fitz.Rect(x0, y0, x0 + w, y0 + h)
        page.insert_image(target, filename=image_path,
                          overlay=True, alpha=int(opacity * 255) if opacity < 1 else -1,
                          keep_proportion=True)


# ---------- annotations ----------

def flatten_annotations(doc: fitz.Document) -> "fitz.Document":
    """Burn annotations into page content. Returns a NEW document."""
    out = fitz.open()
    for page in doc:
        pix = None  # render-free path: use convert via display list & bake
        # PyMuPDF 1.24+: Document.bake() flattens annotations & widgets
    try:
        doc.bake(annots=True, widgets=False)
        return doc
    except Exception:
        # fallback: rasterize pages with annotations
        out = fitz.open()
        for page in doc:
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), annots=True)
            np = out.new_page(width=page.rect.width, height=page.rect.height)
            np.insert_image(np.rect, pixmap=pix)
        return out


def export_annotations_xfdf(doc: fitz.Document) -> str:
    """Minimal XFDF export of annotations."""
    import xml.sax.saxutils as su
    rows = []
    for pno, page in enumerate(doc):
        for a in page.annots() or []:
            r = a.rect
            info = a.info
            rows.append(
                f'<annotation type="{su.escape(a.type[1].lower())}" page="{pno}" '
                f'rect="{r.x0},{r.y0},{r.x1},{r.y1}" '
                f'title="{su.escape(info.get("title", ""))}" '
                f'contents="{su.escape(info.get("content", ""))}"/>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<xfdf xmlns="http://ns.adobe.com/xfdf/" xml:space="preserve">\n'
            '<annots>\n' + "\n".join(rows) + "\n</annots>\n</xfdf>\n")
