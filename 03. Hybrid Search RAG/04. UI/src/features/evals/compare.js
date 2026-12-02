/**
 * Preset comparison helpers.
 *
 * The Evals page compares the retrieval presets A to E (API doc 08): vector
 * only (the Advanced RAG baseline), keyword only, hybrid RRF, hybrid
 * weighted and hybrid RRF with 15 candidates. This file picks the newest
 * finished run of each preset or averages all finished runs of each preset,
 * lists the measures shown in the comparison table (including the
 * chunk-level evidence rates), and computes the change of every measure
 * against the baseline preset A, so the effect of each retrieval can be read
 * in one table.
 */

// Presets in the order of the API
export const PRESET_ORDER = ['A', 'B', 'C', 'D', 'E']

// Short label of each preset: the retrieval it uses
export const PRESET_SHORT = {
  A: 'Vector (Advanced)',
  B: 'Keyword',
  C: 'Hybrid RRF',
  D: 'Hybrid weighted',
  E: 'RRF, 15 candidates',
}

// Label of a run's preset, or "Current settings" for a run without preset
export function presetLabel(preset) {
  return preset ? PRESET_SHORT[preset] ?? preset : 'Current settings'
}

// Measures shown per preset: summary key, label, shown in percent, and whether lower is better
export const MEASURES = [
  { key: 'overall', label: 'Overall' },
  { key: 'correctness', label: 'Correctness' },
  { key: 'context_precision', label: 'Context precision' },
  { key: 'faithfulness', label: 'Faithfulness' },
  { key: 'candidate_chunk_hit_rate', label: 'Evidence in candidates', percent: true },
  { key: 'kept_chunk_hit_rate', label: 'Evidence kept', percent: true },
  { key: 'candidate_chunk_mrr', label: 'Evidence MRR' },
  { key: 'retrieval_hit_rate', label: 'File hit rate', percent: true },
  { key: 'avg_latency_ms', label: 'Avg answer time', lowerIsBetter: true },
]

// Newest finished run of every preset that has one, in preset order
export function latestByPreset(runs = []) {

  // Runs come newest first, so the first match of a preset is its newest run
  const latest = {}
  for (const run of runs) {
    if (run.preset && run.status === 'done' && !latest[run.preset]) {
      latest[run.preset] = run
    }
  }

  // Ablation order, skipping presets that were never run
  return PRESET_ORDER.filter((preset) => latest[preset]).map((preset) => latest[preset])
}

// Mean of every finished run of each preset, as one column per preset with the run count
export function meanByPreset(runs = []) {

  // Finished runs grouped by preset; runs come newest first
  const groups = {}
  for (const run of runs) {
    if (run.preset && run.status === 'done') {
      (groups[run.preset] ??= []).push(run)
    }
  }

  // One column per preset: the newest run's id, and the mean of each measure
  return PRESET_ORDER.filter((preset) => groups[preset]).map((preset) => {
    const group = groups[preset]
    const summary = {}
    for (const { key } of MEASURES) {
      const values = group.map((run) => run.summary?.[key]).filter((value) => value !== null && value !== undefined)
      summary[key] = values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
    }
    return { id: group[0].id, preset, count: group.length, summary }
  })
}

// Change of one measure against the baseline: value minus baseline, null when either is missing
export function deltaFrom(baseline, run, key) {
  const base = baseline?.summary?.[key]
  const value = run?.summary?.[key]
  if (base === null || base === undefined || value === null || value === undefined) {
    return null
  }
  return value - base
}

// Whether a change is an improvement, taking "lower is better" measures into account
export function isBetter(delta, lowerIsBetter = false) {
  if (delta === null || delta === 0) {
    return null
  }
  return lowerIsBetter ? delta < 0 : delta > 0
}
