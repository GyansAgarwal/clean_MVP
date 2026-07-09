# File: streamlit_app.py
# Purpose: Streamlit UI for idempotent SeedGraph-Aligned Incremental GraphRAG MVP.
import streamlit as st, asyncio, pandas as pd
from pathlib import Path
import config # Import config for WORKSPACE_DIR
from storage.workspace_manager import WorkspaceManager
from storage.excel_store import ExcelStore # Import ExcelStore
from main import process_file
from graph.graph_qa import GraphQA
import logging # Import logging
import streamlit.components.v1 as components # Added for components.html
import tempfile, os

import streamlit as st, asyncio, pandas as pd
from pathlib import Path
import config # Import config for WORKSPACE_DIR
from storage.workspace_manager import WorkspaceManager
from storage.excel_store import ExcelStore # Import ExcelStore
from main import process_file
from graph.graph_qa import GraphQA
import logging # Import logging
import streamlit.components.v1 as components # Added for components.html
import tempfile, os

# Assuming wm is initialized once globally in main or passed from main
# For Streamlit, it's better to initialize here if it's used directly
wm = WorkspaceManager()

st.set_page_config(page_title='SeedGraph-Aligned Incremental GraphRAG MVP', layout='wide')
st.title('SeedGraph-Aligned Incremental GraphRAG MVP')
if 'stage' not in st.session_state: st.session_state.stage='UPLOAD'
if 'result' not in st.session_state: st.session_state.result=None
st.info(
    "**Tip for Document Versioning:**\n"
    "To ensure that your latest document version is always used for graph generation and queries, "

    "please follow a consistent naming convention when uploading updated files.\n\n"
    "**Recommendations:**\n"
    "1.  **Consistent Base Name:** Use the same core name for all versions of a document (e.g., 'Project_Report').\n"
    "2.  **Version Identifiers:** Append a version number or timestamp to the base name:\n"
    "    *   **Semantic Versioning:** `[BaseName]_vMAJOR.MINOR.PATCH` (e.g., `Project_Report_v1.0.0.pdf`).\n"
    "    *   **Date/Time Stamp:** `[BaseName]_YYYYMMDDhhmmss` (e.g., `Project_Report_20231027143500.docx`).\n\n"
    "If versioning is unclear, the system will attempt to infer the latest version, but explicit metadata in the filename is preferred for accuracy."
)

excel_store = ExcelStore(config.DATA_DIR / 'workspace_metadata.xlsx')
up=st.file_uploader('Upload PDF/TXT/MD', type=['pdf','txt','md','csv'])

if up:
    st.write(f"Uploaded file: **{up.name}** (Size: {up.size / (1024 * 1024):.2f} MB)")
    try:
        # Save the uploaded file
        path = wm.save_upload(up.name, up.getvalue())
        st.session_state.stage = 'SAVED'
        st.success(f'Successfully saved uploaded file to: **{path}**')
        st.write(f"Saved file size: {path.stat().st_size / (1024 * 1024):.2f} MB")
        
        # Validate if the path exists after saving
        if not path.exists():
            st.error(f"Error: Saved file path does not exist: {path}. Aborting processing.")
            st.stop()

        if st.button('Process document', key='process_button'):
            bar=st.progress(0, text='Starting pipeline')
            for i,msg in enumerate(['Parsing/versioning','Chunk delta','Extraction','Domain detection','Seed selection','Alignment/validation','Neo4j/visualization'],1): bar.progress(i/7, text=msg)
            
            st.session_state.result=asyncio.run(process_file(path))
            st.session_state.stage='DONE'; bar.progress(1.0, text='Done')
    except Exception as e:
        st.error(f"File upload failed: {e}")
        st.session_state.stage = 'UPLOAD_FAILED'
        st.stop() # Stop further execution if upload fails

res=st.session_state.result
if res:
    st.subheader('Upload Status'); st.json(res.get('upload_status'))
    st.subheader('Chunk Delta Summary'); st.json(res.get('chunk_summary'))
    st.subheader('Domain Detection Result'); st.dataframe(res.get('domain_scores',[]))
    st.subheader('Seed Selection Result'); st.json(res.get('seed_selection'))
    st.subheader('Graph Alignment Summary'); st.json(res.get('alignment_summary'))
    st.subheader('Validation Status')
    st.write(res.get('validation_summary', 'No validation summary available.'))
    st.json(res.get('validation_details', {}))

    st.subheader('Neo4j Sync Status')
    st.write(res.get('neo4j_sync_status', 'No Neo4j sync status available.'))
    st.json(res.get('neo4j_details', {}))
    st.subheader('Graph Visualisation')
    html_path=Path(res.get('graph_html',''))
    
    # Fix 7: Logging
    html_exists = html_path.exists()
    html_size = html_path.stat().st_size if html_exists else 0
    logging.info("Streamlit: graph_html path=%s, exists=%s, size=%s bytes", html_path, html_exists, html_size)
    
    if html_exists:
        html_content = html_path.read_text(encoding='utf-8')
        if not html_content.strip():
            logging.warning("Streamlit: graph_html content is empty.")
            st.warning("Graph visualization HTML is empty or malformed.")
        else:
            st.components.v1.html(
                html_content,
                height=700,
                scrolling=True
            )
            # Add a download button for debugging
            st.download_button(
                label="Download Graph HTML",
                data=html_content,
                file_name=html_path.name,
                mime="text/html"
            )
    else:
        logging.warning("Streamlit: graph_html path does not exist.")
        st.warning("Graph visualization file not found.")

    st.subheader('Graph Statistics')
    graph_data = res.get('graph', {})
    logging.info("Streamlit: Graph data for statistics: Entities=%d, Relationships=%d", len(graph_data.get('entities', [])), len(graph_data.get('relationships', [])))
    num_nodes = len(graph_data.get('entities', []))
    num_edges = len(graph_data.get('relationships', []))
    st.write(f"Number of Nodes: {num_nodes}")
    st.write(f"Number of Edges: {num_edges}")
    st.subheader('Graph QA')
    q=st.text_input('Ask a question over the graph')
    if q and st.button('Ask'):
        ans=asyncio.run(GraphQA().answer(q, res.get('graph',{}))); st.write(ans)

    if st.button('Upload Another File'):
        st.session_state.stage = 'UPLOAD'
        st.session_state.result = None
        st.rerun()

    st.subheader('Document and Chunk Logger')
    docs_df = excel_store.read('documents')
    if not docs_df.empty:
        st.write('### Documents')
        # Display version_type and version_value instead of version
        st.dataframe(docs_df[['doc_id', 'file_name', 'logical_document_name', 'version_type', 'version_value', 'lifecycle_status', 'created_at', 'updated_at']])
    
    chunks_df = excel_store.read('chunks')
    if not chunks_df.empty:
        st.write('### Chunks')
        for index, row in chunks_df.iterrows():
            with st.expander(f"Chunk ID: {row['chunk_id']} (Doc ID: {row['doc_id']}, Index: {row['chunk_index']})"):
                st.json(row.to_dict())
                st.code(row['text'], language='plaintext')