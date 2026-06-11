"""Headless smoke test: build a sample PDF, open it in the full UI,
exercise core operations. Run with QT_QPA_PLATFORM=offscreen."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import fitz
from PySide6.QtWidgets import QApplication

failures = []


def check(name, fn):
    try:
        fn()
        print(f"  ok    {name}")
    except Exception as exc:
        failures.append((name, exc))
        print(f"  FAIL  {name}: {exc}")


def make_sample(path):
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page()
        page.insert_text((72, 100), f"WoodPDF sample page {i + 1}",
                         fontsize=18)
        page.insert_text((72, 140),
                         "The quick brown fox jumps over the lazy dog.",
                         fontsize=11)
    doc.set_metadata({"title": "Sample", "author": "Smoke Test"})
    doc.save(path)
    doc.close()


def main():
    app = QApplication(sys.argv)
    tmp = tempfile.mkdtemp()
    sample = os.path.join(tmp, "sample.pdf")
    make_sample(sample)

    from woodpdf.core.document import Document
    from woodpdf.core import pdf_ops, security, convert, forms as form_ops
    from woodpdf.ui.main_window import MainWindow
    from woodpdf.ui.doc_tab import DocTab

    win = MainWindow()
    check("open document", lambda: win.open_path(sample))
    tab = win.current_tab()
    assert tab is not None, "tab did not open"

    doc = tab.document

    def annotate():
        doc.snapshot()
        page = doc.doc[0]
        rects = page.search_for("quick brown")
        a = page.add_highlight_annot(rects)
        a.update()
    check("highlight annotation", annotate)

    def undo_redo():
        assert doc.can_undo
        doc.undo()
        assert doc.can_redo
        doc.redo()
        tab.refresh()
    check("undo/redo", undo_redo)

    check("search", lambda: (tab.find("fox"), )[0])
    assert tab._hits, "search found nothing"

    def page_mgmt():
        doc.snapshot()
        doc.doc.new_page(pno=1)
        doc.doc.move_page(1, 2)
        doc.doc.delete_pages([2])
        tab.refresh()
    check("page management", page_mgmt)

    def watermark():
        doc.snapshot()
        pdf_ops.add_text_watermark(doc.doc, "DRAFT")
        tab.refresh()
    check("text watermark", watermark)

    def header_footer():
        doc.snapshot()
        pdf_ops.add_header_footer(doc.doc, header="Hdr", footer="Ftr",
                                  page_numbers=True)
    check("header/footer", header_footer)

    def meta():
        doc.snapshot()
        security.set_metadata(doc.doc, {"title": "Changed"})
        assert doc.doc.metadata["title"] == "Changed"
        security.strip_metadata(doc.doc)
    check("metadata", meta)

    def redact():
        doc.snapshot()
        page = doc.doc[0]
        for r in page.search_for("lazy"):
            page.add_redact_annot(r, fill=(0, 0, 0))
        n = security.apply_redactions(doc.doc)
        assert n >= 1
        assert "lazy" not in page.get_text()
    check("redaction", redact)

    out_pdf = os.path.join(tmp, "out.pdf")
    check("save as", lambda: doc.save_as(out_pdf))

    def encrypted():
        enc = os.path.join(tmp, "enc.pdf")
        security.encrypt_to(doc.doc, enc, user_pw="secret")
        probe = fitz.open(enc)
        assert probe.needs_pass
        assert probe.authenticate("secret")
        probe.close()
        dec = os.path.join(tmp, "dec.pdf")
        security.remove_password(enc, "secret", dec)
        probe = fitz.open(dec)
        assert not probe.needs_pass
        probe.close()
    check("encrypt/decrypt", encrypted)

    def conversions():
        imgs = convert.pdf_to_images(doc.doc, tmp, "conv", "png", dpi=72)
        assert imgs and os.path.exists(imgs[0])
        back = os.path.join(tmp, "back.pdf")
        convert.images_to_pdf(imgs, back)
        assert os.path.exists(back)
        text = convert.pdf_to_text(doc.doc)
        assert "WoodPDF" in text
        html_out = os.path.join(tmp, "html.pdf")
        convert.html_to_pdf("<h1>Hello</h1><p>world</p>", html_out)
        assert os.path.exists(html_out)
    check("conversions", conversions)

    def merge_split():
        merged = os.path.join(tmp, "merged.pdf")
        pdf_ops.merge_pdfs([sample, out_pdf], merged)
        m = fitz.open(merged)
        assert m.page_count >= 5
        m.close()
        parts = pdf_ops.split_every_page(doc.doc, tmp, "part")
        assert len(parts) == doc.page_count
    check("merge/split", merge_split)

    def form_roundtrip():
        fdoc = fitz.open()
        page = fdoc.new_page()
        w = fitz.Widget()
        w.field_name = "name"
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(72, 72, 300, 96)
        page.add_widget(w)
        assert form_ops.set_field(fdoc, "name", "Woodrow")
        fields = form_ops.list_fields(fdoc)
        assert fields[0]["value"] == "Woodrow"
        xfdf = form_ops.export_xfdf(fdoc, "f.pdf")
        assert "Woodrow" in xfdf
        form_ops.set_field(fdoc, "name", "")
        assert form_ops.import_xfdf(fdoc, xfdf) == 1
        assert form_ops.list_fields(fdoc)[0]["value"] == "Woodrow"
        csv_text = form_ops.export_csv(fdoc)
        assert "Woodrow" in csv_text
        fdf = form_ops.export_fdf(fdoc, "f.pdf")
        form_ops.set_field(fdoc, "name", "")
        assert form_ops.import_fdf(fdoc, fdf) == 1
        fdoc.close()
    check("form fill + FDF/XFDF/CSV roundtrip", form_roundtrip)

    def compare_test():
        from woodpdf.core import compare
        report = compare.text_diff_report(sample, out_pdf)
        assert report
        diff = compare.overlay_diff(sample, out_pdf, 0, dpi=40)
        assert diff is not None
    check("compare", compare_test)

    def signature_store():
        from woodpdf.core import signatures as s
        png = s.render_typed_signature("Woodrow S", "Segoe Script")
        assert png[:4] == b"\x89PNG"
        name = s.save_signature("smoke-test", png)
        assert s.load_signature(name) == png
        s.delete_signature(name)
    check("signature store (DPAPI)", signature_store)

    def view_ops():
        tab.view.set_mode("single")
        tab.view.set_mode("spread")
        tab.view.set_mode("continuous")
        tab.view.set_zoom(2.0)
        tab.view.fit_width()
        tab.view.goto_page(1)
        win.set_reading_mode("sepia", save=False)
        win.set_reading_mode("normal", save=False)
    check("view modes/zoom", view_ops)

    def flatten():
        doc.snapshot()
        doc.doc.bake(annots=True, widgets=False)
        tab.refresh()
    check("flatten annotations (bake)", flatten)

    # clear dirty flags so closeEvent doesn't pop a modal save prompt
    # (no event loop / user in this harness)
    for i in range(win.tabs.count()):
        w = win.tabs.widget(i)
        if isinstance(w, DocTab):
            w.document.dirty = False
    win.close()
    print()
    if failures:
        print(f"{len(failures)} FAILURE(S)")
        sys.exit(1)
    print("ALL SMOKE TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
