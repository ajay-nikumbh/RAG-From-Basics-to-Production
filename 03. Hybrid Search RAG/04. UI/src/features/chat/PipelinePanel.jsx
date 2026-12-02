/**
 * Pipeline panel.
 *
 * This file shows what the Hybrid Search RAG pipeline did for one answer, from
 * the trace that POST /query returns. A one-line summary row opens the
 * panel, which has five parts: the question at each step (as asked,
 * understood, searched with), the retrieval (mode, fusion method, the size
 * of the vector and keyword lists and the time of each part), the two
 * lists and the fused candidates side by side (FusionView), a timeline
 * with the time, tokens and cost of every stage, and a table of all
 * candidates with their vector, keyword and fused rank, which list found
 * them, cosine and BM25 scores, rank after reranking, reranker score and
 * whether they were sent and cited. Scores are coloured against the
 * threshold from GET /health.
 */

// Imports
import { foundBy, rankMove, retrievalFacts, scoreTone, stageRows, traceSummary } from './pipeline'
import { ArrowDown, ArrowUp, ChevronDown, Minus, Workflow } from 'lucide-react'
import { formatInr, formatMs, formatTokens } from '@/lib/format'
import { Tooltip } from '@/components/ui/overlay'
import { useHealth } from '@/api/queries'
import FusionView from './FusionView'
import { useState } from 'react'
import { cn } from '@/lib/utils'

// Text colour of each score tone
const TONE_CLASS = {
  success: 'bg-success-soft text-success',
  warning: 'bg-highlight text-warning',
  muted: 'bg-muted text-muted-foreground',
  neutral: 'bg-muted text-subtle-foreground',
}

// Badge style and label of the list that found a candidate
const FOUND_BY = {
  both: { label: 'Both', className: 'bg-primary/15 text-primary' },
  vector: { label: 'Vector', className: 'bg-chart-2/15 text-chart-2' },
  keyword: { label: 'Keyword', className: 'bg-chart-4/15 text-chart-4' },
  none: { label: '-', className: 'bg-muted text-subtle-foreground' },
}

// Small uppercase section title
function SectionTitle({ children }) {
  return <p className="mb-2 text-[11px] font-medium tracking-wider text-subtle-foreground uppercase">{children}</p>
}

// The question as asked, understood and searched with
function Questions({ trace }) {

  // Three rows; the reason explains a skipped rewrite
  const rows = [
    { label: 'Asked', text: trace.original_question },
    { label: 'Understood as', text: trace.standalone_question },
    { label: 'Searched with', text: trace.search_query },
  ]

  return (
    <div>
      <SectionTitle>Question at each step</SectionTitle>
      <dl className="grid grid-cols-[110px_1fr] gap-x-3 gap-y-1.5 text-[12.5px]">
        {rows.map((row) => (
          <div key={row.label} className="contents">
            <dt className="text-muted-foreground">{row.label}</dt>
            <dd className="min-w-0 break-words">{row.text}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 font-mono text-[11px] text-subtle-foreground">rewrite: {trace.rewrite_reason}  -  rerank: {trace.rerank_reason}  -  select: {trace.selection_reason}</p>
    </div>
  )
}

// Mode, fusion, list sizes and the time of each part of the retrieve stage
function Retrieval({ trace }) {

  // Older answers without hybrid fields show nothing
  const facts = retrievalFacts(trace)
  if (!facts) {
    return null
  }

  // One tile per fact
  const tiles = [
    { label: 'Mode', value: facts.mode, sub: facts.mode === 'hybrid' ? `fusion: ${facts.fusion}` : 'single list' },
    { label: 'Vector list', value: facts.vector, sub: formatMs(facts.timings.vector) },
    { label: 'Keyword list', value: facts.keyword, sub: `${facts.timings.keyword.toFixed(2)} ms` },
    { label: 'Union to candidates', value: `${facts.union} to ${facts.candidates}`, sub: `fusion ${facts.timings.fusion.toFixed(2)} ms` },
  ]

  return (
    <div>
      <SectionTitle>Retrieval</SectionTitle>
      <div className="grid grid-cols-4 gap-2">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-md border px-2.5 py-2">
            <p className="text-[11px] text-muted-foreground">{tile.label}</p>
            <p className="mt-0.5 font-mono text-[13px] font-medium">{tile.value}</p>
            <p className="font-mono text-[11px] text-muted-foreground">{tile.sub}</p>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11.5px] text-muted-foreground">
        Candidates found by both lists: {facts.counts.both}, vector only: {facts.counts.vector}, keyword only: {facts.counts.keyword}
      </p>
    </div>
  )
}

// Timeline bar and per-stage numbers
function Stages({ stageUsage }) {

  // Rows in pipeline order with time shares
  const rows = stageRows(stageUsage)

  return (
    <div>
      <SectionTitle>Time and cost per stage</SectionTitle>

      {/* Timeline: one segment per stage, width by time */}
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted">
        {rows.filter((row) => row.share > 0).map((row) => (
          <Tooltip key={row.name} content={`${row.label}: ${formatMs(row.ms)}`}>
            <div className="h-full" style={{ width: `${row.share * 100}%`, background: row.color }} />
          </Tooltip>
        ))}
      </div>

      {/* Numbers per stage */}
      <div className="mt-3 grid grid-cols-5 gap-2">
        {rows.map((row) => (
          <div key={row.name} className={cn('rounded-md border px-2.5 py-2', row.ms === 0 && row.inr === 0 && 'opacity-50')}>
            <p className="flex items-center gap-1.5 text-[11.5px] font-medium">
              <span className="size-2 rounded-full" style={{ background: row.color }} />{row.label}
            </p>
            <p className="mt-1 font-mono text-[11px] text-muted-foreground">{formatMs(row.ms)}</p>
            <p className="font-mono text-[11px] text-muted-foreground">{formatTokens(row.tokensIn)} in / {formatTokens(row.tokensOut)} out</p>
            <p className="font-mono text-[11px] text-muted-foreground">{formatInr(row.inr)}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

// Up, down or same arrow with the number of places moved
function Move({ candidate }) {

  // Places moved by reranking
  const move = rankMove(candidate)
  if (move === 0) {
    return <span className="flex items-center gap-0.5 text-subtle-foreground"><Minus className="size-3" /></span>
  }

  // Green when the chunk moved up, muted when it moved down
  const Icon = move > 0 ? ArrowUp : ArrowDown
  return (
    <span className={cn('flex items-center gap-0.5', move > 0 ? 'text-success' : 'text-muted-foreground')}>
      <Icon className="size-3" />{Math.abs(move)}
    </span>
  )
}

// Every candidate with ranks, scores and status
function Candidates({ candidates, threshold, cited }) {
  return (
    <div>
      <SectionTitle>Candidates after reranking (threshold {threshold})</SectionTitle>
      <div className="overflow-hidden rounded-md border">
        <table className="w-full table-fixed text-[12px]">

          {/* Fixed widths so the chunk label gets the remaining space */}
          <colgroup>
            <col className="w-11" />
            <col className="w-14" />
            <col />
            <col className="w-[72px]" />
            <col className="w-10" />
            <col className="w-10" />
            <col className="w-14" />
            <col className="w-12" />
            <col className="w-12" />
            <col className="w-[84px]" />
          </colgroup>
          <thead className="bg-muted/60 text-[11px] text-muted-foreground">
            <tr>
              <th className="px-2 py-1.5 text-left font-medium">Rank</th>
              <th className="px-2 py-1.5 text-left font-medium" title="Fused rank, before reranking">Fused</th>
              <th className="px-2 py-1.5 text-left font-medium">Chunk</th>
              <th className="px-2 py-1.5 text-left font-medium">Found by</th>
              <th className="px-2 py-1.5 text-right font-medium" title="Rank in the vector top list">Vec</th>
              <th className="px-2 py-1.5 text-right font-medium" title="Rank in the keyword (BM25) top list">KW</th>
              <th className="px-2 py-1.5 text-right font-medium">Cosine</th>
              <th className="px-2 py-1.5 text-right font-medium">BM25</th>
              <th className="px-2 py-1.5 text-right font-medium">Score</th>
              <th className="px-2 py-1.5 text-right font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {candidates.map((candidate) => {
              const tone = scoreTone(candidate.rerank_score, threshold)
              const isCited = candidate.citation !== null && cited.has(candidate.citation)
              const found = FOUND_BY[foundBy(candidate)]
              return (
                <tr key={`${candidate.retrieval_rank}-${candidate.label}`} className={cn('border-t', !candidate.kept && 'text-muted-foreground')}>
                  <td className="px-2 py-1.5 font-mono">{candidate.final_rank}</td>
                  <td className="px-2 py-1.5 font-mono">
                    <span className="flex items-center gap-1.5">{candidate.retrieval_rank}<Move candidate={candidate} /></span>
                  </td>
                  <td className="truncate px-2 py-1.5" title={candidate.label}>{candidate.label}</td>
                  <td className="px-2 py-1.5">
                    <span className={cn('rounded px-1.5 py-px text-[11px] font-medium', found.className)}>{found.label}</span>
                  </td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">{candidate.vector_rank ?? '-'}</td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">{candidate.keyword_rank ?? '-'}</td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">{candidate.similarity.toFixed(3)}</td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">{candidate.keyword_score === null || candidate.keyword_score === undefined ? '-' : candidate.keyword_score.toFixed(1)}</td>
                  <td className="px-2 py-1.5 text-right">
                    <span className={cn('inline-block min-w-7 rounded px-1.5 py-px text-center font-mono font-medium', TONE_CLASS[tone])}>
                      {candidate.rerank_score ?? '-'}
                    </span>
                  </td>
                  <td className="px-2 py-1.5 text-right text-[11.5px]">
                    {candidate.kept ? <span className="font-medium text-primary">{isCited ? `Cited [${candidate.citation}]` : `Sent [${candidate.citation}]`}</span> : 'Dropped'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// Collapsible pipeline view for one answer
export default function PipelinePanel({ trace, cited }) {

  // Closed by default so the answer stays the focus
  const [open, setOpen] = useState(false)
  const { data: health } = useHealth()
  const threshold = health?.pipeline?.rerank_threshold ?? 6

  // Older answers without a trace show nothing
  if (!trace) {
    return null
  }

  return (
    <div className="rounded-lg border bg-card">

      {/* Summary row that opens the panel */}
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-[12.5px]" aria-expanded={open}>
        <Workflow className="size-3.5 text-primary" />
        <span className="font-medium">Pipeline</span>
        <span className="text-muted-foreground">{traceSummary(trace)}</span>
        <ChevronDown className={cn('ml-auto size-4 text-muted-foreground transition-transform', open && 'rotate-180')} />
      </button>

      {/* Details */}
      {open && (
        <div className="space-y-5 border-t px-3 py-3">
          <Questions trace={trace} />
          <Retrieval trace={trace} />
          <FusionView trace={trace} />
          <Stages stageUsage={trace.stage_usage} />
          <Candidates candidates={trace.candidates} threshold={threshold} cited={cited} />
          {trace.compressed && (
            <p className="text-[12px] text-muted-foreground">Compression kept {trace.context_chars_after} of {trace.context_chars_before} characters.</p>
          )}
        </div>
      )}
    </div>
  )
}
