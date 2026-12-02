# Hybrid Search RAG UI

**Status:** Done.

A React app for the Hybrid Search RAG API. It starts from the [Advanced RAG UI](../../02.%20Advanced%20RAG/04.%20UI/) (follow-up chat, pipeline panel, evaluation presets, stage analytics) and makes keyword search and fusion visible: where every candidate came from (vector list, keyword list or both), the two lists next to the fused order, and the retrieval presets compared with chunk-level evidence metrics.

<img src="docs/images/showcase/showcase-hybrid-dark.png" width="100%" alt="Hybrid Search RAG answer naming the December 2018 Wikipedia dump, with the pipeline panel open: retrieval tiles and the candidate table where the cited chunk was found by keyword search only, fused rank 6, reranker score 10">

## Showcase

All screenshots are from the running app with real answers (gpt-4o-mini, text-embedding-3-small, FAISS plus BM25, weighted fusion). One private file of the local index is left out of the screenshots.

### 1. Where every candidate came from

<img src="docs/images/02-pipeline-retrieval.png" width="100%" alt="Pipeline panel for the rag-corpus question with retrieval tiles, stage timings and the candidate table with found-by badges, vector and keyword ranks, cosine and BM25">

"What document collection does RAG retrieve from?", the question Advanced RAG answered vaguely. The cited chunk has a Keyword badge, no vector rank, keyword rank 4 and the lowest cosine of the top three; fusion placed it 6th and the reranker gave it 10 and moved it to rank 1.

### 2. Two lists and fusion

<img src="docs/images/03-fusion-view.png" width="100%" alt="Fusion view: vector list, fused candidates and keyword list side by side, with the fused rank each list position became">

The vector list, the fused candidates and the keyword list side by side, including what fusion cut: here weighted fusion kept 8 keyword positions and only 3 vector positions.

### 3. Retrieval presets with evidence metrics

<img src="docs/images/04-preset-comparison.png" width="100%" alt="Preset comparison of vector, keyword, hybrid RRF, hybrid weighted and RRF with 15 candidates, three runs each">

Presets A (vector only, the Advanced RAG baseline) to E, each averaged over three runs. The file hit rate is 100 percent everywhere; the evidence rows show the difference: the answer chunk is kept for 60 percent of questions with vector only and 97 percent with weighted hybrid.

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="723" height="1">Vector only: answer chunk missed on 4 questions</th><th><img src="../../assets/spacer.png" align="right" width="676" height="1">Weighted hybrid: answer chunk kept on all 10</th></tr></thead>
<tbody>
<tr><td><img src="docs/images/04-results-vector.png" width="100%" alt="Results table for vector only with evidence crosses on four questions"></td><td><img src="docs/images/04-results-weighted.png" width="100%" alt="Results table for weighted hybrid with evidence ticks on every answerable question"></td></tr>
</tbody>
</table>

### 4. Dark and light theme, with the retrieval settings in the sidebar

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="622" height="1">Dark</th><th><img src="../../assets/spacer.png" align="right" width="777" height="1">Light</th></tr></thead>
<tbody>
<tr><td><img src="docs/images/05-chat-dark.png" width="100%" alt="The rag-components answer naming DPR and BART-large, dark theme"></td><td><img src="docs/images/05-chat-light.png" width="100%" alt="The same answer in light theme"></td></tr>
</tbody>
</table>

The rag-components answer, half right with vector search, now names both the Dense Passage Retriever and BART-large. The sidebar shows "Retrieval: hybrid, weighted 0.5" and "BM25: k1 1.2, b 0.75".

### 5. Cost and time per stage

<img src="docs/images/05-analytics.png" width="100%" alt="Analytics page: retrieve stage near zero cost and about a tenth of the time; rerank about two thirds of the cost">

Hybrid retrieval costs almost nothing: the retrieve stage is near Rs 0 per question, and keyword search and fusion take about a millisecond inside it.

## Run

1. Start the API (from `03. Hybrid Search RAG/03. API`, see its README):

   ```bash
   .venv/bin/uvicorn app.main:app --reload --port 8002
   ```

2. Start the UI (from `03. Hybrid Search RAG/04. UI`):

   ```bash
   npm install
   npm run dev
   ```

3. Open http://localhost:5175. The Naive (5173) and Advanced (5174) RAG UIs can run at the same time.

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="219" height="1">Command</th><th><img src="../../assets/spacer.png" align="right" width="1180" height="1">What it does</th></tr></thead>
<tbody>
<tr><td>npm run dev</td><td>Dev server with hot reload on port 5175; /api is proxied to FastAPI on port 8002</td></tr>
<tr><td>npm run build</td><td>Production build in dist/</td></tr>
<tr><td>npm test</td><td>Unit tests (Vitest), 44 tests</td></tr>
<tr><td>npm run lint</td><td>Lint (oxlint)</td></tr>
</tbody>
</table>

## Build Steps

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="55" height="1">Step</th><th><img src="../../assets/spacer.png" align="right" width="291" height="1">Feature</th><th><img src="../../assets/spacer.png" align="right" width="970" height="1">What it adds</th><th><img src="../../assets/spacer.png" align="right" width="83" height="1">Status</th></tr></thead>
<tbody>
<tr><td>1</td><td>Project base</td><td>Copy of the Advanced RAG UI on port 5175, talking to the Hybrid API on 8002</td><td>Done</td></tr>
<tr><td>2</td><td>Retrieval details</td><td>Retrieval tiles; for every candidate: found by, vector rank, keyword rank, fused rank, cosine and BM25</td><td>Done</td></tr>
<tr><td>3</td><td>Two lists and fusion</td><td>Vector list, fused candidates and keyword list side by side (matched terms left for a later API change)</td><td>Done</td></tr>
<tr><td>4</td><td>Evaluation presets</td><td>Retrieval presets averaged over runs; evidence in candidates, evidence kept, evidence MRR; evidence per case</td><td>Done</td></tr>
<tr><td>5</td><td>Settings and overview</td><td>Retrieval and BM25 settings in the sidebar; the UI overview and screenshots</td><td>Done</td></tr>
</tbody>
</table>

## Docs

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="49" height="1">#</th><th><img src="../../assets/spacer.png" align="right" width="483" height="1">Doc</th><th><img src="../../assets/spacer.png" align="right" width="867" height="1">Topic</th></tr></thead>
<tbody>
<tr><td>01</td><td><a href="docs/01.%20UI%20Project%20Base.md">UI Project Base</a></td><td>Why the UI starts from the Advanced RAG UI, what changed, ports for side by side running</td></tr>
<tr><td>02</td><td><a href="docs/02.%20Retrieval%20Details%20in%20the%20Pipeline%20Panel.md">Retrieval Details in the Pipeline Panel</a></td><td>Retrieval tiles, found-by badges, vector and keyword ranks, cosine and BM25 per candidate</td></tr>
<tr><td>03</td><td><a href="docs/03.%20Two%20Lists%20and%20Fusion%20View.md">Two Lists and Fusion View</a></td><td>The two lists next to the fused order, what fusion cut, why matched terms are not shown</td></tr>
<tr><td>04</td><td><a href="docs/04.%20Evaluation%20Presets%20and%20Evidence%20Metrics.md">Evaluation Presets and Evidence Metrics</a></td><td>Retrieval presets averaged over runs, evidence rows, run summary and per-case evidence</td></tr>
<tr><td>05</td><td><a href="docs/05.%20Hybrid%20Settings%20and%20UI%20Overview.md">Hybrid Settings and UI Overview</a></td><td>Retrieval and BM25 settings in the sidebar, the UI on one map, cost of hybrid retrieval</td></tr>
</tbody>
</table>

## Navigation

Previous: [03. API](../03.%20API/) | [Hybrid Search RAG](../README.md)
