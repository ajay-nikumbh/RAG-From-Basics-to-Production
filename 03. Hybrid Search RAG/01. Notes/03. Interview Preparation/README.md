# 03. Interview Preparation

Hybrid Search RAG from an interview point of view: explanations to say out loud, the diagram to draw, questions and answers on BM25, dense retrieval, fusion and evaluation, the three papers, worked numbers, and the before-and-after story against Advanced RAG.

The preparation is split into small docs. Docs 01 to 04 explain the concepts, papers and numbers (updated with the final fusion decision); doc 05 gives the results of the Hybrid API and its evaluation and the project story.

<table width="100%">
<thead><tr><th><img src="../../../assets/spacer.png" align="right" width="45" height="1">#</th><th><img src="../../../assets/spacer.png" align="right" width="496" height="1">Doc</th><th><img src="../../../assets/spacer.png" align="right" width="790" height="1">What it covers</th><th><img src="../../../assets/spacer.png" align="right" width="67" height="1">Status</th></tr></thead>
<tbody>
<tr><td>1</td><td><a href="01.%20Explanations%20and%20the%20Whiteboard%20Diagram.md">Explanations and the Whiteboard Diagram</a></td><td>How to structure an answer, the 30-second and 2-minute explanations, the diagram to draw, what you can claim before the API exists</td><td>Done</td></tr>
<tr><td>2</td><td><a href="02.%20Concept%20Questions%20and%20Answers.md">Concept Questions and Answers</a></td><td>BM25, text analysis, dense blind spots, learned sparse retrieval, score scales, RRF, weighted fusion, reranking, evaluation, cost</td><td>Done</td></tr>
<tr><td>3</td><td><a href="03.%20Research%20Paper%20Questions%20and%20Answers.md">Research Paper Questions and Answers</a></td><td>RRF (2009), fusion functions (2022), Blended RAG (2024): what each claims, what the tables show, what we took from it</td><td>Done</td></tr>
<tr><td>4</td><td><a href="04.%20Worked%20Numbers%20System%20Design%20and%20Rapid%20Fire.md">Worked Numbers, System Design and Rapid Fire</a></td><td>Numbers to derive on a whiteboard, production design, debugging a bad answer, rapid-fire round, mistakes that cost points</td><td>Done</td></tr>
<tr><td>5</td><td><a href="05.%20Project%20Results%20and%20Story.md">Project Results and Story</a></td><td>Evaluation against the Advanced RAG baseline, cost and latency, the project story with final numbers</td><td>Done</td></tr>
</tbody>
</table>

```mermaid
flowchart LR
    A[01 explain<br/>and draw] --> B[02 concepts]
    B --> C[03 papers]
    C --> D[04 numbers,<br/>design]
    D --> E[05 results<br/>and story]
```

Related: [Advanced RAG Interview Preparation](../../../02.%20Advanced%20RAG/01.%20Notes/03.%20Interview%20Preparation/).

## Navigation

Previous: [02. Research Paper Explained](../02.%20Research%20Paper%20Explained/) | [Notes](../README.md)
