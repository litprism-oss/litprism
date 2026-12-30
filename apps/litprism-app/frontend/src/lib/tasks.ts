import type { ActiveTaskOut } from '@/lib/types'

/** An estimate is shown only once the rate is believable: 10 records and 30 s in. */
const MIN_DONE = 10
const MIN_SECONDS = 30

/** Percent done, or null when the task has no countable total (indeterminate bar). */
export function taskPercent(t: Pick<ActiveTaskOut, 'done' | 'total'>): number | null {
  if (t.done === null || t.total === null || t.total <= 0) return null
  return Math.min(100, Math.max(0, (t.done / t.total) * 100))
}

/** "82 of 150", or null when the task has no counts. */
export function taskCounts(t: Pick<ActiveTaskOut, 'done' | 'total'>): string | null {
  if (t.done === null || t.total === null || t.total <= 0) return null
  return `${t.done} of ${t.total}`
}

/** "about 3 min left", from the rate since the task started. Null while it is too early to say. */
export function etaLabel(
  t: Pick<ActiveTaskOut, 'done' | 'total' | 'started_at'>,
  now: Date = new Date(),
): string | null {
  if (t.done === null || t.total === null || !t.started_at) return null
  const elapsed = (now.getTime() - new Date(t.started_at).getTime()) / 1000
  if (t.done < MIN_DONE || elapsed < MIN_SECONDS || t.done >= t.total) return null
  const seconds = ((t.total - t.done) / t.done) * elapsed
  if (seconds < 60) return 'less than a minute left'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `about ${minutes} min left`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return `about ${hours} h${rest ? ` ${rest} min` : ''} left`
}

/** Screen-reader label for the bell: "2 tasks running". */
export function runningLabel(count: number): string {
  return `${count} ${count === 1 ? 'task' : 'tasks'} running`
}

/** A stable identity for a task across polls. */
export function taskKey(t: ActiveTaskOut): string {
  return `${t.kind}:${t.run_id ?? t.project_id ?? ''}`
}

/** Tasks in `previous` that are no longer in `current`: they have just finished. */
export function finishedTasks(previous: ActiveTaskOut[], current: ActiveTaskOut[]): ActiveTaskOut[] {
  const now = new Set(current.map(taskKey))
  return previous.filter((t) => !now.has(taskKey(t)))
}
