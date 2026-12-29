import type { BenchmarkCompareRow, BenchmarkStrategy } from '@/lib/types'

export const STRATEGIES: { value: BenchmarkStrategy; label: string; calls: number; blurb: string }[] = [
  { value: 'baseline', label: 'Baseline', calls: 1, blurb: 'One AI call per record, as reviews screen today.' },
  { value: 'two-pass', label: 'Two-pass', calls: 2, blurb: 'Asks twice; if the two answers differ, the record goes to a person.' },
  { value: 'per-criterion', label: 'Per-criterion', calls: 1, blurb: 'Answers each criterion on its own; the decision is combined by rules, not by the AI.' },
  { value: 'few-shot', label: 'Few-shot', calls: 1, blurb: 'Shows the AI six solved examples first (those records are not scored).' },
]

/** Minimum share of records set aside for a strategy to count as "Best balance". */
export const MIN_WORK_SAVED = 0.3

export function estimatedCalls(recordsWithAbstract: number, strategy: BenchmarkStrategy): number {
  const per = STRATEGIES.find((s) => s.value === strategy)?.calls ?? 1
  return recordsWithAbstract * per
}

export function rowKey(r: Pick<BenchmarkCompareRow, 'strategy' | 'model'>): string {
  return `${r.strategy}|${r.model ?? ''}`
}

/**
 * The row with the best recall among those that save at least 30 % of the work. Ties go to the
 * row that saves more work. Nothing qualifies -> null. Never auto-adopted: it is only a hint.
 */
export function bestBalanceKey(rows: BenchmarkCompareRow[]): string | null {
  let best: BenchmarkCompareRow | null = null
  for (const r of rows) {
    const { recall, work_saved } = r.metrics
    if (recall == null || work_saved < MIN_WORK_SAVED) continue
    const b = best?.metrics
    if (!b || recall > (b.recall ?? 0) || (recall === b.recall && work_saved > b.work_saved)) best = r
  }
  return best ? rowKey(best) : null
}

export function groupByDataset(rows: BenchmarkCompareRow[]): { slug: string; name: string; rows: BenchmarkCompareRow[] }[] {
  const groups = new Map<string, { slug: string; name: string; rows: BenchmarkCompareRow[] }>()
  for (const r of rows) {
    const g = groups.get(r.dataset_slug) ?? { slug: r.dataset_slug, name: r.dataset_name, rows: [] }
    g.rows.push(r)
    groups.set(r.dataset_slug, g)
  }
  return [...groups.values()]
}

export function formatDuration(seconds: number | null): string {
  if (seconds == null) return 'n/a'
  if (seconds < 90) return `${Math.round(seconds)} s`
  return `${Math.round(seconds / 60)} min`
}
