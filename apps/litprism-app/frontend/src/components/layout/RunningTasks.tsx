import { taskCounts, taskPercent, etaLabel } from '@/lib/tasks'
import type { ActiveTaskOut } from '@/lib/types'

/** A bar that fills to `percent`, or slides back and forth when the end is unknown. */
export function TaskBar({ percent, label }: { percent: number | null; label: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent === null ? undefined : Math.round(percent)}
      className="relative h-1.5 w-full overflow-hidden rounded-full bg-muted"
    >
      {percent === null ? (
        <span
          data-indeterminate
          className="absolute inset-y-0 left-0 w-1/3 rounded-full bg-primary motion-safe:animate-pulse"
        />
      ) : (
        <span className="absolute inset-y-0 left-0 rounded-full bg-primary" style={{ width: `${percent}%` }} />
      )}
    </div>
  )
}

/** One running task: where, what, how far, how long, and anything that needs a word. */
export function RunningTaskContent({ t, now }: { t: ActiveTaskOut; now?: Date }) {
  const counts = taskCounts(t)
  const eta = etaLabel(t, now)
  const meta = [counts, eta].filter(Boolean).join(' · ')
  return (
    <span className="block min-w-0 flex-1 space-y-1">
      {t.project_name && <span className="block truncate text-xs text-text-3">{t.project_name}</span>}
      <span className="block text-sm font-semibold text-ink">{t.title}</span>
      <TaskBar percent={t.kind === 'batch_screening' ? null : taskPercent(t)} label={t.title} />
      {meta && <span className="block text-[13px] text-text-2">{meta}</span>}
      {t.detail && (
        <span
          className={`block text-[13px] ${t.status === 'paused' ? 'text-uncertain-fg' : 'text-text-2'}`}
        >
          {t.detail}
        </span>
      )}
      {t.errors > 0 && (
        <span className="block text-[13px] text-destructive">
          {t.errors} {t.errors === 1 ? 'record' : 'records'} failed
        </span>
      )}
    </span>
  )
}
