# File: loaders/document_parser.py
# Purpose: Async parser for PDF/TXT/MD files.
import asyncio, logging
from pathlib import Path
from loaders.pdf_loader import load_pdf
log=logging.getLogger(__name__)
async def parse_document(path)->str:
    p=Path(path); suffix=p.suffix.lower()
    try:
        if suffix=='.pdf': return await load_pdf(p)
        if suffix in {'.txt','.md','.csv'}: return await asyncio.to_thread(p.read_text, encoding='utf-8', errors='ignore')
        return await asyncio.to_thread(p.read_text, encoding='utf-8', errors='ignore')
    except (OSError, UnicodeError) as e: 
        log.error('document_parser.parse_document path=%s error=%s', p, e, exc_info=True)
        raise # Re-raise the exception
