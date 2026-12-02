"""
Tests for the BM25 keyword index.

Checks the scores against the worked example of the basic concepts note 03,
the idf and length effects, saving and loading, and that the shared keyword
index is rebuilt when it does not match the store or the settings.
"""

# Imports
from app.services.keyword_index import get_keyword_index, rebuild_keyword_index
from app.services.vector_store import get_vector_store
from app.vectorstore.faiss_store import FaissStore
from app.keyword.bm25_index import BM25Index
from app.ingestion.document import Document
from app.core.config import get_settings
import numpy as np
import pytest


# The worked example of basic concepts note 03 (lengths 7, 9 and 8), worded without stop words
# so the analysed lengths are the same as in the note
NOTE_DOCS = [
    "employees get 8 sick days per year",
    "sick leave needs written approval line manager signs too",
    "new joiners get 12 days paid annual leave",
]


def test_worked_example_scores():
    """"sick days" ranks D1 first, then D3, then D2, with the scores from the note."""

    # Build the index over the three documents
    index = BM25Index()
    index.build(NOTE_DOCS)
    scores = index.scores("sick days")

    # Lengths, order and values
    assert index.lengths == [7, 9, 8]
    assert sorted(scores, key=scores.get, reverse=True) == [0, 2, 1]
    assert scores[0] == pytest.approx(0.991, abs=0.001)
    assert scores[2] == pytest.approx(0.470, abs=0.001)
    assert scores[1] == pytest.approx(0.447, abs=0.001)


def test_lengths_and_postings():
    """Each chunk's length and term frequencies are recorded by row."""

    # Two chunks, one term repeated
    index = BM25Index()
    index.build(["rag rag model", "dense retrieval"])

    # Lengths in terms and the inverted index
    assert index.lengths == [3, 2]
    assert index.postings["rag"] == {0: 2}
    assert index.average_length == 2.5


def test_rare_terms_get_higher_idf_and_unknown_terms_zero():
    """A term in one chunk counts more than a term in every chunk."""

    # "rag" is in all chunks, "faiss" in one
    index = BM25Index()
    index.build(["rag faiss", "rag model", "rag index"])

    # idf ordering and unknown term
    assert index.idf("faiss") > index.idf("rag") > 0
    assert index.idf("missing") == 0.0
    assert index.scores("missing words") == {}


def test_query_uses_the_same_analysis():
    """Stop words in the query are ignored and codes match in both forms."""

    # A chunk with an error code
    index = BM25Index()
    index.build(["error code E-4021 means timeout", "other text here"])

    # The code matches written with a space or a hyphen
    assert set(index.scores("What is E 4021?")) == {0}
    assert index.scores("e-4021")[0] > index.scores("4021")[0]


def test_save_and_load_round_trip(tmp_path):
    """A saved index loads with the same parameters, lengths, postings and scores."""

    # Build and save with non-default settings
    index = BM25Index(k1=1.5, b=0.5, stemming=True)
    index.build(NOTE_DOCS)
    index.save(tmp_path)

    # Load and compare
    loaded = BM25Index.load(tmp_path)
    assert (loaded.k1, loaded.b, loaded.stemming) == (1.5, 0.5, True)
    assert loaded.lengths == index.lengths
    assert loaded.postings == index.postings
    assert loaded.scores("sick days") == index.scores("sick days")


def test_load_returns_none_when_nothing_saved(tmp_path):
    """No bm25.json means no index."""

    # Empty folder
    assert BM25Index.load(tmp_path) is None


@pytest.fixture
def shared_store(tmp_path, monkeypatch):
    """A shared FAISS store with two chunks saved in a temporary index folder."""

    # Temporary index folder and fresh shared objects
    monkeypatch.setattr(get_settings(), "index_dir", tmp_path / "index")
    get_vector_store.cache_clear()
    get_keyword_index.cache_clear()

    # Save a small store, as an Advanced RAG index folder would contain
    store = FaissStore(3)
    store.add(np.eye(3)[:2], [Document("sick days policy"), Document("annual leave rules")])
    store.save(get_settings().index_dir)
    get_vector_store.cache_clear()

    yield
    get_vector_store.cache_clear()
    get_keyword_index.cache_clear()


def test_shared_index_is_built_when_missing(shared_store, monkeypatch):
    """With only FAISS files on disk, the keyword index is built from the chunks and saved."""

    # Small embedding size for the test store
    monkeypatch.setattr(get_settings(), "embedding_dimensions", 3)

    # Built, matching the store, and saved
    index = get_keyword_index()
    assert index.count == 2
    assert set(index.scores("sick")) == {0}
    assert (get_settings().index_dir / "bm25.json").exists()


def test_shared_index_is_rebuilt_when_settings_change(shared_store, monkeypatch):
    """A saved index built with other BM25 settings is rebuilt with the current ones."""

    # Save an index with different parameters
    monkeypatch.setattr(get_settings(), "embedding_dimensions", 3)
    old = BM25Index(k1=2.0)
    old.build(["sick days policy", "annual leave rules"])
    old.save(get_settings().index_dir)

    # The shared index uses the settings in force
    assert get_keyword_index().k1 == get_settings().bm25_k1


def test_rebuild_follows_the_store(tmp_path, monkeypatch):
    """After a file is removed from the store, rebuilding drops its chunks from keyword search."""

    # A store with two files
    monkeypatch.setattr(get_settings(), "index_dir", tmp_path)
    store = FaissStore(3)
    store.add(np.eye(3)[:2], [Document("sick days", {"source": "a.txt"}), Document("leave rules", {"source": "b.txt"})])
    index = rebuild_keyword_index(store, BM25Index())
    assert set(index.scores("sick")) == {0}

    # Remove one file and rebuild
    store.remove_source("a.txt")
    rebuild_keyword_index(store, index)
    assert index.count == 1
    assert index.scores("sick") == {}
