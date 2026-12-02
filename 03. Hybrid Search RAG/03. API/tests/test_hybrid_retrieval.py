"""
Tests for hybrid candidate retrieval.

These tests use a small store and BM25 index in memory and replace the
query embedding with a fixed vector, so they run offline. They check that
both lists are searched and fused, that every candidate gets both scores,
that the candidate count is respected, that weighted fusion is used when
set, and that an empty store skips the embedding call.
"""

# Imports
from app.vectorstore.faiss_store import FaissStore
from app.keyword.bm25_index import BM25Index
from app.ingestion.document import Document
from app.core.config import get_settings
from app.retrieval import hybrid
import numpy as np
import pytest


# Four chunks: the vector query points at chunk 0, the keyword query matches chunk 3
TEXTS = ["dense retrieval methods", "laptop policy", "sick leave rules", "error code E-4021 timeout"]
VECTORS = np.array([[1, 0, 0, 0], [0.8, 0.6, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], dtype="float32")


@pytest.fixture
def setup(monkeypatch):
    """Store, index, fixed query vector and small list lengths."""

    # Store and keyword index over the same chunks
    store = FaissStore(dimensions=4)
    store.add(VECTORS, [Document(text) for text in TEXTS])
    index = BM25Index()
    index.build(TEXTS)

    # The query embeds close to chunk 0, a little towards chunk 3
    monkeypatch.setattr(hybrid, "embed_query", lambda query: np.array([[0.9, 0.0, 0.0, 0.3]], dtype="float32"))

    # Two candidates from each list, RRF by default
    settings = get_settings()
    monkeypatch.setattr(settings, "candidate_k", 2)
    monkeypatch.setattr(settings, "keyword_top_k", 2)
    monkeypatch.setattr(settings, "rerank_enabled", True)
    monkeypatch.setattr(settings, "fusion_method", "rrf")
    return store, index


def test_both_lists_are_fused(setup):
    """The vector top chunk and the keyword top chunk both become candidates."""

    # Search with a query that only chunk 3 matches by keyword
    store, index = setup
    result = hybrid.hybrid_candidates("E-4021 error", store, index)

    # Union of vector (0, 1) and keyword (3) lists, fused top 2
    assert (result.vector_count, result.keyword_count, result.union_count) == (2, 1, 3)
    assert {c.row for c in result.candidates} == {0, 3}
    assert result.fusion_method == "rrf"


def test_every_candidate_has_both_scores(setup):
    """A keyword-only chunk gets its exact cosine, a vector-only chunk its BM25 score (0 if no term)."""

    # Fuse
    store, index = setup
    result = hybrid.hybrid_candidates("E-4021 error", store, index)
    fused = {f.row: f for f in result.fused}

    # Chunk 3: keyword rank 1, no vector rank, cosine filled in
    assert fused[3].vector_rank is None and fused[3].keyword_rank == 1
    assert fused[3].vector_score == pytest.approx(0.3 / np.hypot(0.9, 0.3), abs=1e-5)

    # Chunk 0: vector rank 1, no keyword match, BM25 0
    assert fused[0].keyword_rank is None and fused[0].keyword_score == 0.0

    # Candidates carry the cosine for the reranker and the trace
    assert {c.row: c.score for c in result.candidates}[3] == pytest.approx(fused[3].vector_score)


def test_candidate_count_limits_the_fused_list(setup):
    """Only candidate_k fused chunks are returned."""

    # Union of 3, limit 2
    store, index = setup
    assert len(hybrid.hybrid_candidates("E-4021 error", store, index).candidates) == 2


def test_weighted_fusion_when_set(setup, monkeypatch):
    """With fusion_method weighted, weighted fusion with exact scores is used."""

    # Switch the method; alpha 1 trusts only the cosine
    store, index = setup
    monkeypatch.setattr(get_settings(), "fusion_method", "weighted")
    monkeypatch.setattr(get_settings(), "fusion_alpha", 1.0)
    result = hybrid.hybrid_candidates("E-4021 error", store, index)

    # Order by cosine: chunk 0 (0.949), then chunk 1 (0.759)
    assert result.fusion_method == "weighted"
    assert [c.row for c in result.candidates] == [0, 1]


def test_empty_store_skips_embedding(monkeypatch):
    """With nothing indexed, no embedding call is made and there are no candidates."""

    # Fail if the embedding is called
    monkeypatch.setattr(hybrid, "embed_query", lambda query: pytest.fail("embed_query should not be called"))

    # Empty store and index
    result = hybrid.hybrid_candidates("anything", FaissStore(dimensions=4), BM25Index())
    assert result.candidates == [] and result.union_count == 0


def test_vector_mode_keeps_advanced_rag_order(setup, monkeypatch):
    """In vector mode the candidates are the vector top list in its own order."""

    # Vector only
    store, index = setup
    monkeypatch.setattr(get_settings(), "retrieval_mode", "vector")
    result = hybrid.hybrid_candidates("E-4021 error", store, index)

    # Chunks 0 and 1 by cosine, no keyword list, no fusion
    assert [c.row for c in result.candidates] == [0, 1]
    assert (result.keyword_count, result.fusion_method, result.retrieval_mode) == (0, "none", "vector")


def test_keyword_mode_uses_only_bm25(setup, monkeypatch):
    """In keyword mode only the BM25 list becomes candidates."""

    # Keyword only
    store, index = setup
    monkeypatch.setattr(get_settings(), "retrieval_mode", "keyword")
    result = hybrid.hybrid_candidates("E-4021 error", store, index)

    # Only chunk 3 contains the query terms
    assert [c.row for c in result.candidates] == [3]
    assert result.vector_count == 0


def test_timings_are_recorded(setup):
    """Each part of the retrieve stage reports its time."""

    # Hybrid run
    store, index = setup
    timings = hybrid.hybrid_candidates("E-4021 error", store, index).timings_ms
    assert set(timings) == {"vector", "keyword", "fusion"}
