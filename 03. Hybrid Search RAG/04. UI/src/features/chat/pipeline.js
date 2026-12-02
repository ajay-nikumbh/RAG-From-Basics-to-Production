/**
 * Pipeline trace helpers.
 *
 * This file turns the trace that POST /query returns into the rows the
 * pipeline panel draws: one row per stage with its time, tokens, cost and
 * share of the total time, the rank change of every candidate after
 * reranking, the colour of a reranker score against the threshold, which
 * retriever found each candidate, the retrieval facts (mode, fusion, list
 * sizes, time of each part), the three columns of the fusion view (vector
 * list, fused candidates, keyword list) and a one-line summary of what the
 * pipeline did.
 */

// Stages in pipeline order, with the label and chart colour each one uses
export const STAGES = [
  { name: 'rewrite', label: 'Rewrite', color: 'var(--chart-4)' },
  { name: 'retrieve', label: 'Retrieve', color: 'var(--chart-2)' },
  { name: 'rerank', label: 'Rerank', color: 'var(--chart-1)' },
  { name: 'compress', label: 'Compress', color: 'var(--chart-3)' },
  { name: 'generate', label: 'Generate', color: 'var(--success)' },
]

// One row per stage: time, tokens, rupees and share of the total time
export function stageRows(stageUsage = {}) {

  // Total time of all stages, to size each segment of the timeline
  const total = STAGES.reduce((sum, stage) => sum + (stageUsage[stage.name]?.latency_ms ?? 0), 0)

  // Stages in order, zero for a stage that did not run
  return STAGES.map((stage) => {
    const usage = stageUsage[stage.name] ?? {}
    const ms = usage.latency_ms ?? 0
    return {
      ...stage,
      ms,
      tokensIn: (usage.prompt_tokens ?? 0) + (usage.embedding_tokens ?? 0),
      tokensOut: usage.completion_tokens ?? 0,
      inr: usage.cost_inr ?? 0,
      share: total > 0 ? ms / total : 0,
    }
  })
}

// How many places a candidate moved: positive means up, negative down
export function rankMove(candidate) {
  return candidate.retrieval_rank - candidate.final_rank
}

// Colour of a reranker score: at or above the threshold, close below it, or low
export function scoreTone(score, threshold = 6) {
  if (score === null || score === undefined) {
    return 'neutral'
  }
  if (score >= threshold) {
    return 'success'
  }
  if (score >= threshold - 2) {
    return 'warning'
  }
  return 'muted'
}

// Which list found a candidate: both, vector, keyword or none (not in either top list)
export function foundBy(candidate) {
  const inVector = candidate.vector_rank !== null && candidate.vector_rank !== undefined
  const inKeyword = candidate.keyword_rank !== null && candidate.keyword_rank !== undefined
  if (inVector && inKeyword) {
    return 'both'
  }
  return inVector ? 'vector' : inKeyword ? 'keyword' : 'none'
}

// Retrieval facts for the panel: mode, fusion, list sizes and the time of each part
export function retrievalFacts(trace) {

  // Older traces without hybrid fields
  if (!trace || !trace.retrieval_mode) {
    return null
  }

  // How many candidates came from both lists, only vector, only keyword
  const counts = { both: 0, vector: 0, keyword: 0, none: 0 }
  trace.candidates.forEach((candidate) => { counts[foundBy(candidate)] += 1 })

  const timings = trace.retrieval_timings_ms ?? {}
  return {
    mode: trace.retrieval_mode,
    fusion: trace.fusion_method,
    vector: trace.vector_count,
    keyword: trace.keyword_count,
    union: trace.union_count,
    candidates: trace.candidates.length,
    counts,
    timings: { vector: timings.vector ?? 0, keyword: timings.keyword ?? 0, fusion: timings.fusion ?? 0 },
  }
}

// Fusion view columns: each list position with the candidate it became, or null when it did not make the cut
export function fusionColumns(trace) {

  // Older traces without list rows
  if (!trace || !trace.vector_rows) {
    return null
  }

  // Candidates by row, and in fused order
  const byRow = new Map(trace.candidates.map((candidate) => [candidate.row, candidate]))
  const fused = [...trace.candidates].sort((a, b) => a.retrieval_rank - b.retrieval_rank)

  // One entry per list position
  const column = (rows) => rows.map((row, index) => ({ rank: index + 1, row, candidate: byRow.get(row) ?? null }))
  return { vector: column(trace.vector_rows), fused, keyword: column(trace.keyword_rows ?? []) }
}

// Short chunk name for narrow columns: "2005.11401_RAG-Lewis.pdf, page 4" -> "RAG-Lewis p.4"
export function shortLabel(label = '') {
  const [file, page] = label.split(', page ')
  const name = file.replace(/^\d{4}\.\d{4,5}_/, '').replace(/\.(pdf|md|txt|docx|xlsx)$/i, '')
  return page ? `${name} p.${page}` : name
}

// One-line summary, for example "Rewritten - hybrid weighted - 10 candidates - 4 sent"
export function traceSummary(trace) {

  // Nothing to summarise without a trace
  if (!trace) {
    return ''
  }

  // Rewrite, candidates and sent chunks
  const parts = [trace.rewritten ? 'Rewritten' : 'Not rewritten']
  if (trace.retrieval_mode) {
    parts.push(trace.retrieval_mode === 'hybrid' ? `hybrid ${trace.fusion_method}` : `${trace.retrieval_mode} only`)
  }
  parts.push(`${trace.candidates.length} candidates`)
  parts.push(`${trace.candidates.filter((candidate) => candidate.kept).length} sent`)

  // Compression only when it ran
  if (trace.compressed) {
    parts.push('compressed')
  }
  return parts.join(' - ')
}
