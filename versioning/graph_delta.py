# File: versioning/graph_delta.py
# Purpose: Compare graph entity/relationship sets between versions.
class GraphDelta:
    async def diff(self, old:dict, new:dict):
        oldn={n.get('canonical_name') or n.get('name') for n in old.get('entities',[])}; newn={n.get('canonical_name') or n.get('name') for n in new.get('entities',[])}
        oldr={(r.get('source'),r.get('target'),r.get('type')) for r in old.get('relationships',[])}; newr={(r.get('source'),r.get('target'),r.get('type')) for r in new.get('relationships',[])}
        return {'nodes_added':list(newn-oldn),'nodes_removed':list(oldn-newn),'relationships_added':list(newr-oldr),'relationships_removed':list(oldr-newr)}
