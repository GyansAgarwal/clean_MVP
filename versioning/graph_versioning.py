# File: versioning/graph_versioning.py
# Purpose: Store graph version metadata.
import config
from storage.excel_store import ExcelStore, now, new_id
class GraphVersioning:
    def __init__(self): self.store=ExcelStore(config.DATA_DIR/'workspace_metadata.xlsx')
    async def add_version(self, doc_id, seed_graph_id, confidence, status='ACTIVE'):
        vid=new_id('gv'); self.store.append('graph_versions',[{'version_id':vid,'doc_id':doc_id,'seed_graph_id':seed_graph_id,'confidence':confidence,'created_at':now(),'status':status}]); return vid
