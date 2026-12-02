"""
Tests for the keyword retriever.

These tests build a small store and BM25 index in memory, so they run
offline. They check that the best BM25 matches come back first with their
rows, that top_k limits the list, that ties keep store order, that chunks
without a query term are left out, and that vector search reports rows too.
"""

# Imports
from app.vectorstore.faiss_store import FaissStore
from app.keyword.retriever import keyword_search
from app.keyword.bm25_index import BM25Index
from app.ingestion.document import Document
import numpy as np


def build(texts: list[str]) -> tuple[FaissStore, BM25Index]:
    """A FAISS store and a BM25 index over the same texts, in the same order."""

    # Store with one simple vector per chunk
    store = FaissStore(dimensions=len(texts))
    store.add(np.eye(len(texts)), [Document(text) for text in texts])

    # Keyword index over the same chunks
    index = BM25Index()
    index.build(texts)
    return store, index


def test_best_matches_first_with_rows():
    """The chunk with both query words ranks first, and each result carries its row."""

    # Three chunks, the last one matches both words
    store, index = build(["sick leave rules", "laptop policy", "sick days per year"])
    results = keyword_search("sick days", top_k=5, store=store, index=index)

    # Order, rows and texts
    assert [r.row for r in results] == [2, 0]
    assert results[0].document.text == "sick days per year"
    assert results[0].score > results[1].score > 0


def test_top_k_limits_results():
    """Only top_k chunks are returned."""

    # Every chunk matches
    store, index = build(["rag one", "rag two", "rag three"])

    # Ask for two
    assert len(keyword_search("rag", top_k=2, store=store, index=index)) == 2


def test_ties_keep_store_order():
    """Chunks with the same score come back in store order."""

    # Identical chunks score the same
    store, index = build(["error code", "error code", "other"])

    # Rows 0 then 1
    assert [r.row for r in keyword_search("error", top_k=5, store=store, index=index)] == [0, 1]


def test_no_matching_terms_gives_no_results():
    """A query of stop words or unknown words finds nothing."""

    # Nothing matches
    store, index = build(["sick days", "laptops"])
    assert keyword_search("what is the", top_k=5, store=store, index=index) == []
    assert keyword_search("holiday", top_k=5, store=store, index=index) == []


def test_vector_search_reports_rows():
    """FAISS results carry the same row ids as keyword results."""

    # Search along the second axis
    store, _ = build(["a", "b", "c"])
    results = store.search(np.array([0, 1, 0], dtype="float32"), top_k=1)

    # Row 1 is the chunk "b"
    assert results[0].row == 1
    assert results[0].document.text == "b"
