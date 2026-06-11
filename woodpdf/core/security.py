"""Encryption, permissions, metadata, redaction."""

import fitz


PERM_PRINT = fitz.PDF_PERM_PRINT
PERM_COPY = fitz.PDF_PERM_COPY
PERM_MODIFY = fitz.PDF_PERM_MODIFY
PERM_ANNOTATE = fitz.PDF_PERM_ANNOTATE


def encrypt_to(doc: fitz.Document, out_path: str,
               user_pw: str = "", owner_pw: str = "",
               allow_print=True, allow_copy=True, allow_modify=True):
    perm = fitz.PDF_PERM_ACCESSIBILITY
    if allow_print:
        perm |= PERM_PRINT
    if allow_copy:
        perm |= PERM_COPY
    if allow_modify:
        perm |= PERM_MODIFY | PERM_ANNOTATE
    doc.save(out_path,
             encryption=fitz.PDF_ENCRYPT_AES_256,
             user_pw=user_pw, owner_pw=owner_pw or user_pw,
             permissions=perm, garbage=3, deflate=True)


def remove_password(in_path: str, password: str, out_path: str):
    doc = fitz.open(in_path)
    if doc.needs_pass and not doc.authenticate(password):
        doc.close()
        raise PermissionError("wrong password")
    doc.save(out_path, encryption=fitz.PDF_ENCRYPT_NONE,
             garbage=3, deflate=True)
    doc.close()


# ---------- metadata ----------

META_KEYS = ["title", "author", "subject", "keywords",
             "creator", "producer", "creationDate", "modDate"]


def get_metadata(doc: fitz.Document) -> dict:
    return dict(doc.metadata or {})


def set_metadata(doc: fitz.Document, meta: dict):
    doc.set_metadata({k: meta.get(k, "") for k in META_KEYS})


def strip_metadata(doc: fitz.Document):
    doc.set_metadata({})
    try:
        doc.del_xml_metadata()
    except Exception:
        pass


# ---------- redaction ----------

def apply_redactions(doc: fitz.Document) -> int:
    """Apply all pending redaction annotations. Returns count applied."""
    count = 0
    for page in doc:
        annots = [a for a in (page.annots() or [])
                  if a.type[0] == fitz.PDF_ANNOT_REDACT]
        if annots:
            count += len(annots)
            page.apply_redactions()
    return count
