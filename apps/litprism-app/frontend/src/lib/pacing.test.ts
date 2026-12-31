import { describe, expect, it } from 'vitest'
import { paceEstimate, paceMinutes } from '@/lib/pacing'

describe('pacing estimate', () => {
  it('says how long the calls take at the limit', () => {
    expect(paceEstimate(110, 10)).toBe(
      "About 110 AI calls · about 11 minutes at this model's limit of 10 per minute.",
    )
  })
  it('rounds up and never shows 0 minutes', () => {
    expect(paceMinutes(5, 10)).toBe(1)
    expect(paceMinutes(111, 10)).toBe(12)
    expect(paceEstimate(5, 10)).toContain('about 1 minute at')
  })
  it('shows hours for long runs', () => {
    expect(paceEstimate(1200, 10)).toContain('about 2 h at')
  })
  it('is null when unpaced or nothing to do', () => {
    expect(paceEstimate(110, null)).toBeNull()
    expect(paceEstimate(110, 0)).toBeNull()
    expect(paceEstimate(0, 10)).toBeNull()
  })
})
