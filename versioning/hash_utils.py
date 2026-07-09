# File: versioning/hash_utils.py
# Purpose: SHA256 helpers for files, text, and chunks.
import hashlib, re, logging, asyncio
from pathlib import Path
from loaders.pdf_loader import load_pdf
log=logging.getLogger(__name__)
BUF_SIZE = 65536  # 64kb chunks
def normalize_text(text:str)->str: return re.sub(r'\s+',' ',(text or '').lower()).strip()
def file_hash(path)->str:
    try:
        sha256 = hashlib.sha256()
        with open(path, 'rb') as f:
            while True:
                data = f.read(BUF_SIZE)
                if not data: break
                sha256.update(data)
        return sha256.hexdigest()
    except (OSError, FileNotFoundError) as e: log.error('hash_utils.file_hash input=%s error=%s', path, e); return ''
def text_hash(text:str)->str: return hashlib.sha256(normalize_text(text).encode('utf-8')).hexdigest()
def chunk_hash(text:str)->str: return text_hash(text)

async def pdf_content_hash(path)->str:
    try:
        text = await load_pdf(path)
        return text_hash(text)
    except Exception as e:
        log.error('hash_utils.pdf_content_hash input=%s error=%s', path, e)
        return ''

