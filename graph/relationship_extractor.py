# File: graph/relationship_extractor.py
# Purpose: Relationship extraction facade over LightRAG adapter.
from rag.lightrag_manager import LightRAGAdapter
class RelationshipExtractor:
    def __init__(self): self.adapter=LightRAGAdapter()
    async def extract(self, text:str): return (await self.adapter.extract(text)).get('relationships',[])
