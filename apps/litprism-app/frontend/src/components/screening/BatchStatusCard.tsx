import { useState } from 'react'
import { toast } from 'sonner'
import { Loader2 } from 'lucide-react'
import { useCancelScreening } from '@/hooks/useScreening'
import { BATCH_WAIT_NOTE, JOB_STATE_LABEL, batchStatusLine } from '@/lib/batch'
import type { ScreeningRunOut } from '@/lib/types'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { LeaveNote } from '@/components/common/LeaveNote'
import { Button } from '@/components/ui/button'

/** A batch run that is with Google: status, jobs in plain words, Cancel. */
export function BatchStatusCard({ projectId, run }: { projectId: string; run: ScreeningRunOut }) {
  const cancel = useCancelScreening(projectId)
  const [confirming, setConfirming] = useState(false)
  const jobs = run.batch_jobs ?? []

  return (
    <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="batch-h">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="batch-h" className="text-lg font-semibold text-ink">
            Batch screening in progress
          </h2>
          <p className="text-[13px] text-text-2" role="status">
            {run.batch_submitted_at ? batchStatusLine(run) : 'Sending your records to Google…'}
          </p>
          <p className="text-[13px] text-text-2">{BATCH_WAIT_NOTE}</p>
          <LeaveNote />
        </div>
        <Button variant="outline" className="min-h-11" onClick={() => setConfirming(true)} disabled={cancel.isPending}>
          Cancel
        </Button>
      </div>

      <div
        className="mt-4 h-3 overflow-hidden rounded-full bg-muted"
        role="progressbar"
        aria-label="Waiting for Google's batch service"
        aria-valuetext="Waiting"
      >
        <div className="h-full w-1/3 animate-pulse rounded-full bg-primary" />
      </div>

      {jobs.length > 0 && (
        <ul className="mt-3 divide-y divide-line text-[13px]" aria-label="Batch jobs">
          {jobs.map((job, i) => (
            <li key={job.name} className="flex items-center justify-between gap-3 py-1.5">
              <span className="text-text-2">
                Part {i + 1} · {job.request_count.toLocaleString()} requests
              </span>
              <span className="inline-flex items-center gap-1.5 font-medium text-ink">
                {(job.state === 'pending' || job.state === 'running') && (
                  <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
                )}
                {JOB_STATE_LABEL[job.state]}
              </span>
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={confirming}
        title="Cancel this batch?"
        description="Google stops the work. Records without an answer yet stay unscreened, and you can screen them normally afterwards."
        confirmLabel="Cancel batch"
        pending={cancel.isPending}
        onConfirm={() =>
          cancel.mutate(run.id, {
            onSuccess: () => setConfirming(false),
            onError: (e) => toast.error(e.message),
          })
        }
        onCancel={() => setConfirming(false)}
      />
    </section>
  )
}
