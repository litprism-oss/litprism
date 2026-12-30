import { LeaveNote } from '@/components/common/LeaveNote'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import {
  useFulltextEligibility,
  useFulltextStatus,
  useRetrieveFulltext,
} from '@/hooks/useFulltext'
import { Button } from '@/components/ui/button'

interface FulltextRetrievalPanelProps {
  projectId: string
  /** Articles that passed abstract screening (included or uncertain). */
  candidateCount: number
}

/**
 * Retrieve full texts (PMC, Unpaywall), then start full-text screening.
 * Moved unchanged in behaviour from the results page's Uncertain tab (Session 17.2);
 * redesigned in Session 17.5.
 */
export function FulltextRetrievalPanel({ projectId, candidateCount }: FulltextRetrievalPanelProps) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: status } = useFulltextStatus(projectId)
  const retrieve = useRetrieveFulltext(projectId)

  const retrievalComplete = status !== undefined && status.pending === 0 && status.total > 0
  const { data: eligibility } = useFulltextEligibility(projectId, retrievalComplete)

  const startScreening = useMutation({
    mutationFn: () => api.screening.startFulltext(projectId, { stage: 'fulltext', chunk_size: 50 }),
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ['screeningRuns', projectId] })
      navigate(`/projects/${projectId}/screening?run_id=${data.id}`)
    },
    onError: (err) => toast.error(err.message),
  })

  const eligible = eligibility?.eligible ?? 0

  let title: string
  let body: ReactNode
  if (status && status.pending > 0) {
    title = `Retrieving full text… (${status.pending.toLocaleString()} remaining)`
    body = (
      <>
        <p>
          {status.retrieved} retrieved · {status.unavailable} unavailable · {status.error} errors
          out of {status.total} total
        </p>
        <p className="mt-1">
          Articles without full text stay in the review and need manual review.
        </p>
        <LeaveNote />
      </>
    )
  } else if (retrievalComplete && eligible > 0) {
    title = `${eligible} article${eligible !== 1 ? 's' : ''} ready for full-text screening`
    body = (
      <p>
        {eligibility!.unavailable > 0 &&
          `${eligibility!.unavailable} articles unavailable — manual review needed. `}
        Full text retrieved for {eligibility!.retrieved} articles.
      </p>
    )
  } else if (retrievalComplete) {
    title = 'Full text retrieval complete'
    body = (
      <p>
        {status!.retrieved} retrieved · {status!.unavailable} unavailable
        {status!.error > 0 ? ` · ${status!.error} errors` : ''}
      </p>
    )
  } else {
    title = `${candidateCount.toLocaleString()} articles need full-text review`
    body = <p>Retrieve full text automatically where available (PMC, Unpaywall)</p>
  }

  const showRetrieve = (!status || status.not_attempted > 0) && status?.pending === 0

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-uncertain-bar/40 bg-uncertain-bg px-4 py-3 text-uncertain-fg">
      <div className="min-w-0 flex-1 basis-60 text-[13px]">
        <p className="text-sm font-semibold">{title}</p>
        {body}
      </div>
      {retrievalComplete && eligible > 0 ? (
        <Button onClick={() => startScreening.mutate()} disabled={startScreening.isPending}>
          {startScreening.isPending ? 'Starting…' : 'Run full-text screening →'}
        </Button>
      ) : showRetrieve ? (
        <Button
          onClick={() =>
            retrieve.mutate(undefined, { onError: (err) => toast.error(err.message) })
          }
          disabled={retrieve.isPending}
        >
          Retrieve full text →
        </Button>
      ) : null}
    </div>
  )
}
