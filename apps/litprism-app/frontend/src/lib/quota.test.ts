import { describe, expect, it } from 'vitest'
import { isDailyPause, pausedMessage, preRunWarning, untilLabel } from '@/lib/quota'

describe('pausedMessage', () => {
  it('says the free limit is reached and when it continues', () => {
    const now = new Date('2026-12-30T20:00:00Z')
    const text = pausedMessage('2026-12-31T10:00:00Z', now)
    expect(text).toContain("Paused: the AI's daily free limit is reached.")
    expect(text).toMatch(/Continues by itself at \d\d:\d\d \(in 14 h\)\./)
  })
  it('still reads well without a time', () => {
    expect(pausedMessage(null)).toContain('continues by itself')
  })
})

describe('untilLabel', () => {
  it('uses minutes under an hour', () => {
    const now = new Date('2026-12-30T10:00:00Z')
    expect(untilLabel(new Date('2026-12-30T10:40:00Z'), now)).toBe('40 min')
    expect(untilLabel(new Date('2026-12-30T10:00:10Z'), now)).toBe('under a minute')
  })
})

describe('isDailyPause', () => {
  it('is only the daily-limit pause, not a pause by a person', () => {
    expect(isDailyPause({ status: 'paused', paused_reason: 'daily_limit' })).toBe(true)
    expect(isDailyPause({ status: 'paused', paused_reason: null })).toBe(false)
    expect(isDailyPause({ status: 'running', paused_reason: 'daily_limit' })).toBe(false)
  })
})

describe('preRunWarning', () => {
  it('warns when fewer calls are left than needed', () => {
    expect(preRunWarning(110, 40)).toBe(
      'This run needs about 110 AI calls; about 40 are left today. It will pause when the limit is reached and continue tomorrow.',
    )
  })
  it('stays quiet when it fits or the number is unknown', () => {
    expect(preRunWarning(110, 400)).toBeNull()
    expect(preRunWarning(110, null)).toBeNull()
    expect(preRunWarning(null, 40)).toBeNull()
  })
})
