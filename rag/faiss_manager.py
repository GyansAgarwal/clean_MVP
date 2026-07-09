# File: rag/faiss_manager.py
# Purpose: Persistent FAISS vector index with duplicate prevention and soft-delete metadata.
from pathlib import Path
import json, logging
import numpy as np
import faiss
import config
log=logging.getLogger(__name__)
class FAISSManager:
    def __init__(self):
        self.index_path=config.WORKSPACE_DIR/'indexes'/'faiss.index'; self.meta_path=config.WORKSPACE_DIR/'indexes'/'faiss_metadata.json'; self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.dimension=config.EMBEDDING_DIMENSION; self.metadata=[]; self.index=None; self.load()
    def load(self):
        try:
            self.index=faiss.read_index(str(self.index_path)) if self.index_path.exists() else faiss.IndexFlatL2(self.dimension)
            if self.index.d!=self.dimension: raise ValueError(f'FAISS metadata dimension mismatch: index={self.index.d} config={self.dimension}')
            self.metadata=json.loads(self.meta_path.read_text()) if self.meta_path.exists() else []
        except (OSError, ValueError, json.JSONDecodeError) as e:
            log.error('faiss_manager.load error=%s creating fresh', e); self.index=faiss.IndexFlatL2(self.dimension); self.metadata=[]
    def save(self):
        try: faiss.write_index(self.index, str(self.index_path)); self.meta_path.write_text(json.dumps(self.metadata, indent=2), encoding='utf-8')
        except OSError as e: log.error('faiss_manager.save error=%s', e)
    async def add_vectors(self, rows:list[dict], vectors:list[list[float]]):
        added=0; existing={m.get('chunk_hash') for m in self.metadata}
        for row, vec in zip(rows, vectors):
            if row.get('chunk_hash') in existing: continue
            if len(vec)!=self.index.d: raise ValueError(f'Vector dimension {len(vec)} does not match FAISS dimension {self.index.d}')
            self.index.add(np.array([vec], dtype='float32'))
            self.metadata.append({'chunk_id':row.get('chunk_id'),'doc_id':row.get('doc_id'),'chunk_hash':row.get('chunk_hash'),'active':bool(row.get('active',True))}); added+=1
        self.save(); return added
    async def search(self, vector:list[float], k:int=5):
        if not vector or self.index.ntotal==0: return []
        D,I=self.index.search(np.array([vector], dtype='float32'), k)
        out=[]
        for dist,idx in zip(D[0],I[0]):
            if idx<0 or idx>=len(self.metadata): continue
            meta=self.metadata[idx]
            if meta.get('active',True): out.append({'distance':float(dist), **meta})
        return out
