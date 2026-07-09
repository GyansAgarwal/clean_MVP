# File: seed_graph/seed_merger.py
# Purpose: Merge multiple seed graphs with node and relationship deduplication.
import re, logging
from seed_graph.seed_graph_store import SeedGraphStore
log=logging.getLogger(__name__)
def norm(s): return re.sub(r'\s+',' ',(s or '').strip().lower())
class SeedMerger:
    def __init__(self): self.store=SeedGraphStore()
    async def merge(self, seed_ids:list[str])->dict:
        nodes_by_name={}; rel_keys=set(); rels=[]
        try:
            for gid in seed_ids:
                for _,r in self.store.nodes(gid).iterrows(): nodes_by_name.setdefault(norm(r.get('canonical_name','')), r.to_dict())
                for _,r in self.store.relationships(gid).iterrows():
                    key=(r.get('source_node_id',''),r.get('target_node_id',''),norm(r.get('relationship_type','')))
                    rev=(r.get('target_node_id',''),r.get('source_node_id',''),norm(r.get('reverse_relationship_type','')))
                    if key not in rel_keys and rev not in rel_keys: rel_keys.add(key); rels.append(r.to_dict())
            return {'seed_graph_id':'merged_'+'_'.join(seed_ids),'nodes':list(nodes_by_name.values()),'relationships':rels,'confidence':'MERGED'}
        except (KeyError, IndexError, ValueError) as e:
            log.error('seed_merger.merge ids=%s error=%s', seed_ids, e); return {'seed_graph_id':'','nodes':[],'relationships':[],'confidence':'LOW'}
