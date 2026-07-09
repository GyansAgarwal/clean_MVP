# File: graph/graph_alignment.py

import asyncio
import logging
import numpy as np

from thefuzz import process
from sklearn.metrics.pairwise import cosine_similarity

import config

from storage.excel_store import ExcelStore, now, new_id
from seed_graph.seed_graph_store import SeedGraphStore
from rag.embedding_manager import EmbeddingManager

log = logging.getLogger(__name__)


class GraphAlignment:

    def __init__(self):
        self.seed = SeedGraphStore()

        self.map_store = ExcelStore(
            config.DATA_DIR / "alignment_mapping.xlsx"
        )

        self.queue_store = ExcelStore(
            config.DATA_DIR / "review_queue.xlsx"
        )

        self.embedding_mgr = EmbeddingManager()

        self.catalog_cache = {}

        self.alias_conflicts = {}

    # ==========================================================
    # Catalog Build
    # ==========================================================
    async def _build_catalog(self, seed_graph_id: str):

        if seed_graph_id in self.catalog_cache:
            return

        exact = {}
        canonical_map = {}
        terms = []

        nodes_df = self.seed.nodes(seed_graph_id)

        if nodes_df is None or nodes_df.empty:
            log.warning(
                f"No nodes found for seed graph {seed_graph_id}"
            )

            self.catalog_cache[seed_graph_id] = {
                "exact": {},
                "canonical_map": {},
                "terms": [],
                "embeddings": None,
                "relationship_map": {}
            }
            return

        relationship_map = {}

        # --------------------------------------------
        # Build Entity Catalog
        # --------------------------------------------
        for _, row in nodes_df.iterrows():

            canonical = str(
                row.get("canonical_name", "")
            ).strip()

            aliases_str = str(
                row.get("aliases", "")
            )

            aliases = [
                a.strip()
                for a in aliases_str.split(",")
                if a.strip()
            ]

            values = [canonical] + aliases

            for term in values:

                if not term:
                    continue

                lower_term = term.lower()

                exact[lower_term] = canonical

                if lower_term in canonical_map:

                    existing = canonical_map[lower_term]

                    if existing != canonical:

                        self.alias_conflicts.setdefault(
                            lower_term,
                            set()
                        ).update(
                            [existing, canonical]
                        )

                        log.warning(
                            f"Alias collision detected: "
                            f"{lower_term} => "
                            f"{existing}, {canonical}"
                        )

                else:
                    canonical_map[lower_term] = canonical

                terms.append(term)

        terms = list(set(terms))

        embeddings = None

        if terms:
            try:

                embeddings = []

                for term in terms:
                    emb = await self.embedding_mgr.embed_query(
                        term
                    )
                    embeddings.append(emb)

                embeddings = np.array(
                    embeddings,
                    dtype=np.float32
                )

                log.info(
                    f"Built semantic catalog with "
                    f"{len(terms)} terms"
                )

            except Exception as ex:
                log.error(
                    f"Embedding catalog creation failed: {ex}"
                )

        # --------------------------------------------
        # Relationship Catalog
        # --------------------------------------------
        try:

            rel_df = self.seed.relationships(
                seed_graph_id
            )

            if (
                rel_df is not None
                and not rel_df.empty
            ):
                for _, rr in rel_df.iterrows():

                    rel_name = str(
                        rr.get("relationship", "")
                    ).strip()

                    if rel_name:
                        relationship_map[
                            rel_name.lower()
                        ] = rel_name

        except Exception as ex:
            log.warning(
                f"Relationship catalog creation failed: {ex}"
            )

        self.catalog_cache[seed_graph_id] = {

            "exact":
                exact,

            "canonical_map":
                canonical_map,

            "terms":
                terms,

            "embeddings":
                embeddings,

            "relationship_map":
                relationship_map
        }

    # ==========================================================
    # Exact Matching
    # ==========================================================
    def _match_exact(
        self,
        raw_term,
        catalog
    ):

        lower = raw_term.lower()

        if lower in catalog["exact"]:

            canonical = catalog["exact"][lower]

            return (
                raw_term,
                canonical,
                1.0
            )

        return (
            "",
            "",
            0.0
        )

    # ==========================================================
    # Fuzzy Matching
    # ==========================================================
    def _match_fuzzy(
        self,
        raw_term,
        catalog
    ):

        terms = catalog["terms"]

        if not terms:
            return "", "", 0.0

        result = process.extractOne(
            raw_term,
            terms
        )

        if not result:
            return "", "", 0.0

        matched_term = result[0]

        score = float(
            result[1]
        ) / 100.0

        if score < config.ALIGNMENT_REVIEW_THRESHOLD:
            return "", "", 0.0

        canonical = catalog[
            "canonical_map"
        ].get(
            matched_term.lower(),
            matched_term
        )

        return (
            matched_term,
            canonical,
            score
        )

    # ==========================================================
    # Semantic Matching
    # ==========================================================
    async def _match_semantic(
        self,
        raw_term,
        catalog
    ):

        embeddings = catalog["embeddings"]

        if embeddings is None:
            return "", "", 0.0

        try:

            query_embedding = await self.embedding_mgr.embed_query(
                raw_term
            )

            similarities = await asyncio.to_thread(
                cosine_similarity,
                [query_embedding],
                embeddings
            )

            similarities = similarities[0]

            idx = int(
                np.argmax(similarities)
            )

            score = max(
                0.0,
                float(similarities[idx])
            )

            if (
                score
                < config.ALIGNMENT_REVIEW_THRESHOLD
            ):
                return "", "", 0.0

            matched_term = catalog[
                "terms"
            ][idx]

            canonical = catalog[
                "canonical_map"
            ].get(
                matched_term.lower(),
                matched_term
            )

            return (
                matched_term,
                canonical,
                score
            )

        except Exception as ex:

            log.error(
                f"Semantic matching failed "
                f"for {raw_term}: {ex}"
            )

            return "", "", 0.0

    # ==========================================================
    # Relationship Alignment
    # ==========================================================
    def _align_relationships(
        self,
        relationships,
        catalog
    ):

        rel_map = catalog.get(
            "relationship_map",
            {}
        )

        aligned = []

        for rel in relationships:

            relation_name = str(
                rel.get("relationship", "")
            ).strip()

            canonical = rel_map.get(
                relation_name.lower(),
                relation_name
            )

            aligned.append({
                **rel,
                "canonical_relationship":
                    canonical
            })

        return aligned

    # ==========================================================
    # Review Status
    # ==========================================================
    def _status(
        self,
        score: float
    ):

        if score >= 0.95:
            return "AUTO_APPROVED"

        if score >= config.ALIGNMENT_REVIEW_THRESHOLD:
            return "REVIEW_REQUIRED"

        return "NEW_ENTITY"

    # ==========================================================
    # Main Alignment
    # ==========================================================
    async def align(
        self,
        extracted: dict,
        seed_graph_id: str,
        doc_id: str
    ):

        await self._build_catalog(
            seed_graph_id
        )

        catalog = self.catalog_cache[
            seed_graph_id
        ]

        mappings = []
        review_queue = []
        aligned_entities = []

        existing_queue_keys = set()

        try:

            queue_df = self.queue_store.read(
                "queue"
            )

            if (
                queue_df is not None
                and not queue_df.empty
            ):
                existing_queue_keys = set(
                    zip(
                        queue_df["raw_term"],
                        queue_df["seed_graph_id"]
                    )
                )

        except Exception:
            pass

        for entity in extracted.get(
            "entities",
            []
        ):

            raw = (
                entity.get("name", "")
                if isinstance(entity, dict)
                else str(entity)
            ).strip()

            if not raw:
                continue

            match = self._match_exact(
                raw,
                catalog
            )

            if match[2] < 1.0:

                fuzzy = self._match_fuzzy(
                    raw,
                    catalog
                )

                if fuzzy[2] > 0:
                    match = fuzzy

                else:
                    match = await self._match_semantic(
                        raw,
                        catalog
                    )

            _, canonical_name, score = match

            status = self._status(
                score
            )

            mapping_id = new_id(
                "map"
            )

            mapping = {

                "mapping_id":
                    mapping_id,

                "raw_term":
                    raw,

                "canonical_name":
                    canonical_name,

                "seed_graph_id":
                    seed_graph_id,

                "confidence":
                    score,

                "source_doc_id":
                    doc_id,

                "source_chunk_id":
                    entity.get(
                        "chunk_id",
                        ""
                    )
                    if isinstance(entity, dict)
                    else "",

                "review_status":
                    status,

                "created_at":
                    now()
            }

            mappings.append(mapping)

            aligned_entities.append({

                **(
                    entity
                    if isinstance(entity, dict)
                    else {
                        "name": raw
                    }
                ),

                "canonical_name":
                    canonical_name,

                "confidence":
                    score,

                "review_status":
                    status
            })

            if status != "AUTO_APPROVED":

                key = (
                    raw,
                    seed_graph_id
                )

                if key not in existing_queue_keys:

                    review_queue.append({

                        "queue_id":
                            new_id("queue"),

                        "mapping_id":
                            mapping_id,

                        "seed_graph_id":
                            seed_graph_id,

                        "raw_term":
                            raw,

                        "suggested_canonical":
                            (
                                canonical_name
                                if canonical_name
                                else raw
                            ),

                        "confidence":
                            score,

                        "review_status":
                            status,

                        "reviewer_notes":
                            "",

                        "created_at":
                            now()
                    })

                    existing_queue_keys.add(
                        key
                    )

        # Create a dictionary for quick lookup of canonical names from raw terms
        canonical_name_lookup = {m['raw_term']: m['canonical_name'] for m in mappings if m['canonical_name']}

        # Canonicalize source and target for relationships
        canonicalized_relationships = []
        for rel in extracted.get('relationships', []):
            canonical_source = canonical_name_lookup.get(rel.get('source', ''), rel.get('source', ''))
            canonical_target = canonical_name_lookup.get(rel.get('target', ''), rel.get('target', ''))
            canonicalized_relationships.append({
                **rel,
                'source': canonical_source,
                'target': canonical_target
            })

        aligned_relationships = (
            self._align_relationships(
                canonicalized_relationships, # Pass canonicalized relationships
                catalog
            )
        )

        try:

            if mappings:

                if hasattr(
                    self.map_store,
                    "batch_append"
                ):
                    self.map_store.batch_append(
                        "mappings",
                        mappings
                    )
                else:
                    self.map_store.append_rows(
                        "mappings",
                        mappings
                    )

            if review_queue:

                if hasattr(
                    self.queue_store,
                    "batch_append"
                ):
                    self.queue_store.batch_append(
                        "queue",
                        review_queue
                    )
                else:
                    self.queue_store.append_rows(
                        "queue",
                        review_queue
                    )

        except Exception as ex:
            log.error(
                f"Excel write failed: {ex}"
            )

        return {
            "entities":
                aligned_entities,

            "relationships":
                aligned_relationships,

            "mappings":
                mappings,

            "queued":
                review_queue
        }