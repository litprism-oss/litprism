import { useEffect, useMemo } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Lock, SearchX } from 'lucide-react'
import type { SearchProgressEvent } from '@/hooks/useSearchProgress'
import { useArticleCounts } from '@/hooks/useArticles'
import type { SearchRunOut } from '@/lib/types'
import { Banner } from '@/components/common/Banner'
import { EmptyState } from '@/components/common/EmptyState'
import { ProgressBar } from '@/components/common/ProgressBar'
import { Button } from '@/components/ui/button'
import { formatDate } from '@/lib/utils'
import { SOURCES, SOURCE_LABELS } from '@/lib/search'

interface SearchProgressProps {
  events: SearchProgressEvent[]
  startedAt: Date
  projectId: string
  /** The run being executed (or just finished); gives results after a page reload. */
  run?: SearchRunOut
  /** Estimated records per source, used as the bar's full length while fetching. */
  estimates?: Record<string, number>
  onComplete: () => void
  onNewSearch: () => void
}

type Status = 'queued' | 'fetching' | 'done' | 'failed'

const STATUS_BADGE: Record<Status, { label: string; className: string }> = {
  queued: { label: 'Queued', className: 'bg-muted text-text-2' },
  fetching: { label: 'Fetching', className: 'bg-accent-soft-2 text-include-fg' },
  done: { label: 'Done', className: 'bg-include-bg text-include-fg' },
  failed: { label: 'Failed', className: 'bg-error-bg text-error-fg' },
}

export function SearchProgress({
  events,
  startedAt,
  projectId,
  run,
  estimates,
  onComplete,
  onNewSearch,
}: SearchProgressProps) {
  const qc = useQueryClient()
  const { data: counts } = useArticleCounts(projectId)

  const completeEvent = events.find((e) => e.event === 'search_complete')
  const fatalEvent = events.find((e) => e.event === 'search_error')
  const runDone = run?.status === 'completed'
  const runFailed = run?.status === 'failed'
  const isComplete = !!completeEvent || runDone
  const isFailed = !!fatalEvent || runFailed
  const finished = isComplete || isFailed
  const sources = (run?.sources?.length ? run.sources : [...SOURCES]) as string[]

  const state = useMemo(() => {
    const fetched: Record<string, number> = {}
    const errors: Record<string, string> = {}
    for (const ev of events) {
      if (ev.event === 'search_progress' && ev.source) fetched[ev.source] = ev.fetched ?? 0
      if (ev.event === 'search_source_error' && ev.source) errors[ev.source] = ev.message ?? 'Unknown error'
    }
    for (const [src, msg] of Object.entries(completeEvent?.failed_sources ?? {})) errors[src] = msg
    for (const sq of run?.source_queries ?? []) fetched[sq.source] ??= sq.result_count
    return { fetched, errors }
  }, [events, completeEvent, run])

  useEffect(() => {
    if (finished) {
      void qc.invalidateQueries({ queryKey: ['searchRuns', projectId] })
      void qc.invalidateQueries({ queryKey: ['articleCounts', projectId] })
      void qc.invalidateQueries({ queryKey: ['articles', projectId] })
      onComplete()
    }
  }, [finished]) // eslint-disable-line react-hooks/exhaustive-deps

  const statusOf = (source: string): Status => {
    if (state.errors[source]) return 'failed'
    if (source in state.fetched) {
      const done = isComplete || run?.source_queries.some((sq) => sq.source === source)
      return done ? 'done' : 'fetching'
    }
    return isComplete ? 'done' : 'queued'
  }

  const found = Object.entries(state.fetched)
    .filter(([s]) => sources.includes(s))
    .reduce((sum, [, n]) => sum + n, 0)
  const total = completeEvent?.total_articles ?? found
  const failed = sources.filter((s) => state.errors[s])
  const kept = counts?.kept
  const duplicates = counts?.duplicates ?? 0
  const startTime = startedAt.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })

  // ---- Everything failed -------------------------------------------------------------------
  if (isFailed && !isComplete) {
    return (
      <div className="flex flex-col gap-4">
        <Banner
          tone="error"
          title="The search didn't finish"
          action={<Button onClick={onNewSearch}>Edit and try again</Button>}
        >
          {fatalEvent?.message ?? 'The sources could not be reached.'} Nothing was added to your
          review. Rate limits usually clear within a minute.
        </Banner>
      </div>
    )
  }

  // ---- Finished ----------------------------------------------------------------------------
  if (isComplete) {
    if (total === 0 && failed.length === 0) {
      return (
        <EmptyState
          icon={SearchX}
          title="0 records found"
          description="No source returned a match. Try fewer terms in one block, add a synonym, or widen the years."
          actions={<Button onClick={onNewSearch}>Change the search</Button>}
        />
      )
    }

    return (
      <div className="flex flex-col gap-4">
        <section className="rounded-xl border border-line bg-surface p-5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold text-ink">
              <span className="tabular-nums">{total.toLocaleString()}</span> records found
              {kept !== undefined && (
                <>
                  , <span className="tabular-nums">{kept.toLocaleString()}</span> kept
                </>
              )}
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2.5 py-0.5 text-xs font-medium text-ink">
              <Lock className="size-3" aria-hidden="true" />
              Locked for reporting
            </span>
          </div>
          <p className="mt-1 text-[13px] text-text-2">
            This search is saved exactly as run, so the PRISMA-S report can quote it.
          </p>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <caption className="sr-only">Records per source</caption>
              <thead>
                <tr className="border-b border-line text-xs text-text-2">
                  <th scope="col" className="py-2 pr-4 font-semibold">Source</th>
                  <th scope="col" className="py-2 pr-4 text-right font-semibold">Records</th>
                  <th scope="col" className="py-2 font-semibold">Date searched</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => {
                  const sq = run?.source_queries.find((q) => q.source === s)
                  return (
                    <tr key={s} className="border-b border-line">
                      <td className="py-2 pr-4 text-ink">{SOURCE_LABELS[s as keyof typeof SOURCE_LABELS] ?? s}</td>
                      <td className="py-2 pr-4 text-right tabular-nums">
                        {state.errors[s] ? 'Failed' : (state.fetched[s] ?? 0).toLocaleString()}
                      </td>
                      <td className="py-2 text-text-2">{sq ? formatDate(sq.searched_at) : '–'}</td>
                    </tr>
                  )
                })}
                <tr>
                  <td className="py-2 pr-4 text-text-2">Duplicates removed</td>
                  <td className="py-2 pr-4 text-right tabular-nums text-text-2">
                    {duplicates.toLocaleString()}
                  </td>
                  <td />
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        {failed.map((s) => (
          <Banner
            key={s}
            tone="error"
            title={`${SOURCE_LABELS[s as keyof typeof SOURCE_LABELS] ?? s} didn't answer`}
            action={
              <Button variant="outline" size="sm" onClick={onNewSearch}>
                Run the search again
              </Button>
            }
          >
            {state.errors[s]} The other sources are kept. You can continue without it, or run the
            search again later.
          </Banner>
        ))}

        {(counts?.no_abstract ?? 0) > 0 && (
          <Banner tone="info" title={`${counts!.no_abstract.toLocaleString()} records have no abstract yet`}>
            We fetch missing abstracts in the background. Records we can&apos;t complete are kept and
            checked at full text.
          </Banner>
        )}

        <div className="flex flex-wrap gap-2">
          <Button asChild className="min-h-11">
            <Link to={`/projects/${projectId}/screening`}>Screen abstracts</Link>
          </Button>
          <Button variant="outline" asChild className="min-h-11">
            <Link to={`/projects/${projectId}/articles`}>See articles</Link>
          </Button>
          <Button variant="ghost" className="min-h-11" onClick={onNewSearch}>
            Run another search
          </Button>
        </div>
      </div>
    )
  }

  // ---- Running -----------------------------------------------------------------------------
  return (
    <div className="flex flex-col gap-4">
      <section className="rounded-xl border border-line bg-surface p-5" aria-live="polite">
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold text-ink">Searching your sources</h2>
          <span className="text-[13px] text-text-2">Started {startTime}</span>
        </div>

        <ul className="flex flex-col gap-4">
          {sources.map((s) => {
            const status = statusOf(s)
            const fetched = state.fetched[s] ?? 0
            const expected = estimates?.[s]
            const pct = status === 'done' ? 100 : expected ? Math.min(99, (fetched / expected) * 100) : 0
            const label = SOURCE_LABELS[s as keyof typeof SOURCE_LABELS] ?? s
            const badge = STATUS_BADGE[status]
            return (
              <li key={s}>
                <div className="mb-1.5 flex items-center justify-between gap-3 text-sm">
                  <span className="font-semibold text-ink">{label}</span>
                  <span className="flex items-center gap-2">
                    <span className="tabular-nums text-text-2">{fetched.toLocaleString()}</span>
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${badge.className}`}>
                      {badge.label}
                    </span>
                  </span>
                </div>
                <ProgressBar value={pct} label={`${label} progress`} />
                {status === 'failed' && (
                  <p className="mt-1 text-[13px] text-error-fg">
                    {state.errors[s]} Records from the other sources are not affected.
                  </p>
                )}
              </li>
            )
          })}
        </ul>

        <p className="mt-4 border-t border-line pt-3 text-sm text-text-2">
          <span className="font-semibold tabular-nums text-ink">{found.toLocaleString()}</span> records
          so far. You can leave this page; the search keeps running and nothing is lost.
        </p>
      </section>
    </div>
  )
}
