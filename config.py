# File: config.py
# Purpose: Typed configuration constants loaded from .env.
from pathlib import Path
from dotenv import load_dotenv
import os, logging
PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / '.env')
def _s(k:str, d:str='')->str: return os.getenv(k, d)
def _i(k:str, d:int)->int:
    try: return int(os.getenv(k, str(d)))
    except ValueError: return d
def _l(k: str, d: list) -> list:
    val = os.getenv(k)
    if val:
        return [s.strip() for s in val.split(',') if s.strip()]
    return d
OPENAI_API_KEY: str = _s('OPENAI_API_KEY')
OPENAI_API_BASE: str = _s('OPENAI_API_BASE')
OPENAI_API_VERSION: str = _s('OPENAI_API_VERSION')
OPENAI_EMBEDDING_MODEL: str = _s('OPENAI_EMBEDDING_MODEL','text-embedding-3-small')
OPENAI_CHAT_MODEL: str = _s('OPENAI_CHAT_MODEL','gpt-4o-mini')
EMBEDDING_DIMENSION: int = _i('EMBEDDING_DIMENSION',1536)
NEO4J_URI: str = _s('NEO4J_URI','neo4j://130.213.183.103:7687')
NEO4J_USER: str = _s('NEO4J_USER','neo4j')
NEO4J_PASSWORD: str = _s('NEO4J_PASSWORD')
LIGHTRAG_WORKING_DIR: Path = (PROJECT_ROOT / _s('LIGHTRAG_WORKING_DIR','./lightrag_store')).resolve()
WORKSPACE_DIR: Path = (PROJECT_ROOT / _s('WORKSPACE_DIR','./workspace')).resolve()
DATA_DIR: Path = (PROJECT_ROOT / _s('DATA_DIR','./data')).resolve()
LOG_LEVEL: str = _s('LOG_LEVEL','INFO')
CHUNK_SIZE:int=512
CHUNK_OVERLAP:int=64
SEED_HIGH_THRESHOLD:float=0.55
SEED_MEDIUM_THRESHOLD:float=0.35
SEED_MERGE_THRESHOLD:float=0.30
ALIGNMENT_REVIEW_THRESHOLD:float=0.60
ALIGNMENT_STRATEGY: list = _l('ALIGNMENT_STRATEGY', ['exact', 'fuzzy', 'semantic'])
MAX_UPLOAD_FILE_SIZE_MB: int = _i('MAX_UPLOAD_FILE_SIZE_MB', 50)
CONTENT_SIMILARITY_THRESHOLD: float = float(_s('CONTENT_SIMILARITY_THRESHOLD', '0.95'))
CHUNK_SIMILARITY_THRESHOLD: float = float(_s('CHUNK_SIMILARITY_THRESHOLD', '0.9'))
DUPLICATE_EMBEDDING_THRESHOLD: float = float(_s('DUPLICATE_EMBEDDING_THRESHOLD', '0.999')) # Very high threshold for near-perfect embedding match
logging.basicConfig(level=getattr(logging, LOG_LEVEL.upper(), logging.INFO), format='%(asctime)s %(levelname)s %(name)s %(message)s')