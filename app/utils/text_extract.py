"""Extract plain text from uploaded documents (TXT / PDF / DOCX)."""
from __future__ import annotations

import io


def extract_text(filename: str, content: bytes) -> str:
    """Return plain text for a supported document type.

    Raises ValueError for unsupported extensions.
    """
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "txt":
        return content.decode("utf-8", errors="ignore")

    if ext == "pdf":
        return _extract_pdf(content)

    if ext == "docx":
        return _extract_docx(content)

    raise ValueError(
        f"Unsupported file type '.{ext}'. Supported: .txt, .pdf, .docx"
    )


def _extract_pdf(content: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(pages)


def _extract_docx(content: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(content))
    parts = [p.text for p in doc.paragraphs]
    # also pull text out of tables
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)
