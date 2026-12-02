# Hybrid Search RAG API

**Status:** In progress. Steps 1 to 7 done; step 8 (evaluation) in progress: presets and chunk-level metrics done (doc 08), runs next.

The Hybrid Search RAG API starts from the [Advanced RAG API](../../02.%20Advanced%20RAG/03.%20API/) (rewriting, reranking, threshold, trace, per-stage cost, evaluation presets) and add keyword search and fusion step by step, one feature per commit, each with its numbered design doc in `docs/`.

## Steps

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="52" height="1">Step</th><th><img src="../../assets/spacer.png" align="right" width="261" height="1">Feature</th><th><img src="../../assets/spacer.png" align="right" width="915" height="1">What it adds</th><th><img src="../../assets/spacer.png" align="right" width="170" height="1">Status</th></tr></thead>
<tbody>
<tr><td>1</td><td>Project base</td><td>Copy of the Advanced RAG API as the starting point, own data folders, port and settings</td><td><a href="docs/01.%20Project%20Base%20and%20Folder%20Structure.md">Done (doc 01)</a></td></tr>
<tr><td>2</td><td>Text analysis</td><td>Tokeniser for keyword search: lower-casing, punctuation, stop words, numbers and codes kept</td><td><a href="docs/02.%20Text%20Analysis%20for%20Keyword%20Search.md">Done (doc 02)</a></td></tr>
<tr><td>3</td><td>BM25 index</td><td>Keyword index over the same chunks, built at ingestion, saved and loaded with the FAISS index</td><td><a href="docs/03.%20BM25%20Index.md">Done (doc 03)</a></td></tr>
<tr><td>4</td><td>Keyword retrieval</td><td>Top N chunks by BM25 score for the search query</td><td><a href="docs/04.%20Keyword%20Retrieval.md">Done (doc 04)</a></td></tr>
<tr><td>5</td><td>Fusion</td><td>Reciprocal Rank Fusion and weighted score fusion of the keyword and vector lists</td><td><a href="docs/05.%20Fusion.md">Done (doc 05)</a></td></tr>
<tr><td>6</td><td>Pipeline integration</td><td>Fused candidates into the existing reranker and threshold; trace shows both lists and the fused order</td><td><a href="docs/06.%20Pipeline%20Integration%20and%20Trace.md">Done (doc 06)</a></td></tr>
<tr><td>7</td><td>Settings and logs</td><td>Retriever mode (vector, keyword, hybrid), fusion method, weights, per-stage cost and time</td><td><a href="docs/07.%20Settings%2C%20Logs%2C%20Cost%20and%20Time%20per%20Stage.md">Done (doc 07)</a></td></tr>
<tr><td>8</td><td>Evaluation</td><td>Chunk-level hit rate, recall of each retriever, presets comparing vector, keyword and hybrid against Advanced RAG</td><td>Planned</td></tr>
</tbody>
</table>

The stack stays the same: FastAPI, Azure OpenAI (gpt-4o-mini, text-embedding-3-small), FAISS, secrets in the repository root `.env`. BM25 is written in plain Python, with no extra library (decided in step 3, doc 03).

## Run

```bash
cd "03. Hybrid Search RAG/03. API"
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/uvicorn app.main:app --reload --port 8002
```

The API reads the repository root `.env` (names in `.env.example`). Interactive docs: http://127.0.0.1:8002/docs

## Navigation

Previous: [02. Papers](../02.%20Papers/) | [Hybrid Search RAG](../README.md) | Next: [04. UI](../04.%20UI/)
