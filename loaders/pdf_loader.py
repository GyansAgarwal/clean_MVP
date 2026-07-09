# File: loaders/pdf_loader.py
# Purpose: Async PDF text extraction using PyMuPDF with pdfplumber fallback.
import asyncio, logging
from pathlib import Path
log=logging.getLogger(__name__)
def _read_pdf(path:Path)->str:
    try:
        import fitz
        with fitz.open(path) as doc: return '\n'.join(page.get_text('text') for page in doc)
    except (ImportError, RuntimeError, OSError, ValueError) as e:
        log.warning('pdf_loader._read_pdf pymupdf path=%s error=%s', path, e, exc_info=True)
        # Fallback to pdfplumber
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf: return '\n'.join((p.extract_text() or '') for p in pdf.pages)
    except (ImportError, OSError, ValueError) as e:
        log.error('pdf_loader._read_pdf fallback path=%s error=%s', path, e, exc_info=True)
        raise # Re-raise the exception
async def load_pdf(path)->str: return await asyncio.to_thread(_read_pdf, Path(path))
