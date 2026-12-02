"""
Hybrid candidate retrieval.

This file replaces the vector-only candidate retrieval of Advanced RAG. For
one search query it:

1. embeds the query once and takes the vector top candidate_k from FAISS,
2. takes the keyword top keyword_top_k from the BM25 index,
3. fills in the exact score each chunk is missing (the cosine of a chunk
   found only by keyword search, the BM25 score of a chunk found only by
   vector search), so every candidate has both scores,
4. fuses the two lists (RRF by default, weighted fusion as a setting) and
   keeps the top candidate_k for the reranker.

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


@dataclass
class HybridRetrieval:
    """The candidates for the reranker and what each retriever and fusion did."""

    # Candidates in fused order, as the reranker expects them
    candidates: list[SearchResult] = field(default_factory=list)

    # Fused details of every candidate, in the same order
    fused: list[FusedResult] = field(default_factory=list)

    # Fusion method used, and how many chunks each list and their union held
    fusion_method: str = "rrf"
    vector_count: int = 0
    keyword_count: int = 0
    union_count: int = 0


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
    if store.count == 0:
        return HybridRetrieval(fusion_method=settings.fusion_method)

    # Vector list: one embedding call, top candidates from FAISS
    query_vector = embed_query(search_query)
    vector = store.search(query_vector, limit)

    # Keyword list: local BM25 search
    keyword = keyword_search(search_query, settings.keyword_top_k, store, index)

    # Exact scores for every chunk in either list, so each candidate has both
    rows = sorted({hit.row for hit in vector} | {hit.row for hit in keyword})
    cosine = cosine_scores(store, query_vector, rows)
    bm25 = index.scores(search_query)

    # Fuse the two lists with the configured method
    if settings.fusion_method == "weighted":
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

    return HybridRetrieval(
        candidates=candidates,
        fused=fused,
        fusion_method="weighted" if settings.fusion_method == "weighted" else "rrf",
        vector_count=len(vector),
        keyword_count=len(keyword),
        union_count=len(rows),
    )
