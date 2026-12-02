# Hybrid Search RAG UI

**Status:** Done. All 5 steps built, each with its doc and screenshots; 44 tests pass.

The Hybrid Search RAG UI starts from the [Advanced RAG UI](../../02.%20Advanced%20RAG/04.%20UI/) (follow-up chat, pipeline panel, evaluation presets, stage analytics) and add views that make keyword search and fusion visible, one feature per commit, each with its numbered design doc in `docs/`.

## Steps

<table width="100%">
<thead><tr><th><img src="../../assets/spacer.png" align="right" width="51" height="1">Step</th><th><img src="../../assets/spacer.png" align="right" width="272" height="1">Feature</th><th><img src="../../assets/spacer.png" align="right" width="907" height="1">What it shows</th><th><img src="../../assets/spacer.png" align="right" width="168" height="1">Status</th></tr></thead>
<tbody>
<tr><td>1</td><td>Project base</td><td>Copy of the Advanced RAG UI on port 5175, talking to the Hybrid API on 8002</td><td><a href="docs/01.%20UI%20Project%20Base.md">Done (doc 01)</a></td></tr>
<tr><td>2</td><td>Retrieval details</td><td>For every candidate: vector rank, keyword rank, fused rank, cosine and BM25; list sizes and part timings</td><td><a href="docs/02.%20Retrieval%20Details%20in%20the%20Pipeline%20Panel.md">Done (doc 02)</a></td></tr>
<tr><td>3</td><td>Two lists and fusion</td><td>Keyword and vector lists side by side and how each candidate's fused rank came from them (matched terms left for a later API change, doc 03)</td><td><a href="docs/03.%20Two%20Lists%20and%20Fusion%20View.md">Done (doc 03)</a></td></tr>
<tr><td>4</td><td>Evaluation presets</td><td>Evals page comparing vector, keyword and hybrid presets with chunk-level metrics</td><td><a href="docs/04.%20Evaluation%20Presets%20and%20Evidence%20Metrics.md">Done (doc 04)</a></td></tr>
<tr><td>5</td><td>Settings and overview</td><td>Retrieval mode and fusion settings in the sidebar; the UI overview</td><td><a href="docs/05.%20Hybrid%20Settings%20and%20UI%20Overview.md">Done (doc 05)</a></td></tr>
</tbody>
</table>

## Run

```bash
cd "03. Hybrid Search RAG/04. UI"
npm install
npm run dev        # http://localhost:5175, needs the API on port 8002
npm test
```

## Navigation

Previous: [03. API](../03.%20API/) | [Hybrid Search RAG](../README.md)
