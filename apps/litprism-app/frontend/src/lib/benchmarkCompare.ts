import type { BenchmarkCompareRow, BenchmarkStrategy } from '@/lib/types'

export const STRATEGIES: { value: BenchmarkStrategy; label: string; short?: string; calls: number; blurb: string }[] = [
  { value: 'baseline', label: 'Baseline', calls: 1, blurb: 'One AI call per record, as reviews screen today.' },
  { value: 'two-pass', label: 'Two-pass', calls: 2, blurb: 'Asks twice; if the two answers differ, the record goes to a person.' },
  { value: 'per-criterion', label: 'Per-criterion', calls: 1, blurb: 'Answers each criterion on its own; the decision is combined by rules, not by the AI.' },
  { value: 'few-shot', label: 'Few-shot', calls: 1, blurb: 'Shows the AI six solved examples first (those records are not scored).' },
  { value: 'escalate', label: 'Escalate: ask a stronger model about unsure records', short: 'Escalate', calls: 1, blurb: 'A cheap model screens every record; only the ones it is unsure about are asked again by a stronger model.' },
  { value: 'two-pass-escalate', label: 'Two-pass + escalate', short: 'Two-pass + escalate', calls: 2, blurb: 'Asks the cheap model twice; disagreements and unsure answers go to the stronger model.' },
]

export const ESCALATION_STRATEGIES: BenchmarkStrategy[] = ['escalate', 'two-pass-escalate']

export const isEscalation = (s: BenchmarkStrategy) => ESCALATION_STRATEGIES.includes(s)

export function strategyName(s: BenchmarkStrategy): string {
  const info = STRATEGIES.find((x) => x.value === s)
  return info?.short ?? info?.label ?? s
}

/** "Escalate · cheap → strong"; other strategies: "Baseline · model". */
export function rowLabel(r: Pick<BenchmarkCompareRow, 'strategy' | 'model' | 'escalation_model'>): string {
  const base = strategyName(r.strategy)
  if (!r.model && !r.escalation_model) return base
  const models = r.escalation_model ? `${r.model ?? 'default'} → ${r.escalation_model}` : r.model
  return `${base} · ${models}`
}

/** "18 (16 %)" for escalation runs, "—" for the others. */
export function sentToStronger(r: Pick<BenchmarkCompareRow, 'escalated' | 'escalated_share'>): string {
  if (r.escalated == null) return '—'
  return r.escalated_share == null ? `${r.escalated}` : `${r.escalated} (${Math.round(r.escalated_share * 100)} %)`
}

/** Minimum share of records set aside for a strategy to count as "Best balance". */
export const MIN_WORK_SAVED = 0.3

export function estimatedCalls(recordsWithAbstract: number, strategy: BenchmarkStrategy, repeats = 1): number {
  const per = STRATEGIES.find((s) => s.value === strategy)?.calls ?? 1
  return recordsWithAbstract * per * repeats
}

export const REPEAT_OPTIONS = [1, 3, 5]

const pct1 = (v: number) => `${(v * 100).toFixed(1)}%`

/** "82.8% (72.0–85.1)" when several passes were run, else "82.8%"; "n/a" without a value. */
export function formatRange(
  value: number | null | undefined,
  min: number | null | undefined,
  max: number | null | undefined,
  repeats: number,
): string {
  if (value == null) return 'n/a'
  if (repeats <= 1 || min == null || max == null) return pct1(value)
  return `${pct1(value)} (${(min * 100).toFixed(1)}–${(max * 100).toFixed(1)})`
}

/** The recall to rank by: the worst pass when the run was repeated (be conservative). */
export function rankRecall(r: Pick<BenchmarkCompareRow, 'metrics' | 'repeats'>): number | null {
  const { recall, recall_min } = r.metrics
  return r.repeats > 1 && recall_min != null ? recall_min : recall
}

export function rowKey(
  r: Pick<BenchmarkCompareRow, 'strategy' | 'model' | 'escalation_model'> & { criteria_label?: string | null },
): string {
  return `${r.strategy}|${r.model ?? ''}${r.escalation_model ? `|${r.escalation_model}` : ''}${r.criteria_label ? `|c:${r.criteria_label}` : ''}`
}

/**
 * The row with the best recall (the minimum over the passes for repeated runs) among those that
 * save at least 30 % of the work. Ties go to the
 * row that saves more work. Nothing qualifies -> null. Never auto-adopted: it is only a hint.
 */
export function bestBalanceKey(rows: BenchmarkCompareRow[]): string | null {
  let best: BenchmarkCompareRow | null = null
  for (const r of rows) {
    const recall = rankRecall(r)
    const { work_saved } = r.metrics
    if (recall == null || work_saved < MIN_WORK_SAVED) continue
    const bestRecall = best ? rankRecall(best) : null
    if (!best || recall > (bestRecall ?? 0) || (recall === bestRecall && work_saved > best.metrics.work_saved)) best = r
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
