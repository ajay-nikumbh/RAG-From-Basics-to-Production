/**
 * Fusion view.
 *
 * This file shows the two retriever lists and the fused candidates side by
 * side for one answer: the vector top list on the left, the fused
 * candidates in the middle, the keyword (BM25) top list on the right. Each
 * list position says which fused rank it became, or that it did not make
 * the cut, so the reader can see how fusion merged the two lists and which
 * retriever each kept chunk came from. Kept chunks are highlighted.
 */

// Imports
import { fusionColumns, shortLabel } from './pipeline'
import { cn } from '@/lib/utils'

// Small uppercase column title with a count
function ColumnTitle({ title, count }) {
  return (
    <p className="mb-1.5 flex items-baseline justify-between text-[11px] font-medium tracking-wider text-subtle-foreground uppercase">
      {title}<span className="font-mono normal-case">{count}</span>
    </p>
  )
}

// One position of a retriever list
function ListEntry({ entry }) {

  // Not among the fused candidates: only the rank is known
  const candidate = entry.candidate
  if (!candidate) {
    return (
      <li className="flex items-center gap-2 rounded px-2 py-1 text-[11.5px] text-subtle-foreground">
        <span className="w-5 font-mono">{entry.rank}</span>
        <span className="italic">not a candidate</span>
      </li>
    )
  }

  // A candidate: its name and the fused rank it became
  return (
    <li className={cn('flex items-center gap-2 rounded px-2 py-1 text-[11.5px]', candidate.kept ? 'bg-primary/10 text-foreground' : 'text-muted-foreground')}>
      <span className="w-5 font-mono">{entry.rank}</span>
      <span className="min-w-0 flex-1 truncate" title={candidate.label}>{shortLabel(candidate.label)}</span>
      <span className="font-mono text-[11px]">to {candidate.retrieval_rank}</span>
    </li>
  )
}

// One fused candidate with where it came from
function FusedEntry({ candidate }) {

  // Ranks in each list, "-" when absent
  const from = `V ${candidate.vector_rank ?? '-'}  K ${candidate.keyword_rank ?? '-'}`

  return (
    <li className={cn('flex items-center gap-2 rounded px-2 py-1 text-[11.5px]', candidate.kept ? 'bg-primary/10 text-foreground' : 'text-muted-foreground')}>
      <span className="w-5 font-mono">{candidate.retrieval_rank}</span>
      <span className="min-w-0 flex-1 truncate" title={candidate.label}>{shortLabel(candidate.label)}</span>
      <span className="font-mono text-[11px] whitespace-pre">{from}</span>
      {candidate.kept && <span className="font-mono text-[11px] text-primary">[{candidate.citation}]</span>}
    </li>
  )
}

// The three columns for one answer
export default function FusionView({ trace }) {

  // Older answers without list rows show nothing
  const columns = fusionColumns(trace)
  if (!columns) {
    return null
  }

  return (
    <div data-section="fusion-view">
      <p className="mb-2 text-[11px] font-medium tracking-wider text-subtle-foreground uppercase">Two lists and fusion</p>
      <div className="grid grid-cols-[1fr_1.35fr_1fr] gap-3">
        <div className="rounded-md border p-2">
          <ColumnTitle title="Vector list" count={columns.vector.length} />
          <ol className="space-y-0.5">{columns.vector.map((entry) => <ListEntry key={`v${entry.rank}`} entry={entry} />)}</ol>
        </div>
        <div className="rounded-md border border-primary/40 p-2">
          <ColumnTitle title={`Fused (${trace.fusion_method})`} count={columns.fused.length} />
          <ol className="space-y-0.5">{columns.fused.map((candidate) => <FusedEntry key={`f${candidate.retrieval_rank}`} candidate={candidate} />)}</ol>
        </div>
        <div className="rounded-md border p-2">
          <ColumnTitle title="Keyword list" count={columns.keyword.length} />
          <ol className="space-y-0.5">{columns.keyword.map((entry) => <ListEntry key={`k${entry.rank}`} entry={entry} />)}</ol>
        </div>
      </div>
      <p className="mt-2 text-[11.5px] text-muted-foreground">Highlighted: sent to the answer. "to N" is the fused rank a list position became; V and K are the ranks in the vector and keyword lists.</p>
    </div>
  )
}
