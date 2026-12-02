"""
Tests for the keyword search text analysis.

Checks normalisation, tokenisation with whole compound tokens, stop words
(including the citation words "et" and "al"), possessives and the optional
light stemming, using the hard cases from the basic concepts note 04.
"""

# Imports
from app.keyword.analyzer import analyze, light_stem, normalize


def test_lower_case_and_split_on_punctuation():
    """Words are lower-cased and split on anything that is not a letter or digit."""

    # Mixed case and punctuation
    assert analyze("Dense Retrieval, BM25!") == ["dense", "retrieval", "bm25"]


def test_stop_words_include_citation_words():
    """Common words and "et" / "al" from citations are removed."""

    # "et al." appears in almost every paper chunk
    assert analyze("Lewis et al. propose the RAG model") == ["lewis", "propose", "rag", "model"]


def test_not_is_kept():
    """Negation is meaningful and is not a stop word."""

    # "not" must survive analysis
    assert "not" in analyze("this is not allowed")


def test_codes_are_kept_whole_and_in_parts():
    """An error code matches both "E-4021" and "E 4021"."""

    # Parts first, then the whole token
    assert analyze("error code E-4021") == ["error", "code", "e", "4021", "e-4021"]


def test_model_names_and_decimals():
    """Hyphenated model names and decimals are kept whole as well as split."""

    # Both forms are present
    terms = analyze("gpt-4o-mini with k1 = 1.2")
    assert {"gpt", "4o", "mini", "gpt-4o-mini", "k1", "1", "2", "1.2"} <= set(terms)


def test_possessive_s_is_removed():
    """The lone "s" from "Self-RAG's" does not become a term."""

    # Unicode and ASCII apostrophes both split off the "s"
    assert analyze("Self-RAG's tokens") == ["self", "rag", "tokens"]
    assert analyze("Self-RAG\u2019s tokens") == ["self", "rag", "tokens"]


def test_word_compounds_are_only_split():
    """Hyphenated words without a digit are not added whole, so their words count once."""

    # A word compound and a code side by side
    assert analyze("retrieval-augmented model E-4021") == ["retrieval", "augmented", "model", "e", "4021", "e-4021"]


def test_sentence_end_dot_does_not_join_words():
    """A full stop followed by a space does not form a compound token."""

    # "2018." ends a sentence
    assert analyze("Released in 2018. Then updated") == ["released", "2018", "then", "updated"]


def test_pdf_ligatures_are_normalised():
    """NFKC turns the "fi" ligature found in PDF text into two letters."""

    # U+FB01 is the "fi" ligature
    assert normalize("\ufb01xed") == "fixed"
    assert analyze("\ufb01xed size") == ["fixed", "size"]


def test_stemming_is_off_by_default():
    """Without stemming, plural and singular stay different terms."""

    # Default call
    assert analyze("documents") == ["documents"]


def test_light_stemming_removes_plural_s():
    """With stemming on, a plural "s" is removed from simple words only."""

    # Plural, double s, short words, numbers and compounds
    assert analyze("variants documents class gas", stemming=True) == ["variant", "document", "class", "gas"]
    assert light_stem("4021s") == "4021s"
    assert analyze("GPT-4s", stemming=True) == ["gpt", "4s", "gpt-4s"]


def test_empty_and_stop_word_only_text():
    """Text without content words gives no terms."""

    # Empty text and only stop words
    assert analyze("") == []
    assert analyze("What is the") == []
