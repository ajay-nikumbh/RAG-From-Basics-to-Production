"""
Fusion of the vector and keyword lists.

This file merges the two ranked lists (vector search and keyword search) into
one list of candidates for the reranker. Chunks are matched by their row, the
id they share in the FAISS store and the BM25 index.

Two methods (basic concepts notes 09 and 10, and the RRF and fusion
functions paper notes):

- Reciprocal Rank Fusion: each chunk gets 1 / (k + rank) from every list it
  is in, k = 60. Only ranks are used, so the two score scales never
  meet. A chunk missing from a list gets nothing from it.
- Weighted fusion (the default since the evaluation, doc 09): alpha x
  normalised cosine + (1 - alpha) x normalised BM25,
  with theoretical min-max normalisation (lower bound 0 for BM25 and -1 for
  cosine, upper bound the highest score among the candidates). A chunk found
  by one list can have its missing score filled in exactly by the caller;
  otherwise the lower bound is used.

Ties are broken by the better single rank, then the higher cosine
similarity, then the row, so the fused list is always the same for the same
inputs.
"""

# Imports
from app.vectorstore.faiss_store import SearchResult
from app.ingestion.document import Document
from dataclasses import dataclass


@dataclass
class FusedResult:
    """One fused candidate with its position and score in each list."""

    # The chunk and its row in the store
    document: Document
    row: int

    # Fused score (RRF sum or weighted sum)
    score: float

    # Rank (1 = best) and score in each list, None when the chunk is not in that list
    vector_rank: int | None = None
    vector_score: float | None = None
    keyword_rank: int | None = None
    keyword_score: float | None = None

    @property
    def best_rank(self) -> int:
        """The better of the two single-list ranks."""

        # Missing ranks are ignored
        return min(r for r in (self.vector_rank, self.keyword_rank) if r is not None)


def collect(vector: list[SearchResult], keyword: list[SearchResult]) -> dict[int, FusedResult]:
    """Union of both lists by row, with each chunk's rank and score in each list."""

    # One entry per row
    fused: dict[int, FusedResult] = {}

    # Vector list: rank 1 is the most similar chunk
    for rank, hit in enumerate(vector, 1):
        fused[hit.row] = FusedResult(hit.document, hit.row, 0.0, vector_rank=rank, vector_score=hit.score)

    # Keyword list: add to existing entries or create new ones
    for rank, hit in enumerate(keyword, 1):
        entry = fused.setdefault(hit.row, FusedResult(hit.document, hit.row, 0.0))
        entry.keyword_rank, entry.keyword_score = rank, hit.score

    return fused


def ordered(fused: dict[int, FusedResult]) -> list[FusedResult]:
    """Sort by fused score, then better single rank, then higher cosine, then row."""

    # Missing cosine sorts last among equals
    return sorted(
        fused.values(),
        key=lambda f: (-f.score, f.best_rank, -(f.vector_score if f.vector_score is not None else -2.0), f.row),
    )


def rrf_fuse(vector: list[SearchResult], keyword: list[SearchResult], k: int = 60) -> list[FusedResult]:
    """Reciprocal Rank Fusion: sum of 1 / (k + rank) over the lists that contain the chunk."""

    # Union of both lists
    fused = collect(vector, keyword)

    # Add one term per list the chunk appears in
    for entry in fused.values():
        for rank in (entry.vector_rank, entry.keyword_rank):
            if rank is not None:
                entry.score += 1 / (k + rank)

    return ordered(fused)


def weighted_fuse(
    vector: list[SearchResult],
    keyword: list[SearchResult],
    alpha: float = 0.5,
    vector_scores: dict[int, float] | None = None,
    keyword_scores: dict[int, float] | None = None,
) -> list[FusedResult]:
    """Weighted fusion: alpha x normalised cosine + (1 - alpha) x normalised BM25 (theoretical min-max).

    vector_scores and keyword_scores may give the exact cosine or BM25 score of
    chunks found by only the other list; without them the lower bound is used.
    """

    # Union of both lists
    fused = collect(vector, keyword)
    vector_scores = vector_scores or {}
    keyword_scores = keyword_scores or {}

    # Fill in scores for chunks missing from one list: exact if given, else the lower bound
    cosine = {row: e.vector_score if e.vector_score is not None else vector_scores.get(row, -1.0) for row, e in fused.items()}
    bm25 = {row: e.keyword_score if e.keyword_score is not None else keyword_scores.get(row, 0.0) for row, e in fused.items()}

    # Theoretical min-max: fixed lower bounds (-1 and 0), highest candidate score as upper bound
    top_cosine = max(cosine.values(), default=0.0)
    top_bm25 = max(bm25.values(), default=0.0)

    # Weighted sum of the two normalised scores
    for row, entry in fused.items():
        norm_cosine = (cosine[row] + 1) / (top_cosine + 1) if top_cosine > -1 else 0.0
        norm_bm25 = bm25[row] / top_bm25 if top_bm25 > 0 else 0.0
        entry.score = alpha * norm_cosine + (1 - alpha) * norm_bm25

    return ordered(fused)
