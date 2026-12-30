import { describe, expect, it } from 'vitest'
import { batchStatusLine, isWaitingOnGoogle, JOB_STATE_LABEL } from '@/lib/batch'

const at = (iso: string) => iso.slice(11, 16)

describe('batchStatusLine', () => {
  it('says what was sent, when, and when it was last checked', () => {
    expect(
      batchStatusLine(
        {
          total_articles: 150,
          batch_submitted_at: '2026-12-30T10:02:00Z',
          batch_checked_at: '2026-12-30T10:30:00Z',
        },
        at,
      ),
    ).toBe(
      "Sent to Google's batch service · 150 records · submitted 10:02 · last checked 10:30 (every 5 minutes).",
    )
  })
  it('leaves out times that are not known yet', () => {
    expect(
      batchStatusLine({ total_articles: 1, batch_submitted_at: null, batch_checked_at: null }, at),
    ).toBe("Sent to Google's batch service · 1 record.")
  })
})

describe('batch states', () => {
  it('names job states in plain words', () => {
    expect(JOB_STATE_LABEL.pending).toBe('Waiting')
    expect(JOB_STATE_LABEL.running).toBe('Running')
    expect(JOB_STATE_LABEL.succeeded).toBe('Done')
    expect(JOB_STATE_LABEL.expired).toBe('Expired')
  })
  it('shows the status card only for a batch run that is waiting', () => {
    expect(isWaitingOnGoogle({ mode: 'batch', batch_waiting: true })).toBe(true)
    expect(isWaitingOnGoogle({ mode: 'batch', batch_waiting: false })).toBe(false)
    expect(isWaitingOnGoogle({ mode: 'live', batch_waiting: false })).toBe(false)
  })
})
