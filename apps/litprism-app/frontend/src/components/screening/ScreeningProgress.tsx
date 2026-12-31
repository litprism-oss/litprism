import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { ProgressEvent } from '@/hooks/useSearchProgress'
import type { ScreeningRunOut } from '@/lib/types'
import { useAiQuota } from '@/hooks/useMe'
import { useCancelScreening, useStartScreening } from '@/hooks/useScreening'
import { useScreeningResults } from '@/hooks/useScreeningResults'
import { api } from '@/lib/api'
import { paceMinutes } from '@/lib/pacing'
import { runProgress } from '@/lib/progress'
import { isWaitingOnGoogle } from '@/lib/batch'
import { isDailyPause, pausedMessage } from '@/lib/quota'
import { Banner } from '@/components/common/Banner'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { ProgressBar } from '@/components/common/ProgressBar'
import { StatCard } from '@/components/common/StatCard'
import { Button } from '@/components/ui/button'
import { DecisionBadge } from './DecisionBadge'
import { LeaveNote } from '@/components/common/LeaveNote'
import { BatchStatusCard } from './BatchStatusCard'

interface Props {
  projectId: string
  run: ScreeningRunOut
  events: ProgressEvent[]
  criteriaVersion?: number
}

/** What the page says for each state of a run: one title, one sentence, one next step. */
function describe(run: ScreeningRunOut, done: number) {
  const left = Math.max(0, run.total_articles - done)
  switch (run.status) {
    case 'pending':
      return { title: 'Waiting to start', text: 'Your run is queued and will start in a moment.' }
    case 'running':
      return {
        title: 'Screening in progress',
        text: 'You can leave this page. Decisions are saved as they are made.',
      }
    case 'cancelled':
      if (run.mode === 'batch')
        return {
          title: 'Batch cancelled',
          text: `${done.toLocaleString()} of ${run.total_articles.toLocaleString()} are done and kept. ${left.toLocaleString()} have no decision yet; screen them now if you like.`,
        }
      return {
        title: 'Screening paused',
        text: `${done.toLocaleString()} of ${run.total_articles.toLocaleString()} are done and kept. ${left.toLocaleString()} are waiting.`,
      }
    case 'paused':
      if (run.paused_reason === 'daily_limit')
        return {
          title: 'Screening paused: daily AI limit',
          text: `${done.toLocaleString()} of ${run.total_articles.toLocaleString()} are done and kept. ${left.toLocaleString()} are waiting.`,
        }
      return {
        title: 'Screening paused',
        text: `${done.toLocaleString()} of ${run.total_articles.toLocaleString()} are done and kept. ${left.toLocaleString()} are waiting.`,
      }
    case 'failed':
      if (run.mode === 'batch')
        return {
          title: 'The batch could not start',
          text: run.batch_error ?? "Google's batch service did not take the request. Nothing was lost; screen normally instead.",
        }
      return {
        title: 'Screening stopped with an error',
        text: `${done.toLocaleString()} decisions were saved. Nothing was lost; you can try again.`,
      }
    default:
      return {
        title: 'Screening finished',
        text: `${done.toLocaleString()} of ${run.total_articles.toLocaleString()} articles have a decision.`,
      }
  }
}

export function ScreeningProgress({ projectId, run, events, criteriaVersion }: Props) {
  const qc = useQueryClient()
  const cancel = useCancelScreening(projectId)
  const start = useStartScreening(projectId)
  const [confirming, setConfirming] = useState(false)
  // A clock for the time-left estimate, ticking every few seconds while running.
  const [now, setNow] = useState(0)
  const active = run.status === 'running' || run.status === 'pending'

  const resume = useMutation({
    mutationFn: () => api.screening.resume(projectId, run.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['screeningRuns', projectId] }),
    onError: (err) => toast.error(err.message),
  })

  const live = useMemo(() => {
    const counts = { include: 0, exclude: 0, uncertain: 0 }
    let processed: number | null = null
    let total: number | null = null
    for (const e of events) {
      if (e.event !== 'screening_progress') continue
      if (e.decision in counts) counts[e.decision as keyof typeof counts]++
      processed = e.processed
      total = e.total
    }
    return { counts, processed, total }
  }, [events])

  const { done, total, pct } = runProgress(
    Math.max(live.processed ?? 0, run.screened_count),
    live.total ?? run.total_articles,
  )

  // Decision counts from the saved results (accurate after a reload); live events fill the gap.
  // The review's current numbers for this stage under the run's criteria version (distinct
  // articles, effective decision), not what one run happened to write.
  const scope = { criteria_id: run.criteria_id, stage: run.stage, page: 1, page_size: 1 }
  const poll: { refetchInterval: number | false } = { refetchInterval: active ? 5000 : false }
  const include = useScreeningResults(projectId, { ...scope, decision: 'include' }, poll)
  const exclude = useScreeningResults(projectId, { ...scope, decision: 'exclude' }, poll)
  const uncertain = useScreeningResults(projectId, { ...scope, decision: 'uncertain' }, poll)
  const failed = useScreeningResults(projectId, { ...scope, decision: 'error' }, poll)
  const latest = useScreeningResults(projectId, { run_id: run.id, page: 1, page_size: 200 }, { refetchInterval: run.status === 'running' ? 5000 : false })

  const nInclude = include.data?.total ?? live.counts.include
  const nExclude = exclude.data?.total ?? live.counts.exclude
  const nUncertain = uncertain.data?.total ?? live.counts.uncertain
  const nFailed = failed.data?.total ?? run.error_count

  const recent = (latest.data?.items ?? [])
    .filter((a) => a.screening_result && a.screening_result.decision !== 'error')
    .sort((a, b) => b.screening_result!.screened_at.localeCompare(a.screening_result!.screened_at))
    .slice(0, 6)

  // No progress for two minutes while running. The timer restarts whenever progress changes.
  const progressKey = `${run.id}:${done}`
  const [stuckKey, setStuckKey] = useState<string | null>(null)
  useEffect(() => {
    if (run.status !== 'running') return
    const timer = setTimeout(() => setStuckKey(progressKey), 120_000)
    return () => {
      clearTimeout(timer)
      setStuckKey(null)
    }
  }, [run.status, progressKey])
  const stuck = run.status === 'running' && stuckKey === progressKey

  useEffect(() => {
    if (run.status !== 'running') return
    const tick = setInterval(() => setNow(Date.now()), 5000)
    return () => clearInterval(tick)
  }, [run.status])

  const { data: aiQuota } = useAiQuota()
  const waitingOnGoogle = isWaitingOnGoogle(run)
  const batchRun = run.mode === 'batch'
  const { title, text } = describe(run, done)
  const dailyPause = isDailyPause(run)
  const paused = run.status === 'paused' || run.status === 'cancelled'
  // A paced model sends calls at its per-minute limit, so that rate gives the time left.
  const rpm = batchRun ? null : aiQuota?.rpm_limit
  const eta =
    run.status !== 'running'
      ? null
      : rpm
        ? paceMinutes(Math.max(0, total - done), rpm)
        : done > 0 && run.started_at && now > 0
          ? Math.max(1, Math.ceil((((now - new Date(run.started_at).getTime()) / done) * (total - done)) / 60000))
          : null

  return (
    <div className="space-y-4">
      {waitingOnGoogle && <BatchStatusCard projectId={projectId} run={run} />}
      <section
        className={`rounded-xl border border-line bg-surface p-5 ${waitingOnGoogle ? 'hidden' : ''}`}
        aria-labelledby="run-h"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="run-h" className="text-lg font-semibold text-ink">{title}</h2>
            <p className="text-[13px] text-text-2" role="status">{text}</p>
            {run.status === 'running' && !batchRun && <LeaveNote />}
            <p className="mt-1 text-xs text-text-3">
              {run.stage === 'abstract' ? 'Abstracts' : 'Full text'}
              {criteriaVersion != null && ` · criteria version ${criteriaVersion}`}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {active && !batchRun && (
              <Button variant="outline" className="min-h-11" onClick={() => setConfirming(true)} disabled={cancel.isPending}>
                Pause run
              </Button>
            )}
            {paused && (
              <Button className="min-h-11" onClick={() => resume.mutate()} disabled={resume.isPending}>
                {resume.isPending
                  ? 'Resuming…'
                  : dailyPause
                    ? 'Try now'
                    : batchRun
                      ? 'Screen the rest now'
                      : 'Resume screening'}
              </Button>
            )}
            {dailyPause && (
              <Button
                variant="outline"
                className="min-h-11"
                onClick={() => cancel.mutate(run.id, { onError: (e) => toast.error(e.message) })}
                disabled={cancel.isPending}
              >
                Cancel
              </Button>
            )}
            {run.status === 'failed' && (
              <Button className="min-h-11" onClick={() => start.mutate({ mode: 'live' }, { onError: (e) => toast.error(e.message) })} disabled={start.isPending}>
                {start.isPending ? 'Starting…' : batchRun ? 'Screen normally instead' : 'Try again'}
              </Button>
            )}
            {run.status === 'completed' && (
              <Button asChild className="min-h-11">
                <Link to={`/projects/${projectId}/screening/results?run_id=${run.id}`}>Review results</Link>
              </Button>
            )}
          </div>
        </div>

        <div className="mt-4">
          <ProgressBar
            value={pct}
            label="Articles screened"
            segments={[
              { tone: 'include', value: total ? (nInclude / total) * 100 : 0 },
              { tone: 'exclude', value: total ? (nExclude / total) * 100 : 0 },
              { tone: 'uncertain', value: total ? (nUncertain / total) * 100 : 0 },
            ]}
            className="h-3"
          />
          <p className="mt-2 flex justify-between text-[13px] text-text-2 tabular-nums">
            <span>{done.toLocaleString()} of {total.toLocaleString()} ({pct}%)</span>
            {eta != null && <span>About {eta} min left</span>}
          </p>
        </div>
      </section>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Include" value={nInclude} tone="include" />
        <StatCard label="Exclude" value={nExclude} tone="exclude" />
        <StatCard label="Uncertain (kept)" value={nUncertain} tone="uncertain" />
        <StatCard label="Failed" value={nFailed} tone={nFailed ? 'error' : 'default'} />
      </div>

      {dailyPause && (
        <Banner tone="warning" title="Paused by the AI's daily limit">
          {pausedMessage(run.resume_at)} Everything screened so far is kept.
        </Banner>
      )}
      {stuck && (
        <Banner tone="warning" title="This is taking longer than usual">
          Nothing new for 2 minutes. Large batches can pause between updates. If it stays like this,
          pause the run and resume it. Decisions made so far are safe.
        </Banner>
      )}
      {run.auto_retry_pending && (
        <Banner tone="info" title="Trying some articles again">
          Some articles failed because the AI service was busy. Trying them again in a moment.
        </Banner>
      )}
      {run.error_count > 0 && !active && (
        <Banner
          tone="error"
          title={`${run.error_count.toLocaleString()} ${run.error_count === 1 ? 'article' : 'articles'} could not be screened`}
          action={
            <Button asChild size="sm" variant="outline">
              <Link to={`/projects/${projectId}/screening/results?run_id=${run.id}&tab=error`}>Retry failed</Link>
            </Button>
          }
        >
          These usually fail on rate limits. They have no decision yet; retrying only re-sends them.
        </Banner>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <section aria-labelledby="latest-h" className="rounded-xl border border-line bg-surface p-5">
          <h2 id="latest-h" className="text-base font-semibold text-ink">Latest decisions</h2>
          {recent.length === 0 ? (
            <p className="mt-2 text-[13px] text-text-2">Decisions will appear here as they are made.</p>
          ) : (
            <ul className="mt-2 divide-y divide-line">
              {recent.map((a) => (
                <li key={a.id} className="flex items-center gap-3 py-2">
                  <span className="min-w-0 flex-1 truncate text-[13px] text-ink" title={a.title}>{a.title}</span>
                  <DecisionBadge decision={a.screening_result!.decision} confidence={a.screening_result!.confidence} size="sm" />
                </li>
              ))}
            </ul>
          )}
        </section>
        <aside aria-labelledby="wrong-h" className="rounded-xl border border-line bg-surface p-5">
          <h2 id="wrong-h" className="text-base font-semibold text-ink">If something goes wrong</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-4 text-[13px] text-text-2">
            <li>Paused or closed the tab: nothing is lost. Come back and press Resume.</li>
            <li>Some articles failed: they are listed as Failed in the results and can be retried.</li>
            <li>Connection lost: this page catches up when you reconnect.</li>
          </ul>
        </aside>
      </div>

      <ConfirmDialog
        open={confirming}
        title="Pause this run?"
        description={`${done.toLocaleString()} decisions so far are kept. You can resume from where it stopped.`}
        confirmLabel="Pause run"
        pending={cancel.isPending}
        onConfirm={() =>
          cancel.mutate(run.id, {
            onSuccess: () => setConfirming(false),
            onError: (e) => toast.error(e.message),
          })
        }
        onCancel={() => setConfirming(false)}
      />
    </div>
  )
}
