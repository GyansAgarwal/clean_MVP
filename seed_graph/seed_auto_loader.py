# File: seed_graph/seed_auto_loader.py
# Purpose: Ensure seed graph workbook exists and is populated.
from pathlib import Path
import config
from seed_graph.seed_graph_creator import create_seed_graph_store
async def ensure_seed_graphs():
    p=config.DATA_DIR/'seed_graph_store.xlsx'
    if not p.exists(): await create_seed_graph_store()
    return p
