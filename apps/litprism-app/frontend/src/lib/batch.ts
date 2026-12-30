import type { BatchJobOut, ScreeningRunOut } from '@/lib/types'

/** Job states in plain words. */
export const JOB_STATE_LABEL: Record<BatchJobOut['state'], string> = {
  pending: 'Waiting',
  running: 'Running',
  succeeded: 'Done',
  failed: 'Failed',
  cancelled: 'Cancelled',
  expired: 'Expired',
}

const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })

/** "Sent to Google's batch service · 150 records · submitted 10:02 · last checked 10:30 (every 5 minutes)." */
export function batchStatusLine(
  run: Pick<ScreeningRunOut, 'total_articles' | 'batch_submitted_at' | 'batch_checked_at'>,
  format: (iso: string) => string = clock,
): string {
  const parts = [
    "Sent to Google's batch service",
    `${run.total_articles.toLocaleString()} ${run.total_articles === 1 ? 'record' : 'records'}`,
  ]
  if (run.batch_submitted_at) parts.push(`submitted ${format(run.batch_submitted_at)}`)
  if (run.batch_checked_at) parts.push(`last checked ${format(run.batch_checked_at)} (every 5 minutes)`)
  return parts.join(' · ') + '.'
}

export const BATCH_WAIT_NOTE = 'Usually a few hours, at most 24 hours.'

/** The run is a batch run waiting on Google: show the status card, not the progress bar. */
export const isWaitingOnGoogle = (run: Pick<ScreeningRunOut, 'mode' | 'batch_waiting'>) =>
  run.mode === 'batch' && run.batch_waiting

export const RUN_MODE_OPTIONS = [
  { value: 'live', label: 'Now', hint: 'Results appear as the model works. Usually a few minutes.' },
  {
    value: 'batch',
    label: 'Batch: cheaper, results within 24 hours',
    hint: "Google's batch service costs less and has no rate limits. You can leave; we'll notify you when it's done.",
  },
] as const
