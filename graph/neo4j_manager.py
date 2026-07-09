# File: graph/neo4j_manager.py
# Purpose: Async Neo4j sync using MERGE and sanitized labels/relationship types.
import re, logging, json, traceback
from neo4j import AsyncGraphDatabase
from storage.excel_store import now
import config
log=logging.getLogger(__name__)
def sanitize(s):
    s=re.sub(r'[^A-Za-z0-9]+','_',str(s or 'ENTITY')).strip('_').upper(); return s or 'ENTITY'
def _serialize_properties(props):
    serialized_props = {}
    for k, v in props.items():
        if isinstance(v, dict) or isinstance(v, list):
            try:
                serialized_props[k] = json.dumps(v)
            except TypeError:
                # Fallback for non-serializable objects within dict/list, though ideally not expected
                serialized_props[k] = str(v)
        else:
            serialized_props[k] = v
    return serialized_props
class Neo4jManager:
    def __init__(self): self.driver=AsyncGraphDatabase.driver(config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD))
    async def close(self): await self.driver.close()
    async def ping(self):
        try:
            async with self.driver.session() as s: return (await s.run('RETURN 1 AS ok')).single() is not None
        except Exception as e: log.error('neo4j_manager.ping uri=%s error=%s', config.NEO4J_URI, e); return False
    async def sync_graph(self, graph:dict, doc_id:str):
        nodes_synced = 0
        relationships_synced = 0
        total_count = 0
        try:
            async with self.driver.session() as session:
                log.info("Neo4j Sync: Starting synchronization for document %s", doc_id)
                for n in graph.get('entities',[]):
                    label=sanitize(n.get('type') or 'Entity'); name=n.get('canonical_name') or n.get('name')
                    if not name: # Fix 6: Defensive coding for missing entity name
                        log.warning("Neo4j Sync: Skipping node due to missing name/canonical_name: %s", n)
                        continue
                    props_for_node = {**n, 'doc_id':doc_id, 'updated_at':now(), 'lifecycle_status':'ACTIVE'}
                    if 'created_at' not in n: # Only set created_at if not already present from previous extraction
                        props_for_node['created_at'] = now()
                    props_for_node = _serialize_properties(props_for_node)
                    log.debug("Neo4j Sync: Node properties for %s: %s", name, props_for_node)
                    await session.run(f'MERGE (n:{label} {{name:$name}}) SET n += $props_for_node', name=name, props_for_node=props_for_node); nodes_synced+=1; total_count+=1
                log.info("Neo4j Sync: %d nodes processed for document %s", nodes_synced, doc_id)
                for r in graph.get('relationships',[]):
                    typ=sanitize(r.get('type') or r.get('relationship_type')); sname=r.get('source'); tname=r.get('target')
                    if not sname or not tname: # Fix 6: Defensive coding for missing relationship source/target
                        log.warning("Neo4j Sync: Skipping relationship due to missing source or target: %s", r)
                        continue
                    props_for_rel = {**r, 'doc_id':doc_id, 'updated_at':now(), 'lifecycle_status':'ACTIVE'}
                    if 'created_at' not in r: # Only set created_at if not already present
                        props_for_rel['created_at'] = now()
                    props_for_rel = _serialize_properties(props_for_rel)
                    log.debug("Neo4j Sync: Relationship properties for %s->%s: %s", sname, tname, props_for_rel)
                    await session.run(f'MERGE (a {{name:$s}}) MERGE (b {{name:$t}}) MERGE (a)-[rel:{typ}]->(b) SET rel += $props_for_rel', s=sname,t=tname,props_for_rel=props_for_rel); relationships_synced+=1; total_count+=1
                log.info("Neo4j Sync: %d relationships processed for document %s", relationships_synced, doc_id)
            log.info("Neo4j Sync: Successfully synchronized graph for document %s", doc_id)
            return {'status':'SYNCED','count':total_count, 'nodes_synced': nodes_synced, 'relationships_synced': relationships_synced}
        except Exception as e:
            tb_str = traceback.format_exc()
            log.error('neo4j_manager.sync_graph doc=%s error=%s, traceback=%s', doc_id, e, tb_str)
            return {'status':'FAILED','error':str(e),'count':total_count, 'nodes_synced': nodes_synced, 'relationships_synced': relationships_synced}

    async def deactivate_graph_elements(self, doc_id: str):
        try:
            async with self.driver.session() as session:
                # Deactivate nodes associated with this doc_id
                await session.run(
                    "MATCH (n {doc_id: $doc_id}) SET n.lifecycle_status = 'SUPERSEDED', n.updated_at = $updated_at",
                    doc_id=doc_id, updated_at=now()
                )
                # Deactivate relationships associated with this doc_id
                await session.run(
                    "MATCH ()-[r {doc_id: $doc_id}]->() SET r.lifecycle_status = 'SUPERSEDED', r.updated_at = $updated_at",
                    doc_id=doc_id, updated_at=now()
                )
            return {'status':'DEACTIVATED'}
        except Exception as e: log.error('neo4j_manager.deactivate_graph_elements doc=%s error=%s', doc_id, e); return {'status':'FAILED','error':str(e)}


