"""
Evaluation runner.

This file evaluates the whole Hybrid Search RAG pipeline against the
built-in test set (testset.json) and saves a report. For every test case it:

    1. asks the question through the normal query pipeline
    2. checks retrieval at file level: was the expected file among the
       candidates, and among the chunks kept for the answer?
    3. checks retrieval at chunk level: an evidence chunk is a chunk of the
       expected file that contains one of the case's evidence phrases. Was
       one in the vector list, in the keyword list, among the fused
       candidates (and at which rank), and among the kept chunks?
    4. grades the answer with the LLM judge, using the reference answer

Every result also keeps the pipeline trace (rewritten question, candidate
scores, kept chunks, time per stage), and every report records the pipeline
settings it ran with, so runs with different stages switched on can be
compared.

A run can use a preset (A to E) that changes only the retrieval: vector
only (the Advanced RAG baseline), keyword only, hybrid with RRF, hybrid
with weighted fusion, and hybrid with 15 candidates, as planned in the
notes (basic concepts note 13). The preset changes the settings only inside
the run's own thread, so questions asked in the chat at the same time use
the normal settings.

A run happens in a background thread, so POST /evals/runs returns at once.
The report is saved to data/evals/<id>.json after every case, so the UI can
poll it and show progress. Only one run can be active at a time. The summary
averages each metric, the retrieval hit rate, latency and cost.
"""

# Imports
from app.core.logging import get_logger, log_detail, log_spacer
from app.core.config import get_settings, override_settings
from app.services.vector_store import get_vector_store
from app.services.rag_service import answer_question
from app.services.usage import track_usage
from app.evals.judge import judge_answer
from datetime import datetime, timezone
from dataclasses import asdict
from pathlib import Path
import threading
import json
import uuid


# Logger for run progress
log = get_logger(__name__)

# The built-in test set, versioned with the code
TESTSET_FILE = Path(__file__).with_name("testset.json")

# A case passes when its overall score reaches this value
PASS_SCORE = 0.75

# Metrics averaged in the summary
METRICS = ("faithfulness", "answer_relevance", "context_precision", "correctness")

# The Advanced RAG stages every preset keeps: rewrite, rerank, threshold, no compression
ADVANCED_STAGES = {"rewrite_enabled": True, "rerank_enabled": True, "compression_enabled": False}

# Retrieval presets: only the retrieval changes, so differences come from it alone
PRESETS = {
    "A": {
        "name": "Vector (Advanced RAG)",
        "description": "Vector top 10 only: the Advanced RAG baseline",
        "changes": {**ADVANCED_STAGES, "retrieval_mode": "vector", "candidate_k": 10},
    },
    "B": {
        "name": "Keyword",
        "description": "BM25 top 10 only, same reranker",
        "changes": {**ADVANCED_STAGES, "retrieval_mode": "keyword", "candidate_k": 10},
    },
    "C": {
        "name": "Hybrid RRF",
        "description": "Vector and keyword top 10 fused with RRF (k = 60) into 10 candidates",
        "changes": {**ADVANCED_STAGES, "retrieval_mode": "hybrid", "fusion_method": "rrf", "candidate_k": 10},
    },
    "D": {
        "name": "Hybrid weighted",
        "description": "Weighted fusion, theoretical min-max, alpha 0.5, 10 candidates (the default since doc 09)",
        "changes": {**ADVANCED_STAGES, "retrieval_mode": "hybrid", "fusion_method": "weighted", "fusion_alpha": 0.5, "candidate_k": 10},
    },
    "E": {
        "name": "Hybrid RRF, 15 candidates",
        "description": "RRF with 15 candidates (vector top 15), fewer chunks displaced, higher rerank cost",
        "changes": {**ADVANCED_STAGES, "retrieval_mode": "hybrid", "fusion_method": "rrf", "candidate_k": 15},
    },
}

# Only one run at a time; ACTIVE holds the id of the run in progress
RUN_LOCK = threading.Lock()
ACTIVE: set[str] = set()


class RunInProgressError(Exception):
    """Raised when a run is started while another one is active."""


def load_testset() -> list[dict]:
    """Return the test cases from testset.json."""

    # One JSON list of cases
    return json.loads(TESTSET_FILE.read_text(encoding="utf-8"))


def report_path(run_id: str) -> Path:
    """Path of one saved report."""

    # One JSON file per run in the evals folder
    return get_settings().evals_dir / f"{run_id}.json"


def save_report(report: dict) -> None:
    """Write the report to its file."""

    # Create the folder on first use and replace the file
    path = report_path(report["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def get_report(run_id: str) -> dict | None:
    """Return one saved report, or None if it does not exist."""

    # Ids are generated hex strings; anything else cannot be a report
    if not run_id.isalnum():
        return None
    path = report_path(run_id)
    if not path.exists():
        return None

    # A "running" report whose thread is gone was interrupted (for example by a server restart)
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["status"] == "running" and run_id not in ACTIVE:
        report["status"] = "interrupted"
    return report


def list_reports() -> list[dict]:
    """Return every report without its per-case results, newest first."""

    # No folder yet means no runs yet
    folder = get_settings().evals_dir
    if not folder.exists():
        return []

    # Read each report and drop the long results list
    reports = [get_report(path.stem) for path in folder.glob("*.json")]
    summaries = [{key: value for key, value in report.items() if key != "results"} for report in reports if report]
    return sorted(summaries, key=lambda report: report["created_at"], reverse=True)


def summarize_results(results: list[dict]) -> dict:
    """Average the metrics, retrieval hit rate, latency and cost of finished cases."""

    # Cases that finished without an error
    done = [result for result in results if not result.get("error")]

    # Mean of one metric over the cases where it applies
    def mean(values):
        values = [value for value in values if value is not None]
        return round(sum(values) / len(values), 3) if values else None

    # Retrieval is only checked for cases with an expected file
    hits = [result["retrieval_hit"] for result in done if result["retrieval_hit"] is not None]
    candidate_hits = [result["candidate_hit"] for result in done if result.get("candidate_hit") is not None]

    # Share of cases with labelled evidence where the check is true
    def chunk_rate(name):
        values = [result["chunk"][name] for result in done if result.get("chunk")]
        return round(sum(values) / len(values), 3) if values else None

    # Costs of answering and grading, in US dollars and rupees
    cost = sum(result["answer_cost_usd"] + result["judge_cost_usd"] for result in done)
    rate = get_settings().usd_to_inr

    return {
        **{name: mean(result["metrics"][name]["score"] if result["metrics"].get(name) else None for result in done) for name in METRICS},
        "overall": mean(result["overall"] for result in done),
        "retrieval_hit_rate": round(sum(hits) / len(hits), 3) if hits else None,
        "candidate_hit_rate": round(sum(candidate_hits) / len(candidate_hits), 3) if candidate_hits else None,
        "vector_chunk_hit_rate": chunk_rate("vector_hit"),
        "keyword_chunk_hit_rate": chunk_rate("keyword_hit"),
        "candidate_chunk_hit_rate": chunk_rate("candidate_hit"),
        "kept_chunk_hit_rate": chunk_rate("kept_hit"),
        "candidate_chunk_mrr": mean(result["chunk"]["candidate_rr"] for result in done if result.get("chunk")),
        "passed": sum(1 for result in done if (result["overall"] or 0) >= PASS_SCORE),
        "failed_cases": len(results) - len(done),
        "avg_latency_ms": round(sum(result["latency_ms"] for result in done) / len(done)) if done else 0,
        "cost_usd": round(cost, 6),
        "cost_inr": round(cost * rate, 4),
    }


def normalize_text(text: str) -> str:
    """Lower-case text with runs of white space made single spaces, for phrase matching."""

    # PDF text breaks lines inside sentences
    return " ".join(text.lower().split())


def evidence_rows(case: dict) -> set[int]:
    """Rows of the chunks in the expected file that contain one of the case's evidence phrases."""

    # Cases without evidence phrases are not checked at chunk level
    phrases = [normalize_text(p) for p in case.get("evidence", [])]
    if not phrases:
        return set()

    # Search the chunks of the expected file in the shared store
    store = get_vector_store()
    return {
        row
        for row, chunk in enumerate(store.chunks)
        if chunk.metadata.get("source") == case.get("expected_source")
        and any(phrase in normalize_text(chunk.text) for phrase in phrases)
    }


def chunk_checks(evidence: set[int], trace) -> dict | None:
    """Chunk-level retrieval checks for one answered case, or None without evidence."""

    # Nothing to check without labelled evidence chunks
    if not evidence:
        return None

    # Fused candidate rows in fused order, and the kept rows
    fused = sorted(trace.candidates, key=lambda candidate: candidate.retrieval_rank)
    fused_rows = [candidate.row for candidate in fused]
    kept_rows = {candidate.row for candidate in trace.candidates if candidate.kept}

    # Fused rank of the first evidence chunk (0 when none is a candidate)
    first = next((rank for rank, row in enumerate(fused_rows, 1) if row in evidence), None)

    return {
        "evidence_rows": sorted(evidence),
        "vector_hit": bool(evidence & set(trace.vector_rows)),
        "keyword_hit": bool(evidence & set(trace.keyword_rows)),
        "candidate_hit": first is not None,
        "candidate_rank": first,
        "candidate_rr": round(1 / first, 3) if first else 0.0,
        "kept_hit": bool(evidence & kept_rows),
    }


def evaluate_case(case: dict) -> dict:
    """Answer one test case, check retrieval and grade the answer."""

    # Step 1: ask the question through the normal pipeline, recorded as an evaluation question
    rag = answer_question(case["question"], usage_kind="eval_query")
    sources = [source.source for source in rag.sources]
    candidate_sources = [candidate.source for candidate in rag.trace.candidates]

    # Step 2: retrieval hits when the expected file is among the kept chunks and among the candidates
    expected = case.get("expected_source")
    hit = (expected in sources) if expected else None
    candidate_hit = (expected in candidate_sources) if expected else None

    # Step 3: chunk-level checks against the case's evidence chunks
    chunk = chunk_checks(evidence_rows(case), rag.trace)

    # Step 4: grade the answer against the retrieved context and the reference
    with track_usage("eval_judge", question=case["question"][:300]) as meter:
        judgement = judge_answer(case["question"], rag.answer, [source.text for source in rag.sources], case.get("reference"))
        judge_cost = meter.cost(get_settings())

    return {
        "id": case["id"],
        "question": case["question"],
        "reference": case.get("reference"),
        "expected_source": expected,
        "answer": rag.answer,
        "sources": [
            {"number": s.number, "label": s.label, "source": s.source, "page": s.page, "score": s.score, "rerank_score": s.rerank_score}
            for s in rag.sources
        ],
        "metrics": {
            "faithfulness": asdict(judgement.faithfulness),
            "answer_relevance": asdict(judgement.answer_relevance),
            "context_precision": asdict(judgement.context_precision),
            "correctness": asdict(judgement.correctness) if judgement.correctness else None,
        },
        "relevant_chunks": judgement.relevant_chunks,
        "overall": judgement.overall(),
        "retrieval_hit": hit,
        "candidate_hit": candidate_hit,
        "chunk": chunk,
        "trace": asdict(rag.trace),
        "latency_ms": rag.usage.latency_ms,
        "answer_cost_usd": rag.usage.cost_usd,
        "judge_cost_usd": round(judge_cost, 6),
        "error": None,
    }


def run_evaluation(report: dict, cases: list[dict]) -> None:
    """Evaluate every case with the run's preset settings, saving the report after each one."""

    # The preset's settings apply to this thread only
    preset = PRESETS.get(report.get("preset") or "", {})
    with override_settings(**preset.get("changes", {})):
        evaluate_cases(report, cases)


def evaluate_cases(report: dict, cases: list[dict]) -> None:
    """Evaluate every case, saving the report after each one."""

    # Work through the cases in order; each case starts with an empty line
    try:
        for index, case in enumerate(cases, start=1):
            log_spacer()

            # One failing case is recorded and the run continues
            try:
                result = evaluate_case(case)
            except Exception as error:
                result = {"id": case["id"], "question": case["question"], "error": str(error)}
                log.warning(f"  case [bold]{case['id']}[/] failed: {error}")

            # Progress after each case
            report["results"].append(result)
            report["completed"] = index
            report["summary"] = summarize_results(report["results"])
            save_report(report)
            log.info(f"  [bold]eval {index}/{len(cases)}[/]  [cyan]{case['id']}[/]  overall=[cyan]{result.get('overall')}[/]")
            if not result.get("error"):
                scores = "  ".join(f"{name}={metric['score']}" for name, metric in result["metrics"].items() if metric)
                log_detail(log, "scores", f"hit={result['retrieval_hit']}  {scores}")
                log_detail(log, "cost", f"answer=${result['answer_cost_usd']:.6f}  judge=${result['judge_cost_usd']:.6f}  latency={result['latency_ms']} ms")
            log_spacer()

        # All cases done
        report["status"] = "done"

    # Anything unexpected ends the run as failed
    except Exception as error:
        report["status"] = "failed"
        report["error"] = str(error)

    # Save the final state and free the run slot
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        save_report(report)
        ACTIVE.discard(report["id"])
        log.info(f"  eval run [bold]{report['id']}[/] {report['status']}  overall={report['summary'].get('overall')}")


def pipeline_settings() -> dict:
    """The stage settings a run uses, saved with the report."""

    # Hybrid retrieval settings and the switches and limits of every Advanced RAG stage
    settings = get_settings()
    return {
        "retrieval_mode": settings.retrieval_mode,
        "keyword_top_k": settings.keyword_top_k,
        "fusion_method": settings.fusion_method,
        "rrf_k": settings.rrf_k,
        "fusion_alpha": settings.fusion_alpha,
        "keyword_stemming": settings.keyword_stemming,
        "rewrite_enabled": settings.rewrite_enabled,
        "candidate_k": settings.candidate_k,
        "rerank_enabled": settings.rerank_enabled,
        "rerank_threshold": settings.rerank_threshold,
        "rerank_min_best_score": settings.rerank_min_best_score,
        "min_chunks": settings.min_chunks,
        "max_chunks": settings.max_chunks,
        "compression_enabled": settings.compression_enabled,
    }


def preset_pipeline(preset: str | None) -> dict:
    """The stage settings a run with this preset (or the current settings) will use."""

    # Read the settings as the run's thread will see them
    changes = PRESETS[preset]["changes"] if preset else {}
    with override_settings(**changes):
        return pipeline_settings()


def start_run(case_ids: list[str] | None = None, preset: str | None = None) -> dict:
    """Create a report and start evaluating in a background thread."""

    # Only one run at a time
    with RUN_LOCK:
        if ACTIVE:
            raise RunInProgressError("An evaluation run is already in progress.")

        # Pick the cases: all, or the requested ids in test set order
        cases = load_testset()
        if case_ids:
            cases = [case for case in cases if case["id"] in case_ids]

        # Empty report that the thread fills in
        settings = get_settings()
        report = {
            "id": uuid.uuid4().hex[:12],
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "finished_at": None,
            "status": "running",
            "top_k": settings.top_k,
            "preset": preset,
            "preset_name": PRESETS[preset]["name"] if preset else "Current settings",
            "pipeline": preset_pipeline(preset),
            "chat_model": settings.azure_openai_deployment_name,
            "embedding_model": settings.azure_openai_embedding_deployment,
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
            "total": len(cases),
            "completed": 0,
            "summary": summarize_results([]),
            "results": [],
            "error": None,
        }
        save_report(report)
        ACTIVE.add(report["id"])

    # Evaluate in the background so the request returns at once
    log.info(f"  eval run [bold]{report['id']}[/] started  cases={len(cases)}  preset={report['preset'] or '-'} ({report['preset_name']})")
    threading.Thread(target=run_evaluation, args=(report, cases), daemon=True).start()
    return report
