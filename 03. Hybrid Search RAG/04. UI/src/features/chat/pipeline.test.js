/**
 * Tests for the pipeline trace helpers.
 *
 * Checks the stage rows (order, zeros for stages that did not run, shares of
 * the total time), the rank change of a candidate, the score colours against
 * the threshold, and the one-line summary.
 */

// Imports
import { foundBy, fusionColumns, rankMove, retrievalFacts, scoreTone, shortLabel, stageRows, traceSummary } from './pipeline.js'
import { describe, expect, it } from 'vitest'

describe('stageRows', () => {

  it('lists every stage in order with time shares, tokens and cost', () => {

    // Rerank and generate ran, the others are missing
    const rows = stageRows({
      rerank: { prompt_tokens: 2500, completion_tokens: 33, embedding_tokens: 0, cost_inr: 0.033, latency_ms: 1000 },
      generate: { prompt_tokens: 1250, completion_tokens: 140, embedding_tokens: 0, cost_inr: 0.023, latency_ms: 3000 },
    })

    // Five stages in pipeline order
    expect(rows.map((row) => row.name)).toEqual(['rewrite', 'retrieve', 'rerank', 'compress', 'generate'])

    // Missing stages count as zero, shares add up to the total time
    expect(rows[0]).toMatchObject({ ms: 0, tokensIn: 0, inr: 0, share: 0 })
    expect(rows[2]).toMatchObject({ ms: 1000, tokensIn: 2500, tokensOut: 33, inr: 0.033, share: 0.25 })
    expect(rows[4].share).toBe(0.75)
  })

  it('handles an empty trace', () => {

    // No stage data at all
    expect(stageRows(undefined).every((row) => row.share === 0)).toBe(true)
  })
})

describe('candidates', () => {

  it('rankMove is positive when a chunk moved up', () => {

    // From rank 7 to rank 1, and from 1 to 3
    expect(rankMove({ retrieval_rank: 7, final_rank: 1 })).toBe(6)
    expect(rankMove({ retrieval_rank: 1, final_rank: 3 })).toBe(-2)
  })

  it('scoreTone compares the score with the threshold', () => {

    // Threshold 6: 6 and above pass, 4 and 5 are close, below is low
    expect(scoreTone(9, 6)).toBe('success')
    expect(scoreTone(6, 6)).toBe('success')
    expect(scoreTone(4, 6)).toBe('warning')
    expect(scoreTone(1, 6)).toBe('muted')
    expect(scoreTone(null, 6)).toBe('neutral')
  })
})

describe('traceSummary', () => {

  it('summarises rewrite, candidates and sent chunks', () => {

    // A rewritten question with 3 candidates, 2 sent
    const trace = { rewritten: true, compressed: false, candidates: [{ kept: true }, { kept: true }, { kept: false }] }
    expect(traceSummary(trace)).toBe('Rewritten - 3 candidates - 2 sent')

    // Compression is mentioned when it ran; no trace gives an empty string
    expect(traceSummary({ ...trace, rewritten: false, compressed: true })).toBe('Not rewritten - 3 candidates - 2 sent - compressed')
    expect(traceSummary(null)).toBe('')
  })
})

describe('hybrid retrieval', () => {

  // Three candidates: found by both lists, by vector only, by keyword only
  const trace = {
    rewritten: true,
    retrieval_mode: 'hybrid',
    fusion_method: 'weighted',
    vector_count: 10,
    keyword_count: 10,
    union_count: 19,
    retrieval_timings_ms: { vector: 320.5, keyword: 0.6, fusion: 0.58 },
    compressed: false,
    candidates: [
      { vector_rank: 4, keyword_rank: 5, kept: true },
      { vector_rank: 1, keyword_rank: null, kept: false },
      { vector_rank: null, keyword_rank: 4, kept: true },
    ],
  }

  it('tells which list found each candidate', () => {
    expect(trace.candidates.map(foundBy)).toEqual(['both', 'vector', 'keyword'])
    expect(foundBy({})).toBe('none')
  })

  it('collects the retrieval facts', () => {
    expect(retrievalFacts(trace)).toMatchObject({
      mode: 'hybrid', fusion: 'weighted', union: 19, candidates: 3,
      counts: { both: 1, vector: 1, keyword: 1, none: 0 },
      timings: { vector: 320.5, keyword: 0.6, fusion: 0.58 },
    })
    expect(retrievalFacts({ candidates: [] })).toBeNull()
  })

  it('names the mode in the summary', () => {
    expect(traceSummary(trace)).toBe('Rewritten - hybrid weighted - 3 candidates - 2 sent')
    expect(traceSummary({ ...trace, retrieval_mode: 'vector' })).toBe('Rewritten - vector only - 3 candidates - 2 sent')
  })
})

describe('fusion view', () => {

  it('maps each list position to the candidate it became', () => {

    // Row 17 is keyword rank 2 and fused rank 1; row 5 is vector rank 1 and fused rank 2; row 9 did not make the cut
    const trace = {
      vector_rows: [5, 9],
      keyword_rows: [3, 17],
      candidates: [
        { row: 5, retrieval_rank: 2, label: 'b.pdf, page 1' },
        { row: 17, retrieval_rank: 1, label: 'a.pdf, page 4' },
        { row: 3, retrieval_rank: 3, label: 'c.md' },
      ],
    }
    const columns = fusionColumns(trace)

    // Fused order, and list positions with or without a candidate
    expect(columns.fused.map((c) => c.row)).toEqual([17, 5, 3])
    expect(columns.vector.map((e) => e.candidate?.retrieval_rank ?? null)).toEqual([2, null])
    expect(columns.keyword.map((e) => e.candidate.retrieval_rank)).toEqual([3, 1])
    expect(fusionColumns({ candidates: [] })).toBeNull()
  })

  it('shortens chunk labels for narrow columns', () => {
    expect(shortLabel('2005.11401_RAG-Lewis.pdf, page 4')).toBe('RAG-Lewis p.4')
    expect(shortLabel('hr_policy.md')).toBe('hr_policy')
  })
})
