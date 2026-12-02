"""
RAG service (online query pipeline).

This file runs the full Hybrid Search RAG query pipeline for one question:

    rewrite -> vector + keyword search -> fuse -> rerank -> select chunks
    -> (compress) -> generate

The rewriter turns the question (and the recent chat turns) into a
standalone question and a search query. The search query goes to vector
search and to BM25 keyword search, and the two lists are fused into the
candidate chunks (doc 06). The reranker scores them against the standalone question,
and the selector keeps the best few. If compression is switched on, only
the sentences of the kept chunks that help answer are kept. The generator
answers the standalone question from the kept (and compressed) chunks only.

It returns the answer, the sources used (citations), the usage of the run
(tokens, cost, time) and a trace of every stage: the questions at each step,
every candidate with its vector rank, keyword rank, fused rank, cosine and
BM25 scores, reranker score and whether it was kept,
and the tokens, cost and time of each stage. If no chunk is kept (empty index or nothing
relevant), it returns the fixed not-found answer without calling the chat
model. Like the ingestion service, it knows nothing about HTTP.
"""

# Imports
from app.generation.prompts import NOT_FOUND_ANSWER, build_messages, source_label
from app.core.logging import get_logger, is_debug, log_detail, log_step, preview
from app.services.usage import track_stage, track_usage
from app.compression.compressor import compress_chunks
from app.reranking.reranker import RankedChunk, rerank
from app.vectorstore.faiss_store import SearchResult
from app.generation.generator import generate_answer
from app.retrieval.hybrid import hybrid_candidates
from app.reranking.selector import select_chunks
from app.rewriting.rewriter import rewrite_query
from app.fusion.fusion import FusedResult
from app.core.config import get_settings
from dataclasses import dataclass, field
import time
import re


# Logger for pipeline steps
log = get_logger(__name__)

# Pipeline stages in order, as named in the trace and the usage events
STAGES = ("rewrite", "retrieve", "rerank", "compress", "generate")


@dataclass
class Source:
    """One kept chunk shown to the user as a citation."""

    # Citation number used in the answer, for example 1 for [1]
    number: int

    # Short label, for example "report.pdf, page 3"
    label: str

    # Cosine similarity between the search query and the chunk
    score: float

    # The chunk text sent to the model
    text: str

    # File name and page (PDF only), so the UI can open the exact page
    source: str = ""
    page: int | None = None

    # Reranker score (0 to 10) and position before reranking
    rerank_score: float | None = None
    retrieval_rank: int | None = None


@dataclass
class Usage:
    """Tokens, cost and time of one query."""

    # Tokens used by the query embedding and the chat model (rewrite, rerank, answer)
    embedding_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    # Cost in US dollars and Indian rupees, and total time in milliseconds
    cost_usd: float = 0.0
    cost_inr: float = 0.0
    latency_ms: int = 0


@dataclass
class TraceCandidate:
    """One retrieved candidate and what happened to it."""

    # Position after fusion (before reranking) and after reranking (1 = best)
    retrieval_rank: int
    final_rank: int

    # Where the chunk comes from
    label: str
    source: str
    page: int | None

    # Cosine similarity and reranker score (None when not reranked)
    similarity: float
    rerank_score: float | None

    # Sent to the generator, and its citation number when sent
    kept: bool
    citation: int | None = None

    # Position in the vector and keyword top lists (None when not in that list)
    vector_rank: int | None = None
    keyword_rank: int | None = None

    # Row of the chunk in the store (the id shared by FAISS and BM25)
    row: int = -1

    # BM25 score of the chunk for the search query, and its fused score
    keyword_score: float | None = None
    fused_score: float | None = None


@dataclass
class Trace:
    """What every stage of the pipeline did for one question."""

    # The question at each step
    original_question: str = ""
    standalone_question: str = ""
    search_query: str = ""

    # Whether each model stage ran, and why or why not
    rewritten: bool = False
    rewrite_reason: str = ""
    reranked: bool = False
    rerank_reason: str = ""
    selection_reason: str = ""

    # Whether compression ran, why, and the context size before and after (characters)
    compressed: bool = False
    compression_reason: str = ""
    context_chars_before: int = 0
    context_chars_after: int = 0

    # Retrieval mode, fusion method, and how many chunks the vector list, the keyword list and their union held
    retrieval_mode: str = ""
    fusion_method: str = ""
    vector_count: int = 0
    keyword_count: int = 0
    union_count: int = 0

    # Milliseconds of each part of the retrieve stage: vector search, keyword search, fusion
    retrieval_timings_ms: dict = field(default_factory=dict)

    # Rows of the vector and keyword lists in rank order (for the chunk-level evaluation)
    vector_rows: list[int] = field(default_factory=list)
    keyword_rows: list[int] = field(default_factory=list)

    # Every candidate, in final order
    candidates: list[TraceCandidate] = field(default_factory=list)

    # Milliseconds spent in each stage
    timings_ms: dict = field(default_factory=dict)

    # Tokens, cost (USD and Rs) and time of each stage
    stage_usage: dict = field(default_factory=dict)


@dataclass
class RagAnswer:
    """The answer, the sources it was generated from, the usage and the trace of the run."""

    # Answer text from the chat model (or the fixed not-found answer)
    answer: str

    # Kept chunks in citation order
    sources: list[Source]

    # Tokens, cost and time
    usage: Usage = field(default_factory=Usage)

    # What each stage did
    trace: Trace = field(default_factory=Trace)


def elapsed_ms(start: float) -> int:
    """Milliseconds since start."""

    # perf_counter is in seconds
    return round((time.perf_counter() - start) * 1000)


def build_trace_candidates(chunks: list[RankedChunk], sent: list[RankedChunk], fused: list[FusedResult]) -> list[TraceCandidate]:
    """Describe every candidate in final order, with its fusion details and the citation number of those sent."""

    # Citation number of every chunk that was sent, by object identity
    citations = {id(chunk): number for number, chunk in enumerate(sent, start=1)}

    # One entry per candidate
    candidates = []
    for final_rank, chunk in enumerate(chunks, start=1):
        meta = chunk.result.document.metadata
        citation = citations.get(id(chunk))

        # Fusion details of this candidate (its fused position is its retrieval rank)
        details = fused[chunk.retrieval_rank - 1] if chunk.retrieval_rank <= len(fused) else None
        candidates.append(TraceCandidate(
            retrieval_rank=chunk.retrieval_rank,
            final_rank=final_rank,
            label=source_label(meta),
            source=meta.get("source", ""),
            page=meta.get("page"),
            similarity=round(chunk.result.score, 4),
            rerank_score=chunk.rerank_score,
            kept=citation is not None,
            citation=citation,
            vector_rank=details.vector_rank if details else None,
            keyword_rank=details.keyword_rank if details else None,
            row=chunk.result.row,
            keyword_score=round(details.keyword_score, 3) if details and details.keyword_score is not None else None,
            fused_score=round(details.score, 5) if details else None,
        ))
    return candidates


def log_candidates(candidates: list[TraceCandidate]) -> None:
    """One log line per candidate: new rank, fused rank, vector and keyword ranks, scores, kept mark, file and page."""

    # Kept chunks are marked with "keep", the others are dimmed; "-" means not in that list
    for candidate in candidates:
        score = "-" if candidate.rerank_score is None else f"{candidate.rerank_score:.0f}"
        mark = "[green]keep[/]" if candidate.kept else "[dim]drop[/]"
        page = f"p.{candidate.page}" if candidate.page else "-"
        ranks = f"vec={candidate.vector_rank or '-'} kw={candidate.keyword_rank or '-'}"
        log_detail(log, f"#{candidate.final_rank}", f"{mark}  was #{candidate.retrieval_rank}  {ranks}  sim=[cyan]{candidate.similarity:.3f}[/]  score=[cyan]{score}[/]  {candidate.source}  [dim]{page}[/]")


def stage_usage(stages: dict, usd_to_inr: float) -> dict:
    """Usage of every stage in pipeline order, with the cost in rupees added."""

    # Zero usage for a stage that did not run (for example generate on a not-found answer)
    empty = {"embedding_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "latency_ms": 0}

    # Copy each stage and add its rupee cost
    usage = {}
    for name in STAGES:
        values = dict(stages.get(name, empty))
        values["cost_inr"] = round(values["cost_usd"] * usd_to_inr, 4)
        usage[name] = values
    return usage


def log_stage_usage(usage: dict) -> None:
    """One log line per stage: tokens in and out, rupees and time."""

    # Aligned columns so stages can be compared at a glance
    for name, values in usage.items():
        tokens_in = values["prompt_tokens"] + values["embedding_tokens"]
        log_detail(log, name, f"in=[cyan]{tokens_in:>5}[/]  out=[cyan]{values['completion_tokens']:>4}[/]  Rs [cyan]{values['cost_inr']:.4f}[/]  [dim]{values['latency_ms']} ms[/]")


def answer_question(question: str, history: list[dict] | None = None, usage_kind: str = "query") -> RagAnswer:
    """Rewrite, retrieve, rerank, select and generate, and return the answer with sources and trace.

    history holds earlier turns as {"question": ..., "answer": ...}, oldest
    first. usage_kind names the recorded run: "query" for user questions,
    "eval_query" when an evaluation run asks the question.
    """

    # Read the shared settings, start the clock and an empty trace
    settings = get_settings()
    start = time.perf_counter()
    trace = Trace(original_question=question)
    limit = 300 if is_debug(log) else 64

    # The question being answered
    log.info(f"  [bold]{'question':<12}[/]  \"{preview(question, 120)}\"  [dim]kind={usage_kind}  history={len(history or [])}[/]")

    # Measure tokens, cost and time of this query
    with track_usage(usage_kind, question=question[:300]) as meter:

        # Stage 1: condense and rewrite the question
        with track_stage(meter, "rewrite"), log_step(log, "rewrite") as step:
            rewrite = rewrite_query(question, history)
            step["reason"] = rewrite.reason
        trace.standalone_question = rewrite.standalone_question
        trace.search_query = rewrite.search_query
        trace.rewritten = rewrite.rewritten
        trace.rewrite_reason = rewrite.reason
        if rewrite.rewritten:
            log_detail(log, "standalone", f"\"{preview(rewrite.standalone_question, limit + 60)}\"")
            log_detail(log, "search", f"\"{preview(rewrite.search_query, limit + 60)}\"")

        # Stage 2: vector and keyword search with the search query, fused into the candidates
        with track_stage(meter, "retrieve"), log_step(log, "retrieve") as step:
            retrieval = hybrid_candidates(rewrite.search_query)
            candidates = retrieval.candidates
            step["vector"] = retrieval.vector_count
            step["keyword"] = retrieval.keyword_count
            step["union"] = retrieval.union_count
            step["candidates"] = len(candidates)
            step["mode"] = retrieval.retrieval_mode
            step["fusion"] = retrieval.fusion_method
        trace.retrieval_mode = retrieval.retrieval_mode
        trace.fusion_method = retrieval.fusion_method
        trace.retrieval_timings_ms = retrieval.timings_ms
        trace.vector_rows = retrieval.vector_rows
        trace.keyword_rows = retrieval.keyword_rows
        if retrieval.timings_ms:
            parts = retrieval.timings_ms
            log_detail(log, "parts", f"vector=[cyan]{parts['vector']:.0f} ms[/]  keyword=[cyan]{parts['keyword']:.2f} ms[/]  fusion=[cyan]{parts['fusion']:.3f} ms[/]")
        trace.vector_count = retrieval.vector_count
        trace.keyword_count = retrieval.keyword_count
        trace.union_count = retrieval.union_count

        # Stage 3: score the candidates against the standalone question
        with track_stage(meter, "rerank"), log_step(log, "rerank") as step:
            outcome = rerank(rewrite.standalone_question, candidates)
            step["reason"] = outcome.reason
        trace.reranked = outcome.reranked
        trace.rerank_reason = outcome.reason

        # Stage 4: keep the chunks that pass the threshold and limits
        selection = select_chunks(outcome)
        trace.selection_reason = selection.reason
        log_detail(log, "select", f"kept=[cyan]{len(selection.kept)}[/] of {len(outcome.chunks)}  [dim]{selection.reason}[/]")

        # Stage 5 (optional): keep only the useful sentences of the kept chunks
        with track_stage(meter, "compress"):
            compression = compress_chunks(rewrite.standalone_question, [chunk.result.document for chunk in selection.kept])
        sent = [selection.kept[index] for index in compression.kept_indexes]
        context = [SearchResult(document, chunk.result.score) for chunk, document in zip(sent, compression.chunks)]
        trace.compressed = compression.compressed
        trace.compression_reason = compression.reason
        trace.context_chars_before = compression.chars_before
        trace.context_chars_after = compression.chars_after
        if compression.compressed:
            log_detail(log, "compress", f"chars=[cyan]{compression.chars_before}[/] -> [cyan]{compression.chars_after}[/]  chunks={len(selection.kept)} -> {len(sent)}")

        # Every candidate with its rank, score and citation number
        trace.candidates = build_trace_candidates(outcome.chunks, sent, retrieval.fused)
        log_candidates(trace.candidates)

        # Nothing to answer from: fixed answer without calling the chat model
        if not context:
            log.info(f"  [yellow]no chunks kept ({selection.reason}), returning the not-found answer[/]")
            answer = NOT_FOUND_ANSWER

        # Stage 6: answer the standalone question from the kept chunks
        else:
            messages = build_messages(rewrite.standalone_question, context)
            log.debug(f"      [dim]prompt[/]\n{preview(messages[1]['content'], 20000)}")
            with track_stage(meter, "generate"), log_step(log, "generate", model=settings.azure_openai_deployment_name) as step:
                answer = generate_answer(messages)
                step["context_chars"] = len(messages[1]["content"])

            # The answer and the sources it cites
            cited = sorted({int(number) for number in re.findall(r"\[(\d+)\]", answer)})
            log_detail(log, "answer", f"\"{preview(answer, limit + 60)}\"")
            log_detail(log, "cited", f"{cited or 'none'}  [dim]of {len(context)} sent[/]")

        # Keep the number of sources with the saved event
        meter.details["sources"] = len(context)
        meter.details["candidates"] = len(candidates)
        meter.details["retrieval_mode"] = retrieval.retrieval_mode

    # Tokens, cost and time of every stage (a stage that did not run counts as zero)
    trace.stage_usage = stage_usage(meter.stages, settings.usd_to_inr)
    trace.timings_ms = {name: values["latency_ms"] for name, values in trace.stage_usage.items()}
    log_stage_usage(trace.stage_usage)

    # Number the sources the same way as the context blocks in the prompt (text as sent)
    sources = [
        Source(
            number=number,
            label=source_label(result.document.metadata),
            score=round(result.score, 4),
            text=result.document.text,
            source=result.document.metadata.get("source", ""),
            page=result.document.metadata.get("page"),
            rerank_score=chunk.rerank_score,
            retrieval_rank=chunk.retrieval_rank,
        )
        for number, (chunk, result) in enumerate(zip(sent, context), start=1)
    ]

    # Usage of the whole run
    cost = meter.cost(settings)
    total_tokens = meter.embedding_tokens + meter.prompt_tokens + meter.completion_tokens
    log.info(f"  [bold]{'usage':<12}[/]  tokens=[cyan]{total_tokens}[/]  cost=[cyan]${cost:.6f}[/]  inr=[cyan]Rs {cost * settings.usd_to_inr:.4f}[/]")
    usage = Usage(
        embedding_tokens=meter.embedding_tokens,
        prompt_tokens=meter.prompt_tokens,
        completion_tokens=meter.completion_tokens,
        cost_usd=round(cost, 6),
        cost_inr=round(cost * settings.usd_to_inr, 4),
        latency_ms=elapsed_ms(start),
    )

    return RagAnswer(answer=answer, sources=sources, usage=usage, trace=trace)
