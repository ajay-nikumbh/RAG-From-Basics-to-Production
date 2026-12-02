"""
Fusion package (online query, after retrieval).

Merges the keyword (BM25) and vector ranked lists into one candidate list,
with Reciprocal Rank Fusion by default or weighted fusion of normalised
scores as a setting. The code is added step by step.
"""
