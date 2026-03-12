"""
Universal document parser supporting PDF, TXT, CSV, DOCX, and scanned PDFs.

Uses:
- PyMuPDF (fitz) for native PDF text extraction
- pytesseract OCR for scanned/image-based PDFs
- python-docx for Word documents
"""
from __future__ import annotations

from io import BytesIO
from typing import Optional

# Optional imports - graceful fallbacks
_PYMUPDF_AVAILABLE = False
_PYTESSERACT_AVAILABLE = False
_DOCX_AVAILABLE = False
_PDFPLUMBER_AVAILABLE = False

try:
    import fitz  # PyMuPDF
    _PYMUPDF_AVAILABLE = True
except ImportError:
    pass

try:
    import pytesseract
    from PIL import Image
    _PYTESSERACT_AVAILABLE = True
except ImportError:
    pass

try:
    from docx import Document as DocxDocument
    _DOCX_AVAILABLE = True
except ImportError:
    pass

try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    pass


def extract_text_from_file(file_bytes: bytes, filename: str) -> str:
    """
    Extract raw text from an uploaded file.

    Supports:
    - PDF (native text via PyMuPDF; scanned PDFs via OCR)
    - TXT, CSV (decoded as text)
    - DOCX (via python-docx)
    """
    filename_lower = (filename or "").lower()

    if filename_lower.endswith(".txt"):
        return _decode_text(file_bytes)

    if filename_lower.endswith(".csv"):
        return _decode_text(file_bytes)

    if filename_lower.endswith(".pdf"):
        return _extract_text_from_pdf(file_bytes)

    if filename_lower.endswith(".docx"):
        return _extract_text_from_docx(file_bytes)

    # Unknown format: try generic decode
    return _decode_text(file_bytes)


def _decode_text(data: bytes) -> str:
    """Decode bytes as UTF-8 text with fallback."""
    try:
        return data.decode("utf-8", errors="ignore")
    except Exception:  # noqa: BLE001
        return data.decode(errors="ignore")


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Extract text from PDF using PyMuPDF first, then OCR for scanned pages.
    Falls back to pdfplumber if PyMuPDF unavailable.
    """
    if _PYMUPDF_AVAILABLE:
        return _extract_pdf_pymupdf(file_bytes)
    if _PDFPLUMBER_AVAILABLE:
        return _extract_pdf_plumber(file_bytes)
    return _decode_text(file_bytes)


def _extract_pdf_pymupdf(file_bytes: bytes) -> str:
    """Extract text using PyMuPDF; use OCR for pages with little/no text."""
    chunks: list[str] = []
    doc = fitz.open(stream=file_bytes, filetype="pdf")

    try:
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            text = (text or "").strip()

            # If page has very little text, assume scanned and run OCR
            if len(text) < 50 and _PYTESSERACT_AVAILABLE:
                pix = page.get_pixmap(dpi=150, alpha=False)
                img_bytes = pix.tobytes("png")
                img = Image.open(BytesIO(img_bytes))
                text = pytesseract.image_to_string(img) or ""

            if text:
                chunks.append(text)
    finally:
        doc.close()

    return "\n\n".join(chunks)


def _extract_pdf_plumber(file_bytes: bytes) -> str:
    """Fallback PDF extraction using pdfplumber."""
    text_chunks: list[str] = []
    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            page_text: Optional[str] = page.extract_text()
            if page_text:
                text_chunks.append(page_text)
    return "\n".join(text_chunks)


def _extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract text from DOCX using python-docx."""
    if not _DOCX_AVAILABLE:
        return ""

    doc = DocxDocument(BytesIO(file_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    tables_text: list[str] = []
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                tables_text.append(" | ".join(cells))
    return "\n\n".join(paragraphs + tables_text)
