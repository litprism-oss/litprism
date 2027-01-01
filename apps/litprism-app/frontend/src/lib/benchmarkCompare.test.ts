import { describe, expect, it } from 'vitest'
import { bestBalanceKey, estimatedCalls, formatRange, formatDuration, isEscalation, rowKey, rowLabel, sentToStronger } from '@/lib/benchmarkCompare'
import type { BenchmarkCompareRow, BenchmarkMetrics } from '@/lib/types'

function row(strategy: BenchmarkCompareRow['strategy'], recall: number | null, work_saved: number): BenchmarkCompareRow {
  const metrics = { n: 150, relevant: 30, errors: 0, recall, precision: 0.5, specificity: 0.5, work_saved, missed: 0 } as BenchmarkMetrics
  return {
    dataset_slug: 'd', dataset_name: 'D', strategy, model: 'm', run_id: strategy, completed_at: null,
    metrics, calls: 1, input_tokens: null, output_tokens: null, duration_seconds: null, excluded_from_scoring: 0,
    escalation_model: null, escalated: null, escalated_share: null, repeats: 1, criteria_label: null, criteria: null,
  }
}

describe('bestBalanceKey', () => {
  it('picks the best recall among rows that save at least 30 % of the work', () => {
    const rows = [row('baseline', 0.9, 0.4), row('two-pass', 0.97, 0.2), row('per-criterion', 0.95, 0.35)]
    expect(bestBalanceKey(rows)).toBe('per-criterion|m')
  })
  it('breaks a recall tie by work saved', () => {
    expect(bestBalanceKey([row('baseline', 0.95, 0.4), row('few-shot', 0.95, 0.6)])).toBe('few-shot|m')
  })
  it('counts exactly 30 % and ignores rows without recall', () => {
    expect(bestBalanceKey([row('baseline', null, 0.9), row('two-pass', 0.8, 0.3)])).toBe('two-pass|m')
  })
  it('marks nothing when no strategy saves enough work', () => {
    expect(bestBalanceKey([row('baseline', 1, 0.1)])).toBeNull()
    expect(bestBalanceKey([])).toBeNull()
  })
})

describe('repeated runs', () => {
  function repeated(strategy: BenchmarkCompareRow['strategy'], recall: number, min: number, work_saved = 0.5): BenchmarkCompareRow {
    const r = row(strategy, recall, work_saved)
    return { ...r, repeats: 3, metrics: { ...r.metrics, recall_min: min, recall_max: 0.99 } }
  }
  it('formats mean and range, or just the value for one run', () => {
    expect(formatRange(0.828, 0.72, 0.851, 3)).toBe('82.8% (72.0–85.1)')
    expect(formatRange(0.828, 0.72, 0.851, 1)).toBe('82.8%')
    expect(formatRange(null, null, null, 3)).toBe('n/a')
  })
  it('ranks "Best balance" by the minimum recall across passes', () => {
    // a has the higher mean but a worse worst pass
    const a = repeated('baseline', 0.95, 0.7)
    const b = repeated('two-pass', 0.9, 0.88)
    expect(bestBalanceKey([a, b])).toBe('two-pass|m')
  })
  it('multiplies the call estimate by the repeats', () => {
    expect(estimatedCalls(110, 'two-pass', 3)).toBe(660)
  })
})

describe('helpers', () => {
  it('estimates calls from records with an abstract', () => {
    expect(estimatedCalls(110, 'two-pass')).toBe(220)
    expect(estimatedCalls(110, 'baseline')).toBe(110)
  })
  it('formats durations', () => {
    expect(formatDuration(null)).toBe('n/a')
    expect(formatDuration(42.4)).toBe('42 s')
    expect(formatDuration(300)).toBe('5 min')
  })
})

describe('escalation', () => {
  it('knows which strategies need a stronger model', () => {
    expect(isEscalation('escalate')).toBe(true)
    expect(isEscalation('two-pass-escalate')).toBe(true)
    expect(isEscalation('baseline')).toBe(false)
  })
  it('labels rows with both models', () => {
    const r = { ...row('escalate', 0.9, 0.5), model: 'cheap', escalation_model: 'strong' }
    expect(rowLabel(r)).toBe('Escalate · cheap → strong')
    expect(rowLabel(row('baseline', 0.9, 0.5))).toBe('Baseline · m')
    expect(rowKey(r)).toBe('escalate|cheap|strong')
  })
  it('shows how many records went to the stronger model', () => {
    expect(sentToStronger({ escalated: 18, escalated_share: 0.16 })).toBe('18 (16 %)')
    expect(sentToStronger({ escalated: null, escalated_share: null })).toBe('—')
  })
  it('counts two calls per record for two-pass + escalate', () => {
    expect(estimatedCalls(110, 'two-pass-escalate')).toBe(220)
    expect(estimatedCalls(110, 'escalate')).toBe(110)
  })
})

describe('rowKey with reworded criteria', () => {
  it('gives the published wording and each variant their own key', () => {
    const a = { ...row('baseline', 0.8, 0.4), criteria_label: 'A' }
    expect(rowKey(a)).toBe('baseline|m|c:A')
    expect(rowKey(row('baseline', 0.8, 0.4))).toBe('baseline|m')
    expect(bestBalanceKey([row('baseline', 0.8, 0.4), { ...a, metrics: { ...a.metrics, recall: 0.9 } }])).toBe(
      'baseline|m|c:A',
    )
  })
})
