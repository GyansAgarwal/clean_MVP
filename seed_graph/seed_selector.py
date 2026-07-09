# File: seed_graph/seed_selector.py
# Purpose: Select, merge, or draft seed graph based on exact thresholds.
import logging
import pandas as pd
import config
from storage.excel_store import ExcelStore, now
from seed_graph.seed_merger import SeedMerger
log=logging.getLogger(__name__)
class SeedSelector:
    def __init__(self): self.store=ExcelStore(config.DATA_DIR/'seed_graph_store.xlsx')
    async def select(self, scores:list[dict], extracted_data: dict = None)->dict:
        scores=sorted(scores, key=lambda x: float(x.get('final_seed_score') or 0), reverse=True)
        if not scores: return await self._draft('unknown', extracted_data)
        eligible=[s for s in scores if float(s.get('final_seed_score') or 0)>=config.SEED_MERGE_THRESHOLD]

        best_score_candidate = None
        
        if len(eligible)>1:
            eligible = sorted(eligible, key=lambda x: float(x.get('final_seed_score') or 0), reverse=True)
            domains_to_merge = [eligible[0].get('seed_graph_id','')]
            primary_score = float(eligible[0].get('final_seed_score') or 0)

            for s in eligible[1:]:
                current_score = float(s.get('final_seed_score') or 0)
                if abs(primary_score - current_score) <= 0.10:
                    domains_to_merge.append(s.get('seed_graph_id',''))
                else:
                    break
            
            if len(domains_to_merge) > 1:
                merged=await SeedMerger().merge(domains_to_merge); merged['selection_type']='MERGED'; return merged
            else: # Fall through to single best selection if no smart merge happened
                best_score_candidate = eligible[0]
        elif len(eligible) == 1:
            best_score_candidate = eligible[0]
        else: # len(eligible) is 0, meaning no domains met SEED_MERGE_THRESHOLD
            best_score_candidate = scores[0] # Take the top score, even if below threshold, for draft creation

        best = best_score_candidate
        val = float(best.get('final_seed_score') or 0)

        if val >= 0.75: return {'selection_type':'VERY_HIGH','seed_graph_id':best.get('seed_graph_id'),'score':val}
        if val >= config.SEED_HIGH_THRESHOLD: return {'selection_type':'HIGH','seed_graph_id':best.get('seed_graph_id'),'score':val}
        if val >= config.SEED_MEDIUM_THRESHOLD: return {'selection_type':'MEDIUM_REVIEW','seed_graph_id':best.get('seed_graph_id'),'score':val}
        return await self._draft(best.get('domain_name','new_domain'), extracted_data)
    async def _draft(self, domain, extracted: dict = None):
        gid=f'draft_{domain}_{int(__import__("time").time())}'
        self.store.append('seed_graphs',[{'seed_graph_id':gid,'domain_name':domain,'description':'Draft domain auto-created from low-confidence upload','status':'DRAFT','quality_score':0.0,'created_at':now(),'updated_at':now()}])

        extracted = extracted or {}
        # Add extracted entities as draft seed nodes
        draft_nodes = []
        for i, entity in enumerate(extracted.get('entities', [])):
            node_id = f'{gid}_node_{i}'
            draft_nodes.append({
                'node_id': node_id,
                'seed_graph_id': gid,
                'canonical_name': entity.get('canonical_name') or entity.get('name', ''),
                'aliases': '', # No aliases for auto-generated
                'description': entity.get('description', 'Auto-generated from document'),
                'mandatory_flag': 'NO',
                'node_type': entity.get('type', 'AUTO_GENERATED')
            })
        if draft_nodes:
            self.store.append('seed_nodes', draft_nodes)

        # Add extracted relationships as draft seed relationships
        draft_rels = []
        for i, rel in enumerate(extracted.get('relationships', [])):
            rel_id = f'{gid}_rel_{i}'
            draft_rels.append({
                'rel_id': rel_id,
                'seed_graph_id': gid,
                'source_node_id': rel.get('source', ''),
                'target_node_id': rel.get('target', ''),
                'relationship_type': rel.get('type') or rel.get('relationship_type', ''),
                'reverse_relationship_type': '',
                'direction': 'OUT', # Default direction
                'weight': 1.0, # Default weight
                'description': rel.get('description', 'Auto-generated from document'),
                'allowed_flag': 'YES'
            })
        if draft_rels:
            self.store.append('seed_relationships', draft_rels)
        return {'selection_type':'DRAFT_NEW_DOMAIN','seed_graph_id':gid,'score':0.0}
