# File: main.py
# Purpose: End-to-end async SeedGraph-Aligned Incremental GraphRAG pipeline.
import asyncio, logging, config
from pathlib import Path
from datetime import datetime # Added datetime import
from storage.workspace_manager import WorkspaceManager
from seed_graph.seed_auto_loader import ensure_seed_graphs
from loaders.document_parser import parse_document
from versioning.document_versioning import DocumentVersioning
from versioning.chunk_manager import ChunkManager
from rag.lightrag_manager import LightRAGAdapter
from graph.domain_detector import DomainDetector
from seed_graph.seed_selector import SeedSelector
from graph.graph_alignment import GraphAlignment
from graph.graph_validator import GraphValidator
from graph.neo4j_manager import Neo4jManager
from graph.graph_visualizer import GraphVisualizer
from storage.knowledge_store import KnowledgeStore
from versioning.graph_versioning import GraphVersioning
log=logging.getLogger(__name__)

wm = WorkspaceManager() # Initialize once

async def process_file(path:Path):
    await ensure_seed_graphs()
async def process_file(path:Path):
    WorkspaceManager(); await ensure_seed_graphs()
    if not path.exists():
        log.error("Main: Document path does not exist: %s", path)
        return {'doc_id':'', 'upload_status':{'status':'REJECTED', 'reason':'File not found'}}

    file_size_mb = path.stat().st_size / (1024 * 1024)
    log.info("Main: Processing document: %s (Size: %.2f MB, Last modified: %s)", path.name, file_size_mb, datetime.fromtimestamp(path.stat().st_mtime))

    if file_size_mb > config.MAX_UPLOAD_FILE_SIZE_MB:
        log.error('Main: File size %.2f MB exceeds maximum allowed: %s MB', file_size_mb, config.MAX_UPLOAD_FILE_SIZE_MB)
        return {'doc_id':'', 'upload_status':{'status':'REJECTED', 'reason':'File too large'}}
    
    text = ""
    try:
        text = await parse_document(path)
        if not text:
            log.error("Main: Document parser returned empty text for path: %s", path)
            return {'doc_id':'', 'upload_status':{'status':'FAILED', 'reason':'Empty text after parsing'}}
    except Exception as e:
        log.error("Main: Error parsing document %s: %s", path, e, exc_info=True)
        return {'doc_id':'', 'upload_status':{'status':'FAILED', 'reason':f'Parsing error: {e}'}}

    log.info("Main: Text length after parsing: %d", len(text))
    log.info("Main: Text sample after parsing: %s", repr(text[:500]))

    dv=DocumentVersioning(); info=await dv.classify_upload(path,text); doc_id=info.get('doc_id') or __import__('uuid').uuid4().hex # Ensure doc_id is never empty
    logging.info("Main: Document ID for visualization: %s", doc_id) # Add logging for doc_id
    if info.get('status')!='DUPLICATE': await dv.upsert_document(info, Path(path).name)
    chunks, chunk_summary=await ChunkManager().classify_chunks(doc_id, text, parent_doc_id=info.get('parent_doc_id'))
    logging.info("Main: Number of chunks generated: %d", len(chunks))
    logging.info("Main: Chunk summary: %s", chunk_summary)

    process_text='\n'.join(c.get('text','') for c in chunks if c.get('status')!='UNCHANGED' and c.get('active',True)) or text[:9000]
    log.info("Main: Processed text length for extraction: %d", len(process_text))
    if process_text:
        log.info("Main: Processed text sample for extraction: %s", repr(process_text[:500]))
        if chunks:
            log.info("Main: First chunk preview: %s", repr(chunks[0].get('text', '')[:500]))
    else:
        log.warning("Main: Processed text is empty, skipping extraction.")
        return {'doc_id':doc_id,'upload_status':info,'chunk_summary':chunk_summary,'domain_scores':{},'seed_selection':{},'alignment_summary':{'mapped':0,'queued':0},'validation_summary':'Skipped due to empty text','validation_details':{'valid':False,'errors':['Empty processed text']},'neo4j_sync_status':'Skipped','neo4j_details':{},'graph_json':'','graph_html':'','graph':{}}

    extracted=await LightRAGAdapter().extract(process_text)
    scores=await DomainDetector().detect(doc_id,text,extracted)
    selection=await SeedSelector().select(scores, extracted_data=extracted); seed_id=selection.get('seed_graph_id','')
    aligned=await GraphAlignment().align(extracted, seed_id, doc_id) if seed_id else extracted
    validation=await GraphValidator().validate(aligned, seed_id) if seed_id else {'valid':False,'errors':['No seed selected']}
    logging.info("Main: Seed ID: %s, Validation Result: %s", seed_id, validation) # Added logging
    # Log a sample of aligned entities and relationships before visualization
    logging.info("Main: Aligned Graph - Entities sample: %s", aligned.get('entities', [])[:5])
    logging.info("Main: Aligned Graph - Relationships sample: %s", aligned.get('relationships', [])[:5])
    mgr=Neo4jManager(); neo=await mgr.sync_graph(aligned,doc_id); await mgr.close()
    neo4j_sync_status = "✅ Synced" if neo.get('status') == 'SYNCED' else f"❌ Sync Failed: {neo.get('error','')}"
    validation_status = "✅ Validated" if validation.get('valid') else f"⚠ Validation Warning: {', '.join(validation.get('errors',[]))}"
    graph_path=await KnowledgeStore().save_graph(doc_id, aligned)
    html=await GraphVisualizer().render(aligned, f'{doc_id}_graph.html')
    await GraphVersioning().add_version(doc_id, seed_id, selection.get('selection_type',''))
    return {'doc_id':doc_id,'upload_status':info,'chunk_summary':chunk_summary,'domain_scores':scores,'seed_selection':selection,'alignment_summary':{'mapped':len(aligned.get('mappings',[])),'queued':len(aligned.get('queued',[]))},'validation_summary':validation_status,'validation_details':validation,'neo4j_sync_status':neo4j_sync_status,'neo4j_details':neo,'graph_json':str(graph_path),'graph_html':str(html),'graph':aligned}
if __name__=='__main__':
    import sys
    if len(sys.argv)<2: print('Usage: python main.py <file.pdf|txt>')
    else: print(asyncio.run(process_file(Path(sys.argv[1]))))
