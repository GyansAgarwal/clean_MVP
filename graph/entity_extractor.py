# File: graph/entity_extractor.py
# Purpose: Entity extraction facade over LightRAG adapter.
from rag.lightrag_manager import LightRAGAdapter
class EntityExtractor:
    def __init__(self): self.adapter=LightRAGAdapter()
    async def extract(self, text:str): return (await self.adapter.extract(text)).get('entities',[])
