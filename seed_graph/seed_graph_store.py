# File: seed_graph/seed_graph_store.py
# Purpose: Read seed graph sheets from Excel.
import config
from storage.excel_store import ExcelStore
class SeedGraphStore:
    def __init__(self): self.store=ExcelStore(config.DATA_DIR/'seed_graph_store.xlsx')
    def graphs(self): return self.store.read('seed_graphs')
    def nodes(self, seed_graph_id=None):
        df=self.store.read('seed_nodes'); return df[df.get('seed_graph_id','')==seed_graph_id] if seed_graph_id else df
    def relationships(self, seed_graph_id=None):
        df=self.store.read('seed_relationships'); return df[df.get('seed_graph_id','')==seed_graph_id] if seed_graph_id else df
    def paths(self, seed_graph_id=None):
        df=self.store.read('seed_traversal_paths'); return df[df.get('seed_graph_id','')==seed_graph_id] if seed_graph_id else df
