"""
Keyword retriever.

This file is the keyword side of retrieval. It scores the chunks with the
BM25 index for the search query and returns the top keyword_top_k chunks,
best first, as SearchResult objects (chunk, BM25 score, row).

The row is the chunk's position in the FAISS store, so the same chunk found
by vector search and by keyword search has the same row; fusion uses it to
merge the two lists. No model is called: keyword search is local and takes
well under a millisecond.
"""

# Imports
from app.vectorstore.faiss_store import FaissStore, SearchResult
from app.services.keyword_index import get_keyword_index
from app.services.vector_store import get_vector_store
from app.keyword.bm25_index import BM25Index
from app.core.config import get_settings


def keyword_search(query: str, top_k: int | None = None, store: FaissStore | None = None, index: BM25Index | None = None) -> list[SearchResult]:
    """Return the top_k chunks by BM25 score for the query, best first."""

    # Use the configured list length and the shared store and index unless the caller passes them
    top_k = top_k or get_settings().keyword_top_k
    store = store or get_vector_store()
    index = index or get_keyword_index()

    # Score every chunk that contains a query term
    scores = index.scores(query)

    # Best score first; equal scores keep store order, so results are repeatable
    rows = sorted(scores, key=lambda row: (-scores[row], row))[:top_k]

    # Turn rows back into chunks
    return [SearchResult(document=store.chunks[row], score=scores[row], row=row) for row in rows]
