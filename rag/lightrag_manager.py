# File: rag/lightrag_manager.py
# Purpose: Single adapter wrapping LightRAG-style extraction and graph-aware retrieval.
import json, re, logging
from openai import AsyncOpenAI, AsyncAzureOpenAI
import config
log=logging.getLogger(__name__)
class LightRAGAdapter:
    def __init__(self):
        self.has_lightrag=False
        try: import lightrag; self.has_lightrag=True
        except ImportError: self.has_lightrag=False
        self.client=AsyncAzureOpenAI(api_key=config.OPENAI_API_KEY, azure_endpoint=config.OPENAI_API_BASE, api_version=config.OPENAI_API_VERSION) if config.OPENAI_API_BASE and config.OPENAI_API_VERSION else AsyncOpenAI(api_key=config.OPENAI_API_KEY)
    async def extract(self, text:str)->dict:
        prompt="""You are an expert graph data modeler. Your task is to extract a comprehensive and dense graph of entities and their relationships from the provided text. Focus on identifying key concepts, people, organizations, locations, events, and any other relevant entities. For relationships, identify how these entities are connected, including actions, associations, hierarchies, and properties.

Output the entities and relationships strictly in JSON format. Ensure all entities are linked by at least one relationship where possible. Be exhaustive.

Strict JSON format:
{
  "entities": [
    {"name": "", "type": ""},
    {"name": "", "type": ""},
    {"name": "", "type": ""}
  ],
  "relationships": [
    {"source": "", "target": "", "type": ""},
    {"source": "", "target": "", "type": ""}
  ]
}

Text:
""" + (text or '')[:9000]
        try:
            r=await self.client.chat.completions.create(model=config.OPENAI_CHAT_MODEL, messages=[{'role':'user','content':prompt}], response_format={'type':'json_object'})
            content=r.choices[0].message.content or '{}'
            log.info('LightRAGAdapter.extract raw LLM response: %s', content) # Added logging
            data=json.loads(content)
            log.info('LightRAGAdapter.extract parsed data: entities=%d, relationships=%d', len(data.get('entities',[])), len(data.get('relationships',[]))) # Added logging
            return {'entities':data.get('entities',[]) if isinstance(data.get('entities',[]),list) else [], 'relationships':data.get('relationships',[]) if isinstance(data.get('relationships',[]),list) else []}
        except (json.JSONDecodeError, AttributeError, TypeError, Exception) as e:
            log.error('lightrag_manager.extract len=%s error=%s', len(text or ''), e); return {'entities':[],'relationships':[]}
    async def query(self, question:str, context:str='')->str:
        try:
            r=await self.client.chat.completions.create(model=config.OPENAI_CHAT_MODEL, messages=[{'role':'user','content':context+'\n'+question}])
            return r.choices[0].message.content or ''
        except Exception as e: log.error('lightrag_manager.query error=%s', e); return ''
