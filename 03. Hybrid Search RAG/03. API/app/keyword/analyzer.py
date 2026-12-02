"""
Text analysis for keyword search.

This file turns text into the list of terms that BM25 compares. The same
function, analyze(), is used for chunk text at ingestion and for the search
query at question time, so a word in a question matches the same word in a
chunk.

The steps follow the basic concepts note 04:

1. Normalise: Unicode NFKC (turns PDF ligatures such as "fi" into plain
   letters) and lower-case.
2. Tokenise: split on anything that is not a letter or digit. Tokens joined
   by a hyphen or a dot that contain a digit (codes, model versions,
   decimals: "e-4021", "gpt-4o-mini", "1.2") are also kept whole, so a code
   matches in both forms. Word compounds such as "retrieval-augmented" are
   only split: keeping them whole as well counted those words twice and
   lowered the test set results (doc 02).
3. Remove stop words: a small English list plus "et" and "al", which come
   from citations in research papers, and the lone "s" left by possessives.
4. Stem (optional, off by default): remove a plural "s" from simple words.
"""

# Imports
import unicodedata
import re


# Letters and digits only: the basic parts of every token
PART_PATTERN = re.compile(r"[a-z0-9]+")

# Parts joined by a hyphen or a dot: "e-4021", "gpt-4o-mini", "1.2", "retrieval-augmented"
COMPOUND_PATTERN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)+")

# Very common words that carry little meaning, plus citation words from papers ("Lewis et al.")
STOP_WORDS = frozenset(
    "a an the of to in for on and or is are was were be by with as at from that this it "
    "what which who does do how et al s".split()
)


def light_stem(term: str) -> str:
    """Remove a plural "s" from a simple word: "variants" to "variant", but not "class" or "gas"."""

    # Only plain words longer than three letters that end in a single "s"
    if len(term) > 3 and term.isalpha() and term.endswith("s") and not term.endswith("ss"):
        return term[:-1]

    # Everything else stays as it is
    return term


def normalize(text: str) -> str:
    """Unicode NFKC normalisation and lower-case."""

    # NFKC turns ligatures and full-width characters into plain ones, then lower-case
    return unicodedata.normalize("NFKC", text).lower()


def analyze(text: str, stemming: bool = False) -> list[str]:
    """Turn text into BM25 terms: parts of every token, plus compound tokens with a digit kept whole."""

    # Normalise once for both patterns
    clean = normalize(text)

    # Basic parts ("e", "4021") and whole compound tokens that contain a digit ("e-4021")
    parts = PART_PATTERN.findall(clean)
    compounds = [c for c in COMPOUND_PATTERN.findall(clean) if any(ch.isdigit() for ch in c)]

    # Drop stop words from the parts; stem them only when asked
    terms = [light_stem(p) if stemming else p for p in parts if p not in STOP_WORDS]

    # Compound tokens are added whole and never stemmed
    terms.extend(compounds)

    return terms
