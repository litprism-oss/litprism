import { describe, expect, it } from 'vitest'
import { formatKappa, kappaBandLabel, latestCompleteRound } from '@/lib/calibration'
import type { CalibrationRoundOut } from '@/lib/types'

const round = (over: Partial<CalibrationRoundOut>): CalibrationRoundOut => ({
  id: 'r',
  project_id: 'p',
  criteria_id: 'c',
  criteria_version: 1,
  created_at: '2026-12-01T00:00:00Z',
  sample_size: 10,
  status: 'complete',
  decided: 10,
  kappa: 0.5,
  ...over,
})

describe('calibration helpers', () => {
  it('bands kappa in plain words', () => {
    expect(kappaBandLabel(0.39)).toBe('Poor agreement')
    expect(kappaBandLabel(0.4)).toBe('Moderate agreement')
    expect(kappaBandLabel(0.6)).toBe('Good agreement')
    expect(kappaBandLabel(0.8)).toBe('Very good agreement')
    expect(kappaBandLabel(null)).toBe('Not enough answers yet')
  })
  it('formats kappa to two places', () => {
    expect(formatKappa(0.6234)).toBe('0.62')
    expect(formatKappa(null)).toBe('—')
  })
  it('picks the newest complete round', () => {
    const rounds = [
      round({ id: 'a', created_at: '2026-12-01T00:00:00Z' }),
      round({ id: 'b', created_at: '2026-12-03T00:00:00Z' }),
      round({ id: 'c', created_at: '2026-12-05T00:00:00Z', status: 'open' }),
    ]
    expect(latestCompleteRound(rounds)?.id).toBe('b')
    expect(latestCompleteRound([])).toBeUndefined()
  })
})
