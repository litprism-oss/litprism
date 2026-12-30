import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { api } from '@/lib/api'
import { useScreeningRuns } from '@/hooks/useScreening'
import { useCriteriaHistory } from '@/hooks/useCriteria'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { runProgress } from '@/lib/progress'
import type { ScreeningRunOut } from '@/lib/types'

const STATUS_LABEL: Record<ScreeningRunOut['status'], string> = {
  pending: 'queued',
  running: 'in progress',
  paused: 'paused',
  cancelled: 'paused',
  completed: 'done',
  failed: 'failed',
}

function RunRow({ run, version, projectId }: { run: ScreeningRunOut; version: number | string; projectId: string }) {
  const [confirming, setConfirming] = useState(false)
  const qc = useQueryClient()
  const remove = useMutation({
    mutationFn: () => api.screening.deleteRun(projectId, run.id),
    onSuccess: () => {
      setConfirming(false)
      qc.invalidateQueries({ queryKey: ['screeningRuns', projectId] })
      qc.invalidateQueries({ queryKey: ['projects', projectId] })
    },
  })
  const progress = runProgress(run.screened_count, run.total_articles)
  const when = run.completed_at ?? run.created_at
  const label = `${run.stage === 'fulltext' ? 'Full text' : 'Abstracts'} · criteria v${version}${run.mode === 'batch' ? ' · Batch' : ''}`

  return (
    <li className="flex items-center gap-3 border-t border-line py-2 first:border-t-0">
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-ink">{label}</p>
        <p className="text-xs text-text-3">
          {STATUS_LABEL[run.status]} · {progress.done.toLocaleString()} of{' '}
          {progress.total.toLocaleString()} ·{' '}
          {new Date(when).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}
        </p>
      </div>
      <Link
        to={`/projects/${projectId}/screening/results?run_id=${run.id}`}
        className="inline-flex min-h-8 items-center rounded-md px-2 text-[13px] font-medium text-primary outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
      >
        View results
      </Link>
      <button
        type="button"
        onClick={() => setConfirming(true)}
        aria-label={`Remove screening results: ${label}`}
        title="Remove from list"
        className="inline-flex size-8 cursor-pointer items-center justify-center rounded-md text-text-3 outline-none hover:bg-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Trash2 className="size-4" aria-hidden="true" />
      </button>
      <ConfirmDialog
        open={confirming}
        title="Remove these screening results?"
        description="You won't be able to get them back."
        confirmLabel="Remove"
        tone="danger"
        onConfirm={() => remove.mutate()}
        onCancel={() => {
          setConfirming(false)
          remove.reset()
        }}
        pending={remove.isPending}
        // e.g. 409 when the run is active or has human-overridden decisions
        blockedReason={remove.error?.message}
      />
    </li>
  )
}

/** Every screening run of the project, newest first, with its results and a remove action. */
export function ScreeningRunList({ projectId }: { projectId: string }) {
  const { data: runs } = useScreeningRuns(projectId)
  const { data: history } = useCriteriaHistory(projectId)
  if (!runs || runs.length === 0) return null

  const versions = new Map(history?.map((c) => [c.id, c.version]) ?? [])
  const sorted = [...runs].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  )

  return (
    <section aria-labelledby="screening-runs" className="mt-8 rounded-xl border border-line bg-surface px-5 py-4">
      <h2 id="screening-runs" className="mb-2 text-base font-semibold text-ink">
        Screening runs
      </h2>
      <ul>
        {sorted.map((run) => (
          <RunRow key={run.id} run={run} version={versions.get(run.criteria_id) ?? '?'} projectId={projectId} />
        ))}
      </ul>
    </section>
  )
}
