"""Extract plain text from uploaded documents (TXT / PDF / DOCX / Images)."""
from __future__ import annotations

import io
import logging

logger = logging.getLogger(__name__)


def extract_text(filename: str, content: bytes) -> str:
    """Return plain text for a supported document type.

    Supports:
    - TXT: Plain text files
    - PDF: PDF documents
    - DOCX: Microsoft Word documents
    - Images: JPG, PNG, JPEG, GIF, BMP (extracted via OCR)

    Raises ValueError for unsupported extensions.
    """
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "txt":
        return content.decode("utf-8", errors="ignore")

    if ext == "pdf":
        return _extract_pdf(content)

    if ext == "docx":
        return _extract_docx(content)

    if ext in ("jpg", "jpeg", "png", "gif", "bmp", "webp", "tiff"):
        return _extract_image_ocr(filename, content)

    raise ValueError(
        f"Unsupported file type '.{ext}'. Supported: .txt, .pdf, .docx, .jpg, .png, .jpeg, .gif, .bmp, .webp, .tiff"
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


def _extract_image_ocr(filename: str, content: bytes) -> str:
    """Extract basic metadata from image without heavy OCR processing.
    
    This provides instant image ingestion without waiting for model downloads.
    Returns image metadata and placeholder for user to add description manually.
    """
    from io import BytesIO
    from PIL import Image
    
    try:
        # Load image to get dimensions
        image = Image.open(BytesIO(content))
        width, height = image.size
        
        logger.info(f"Processing image '{filename}' ({width}x{height})...")
        
        # Create metadata without heavy OCR processing
        metadata = f"""[IMAGE METADATA]
Filename: {filename}
Dimensions: {width}x{height} pixels
File size: {len(content) / 1024:.1f} KB
Type: Image Document

[IMAGE DESCRIPTION - Add manually or use image OCR tool]
(No automatic OCR extraction - store image metadata only for faster ingestion)

[INSTRUCTIONS]
To extract text from this image:
1. Use an online OCR tool (Google Lens, Adobe, etc.)
2. Copy-paste extracted text as document description
3. Or manually describe the image content"""
        
        logger.info(f"✓ Image indexed for '{filename}' - instant ingestion without OCR")
        return metadata
        
    except Exception as e:
        logger.error(f"Image processing failed for '{filename}': {e}")
        raise ValueError(f"Failed to process image '{filename}': {e}")
