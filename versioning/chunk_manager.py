# File: versioning/chunk_manager.py
# Purpose: Chunk text and compute incremental chunk deltas.
import logging, json, numpy as np, asyncio
import config
import pandas as pd
from storage.excel_store import ExcelStore, now, new_id
from versioning.hash_utils import chunk_hash
from rag.embedding_manager import EmbeddingManager
log=logging.getLogger(__name__)
class ChunkManager:
    def __init__(self): self.store=ExcelStore(config.DATA_DIR/'workspace_metadata.xlsx'); self.embedding_mgr=EmbeddingManager()
    def split_text(self, text: str) -> list[str]:
        # Custom recursive character text splitter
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
        return _split_recursively(text, separators, config.CHUNK_SIZE, config.CHUNK_OVERLAP)
    async def classify_chunks(self, doc_id: str, text: str, parent_doc_id: str = None):
        new_chunks_text = self.split_text(text)
        current_time = now()
        
        all_existing_chunks = self.store.read('chunks')
        previous_active_chunks_df = all_existing_chunks[
            (all_existing_chunks['doc_id'] == parent_doc_id) & 
            (all_existing_chunks['active'] == 'True') # Ensure we only compare with active chunks from the parent
        ] if parent_doc_id else pd.DataFrame(columns=self.store.schemas.get('chunks', []))

        # Prepare for efficient lookup of previous chunks
        previous_hash_to_chunk_data = {}
        previous_embeddings_list = []
        previous_chunk_ids_list = []
        previous_chunk_id_to_data = {} # To mark matched chunks
        
        for _, row in previous_active_chunks_df.iterrows():
            previous_hash_to_chunk_data[row['chunk_hash']] = row
            try:
                embedding = json.loads(row['chunk_embedding'])
                previous_embeddings_list.append(np.array(embedding))
                previous_chunk_ids_list.append(row['chunk_id'])
                previous_chunk_id_to_data[row['chunk_id']] = {'matched': False, 'data': row}
            except (json.JSONDecodeError, ValueError) as e:
                log.warning(f"Failed to decode chunk embedding for chunk_id {row['chunk_id']}: {e}")

        # Convert to numpy array for cosine similarity if not empty
        previous_embedding_vectors = np.array(previous_embeddings_list) if previous_embeddings_list else np.array([])

        classified_rows = []
        summary = {'UNCHANGED': 0, 'ADDED': 0, 'MODIFIED': 0, 'REMOVED': 0}

        for idx, chunk_text in enumerate(new_chunks_text):
            new_chunk_hash = chunk_hash(chunk_text)
            new_chunk_embedding_list = await self.embedding_mgr.embed_query(chunk_text)
            new_chunk_embedding_json = json.dumps(new_chunk_embedding_list)
            new_chunk_vec = np.array(new_chunk_embedding_list).reshape(1, -1)

            status = 'ADDED'
            assigned_chunk_id = new_id('chunk')
            assigned_embedding_status = 'PENDING'
            assigned_graph_status = 'PENDING'
            
            matched_prev_chunk_data = None
            
            # 1. Check for Exact Hash Match (UNCHANGED)
            if new_chunk_hash in previous_hash_to_chunk_data:
                matched_prev_chunk_data = previous_hash_to_chunk_data[new_chunk_hash]
                status = 'UNCHANGED'
                assigned_chunk_id = matched_prev_chunk_data['chunk_id']
                assigned_embedding_status = 'SKIPPED'
                assigned_graph_status = 'SKIPPED'
                previous_chunk_id_to_data[assigned_chunk_id]['matched'] = True
            elif previous_embedding_vectors.size > 0:
                # 2. Check for Semantic Similarity Match (MODIFIED)
                norm_new = np.linalg.norm(new_chunk_vec)
                norm_previous_active = np.linalg.norm(previous_embedding_vectors, axis=1)

                if norm_new > 0 and np.any(norm_previous_active > 0):
                    dot_product = np.dot(new_chunk_vec, previous_embedding_vectors.T)
                    similarities = dot_product / (norm_new * norm_previous_active)
                    
                    best_sim_score = -1
                    best_sim_idx = -1

                    for i, sim in enumerate(similarities[0]):
                        # Only consider unmatched previous chunks
                        prev_chunk_id_for_sim = previous_chunk_ids_list[i]
                        if not previous_chunk_id_to_data[prev_chunk_id_for_sim]['matched'] and sim > best_sim_score and sim >= config.CHUNK_SIMILARITY_THRESHOLD:
                            best_sim_score = sim
                            best_sim_idx = i
                    
                    if best_sim_idx != -1:
                        matched_prev_chunk_data = previous_chunk_id_to_data[previous_chunk_ids_list[best_sim_idx]]['data']
                        status = 'MODIFIED'
                        assigned_chunk_id = matched_prev_chunk_data['chunk_id']
                        assigned_embedding_status = 'PENDING' # Re-embed if modified
                        assigned_graph_status = 'PENDING' # Re-process graph if modified
                        previous_chunk_id_to_data[assigned_chunk_id]['matched'] = True

            summary[status] += 1
            classified_rows.append({
                'chunk_id': assigned_chunk_id,
                'doc_id': doc_id,
                'chunk_hash': new_chunk_hash,
                'chunk_index': idx,
                'text': chunk_text,
                'chunk_embedding': new_chunk_embedding_json,
                'status': status,
                'embedding_status': assigned_embedding_status,
                'graph_status': assigned_graph_status,
                'active': 'True',
                'created_at': current_time # Set created_at for all, will be updated for existing chunks during write
            })
        
        # Identify REMOVED chunks and mark as inactive
        for chunk_id, data in previous_chunk_id_to_data.items():
            if not data['matched']:
                summary['REMOVED'] += 1
                removed_chunk = data['data'].to_dict()
                removed_chunk['status'] = 'REMOVED'
                removed_chunk['active'] = 'False'
                removed_chunk['updated_at'] = current_time # Mark when it was deactivated
                classified_rows.append(removed_chunk)

        # Update existing chunks and append new/modified/removed ones
        final_chunks_df = pd.DataFrame(classified_rows)
        if not all_existing_chunks.empty:
            # Filter out old chunks for this doc_id
            other_chunks = all_existing_chunks[all_existing_chunks['doc_id'] != doc_id]
            final_df = pd.concat([other_chunks, final_chunks_df], ignore_index=True)
        else:
            final_df = final_chunks_df

        self.store.write('chunks', final_df)
        return classified_rows, summary
