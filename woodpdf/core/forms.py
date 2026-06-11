"""Interactive form support: read/fill fields, import/export data."""

import csv
import io
import xml.etree.ElementTree as ET
import xml.sax.saxutils as su

import fitz

FIELD_TYPES = {
    fitz.PDF_WIDGET_TYPE_TEXT: "text",
    fitz.PDF_WIDGET_TYPE_CHECKBOX: "checkbox",
    fitz.PDF_WIDGET_TYPE_RADIOBUTTON: "radio",
    fitz.PDF_WIDGET_TYPE_COMBOBOX: "dropdown",
    fitz.PDF_WIDGET_TYPE_LISTBOX: "listbox",
    fitz.PDF_WIDGET_TYPE_BUTTON: "button",
    fitz.PDF_WIDGET_TYPE_SIGNATURE: "signature",
}


def list_fields(doc: fitz.Document) -> list[dict]:
    fields = []
    for pno, page in enumerate(doc):
        for w in page.widgets() or []:
            fields.append({
                "page": pno,
                "name": w.field_name or "",
                "type": FIELD_TYPES.get(w.field_type, "unknown"),
                "value": w.field_value,
                "rect": tuple(w.rect),
                "options": getattr(w, "choice_values", None) or [],
            })
    return fields


def set_field(doc: fitz.Document, name: str, value) -> bool:
    changed = False
    for page in doc:
        for w in page.widgets() or []:
            if w.field_name == name:
                if w.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                    w.field_value = bool(value) if not isinstance(
                        value, str) else value.lower() in ("true", "yes", "on", "1")
                else:
                    w.field_value = value
                w.update()
                changed = True
    return changed


def has_form(doc: fitz.Document) -> bool:
    for page in doc:
        for _ in page.widgets() or []:
            return True
    return False


def flatten_form(doc: fitz.Document):
    """Bake widget values into page content (PyMuPDF 1.24+)."""
    doc.bake(annots=False, widgets=True)


# ---------- export ----------

def export_csv(doc: fitz.Document) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["name", "type", "value", "page"])
    for f in list_fields(doc):
        writer.writerow([f["name"], f["type"], f["value"], f["page"] + 1])
    return buf.getvalue()


def export_xfdf(doc: fitz.Document, pdf_name: str = "") -> str:
    rows = []
    for f in list_fields(doc):
        value = "" if f["value"] is None else str(f["value"])
        rows.append(f'<field name="{su.escape(f["name"], {chr(34): "&quot;"})}">'
                    f'<value>{su.escape(value)}</value></field>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<xfdf xmlns="http://ns.adobe.com/xfdf/" xml:space="preserve">\n'
            f'<f href="{su.escape(pdf_name)}"/>\n<fields>\n'
            + "\n".join(rows) + "\n</fields>\n</xfdf>\n")


def export_fdf(doc: fitz.Document, pdf_name: str = "") -> bytes:
    fields = []
    for f in list_fields(doc):
        value = "" if f["value"] is None else str(f["value"])
        name = f["name"].replace("(", r"\(").replace(")", r"\)")
        value = value.replace("(", r"\(").replace(")", r"\)")
        fields.append(f"<< /T ({name}) /V ({value}) >>")
    body = (f"%FDF-1.2\n1 0 obj\n<< /FDF << /Fields [ {' '.join(fields)} ] "
            f"/F ({pdf_name}) >> >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n")
    return body.encode("latin-1", errors="replace")


# ---------- import ----------

def import_xfdf(doc: fitz.Document, xml_text: str) -> int:
    ns = {"x": "http://ns.adobe.com/xfdf/"}
    root = ET.fromstring(xml_text)
    count = 0
    fields = root.find("x:fields", ns)
    if fields is None:
        return 0
    for field in fields.findall("x:field", ns):
        name = field.get("name", "")
        value_el = field.find("x:value", ns)
        value = value_el.text if value_el is not None else ""
        if name and set_field(doc, name, value or ""):
            count += 1
    return count


def import_csv(doc: fitz.Document, csv_text: str) -> int:
    reader = csv.DictReader(io.StringIO(csv_text))
    count = 0
    for row in reader:
        name = row.get("name", "")
        if name and set_field(doc, name, row.get("value", "")):
            count += 1
    return count


def import_fdf(doc: fitz.Document, data: bytes) -> int:
    """Very small FDF parser for /T (...) /V (...) pairs."""
    import re
    text = data.decode("latin-1", errors="replace")
    count = 0
    for m in re.finditer(r"/T\s*\(((?:[^()\\]|\\.)*)\)\s*/V\s*\(((?:[^()\\]|\\.)*)\)", text):
        name = m.group(1).replace(r"\(", "(").replace(r"\)", ")")
        value = m.group(2).replace(r"\(", "(").replace(r"\)", ")")
        if set_field(doc, name, value):
            count += 1
    return count
