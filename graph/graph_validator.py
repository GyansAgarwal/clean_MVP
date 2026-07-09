# File: graph/graph_validator.py
# Purpose: Validate graph against seed schema before Neo4j sync.
import logging
from seed_graph.seed_graph_store import SeedGraphStore
log=logging.getLogger(__name__)
class GraphValidator:
    def __init__(self): self.seed=SeedGraphStore()
    async def validate(self, graph:dict, seed_graph_id:str):
        errors=[]; nodes=graph.get('entities',[]); rels=graph.get('relationships',[])
        names=[n.get('canonical_name') or n.get('name') for n in nodes if isinstance(n,dict)]
        if len(names)!=len(set(names)): errors.append('Duplicate canonical IDs detected')
        seed_nodes=self.seed.nodes(seed_graph_id); mandatory=[n.get('canonical_name') for _,n in seed_nodes.iterrows() if str(n.get('mandatory_flag','')).upper() in {'YES','TRUE','1'}]
        missing=[m for m in mandatory if m not in names]
        if missing: errors.append(f'Mandatory nodes missing: {missing}')
        connected=set()
        allowed=set(self.seed.relationships(seed_graph_id).get('relationship_type',[])); allowed_dirs={(r.get('source_node_id'),r.get('target_node_id'),r.get('relationship_type')) for _,r in self.seed.relationships(seed_graph_id).iterrows()}
        for r in rels:
            rt=r.get('type') or r.get('relationship_type'); s=r.get('source'); t=r.get('target'); connected.update([s,t])
            if rt not in allowed: errors.append(f'Relationship not allowed: {rt}')
        orphans=[n for n in names if n not in connected]
        if len(names)>1 and orphans: errors.append(f'Orphan nodes: {orphans}')
        return {'valid':not errors,'errors':errors}
