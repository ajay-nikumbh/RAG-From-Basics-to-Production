"""
Keyword search package (indexing and online query).

Turns chunk text and questions into terms (text analysis), keeps a BM25
inverted index over the same chunks as the FAISS index, and returns the top
chunks by BM25 score for a search query. The code is added step by step.
"""
