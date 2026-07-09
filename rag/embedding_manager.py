# File: rag/embedding_manager.py
# Purpose: Async OpenAI/Azure OpenAI embedding client with dimension validation.
import logging, asyncio
from openai import AsyncOpenAI, AsyncAzureOpenAI
import config
log=logging.getLogger(__name__)
class EmbeddingManager:
    def __init__(self):
        if not config.OPENAI_API_KEY: raise ValueError('OPENAI_API_KEY missing in .env')
        self.model=config.OPENAI_EMBEDDING_MODEL; self.dimension=config.EMBEDDING_DIMENSION
        if config.OPENAI_API_BASE and config.OPENAI_API_VERSION:
            self.client=AsyncAzureOpenAI(api_key=config.OPENAI_API_KEY, azure_endpoint=config.OPENAI_API_BASE, api_version=config.OPENAI_API_VERSION)
        else:
            self.client=AsyncOpenAI(api_key=config.OPENAI_API_KEY)
    async def embed_texts(self, texts:list[str])->list[list[float]]:
        clean=[t for t in texts if (t or '').strip()]
        if not clean: return []
        try:
            res=await self.client.embeddings.create(model=self.model, input=clean)
            vectors=[d.embedding for d in res.data]
            for v in vectors:
                if len(v)!=self.dimension: raise ValueError(f'Embedding dimension mismatch: got {len(v)}, expected {self.dimension}')
            return vectors
        except Exception as e:
            log.error('embedding_manager.embed_texts count=%s error=%s', len(clean), e); raise
    async def embed_query(self, text:str):
        vs=await self.embed_texts([text]); return vs[0] if vs else []
