"""
Hybrid candidate retrieval.

This file replaces the vector-only candidate retrieval of Advanced RAG. For
one search query it:

1. embeds the query once and takes the vector top candidate_k from FAISS,
2. takes the keyword top keyword_top_k from the BM25 index,
3. fills in the exact score each chunk is missing (the cosine of a chunk
   found only by keyword search, the BM25 score of a chunk found only by
   vector search), so every candidate has both scores,
4. fuses the two lists (weighted fusion by default, RRF as a setting) and
   keeps the top candidate_k for the reranker.

The retrieval_mode setting chooses which lists take part: both (hybrid,
the default), only the vector list (Advanced RAG behaviour) or only the
keyword list. Both searches always run, so the trace shows both scores for
every candidate; in a single-list mode the other list is simply left out of
the fusion. The time of each part is recorded for the logs.

The candidates are returned as SearchResult objects (chunk, cosine, row) in
fused order, which is what the reranker expects, together with the fused
details of every chunk for the trace.
"""

# Imports
from app.fusion.fusion import FusedResult, rrf_fuse, weighted_fuse
from app.vectorstore.faiss_store import FaissStore, SearchResult
from app.services.keyword_index import get_keyword_index
from app.services.vector_store import get_vector_store
from app.retrieval.retriever import candidate_count
from app.keyword.retriever import keyword_search
from app.embeddings.embedder import embed_query
from app.keyword.bm25_index import BM25Index
from app.core.config import get_settings
from dataclasses import dataclass, field
import numpy as np
import time


@dataclass
class HybridRetrieval:
    """The candidates for the reranker and what each retriever and fusion did."""

    # Candidates in fused order, as the reranker expects them
    candidates: list[SearchResult] = field(default_factory=list)

    # Fused details of every candidate, in the same order
    fused: list[FusedResult] = field(default_factory=list)

    # Retrieval mode and fusion method used, and how many chunks each list and their union held
    retrieval_mode: str = "hybrid"
    fusion_method: str = "rrf"
    vector_count: int = 0
    keyword_count: int = 0
    union_count: int = 0

    # Rows of the vector and keyword lists in rank order, for the chunk-level evaluation
    vector_rows: list[int] = field(default_factory=list)
    keyword_rows: list[int] = field(default_factory=list)

    # Milliseconds of each part: vector search (with the embedding call), keyword search, fusion
    timings_ms: dict = field(default_factory=dict)


def cosine_scores(store: FaissStore, query_vector: np.ndarray, rows: list[int]) -> dict[int, float]:
    """Exact cosine similarity between the query and the given chunks."""

    # Normalised query vector, as in FaissStore.search
    query = np.array(query_vector, dtype="float32").reshape(-1)
    query = query / np.linalg.norm(query)

    # Stored vectors are already normalised, so the dot product is the cosine
    return {row: float(store.index.reconstruct(row) @ query) for row in rows}


def hybrid_candidates(search_query: str, store: FaissStore | None = None, index: BM25Index | None = None) -> HybridRetrieval:
    """Vector and keyword search for the query, fused into the candidate list for the reranker."""

    # Shared settings, store and keyword index unless a test passes them
    settings = get_settings()
    store = store or get_vector_store()
    index = index or get_keyword_index()
    limit = candidate_count()

    # Nothing indexed yet: skip the embedding call
    mode = settings.retrieval_mode
    if store.count == 0:
        return HybridRetrieval(retrieval_mode=mode, fusion_method=settings.fusion_method)

    # Vector list: one embedding call, top candidates from FAISS
    start = time.perf_counter()
    query_vector = embed_query(search_query)
    vector = store.search(query_vector, limit)
    vector_ms = (time.perf_counter() - start) * 1000

    # Keyword list: local BM25 search
    start = time.perf_counter()
    keyword = keyword_search(search_query, settings.keyword_top_k, store, index)
    keyword_ms = (time.perf_counter() - start) * 1000

    # The lists that take part in this mode
    start = time.perf_counter()
    vector = vector if mode in ("hybrid", "vector") else []
    keyword = keyword if mode in ("hybrid", "keyword") else []

    # Exact scores for every chunk in the lists, so each candidate has both
    rows = sorted({hit.row for hit in vector} | {hit.row for hit in keyword})
    cosine = cosine_scores(store, query_vector, rows)
    bm25 = index.scores(search_query)

    # Fuse with the configured method (a single list keeps its own order with RRF)
    if settings.fusion_method == "weighted" and mode == "hybrid":
        fused = weighted_fuse(vector, keyword, settings.fusion_alpha, cosine, bm25)
    else:
        fused = rrf_fuse(vector, keyword, settings.rrf_k)

    # Fill in the missing score of each chunk for the trace
    for entry in fused:
        entry.vector_score = cosine[entry.row] if entry.vector_score is None else entry.vector_score
        entry.keyword_score = bm25.get(entry.row, 0.0) if entry.keyword_score is None else entry.keyword_score

    # Keep the best candidates; the reranker sees each chunk with its cosine similarity
    fused = fused[:limit]
    candidates = [SearchResult(entry.document, entry.vector_score, entry.row) for entry in fused]

    fusion_ms = (time.perf_counter() - start) * 1000

    return HybridRetrieval(
        candidates=candidates,
        fused=fused,
        retrieval_mode=mode,
        fusion_method=settings.fusion_method if mode == "hybrid" else "none",
        vector_count=len(vector),
        keyword_count=len(keyword),
        union_count=len(rows),
        vector_rows=[hit.row for hit in vector],
        keyword_rows=[hit.row for hit in keyword],
        timings_ms={"vector": round(vector_ms, 2), "keyword": round(keyword_ms, 2), "fusion": round(fusion_ms, 3)},
    )
