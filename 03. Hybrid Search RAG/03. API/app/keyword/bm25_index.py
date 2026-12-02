"""
BM25 keyword index.

This file keeps an inverted index over the chunk texts: for every term, the
chunk rows that contain it and how often. Row i is the same chunk as row i of
the FAISS store, so a keyword hit and a vector hit for the same chunk share
one id.

BM25 score of a chunk for a query (basic concepts note 03), summed over the
query terms:

    idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))
    score  = idf(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))

where N is the number of chunks, df the number of chunks containing t, f how
often t occurs in the chunk, dl the chunk length in terms and avgdl the
average length. BM25 statistics are global (N, df, avgdl), so the index is
rebuilt from all chunks whenever a file is added or removed.

The index is plain Python (no extra library) and is saved as JSON next to
the FAISS files.
"""

# Imports
from app.keyword.analyzer import analyze
from collections import Counter
from pathlib import Path
import json
import math


# File name inside the index folder
BM25_FILE = "bm25.json"


class BM25Index:
    """An inverted index over chunk texts that scores chunks with BM25."""

    def __init__(self, k1: float = 1.2, b: float = 0.75, stemming: bool = False):
        """Create an empty index with the BM25 parameters and the analysis setting."""

        # BM25 parameters: term frequency saturation and length normalisation
        self.k1 = k1
        self.b = b

        # Whether chunk and query terms are stemmed (must match at index and query time)
        self.stemming = stemming

        # Length of every chunk in terms, by row
        self.lengths: list[int] = []

        # Inverted index: term -> {row: term frequency}
        self.postings: dict[str, dict[int, int]] = {}

    @property
    def count(self) -> int:
        """Number of chunks in the index."""

        # One length per chunk
        return len(self.lengths)

    @property
    def average_length(self) -> float:
        """Average chunk length in terms (0 for an empty index)."""

        # Avoid dividing by zero on an empty index
        return sum(self.lengths) / self.count if self.count else 0.0

    def build(self, texts: list[str]) -> None:
        """Index the chunk texts from scratch; row i is texts[i]."""

        # Start empty
        self.lengths = []
        self.postings = {}

        # Count the terms of every chunk and record its length
        for row, text in enumerate(texts):
            counts = Counter(analyze(text, self.stemming))
            self.lengths.append(sum(counts.values()))
            for term, frequency in counts.items():
                self.postings.setdefault(term, {})[row] = frequency

    def idf(self, term: str) -> float:
        """Inverse document frequency: rare terms count more (0 for unknown terms)."""

        # Chunks that contain the term
        df = len(self.postings.get(term, {}))
        if df == 0:
            return 0.0

        # Lucene's BM25 idf, never negative
        return math.log(1 + (self.count - df + 0.5) / (df + 0.5))

    def scores(self, query: str) -> dict[int, float]:
        """BM25 score of every chunk that contains at least one query term, by row."""

        # Same analysis as the chunks
        terms = analyze(query, self.stemming)
        average = self.average_length
        result: dict[int, float] = {}

        # Add the contribution of each query term to each chunk that contains it
        for term in terms:
            idf = self.idf(term)
            for row, frequency in self.postings.get(term, {}).items():
                norm = self.k1 * (1 - self.b + self.b * self.lengths[row] / average)
                result[row] = result.get(row, 0.0) + idf * frequency * (self.k1 + 1) / (frequency + norm)

        return result

    def save(self, folder: Path) -> None:
        """Write the index to the folder as JSON."""

        # Make sure the folder exists
        folder.mkdir(parents=True, exist_ok=True)

        # Parameters, lengths and postings (row numbers become strings in JSON)
        data = {
            "k1": self.k1,
            "b": self.b,
            "stemming": self.stemming,
            "lengths": self.lengths,
            "postings": self.postings,
        }
        (folder / BM25_FILE).write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "BM25Index | None":
        """Load a saved index from the folder, or return None if there is none."""

        # Nothing saved yet
        path = folder / BM25_FILE
        if not path.exists():
            return None

        # Rebuild the object, turning row numbers back into integers
        data = json.loads(path.read_text(encoding="utf-8"))
        index = cls(data["k1"], data["b"], data["stemming"])
        index.lengths = data["lengths"]
        index.postings = {term: {int(row): f for row, f in rows.items()} for term, rows in data["postings"].items()}

        return index
