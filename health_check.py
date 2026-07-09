# File: health_check.py
# Purpose: Validate environment, Excel schemas, workspace, FAISS, LightRAG, APIs, Neo4j.
import sys, asyncio, os
from pathlib import Path
import config
from storage.excel_store import SCHEMAS, ExcelStore
from storage.workspace_manager import WorkspaceManager
async def main():
    fails=0
    def p(status,msg):
        nonlocal fails
        print(f'{status}: {msg}')
        if status=='FAIL': fails+=1
    env=config.PROJECT_ROOT/'.env'; required=['OPENAI_API_KEY','OPENAI_EMBEDDING_MODEL','OPENAI_CHAT_MODEL','EMBEDDING_DIMENSION','NEO4J_URI','NEO4J_USER','NEO4J_PASSWORD']
    vals={k:getattr(config,k,'') for k in required}
    p('PASS' if env.exists() and all(vals.values()) else 'FAIL', '.env exists and has all required keys')
    try:
        from graph.neo4j_manager import Neo4jManager
        m=Neo4jManager(); ok=await m.ping(); await m.close(); p('PASS' if ok else 'FAIL','Neo4j connection async ping')
    except Exception as e: p('FAIL',f'Neo4j connection: {e}')
    try:
        from rag.embedding_manager import EmbeddingManager
        v=await EmbeddingManager().embed_query('health check'); p('PASS' if v else 'FAIL','Azure/OpenAI embedding API reachable')
    except Exception as e: p('FAIL',f'Embedding API reachable: {e}')
    for file, sheets in SCHEMAS.items():
        store=ExcelStore(config.DATA_DIR/file)
        p('PASS' if (config.DATA_DIR/file).exists() else 'FAIL', f'{file} exists')
        for sh, cols in sheets.items():
            df=store.read(sh); p('PASS' if set(cols).issubset(df.columns) else 'FAIL', f'{file}:{sh} required columns exist')
    wm=WorkspaceManager(); p('PASS' if all(d.exists() for d in [wm.documents,wm.graphs,wm.indexes,wm.visualizations,wm.reports]) else 'FAIL','workspace/ subdirs exist')
    try:
        from rag.faiss_manager import FAISSManager
        fm=FAISSManager(); p('PASS' if fm.index is not None else 'FAIL','FAISS index exists OR can be created fresh'); p('PASS' if fm.index.d==config.EMBEDDING_DIMENSION else 'FAIL','FAISS metadata dimension matches config embedding_dimension')
    except Exception as e: p('FAIL',f'FAISS check: {e}')
    try: import lightrag; p('PASS','LightRAG import succeeds')
    except ImportError: p('WARN','LightRAG import failed; adapter fallback still uses LLM JSON extraction')
    try:
        sg=ExcelStore(config.DATA_DIR/'seed_graph_store.xlsx').read('seed_graphs'); p('PASS' if any(sg.get('status','').astype(str).str.upper()=='ACTIVE') else 'FAIL','At least one ACTIVE seed graph exists')
    except Exception as e: p('FAIL',f'Active seed graph check: {e}')
    test=wm.documents/'.write_test';
    try: test.write_text('ok'); test.unlink(); p('PASS','workspace upload folder writable by Streamlit')
    except OSError as e: p('FAIL',f'workspace upload folder writable: {e}')
    sys.exit(1 if fails else 0)
if __name__=='__main__': asyncio.run(main())
