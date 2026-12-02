"""
Shared keyword index.

This file gives every part of the app the same BM25Index object, kept in
step with the shared FAISS store: row i of both is the same chunk.

On first use it loads the saved bm25.json from data/index. If there is no
saved index, or it does not match the store (a different number of chunks,
for example an index folder copied from Advanced RAG) or the BM25 settings
changed, it is rebuilt from the chunk texts and saved. After an upload or a
delete, rebuild_keyword_index() rebuilds it from the store, because BM25
statistics depend on all chunks.
"""

# Imports
from app.services.vector_store import get_vector_store
from app.vectorstore.faiss_store import FaissStore
from app.keyword.bm25_index import BM25Index
from app.core.config import get_settings
from functools import lru_cache


def matches_settings(index: BM25Index) -> bool:
    """True when the index was built with the BM25 settings in force."""

    # Parameters and stemming must all match
    settings = get_settings()
    return (index.k1, index.b, index.stemming) == (settings.bm25_k1, settings.bm25_b, settings.keyword_stemming)


def rebuild_keyword_index(store: FaissStore, index: BM25Index) -> BM25Index:
    """Rebuild the index from the store's chunks with the current settings and save it."""

    # Use the current BM25 settings
    settings = get_settings()
    index.k1, index.b, index.stemming = settings.bm25_k1, settings.bm25_b, settings.keyword_stemming

    # Index every chunk text in store order, then save next to the FAISS files
    index.build([chunk.text for chunk in store.chunks])
    index.save(settings.index_dir)

    return index


@lru_cache
def get_keyword_index() -> BM25Index:
    """Return the shared BM25Index, loaded from disk or rebuilt to match the shared store."""

    # Load what was saved
    settings = get_settings()
    store = get_vector_store()
    index = BM25Index.load(settings.index_dir)

    # Use it only if it matches the store and the settings
    if index is not None and index.count == store.count and matches_settings(index):
        return index

    # Otherwise build it from the chunks
    return rebuild_keyword_index(store, BM25Index())
