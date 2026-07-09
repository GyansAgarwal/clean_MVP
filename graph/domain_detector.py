# File: graph/domain_detector.py
# Purpose: Domain scoring with exact weighted formula.
import logging, re
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
import config
from storage.excel_store import ExcelStore, now, new_id
from seed_graph.seed_graph_store import SeedGraphStore
from rag.embedding_manager import EmbeddingManager
log=logging.getLogger(__name__)
def safe_float(v):
    try: return float(v or 0.0)
    except (TypeError, ValueError): return 0.0
class DomainDetector:
    def __init__(self): self.seed=SeedGraphStore(); self.score_store=ExcelStore(config.DATA_DIR/'domain_detection_scores.xlsx')
    def final_score(self,d):
        return 0.40*safe_float(d.get('domain_embedding_similarity'))+0.20*safe_float(d.get('entity_overlap_score'))+0.15*safe_float(d.get('entity_type_match_score'))+0.10*safe_float(d.get('relationship_overlap_score'))+0.10*safe_float(d.get('keyword_match_score'))+0.05*safe_float(d.get('seed_quality_score'))
    async def detect(self, doc_id:str, text:str, extracted:dict=None):
        extracted=extracted or {};
        ents={str(e.get('name','')).lower() for e in extracted.get('entities',[]) if isinstance(e,dict)};
        reltypes={str(r.get('type','')).lower() for r in extracted.get('relationships',[]) if isinstance(r,dict)}
        words=set(re.findall(r'[a-zA-Z]{3,}', (text or '').lower()));
        out=[]

        document_summary_parts = []
        document_summary_parts.extend([e.get('name','') for e in extracted.get('entities',[]) if isinstance(e,dict)])
        document_summary_parts.extend([r.get('type','') for r in extracted.get('relationships',[]) if isinstance(r,dict)])
        document_summary_parts.append(text[:500]) # Take first 500 chars of text
        document_summary = " ".join(document_summary_parts).strip()

        embedding_manager = EmbeddingManager()
        document_embedding = np.array(await embedding_manager.embed_query(document_summary)) if document_summary else np.array([])
        for _,g in self.seed.graphs().iterrows():
            if str(g.get('status','')).upper()!='ACTIVE': continue
            gid=g.get('seed_graph_id',''); nodes=self.seed.nodes(gid); rels=self.seed.relationships(gid)

            domain_embedding_str = g.get('domain_embedding')
            domain_embedding = np.array(eval(domain_embedding_str)) if domain_embedding_str else np.array([])

            embedding_similarity = 0.0
            if document_embedding.size > 0 and domain_embedding.size > 0:
                embedding_similarity = cosine_similarity(document_embedding.reshape(1, -1), domain_embedding.reshape(1, -1))[0][0]

            node_terms=set();
            for _,n in nodes.iterrows(): node_terms.add(str(n.get('canonical_name','')).lower()); node_terms.update(a.strip().lower() for a in str(n.get('aliases','')).split(',') if a.strip())
            rel_terms={str(r.get('relationship_type','')).lower() for _,r in rels.iterrows()}
            kw_match = len(words & node_terms) / max(1, len(words));
            matched_entities = len(ents & node_terms)
            entity_precision = matched_entities / max(1, len(ents))
            entity_recall = matched_entities / max(1, len(node_terms))
            ent = (0.8 * entity_precision +0.2 * entity_recall)
            matched_rel = len(reltypes & rel_terms)
            relationship_precision = (matched_rel / max(1, len(reltypes)))
            relationship_recall = (matched_rel / max(1, len(rel_terms)))
            rel = (0.8 * relationship_precision +0.2 * relationship_recall)

            extracted_types = {str(e.get('type','')).lower() for e in extracted.get('entities',[]) if isinstance(e,dict)}
            seed_types = {str(n.get('node_type','')).lower() for _,n in nodes.iterrows()}
            
            matched_types = len(extracted_types & seed_types)
            type_precision = matched_types / max(1, len(extracted_types))
            type_recall = matched_types / max(1, len(seed_types))
            type_match_score = (0.8 * type_precision + 0.2 * type_recall)
            row={'score_id':new_id('score'),'doc_id':doc_id,'seed_graph_id':gid,'domain_embedding_similarity':embedding_similarity,'entity_overlap_score':ent,'relationship_overlap_score':rel,'entity_type_match_score':type_match_score,'keyword_match_score':kw_match,'graph_structure_similarity':min(len(extracted.get('relationships',[]))/max(1,len(rels)),1.0),'seed_quality_score':safe_float(g.get('quality_score')),'created_at':now()}
            row['final_seed_score']=self.final_score(row); row['domain_name']=g.get('domain_name',''); out.append(row)
            log.info(
                "Domain=%s, Embedding=%.2f, Entity=%.2f, Type=%.2f, Relationship=%.2f, Keyword=%.2f, Final=%.2f",
                row.get('domain_name'),
                row.get('domain_embedding_similarity', 0.0),
                row.get('entity_overlap_score', 0.0),
                row.get('entity_type_match_score', 0.0),
                row.get('relationship_overlap_score', 0.0),
                row.get('keyword_match_score', 0.0),
                row.get('final_seed_score', 0.0)
            )
        self.score_store.append('scores', out)
        return sorted(out, key=lambda x:x.get('final_seed_score',0), reverse=True)
