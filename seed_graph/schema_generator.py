# File: seed_graph/schema_generator.py
# Purpose: Generate allowed node and relationship schema for a seed graph.
from seed_graph.seed_graph_store import SeedGraphStore
class SchemaGenerator:
    def __init__(self): self.store=SeedGraphStore()
    async def generate(self, seed_graph_id:str):
        nodes=self.store.nodes(seed_graph_id); rels=self.store.relationships(seed_graph_id)
        return {'nodes':nodes.to_dict('records'), 'relationships':rels.to_dict('records'), 'allowed_relationships':set(rels.get('relationship_type',[]))}
