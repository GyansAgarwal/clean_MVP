# File: rag/rag_utils.py
# Purpose: Retrieval helper combining embeddings and FAISS.
from rag.embedding_manager import EmbeddingManager
from rag.faiss_manager import FAISSManager
class RAGUtils:
    def __init__(self): self.emb=EmbeddingManager(); self.faiss=FAISSManager()
    async def retrieve(self, query:str, k:int=5):
        vec=await self.emb.embed_query(query)
        return await self.faiss.search(vec,k)
