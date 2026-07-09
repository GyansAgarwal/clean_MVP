# File: graph/graph_traversal.py
# Purpose: Simple in-memory graph traversal for QA context.
from collections import defaultdict, deque
class GraphTraversal:
    async def neighbors(self, graph:dict, start:str, depth:int=2):
        adj=defaultdict(list)
        for r in graph.get('relationships',[]): adj[r.get('source')].append((r.get('target'), r.get('type') or r.get('relationship_type')))
        seen={start}; q=deque([(start,0)]); out=[]
        while q:
            n,d=q.popleft()
            if d>=depth: continue
            for nb,typ in adj.get(n,[]):
                out.append({'source':n,'relationship':typ,'target':nb})
                if nb not in seen: seen.add(nb); q.append((nb,d+1))
        return out
