# File: storage/knowledge_store.py
# Purpose: JSON knowledge graph persistence.
import json, logging
import config
log=logging.getLogger(__name__)
class KnowledgeStore:
    async def save_graph(self, doc_id:str, graph:dict):
        p=config.WORKSPACE_DIR/'graphs'/f'{doc_id}.json'; p.parent.mkdir(parents=True, exist_ok=True)
        try: p.write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding='utf-8'); return p
        except OSError as e: log.error('knowledge_store.save_graph doc=%s error=%s', doc_id, e); return p
    async def load_graph(self, doc_id:str):
        p=config.WORKSPACE_DIR/'graphs'/f'{doc_id}.json'
        try: return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'entities':[],'relationships':[]}
        except (OSError, json.JSONDecodeError) as e: log.error('knowledge_store.load_graph doc=%s error=%s', doc_id, e); return {'entities':[],'relationships':[]}
