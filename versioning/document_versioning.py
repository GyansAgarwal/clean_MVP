# File: versioning/document_versioning.py
# Purpose: Classify documents as NEW, DUPLICATE, UPDATED_VERSION, or OLDER_VERSION.
from pathlib import Path
import logging, asyncio, json, numpy as np, re
from typing import List, Optional
from datetime import datetime
from packaging.version import Version as PkgVersion, InvalidVersion
import config
from storage.excel_store import ExcelStore, now, new_id
from versioning.hash_utils import file_hash as fh, text_hash as th, pdf_content_hash as pcfh
from rag.embedding_manager import EmbeddingManager
from graph.neo4j_manager import Neo4jManager
import pandas as pd # Import pandas for DataFrame operations

log=logging.getLogger(__name__)

class DocumentVersioning:
    def __init__(self):
        self.store = ExcelStore(config.DATA_DIR / 'workspace_metadata.xlsx')

    def _parse_filename_for_version_info(self, filename: str) -> dict:
        name_without_ext = Path(filename).stem
        
        # 1. Try to detect Semantic Versioning (vX.Y.Z or X.Y.Z)
        semantic_pattern = r"[_-]v?(\d+\.\d+\.\d+(?:-[a-zA-Z0-9.]+)?(?:\\+[a-zA-Z0-9.]+)?)"
        match = re.search(semantic_pattern, name_without_ext, re.IGNORECASE)
        if match:
            version_str = match.group(1)
            try:
                PkgVersion(version_str) # Validate if it's a valid semantic version
                # Remove version string from name_without_ext to get logical_document_name
                logical_document_name = re.sub(semantic_pattern, '', name_without_ext, flags=re.IGNORECASE).strip('_- ')
                if not logical_document_name:
                    logical_document_name = Path(filename).stem # Fallback if only version in name
                return {
                    'logical_document_name': logical_document_name,
                    'version_type': 'SEMANTIC',
                    'version_value': version_str
                }
            except InvalidVersion:
                log.warning(f"Invalid semantic version format found in filename: {version_str}")

        # 2. Try to detect Timestamp Versioning (YYYYMMDDhhmmss)
        timestamp_pattern = r"[_-](\d{14})" # e.g., 20231027143500
        match = re.search(timestamp_pattern, name_without_ext)
        if match:
            timestamp_str = match.group(1)
            try:
                datetime.strptime(timestamp_str, '%Y%m%d%H%M%S')
                # Remove timestamp string from name_without_ext to get logical_document_name
                logical_document_name = re.sub(timestamp_pattern, '', name_without_ext).strip('_- ')
                if not logical_document_name:
                    logical_document_name = Path(filename).stem
                return {
                    'logical_document_name': logical_document_name,
                    'version_type': 'TIMESTAMP',
                    'version_value': timestamp_str
                }
            except ValueError:
                log.warning(f"Invalid timestamp format found in filename: {timestamp_str}")

        # 3. Fallback: Simple Integer Versioning (e.g., v1, _2)
        simple_int_pattern = r"[_-]v?(\d+)$"
        match = re.search(simple_int_pattern, name_without_ext, re.IGNORECASE)
        if match:
            version_str = match.group(1)
            if version_str.isdigit():
                logical_document_name = re.sub(simple_int_pattern, '', name_without_ext, flags=re.IGNORECASE).strip('_- ')
                if not logical_document_name:
                    logical_document_name = Path(filename).stem
                return {
                    'logical_document_name': logical_document_name,
                    'version_type': 'SIMPLE_INT',
                    'version_value': version_str
                }

        # 4. Default: Infer logical name, assign initial simple integer version
        logical_document_name = name_without_ext.strip('_- ')
        return {
            'logical_document_name': logical_document_name,
            'version_type': 'INFERRED',
            'version_value': '1' # Will be incremented if multiple inferred versions exist
        }

    def _compare_versions(self, version1: dict, version2: dict) -> int:
        # Returns: 1 if version1 > version2, -1 if version1 < version2, 0 if equal
        type1 = version1['version_type']
        value1 = version1['version_value']
        type2 = version2['version_type']
        value2 = version2['version_value']

        # Prioritize Semantic, then Timestamp, then Simple Int
        type_priority = {'SEMANTIC': 3, 'TIMESTAMP': 2, 'SIMPLE_INT': 1, 'INFERRED': 1} # INFERRED treated as SIMPLE_INT for comparison
        
        if type_priority[type1] > type_priority[type2]: return 1
        if type_priority[type1] < type_priority[type2]: return -1

        # If types are same, compare values based on type
        if type1 == 'SEMANTIC':
            try:
                pkg_v1 = PkgVersion(value1)
                pkg_v2 = PkgVersion(value2)
                if pkg_v1 > pkg_v2: return 1
                if pkg_v1 < pkg_v2: return -1
                return 0
            except InvalidVersion:
                log.error(f"Invalid semantic version during comparison: {value1} or {value2}")
                return 0 # Treat as equal if invalid
        elif type1 == 'TIMESTAMP':
            try:
                dt_v1 = datetime.strptime(value1, '%Y%m%d%H%M%S')
                dt_v2 = datetime.strptime(value2, '%Y%m%d%H%M%S')
                if dt_v1 > dt_v2: return 1
                if dt_v1 < dt_v2: return -1
                return 0
            except ValueError:
                log.error(f"Invalid timestamp during comparison: {value1} or {value2}")
                return 0 # Treat as equal if invalid
        elif type1 == 'SIMPLE_INT' or type1 == 'INFERRED':
            try:
                int_v1 = int(value1)
                int_v2 = int(value2)
                if int_v1 > int_v2: return 1
                if int_v1 < int_v2: return -1
                return 0
            except ValueError:
                log.error(f"Invalid integer version during comparison: {value1} or {value2}")
                return 0 # Treat as equal if invalid
        return 0

    async def _find_by_content_hash(self, text_hash_val: str, pdf_content_hash_val: str = None) -> Optional[pd.Series]:
        docs = self.store.read('documents')
        if docs.empty:
            return None
        
        # Prioritize matching an ACTIVE document
        active_docs = docs[docs.get('lifecycle_status', '') == 'ACTIVE']
        
        if pdf_content_hash_val:
            match = active_docs[active_docs.get('pdf_content_hash', '') == pdf_content_hash_val]
            if not match.empty: 
                return match.iloc[-1]
        
        match = active_docs[active_docs.get('text_hash', '') == text_hash_val]
        if not match.empty: 
            return match.iloc[-1]
        
        # If no active match, check all docs
        if pdf_content_hash_val:
            match = docs[docs.get('pdf_content_hash', '') == pdf_content_hash_val]
            if not match.empty: 
                return match.iloc[-1]
        
        match = docs[docs.get('text_hash', '') == text_hash_val]
        if not match.empty: 
            return match.iloc[-1]
        
        return None

    async def _find_similar_content(self, current_text: str, current_pdf_content: str, current_doc_embedding_list: list[float]) -> Optional[pd.Series]:
        # Current document's embedding
        if not current_doc_embedding_list: return None
        current_doc_vec = np.array(current_doc_embedding_list).reshape(1, -1)

        docs_df = self.store.read('documents')
        if docs_df.empty: return None

        # Filter out documents without embeddings or inactive ones
        active_docs = docs_df[
            (docs_df['document_embedding'] != '') &
            (docs_df['lifecycle_status'] == 'ACTIVE')
        ].copy() # Use .copy() to avoid SettingWithCopyWarning

        if active_docs.empty: return None

        existing_embeddings = []
        doc_ids_to_compare = []

        for _, row in active_docs.iterrows():
            try:
                embedding_list = json.loads(row['document_embedding'])
                existing_embeddings.append(embedding_list)
                doc_ids_to_compare.append(row['doc_id'])
            except json.JSONDecodeError:
                log.warning(f"Could not decode embedding for doc_id {row['doc_id']}")
                continue

        if not existing_embeddings: return None

        existing_doc_vectors = np.array(existing_embeddings)

        # Calculate cosine similarity manually
        norm_current = np.linalg.norm(current_doc_vec)
        norm_existing = np.linalg.norm(existing_doc_vectors, axis=1)
        
        if norm_current == 0 or np.any(norm_existing == 0):
            log.warning("Zero norm detected in embeddings, skipping similarity calculation.")
            return None

        dot_product = np.dot(current_doc_vec, existing_doc_vectors.T)
        similarities = dot_product / (norm_current * norm_existing)
        
        max_similarity = -1
        most_similar_doc = None

        for i, sim in enumerate(similarities[0]):
            if sim > max_similarity and sim >= config.CONTENT_SIMILARITY_THRESHOLD:
                max_similarity = sim
                most_similar_doc = active_docs[active_docs['doc_id'] == doc_ids_to_compare[i]].iloc[-1]
        
        return most_similar_doc

    def _split_text_into_chunks(self, text: str, chunk_size: int, chunk_overlap: int) -> List[str]:
        # Custom recursive character text splitter (duplicate of ChunkManager for self-containment)
        def _split_recursively(text_segment: str, separators: list[str], chunk_size: int, chunk_overlap: int) -> list[str]:
            if not text_segment:
                return []

            if len(text_segment.split()) <= chunk_size: # Approximate word count
                return [text_segment]

            for separator in separators:
                if separator in text_segment:
                    parts = text_segment.split(separator)
                    recursed_chunks = []
                    for part in parts:
                        recursed_chunks.extend(_split_recursively(part.strip(), separators, chunk_size, chunk_overlap))
                    # Attempt to merge small chunks with overlap
                    merged_chunks = []
                    if recursed_chunks:
                        merged_chunks.append(recursed_chunks[0])
                        for i in range(1, len(recursed_chunks)):
                            last_chunk = merged_chunks[-1]
                            current_chunk = recursed_chunks[i]
                            # Simple merge if last chunk + overlap + current chunk is within size
                            potential_merge = last_chunk + separator + current_chunk
                            if len(potential_merge.split()) <= chunk_size:
                                merged_chunks[-1] = potential_merge
                            else:
                                merged_chunks.append(current_chunk)
                    return merged_chunks
            
            # If no suitable separator is found, do a simple word-based split
            words = text_segment.split()
            chunks = []
            step = max(1, chunk_size - chunk_overlap)
            for i in range(0, len(words), step):
                chunk = " ".join(words[i : i + chunk_size])
                chunks.append(chunk)
            return chunks

        separators = ["\n\n", "\n", ". ", "? ", "! ", " ", ""] # Ordered by preference
        return _split_recursively(text, separators, chunk_size, chunk_overlap)

    async def classify_upload(self, path: Path, text:str) -> dict:
        fhash = fh(path)
        txhash = th(text)
        pdf_chash = await pcfh(path) if Path(path).suffix.lower() == '.pdf' else ''
        file_name = path.name

        # Parse version info from filename
        version_info = self._parse_filename_for_version_info(file_name)
        logical_document_name = version_info['logical_document_name']
        version_type = version_info['version_type']
        version_value = version_info['version_value']

        current_doc_metadata = {
            'logical_document_name': logical_document_name,
            'version_type': version_type,
            'version_value': version_value
        }

        embedding_mgr = EmbeddingManager()
        text_for_embedding = pdf_chash if pdf_chash else text
        current_doc_embedding_list = []
        
        if text_for_embedding:
            chunks = self._split_text_into_chunks(text_for_embedding, config.CHUNK_SIZE, config.CHUNK_OVERLAP)
            if chunks:
                chunk_embeddings = await embedding_mgr.embed_texts(chunks)
                if chunk_embeddings:
                    current_doc_embedding_list = np.mean(chunk_embeddings, axis=0).tolist()
        
        current_doc_embedding_json = json.dumps(current_doc_embedding_list)

        try:
            # 1. Check for exact duplicate by content hash (regardless of filename or version)
            existing_doc_by_content = await self._find_by_content_hash(txhash, pdf_chash)
            if existing_doc_by_content is not None:
                # If it's an exact content hash match, now check embedding similarity for true duplication
                if existing_doc_by_content.get('lifecycle_status') == 'ACTIVE':
                    existing_doc_embedding_list = json.loads(existing_doc_by_content.get('document_embedding', '[]'))
                    if existing_doc_embedding_list and current_doc_embedding_list:
                        existing_doc_vec = np.array(existing_doc_embedding_list).reshape(1, -1)
                        current_doc_vec = np.array(current_doc_embedding_list).reshape(1, -1)

                        norm_current = np.linalg.norm(current_doc_vec)
                        norm_existing = np.linalg.norm(existing_doc_vec)

                        if norm_current > 0 and norm_existing > 0:
                            similarity = np.dot(current_doc_vec, existing_doc_vec.T)[0][0] / (norm_current * norm_existing)
                            
                            if similarity >= config.DUPLICATE_EMBEDDING_THRESHOLD:
                                return {
                                    'status': 'DUPLICATE',
                                    'doc_id': existing_doc_by_content.get('doc_id'),
                                    'logical_document_name': logical_document_name,
                                    'version_type': version_type,
                                    'version_value': version_value,
                                    'file_hash': fhash,
                                    'text_hash': txhash,
                                    'pdf_content_hash': pdf_chash,
                                    'document_embedding': existing_doc_by_content.get('document_embedding', '')
                                }
                    # If content hash matched but embedding is not a near-perfect match, or embedding was missing/invalid,
                    # treat as an UPDATED_VERSION, allowing chunk-level changes to be processed.
                    # This falls through to the versioning logic below.
                # If it's an exact content duplicate but the existing one is NOT ACTIVE (e.g., SUPERSEDED, HISTORICAL)
                # We treat this as a new upload of potentially older content, or a re-upload of a historical version.
                # For simplicity in MVP, we might still process it as a new version if not ACTIVE,
                # but if we want strict content-deduplication even for inactive, this logic needs adjustment.
                # For now, if content exists but is not active, we proceed to check for content similarity / naming for versioning.




            # 2. Find all existing documents belonging to the same logical_document_name
            docs_df = self.store.read('documents')
            
            # Ensure 'logical_document_name' column exists, if not, create it for filtering
            if 'logical_document_name' not in docs_df.columns:
                docs_df['logical_document_name'] = docs_df['file_name'].apply(lambda x: self._parse_filename_for_version_info(x)['logical_document_name'])

            # Filter documents by logical_document_name
            related_docs = docs_df[docs_df.get('logical_document_name', '') == logical_document_name]

            # If there are related documents, determine the latest version
            if not related_docs.empty:
                latest_known_version_doc = None
                for _, doc_row in related_docs.iterrows():
                    doc_version_info = {
                        'version_type': doc_row.get('version_type', 'INFERRED'), # Default if old schema
                        'version_value': doc_row.get('version_value', str(doc_row.get('version', '1'))) # Default if old schema
                    }
                    if latest_known_version_doc is None or self._compare_versions(doc_version_info, {'version_type': latest_known_version_doc.get('version_type', 'INFERRED'), 'version_value': latest_known_version_doc.get('version_value', str(latest_known_version_doc.get('version', '1')))}) > 0:
                        latest_known_version_doc = doc_row

                # Compare current upload with the latest known version
                if latest_known_version_doc:
                    latest_doc_version_info = {
                        'version_type': latest_known_version_doc.get('version_type', 'INFERRED'),
                        'version_value': latest_known_version_doc.get('version_value', str(latest_known_version_doc.get('version', '1')))
                    }
                    comparison_result = self._compare_versions(current_doc_metadata, latest_doc_version_info)
                    
                    if comparison_result > 0: # Current document is newer
                        return {
                            'status': 'UPDATED_VERSION',
                            'doc_id': new_id('doc'),
                            'logical_document_name': logical_document_name,
                            'version_type': version_type,
                            'version_value': version_value,
                            'file_hash': fhash,
                            'text_hash': txhash,
                            'pdf_content_hash': pdf_chash,
                            'parent_doc_id': latest_known_version_doc.get('doc_id'),
                            'document_embedding': current_doc_embedding_json
                        }
                    elif comparison_result < 0: # Current document is older
                        return {
                            'status': 'OLDER_VERSION',
                            'doc_id': new_id('doc'),
                            'logical_document_name': logical_document_name,
                            'version_type': version_type,
                            'version_value': version_value,
                            'file_hash': fhash,
                            'text_hash': txhash,
                            'pdf_content_hash': pdf_chash,
                            'parent_doc_id': None, # No direct parent in this scenario, just a historical version
                            'document_embedding': current_doc_embedding_json
                        }
                    else: # Versions are equal, could be re-upload of same version or same content
                        # If content hashes are identical to an active document of the same version, treat as duplicate
                        active_same_version = related_docs[
                            (related_docs['lifecycle_status'] == 'ACTIVE') &
                            (related_docs['version_type'] == version_type) &
                            (related_docs['version_value'] == version_value)
                        ]
                        if not active_same_version.empty:
                            for _, row in active_same_version.iterrows():
                                if (row.get('text_hash') == txhash and txhash != '') or \
                                   (row.get('pdf_content_hash') == pdf_chash and pdf_chash != ''):
                                    return {
                                        'status': 'DUPLICATE',
                                        'doc_id': row.get('doc_id'),
                                        'logical_document_name': logical_document_name,
                                        'version_type': version_type,
                                        'version_value': version_value,
                                        'file_hash': fhash,
                                        'text_hash': txhash,
                                        'pdf_content_hash': pdf_chash,
                                        'document_embedding': row.get('document_embedding', '')
                                    }
                        # If same logical name and version but content differs, it's a new upload that should supersede.
                        # This scenario should be rare if versioning is done correctly and content hashing is robust.
                        # For simplicity, if content is different but versions are same, we treat it as an update.
                        return {
                            'status': 'UPDATED_VERSION', # Treat as update to override existing
                            'doc_id': new_id('doc'),
                            'logical_document_name': logical_document_name,
                            'version_type': version_type,
                            'version_value': version_value,
                            'file_hash': fhash,
                            'text_hash': txhash,
                            'pdf_content_hash': pdf_chash,
                            'parent_doc_id': latest_known_version_doc.get('doc_id'),
                            'document_embedding': current_doc_embedding_json
                        }

            # 3. If no content-based match and no related documents, it's a NEW document
            return {
                'status': 'NEW',
                'doc_id': new_id('doc'),
                'logical_document_name': logical_document_name,
                'version_type': version_type,
                'version_value': version_value,
                'file_hash': fhash,
                'text_hash': txhash,
                'pdf_content_hash': pdf_chash,
                'document_embedding': current_doc_embedding_json
            }
        except (KeyError, IndexError, ValueError, Exception) as e:
            log.error('document_versioning.classify_upload name=%s error=%s', file_name, e, exc_info=True)
            return {
                'status': 'NEW',
                'doc_id': new_id('doc'),
                'logical_document_name': logical_document_name,
                'version_type': 'INFERRED',
                'version_value': '1',
                'file_hash': fhash,
                'text_hash': txhash,
                'pdf_content_hash': pdf_chash,
                'document_embedding': ''
            }

    async def upsert_document(self, info: dict, file_name: str, domain: str = '', seed_graph_id: str = ''):
        if info.get('status') == 'DUPLICATE':
            return info.get('doc_id')

        docs_df = self.store.read('documents')
        current_doc_id = info.get('doc_id')
        logical_document_name = info.get('logical_document_name')

        if info.get('status') == 'UPDATED_VERSION':
            # Mark the previous ACTIVE version for this logical document as SUPERSEDED
            if not docs_df.empty and logical_document_name:
                active_previous_versions = docs_df[
                    (docs_df['logical_document_name'] == logical_document_name) &
                    (docs_df['lifecycle_status'] == 'ACTIVE')
                ]
                for _, row_to_update in active_previous_versions.iterrows():
                    idx_to_update = docs_df[docs_df['doc_id'] == row_to_update['doc_id']].index
                    if not idx_to_update.empty:
                        docs_df.loc[idx_to_update[0], 'lifecycle_status'] = 'SUPERSEDED'
                        docs_df.loc[idx_to_update[0], 'updated_at'] = now()
                        # Deactivate graph elements associated with the previous document version
                        neo4j_mgr = Neo4jManager()
                        await neo4j_mgr.deactivate_graph_elements(row_to_update['doc_id'])
                        await neo4j_mgr.close()
            
            # The new document will be ACTIVE
            new_lifecycle_status = 'ACTIVE'
            parent_doc_id_to_store = info.get('parent_doc_id')

        elif info.get('status') == 'OLDER_VERSION':
            # This document is older than an existing ACTIVE one, so it's HISTORICAL
            new_lifecycle_status = 'HISTORICAL'
            parent_doc_id_to_store = None # No direct parent in this version context

        else: # 'NEW' status
            new_lifecycle_status = 'ACTIVE'
            parent_doc_id_to_store = None


        # Append the new document (or updated version) with full metadata
        new_doc_entry = {
            'doc_id': current_doc_id,
            'file_name': file_name,
            'file_hash': info.get('file_hash'),
            'text_hash': info.get('text_hash'),
            'pdf_content_hash': info.get('pdf_content_hash'),
            'document_embedding': info.get('document_embedding', ''),
            'status': info.get('status'), # Classification status (NEW, UPDATED_VERSION, OLDER_VERSION)
            'lifecycle_status': new_lifecycle_status, # Actual state for system use (ACTIVE, SUPERSEDED, HISTORICAL)
            'domain': domain,
            'seed_graph_id': seed_graph_id,
            'logical_document_name': logical_document_name,
            'version_type': info.get('version_type'),
            'version_value': info.get('version_value'),
            'parent_doc_id': parent_doc_id_to_store,
            'created_at': now(),
            'updated_at': now()
        }
        
        # Append new document
        self.store.append('documents', [new_doc_entry])

        return current_doc_id
