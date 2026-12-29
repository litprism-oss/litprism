import { describe, expect, it } from 'vitest'
import { bestBalanceKey, estimatedCalls, formatDuration } from '@/lib/benchmarkCompare'
import type { BenchmarkCompareRow, BenchmarkMetrics } from '@/lib/types'

function row(strategy: BenchmarkCompareRow['strategy'], recall: number | null, work_saved: number): BenchmarkCompareRow {
  const metrics = { n: 150, relevant: 30, errors: 0, recall, precision: 0.5, specificity: 0.5, work_saved, missed: 0 } as BenchmarkMetrics
  return {
    dataset_slug: 'd', dataset_name: 'D', strategy, model: 'm', run_id: strategy, completed_at: null,
    metrics, calls: 1, input_tokens: null, output_tokens: null, duration_seconds: null, excluded_from_scoring: 0,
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
