import { describe, expect, it } from 'vitest'
import { formatDateOnly, localDateISO } from '@/lib/dates'
import { todayISO } from '@/lib/upload'

describe('formatDateOnly', () => {
  it('shows the same calendar day, whatever the time zone', () => {
    expect(formatDateOnly('2026-12-27')).toBe('27 Dec 2026')
    expect(formatDateOnly('2026-01-01')).toBe('1 Jan 2026')
    expect(formatDateOnly('2026-03-09T00:00:00')).toBe('9 Mar 2026')
  })

  it('leaves values it cannot read alone', () => {
    expect(formatDateOnly('')).toBe('')
    expect(formatDateOnly('soon')).toBe('soon')
    expect(formatDateOnly('2026-13-01')).toBe('2026-13-01')
  })
})

describe('todayISO / localDateISO', () => {
  // Dates built from local parts, so the test means the same thing on any machine. In
  // America/New_York, 22:30 on the 27th is already the 28th in UTC: toISOString() got this wrong.
  it('uses the local calendar date late in the evening', () => {
    expect(todayISO(new Date(2026, 11, 27, 22, 30))).toBe('2026-12-27')
  })

  it('uses the local calendar date just after midnight', () => {
    expect(todayISO(new Date(2026, 11, 28, 0, 30))).toBe('2026-12-28')
  })

  it('pads month and day', () => {
    expect(localDateISO(new Date(2026, 0, 5, 12, 0))).toBe('2026-01-05')
  })
})
