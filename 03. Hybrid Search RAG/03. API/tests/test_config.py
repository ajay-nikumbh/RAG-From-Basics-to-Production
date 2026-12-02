"""
Tests for the Hybrid Search RAG settings.

Checks the default values of the new stage settings, that each one can be
changed from an environment variable without reading real secrets, and that
override_settings() changes values only inside its block.
"""

# Imports
from app.core.config import Settings, get_settings, override_settings
from pydantic import ValidationError
import pytest


def test_stage_defaults():
    """Rewriting and reranking are on, compression is off, limits are sensible."""

    # Build settings without the .env file so only defaults are used
    settings = Settings(_env_file=None)

    # Stage switches
    assert settings.rewrite_enabled is True
    assert settings.rerank_enabled is True
    assert settings.compression_enabled is False

    # Candidate count and chunk limits
    assert settings.candidate_k == 10
    assert 0 <= settings.rerank_threshold <= 10
    assert 1 <= settings.min_chunks <= settings.max_chunks <= settings.candidate_k


def test_stage_settings_read_from_environment(monkeypatch):
    """Environment variables override the defaults and are converted to the right type."""

    # Set a few variables as strings, the way a .env file provides them
    monkeypatch.setenv("RERANK_ENABLED", "false")
    monkeypatch.setenv("CANDIDATE_K", "20")
    monkeypatch.setenv("RERANK_THRESHOLD", "6.5")

    # Build settings without the .env file
    settings = Settings(_env_file=None)

    # Values are converted to bool, int and float
    assert settings.rerank_enabled is False
    assert settings.candidate_k == 20
    assert settings.rerank_threshold == 6.5


def test_override_settings_applies_inside_block_only():
    """Inside the block get_settings() returns the changed copy; outside, the shared settings."""

    # The shared value before
    shared = get_settings()
    before = shared.rerank_enabled

    # Inside the block the value is changed on a copy
    with override_settings(rerank_enabled=not before):
        assert get_settings().rerank_enabled is (not before)
        assert get_settings() is not shared

    # After the block the shared settings are back and unchanged
    assert get_settings() is shared
    assert shared.rerank_enabled is before


def test_hybrid_settings_defaults():
    """The hybrid retrieval settings default to the values chosen in the notes."""

    # Defaults without any environment variables
    settings = Settings(_env_file=None)
    assert (settings.retrieval_mode, settings.fusion_method, settings.rrf_k, settings.fusion_alpha) == ("hybrid", "rrf", 60, 0.5)
    assert (settings.keyword_top_k, settings.bm25_k1, settings.bm25_b, settings.keyword_stemming) == (10, 1.2, 0.75, False)


def test_hybrid_settings_from_environment(monkeypatch):
    """Mode, fusion method and alpha can be changed from environment variables."""

    # Set the variables for this test only
    monkeypatch.setenv("RETRIEVAL_MODE", "vector")
    monkeypatch.setenv("FUSION_METHOD", "weighted")
    monkeypatch.setenv("FUSION_ALPHA", "0.3")
    settings = Settings(_env_file=None)
    assert (settings.retrieval_mode, settings.fusion_method, settings.fusion_alpha) == ("vector", "weighted", 0.3)


def test_invalid_hybrid_settings_are_rejected():
    """An unknown mode or method, or alpha outside 0 to 1, is an error at startup."""

    # Each bad value fails validation
    for bad in ({"retrieval_mode": "sparse"}, {"fusion_method": "condorcet"}, {"fusion_alpha": 1.5}):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **bad)
