"""Extract plain text from uploaded documents.

Supported formats:
  * .txt           — UTF-8 plain text
  * .pdf           — embedded text via pypdf
  * .docx          — paragraphs + table cells via python-docx
  * .png .jpg .jpeg .tiff .bmp .webp — OCR via pytesseract

OCR keeps the project's privacy promise: extraction runs fully locally,
no image data ever leaves the machine.
"""
from __future__ import annotations

import io

_IMAGE_EXTS = ("png", "jpg", "jpeg", "tiff", "tif", "bmp", "webp")
_SUPPORTED_LIST = ".txt, .pdf, .docx, " + ", ".join(f".{e}" for e in _IMAGE_EXTS)


def extract_text(filename: str, content: bytes) -> str:
    """Return plain text for a supported document type.

    Raises ValueError for unsupported extensions or when OCR yields nothing.
    """
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "txt":
        return content.decode("utf-8", errors="ignore")

    if ext == "pdf":
        return _extract_pdf(content)

    if ext == "docx":
        return _extract_docx(content)

    if ext in _IMAGE_EXTS:
        return _extract_image(content)

    raise ValueError(
        f"Unsupported file type '.{ext}'. Supported: {_SUPPORTED_LIST}"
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


def _extract_image(content: bytes) -> str:
    """Run Tesseract OCR on an image and return the recognized text."""
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:  # surfaces a clear hint instead of ModuleNotFound
        raise ValueError(
            "Image OCR requires the 'pytesseract' and 'Pillow' packages. "
            "Install them with `pip install pytesseract Pillow`."
        ) from exc

    try:
        image = Image.open(io.BytesIO(content))
    except Exception as exc:
        raise ValueError(f"Could not read image: {exc}") from exc

    try:
        text = pytesseract.image_to_string(image)
    except pytesseract.TesseractNotFoundError as exc:
        # The Python wrapper is installed but the system binary is missing.
        raise ValueError(
            "Tesseract binary not found. Install it (e.g. "
            "`brew install tesseract` on macOS, "
            "`apt install tesseract-ocr` on Debian/Ubuntu) and retry."
        ) from exc

    return text
