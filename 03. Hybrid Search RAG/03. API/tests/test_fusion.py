"""
Tests for fusion of the vector and keyword lists.

Checks Reciprocal Rank Fusion against the worked example of the interview
preparation doc 04 (chunk B found by both lists wins, A and C tie), the
effect of k, the tie rule, and weighted fusion with theoretical min-max
normalisation, alpha and exact missing scores.
"""

# Imports
from app.fusion.fusion import rrf_fuse, weighted_fuse
from app.vectorstore.faiss_store import SearchResult
from app.ingestion.document import Document
import pytest


def hits(rows_and_scores: list[tuple[int, float]]) -> list[SearchResult]:
    """A ranked list of search results for the given rows and scores, best first."""

    # One result per row, with the row number as the chunk text
    return [SearchResult(Document(f"chunk {row}"), score, row) for row, score in rows_and_scores]


def worked_example() -> tuple[list[SearchResult], list[SearchResult]]:
    """A is vector rank 1, C is BM25 rank 1, B is BM25 rank 5 and vector rank 4."""

    # Rows: A = 1, B = 2, C = 3; other rows fill the lists
    vector = hits([(1, 0.60), (10, 0.58), (11, 0.57), (2, 0.56)])
    keyword = hits([(3, 9.0), (20, 8.0), (21, 7.0), (22, 6.0), (2, 5.0)])
    return vector, keyword


def test_rrf_worked_example():
    """B, found by both lists, comes first with 1/65 + 1/64; A and C score 1/61."""

    # Fuse with k = 60
    fused = rrf_fuse(*worked_example(), k=60)

    # B first, then A and C with equal scores
    assert fused[0].row == 2
    assert fused[0].score == pytest.approx(1 / 65 + 1 / 64)
    assert {fused[1].row, fused[2].row} == {1, 3}
    assert fused[1].score == pytest.approx(1 / 61) == fused[2].score


def test_rrf_tie_rule_prefers_chunk_with_a_cosine_score():
    """A and C tie on score and best rank; A has a cosine similarity, so it comes first."""

    # A (row 1) before C (row 3)
    fused = rrf_fuse(*worked_example(), k=60)
    assert [fused[1].row, fused[2].row] == [1, 3]


def test_rrf_records_ranks_and_scores_per_list():
    """Each fused result keeps its rank and score in both lists, None when missing."""

    # Look up B and C
    fused = {f.row: f for f in rrf_fuse(*worked_example())}

    # B is in both lists, C only in the keyword list
    assert (fused[2].vector_rank, fused[2].keyword_rank) == (4, 5)
    assert fused[2].vector_score == 0.56 and fused[2].keyword_score == 5.0
    assert fused[3].vector_rank is None and fused[3].vector_score is None


def test_rrf_small_k_lets_a_first_place_win():
    """With k = 1, a first place in one list beats ranks 5 and 4 in both."""

    # 1/2 for a first place against 1/6 + 1/5
    fused = rrf_fuse(*worked_example(), k=1)
    assert fused[0].row in (1, 3)
    assert fused[2].row == 2


def test_rrf_union_size_and_empty_lists():
    """The fused list holds every chunk of either list once; empty input gives nothing."""

    # 4 + 5 results with one shared chunk
    assert len(rrf_fuse(*worked_example())) == 8
    assert rrf_fuse([], []) == []


def test_weighted_theoretical_min_max_values():
    """Scores are normalised with lower bounds -1 (cosine) and 0 (BM25)."""

    # One chunk in both lists, one only in each
    vector = hits([(1, 0.8), (2, 0.5)])
    keyword = hits([(2, 40.0), (3, 20.0)])
    fused = {f.row: f for f in weighted_fuse(vector, keyword, alpha=0.5)}

    # Row 2: cosine (0.5 + 1) / 1.8, BM25 40 / 40
    assert fused[2].score == pytest.approx(0.5 * 1.5 / 1.8 + 0.5 * 1.0)

    # Row 3 has no cosine: lower bound -1 gives 0; row 1 has no BM25: 0
    assert fused[3].score == pytest.approx(0.5 * 0.5)
    assert fused[1].score == pytest.approx(0.5 * 1.0)


def test_weighted_alpha_extremes_follow_one_list():
    """alpha 1 orders by cosine, alpha 0 orders by BM25."""

    # Shared chunks, opposite orders
    vector = hits([(1, 0.9), (2, 0.5)])
    keyword = hits([(2, 30.0), (1, 10.0)])

    # Vector order, then keyword order
    assert [f.row for f in weighted_fuse(vector, keyword, alpha=1.0)] == [1, 2]
    assert [f.row for f in weighted_fuse(vector, keyword, alpha=0.0)] == [2, 1]


def test_weighted_uses_exact_missing_scores():
    """A keyword-only chunk with a known cosine is scored with it instead of the lower bound."""

    # Row 3 is only in the keyword list
    vector = hits([(1, 0.8)])
    keyword = hits([(3, 20.0)])
    without = {f.row: f.score for f in weighted_fuse(vector, keyword, alpha=0.5)}
    exact = {f.row: f.score for f in weighted_fuse(vector, keyword, alpha=0.5, vector_scores={3: 0.7})}

    # The exact cosine raises its score
    assert exact[3] == pytest.approx(0.5 * 1.7 / 1.8 + 0.5 * 1.0)
    assert exact[3] > without[3]
