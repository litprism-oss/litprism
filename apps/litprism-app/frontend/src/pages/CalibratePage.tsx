import { Link, useParams, useSearchParams } from 'react-router-dom'
import { FlaskConical } from 'lucide-react'
import { toast } from 'sonner'
import {
  useCalibrationRound,
  useCalibrationRounds,
  useDecideCalibrationItem,
  useStartCalibration,
} from '@/hooks/useCalibration'
import { useCriteria } from '@/hooks/useCriteria'
import { useProject } from '@/hooks/useProjects'
import { formatKappa, kappaBandLabel } from '@/lib/calibration'
import { cn } from '@/lib/utils'
import type { CalibrationCall, CalibrationItemOut, ScreeningDecision } from '@/lib/types'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { StatCard } from '@/components/common/StatCard'
import { DecisionBadge } from '@/components/screening/DecisionBadge'
import { Button } from '@/components/ui/button'

const CALLS: { key: CalibrationCall; label: string }[] = [
  { key: 'include', label: 'Include' },
  { key: 'exclude', label: 'Exclude' },
  { key: 'unsure', label: 'Unsure' },
]

function CallControl({
  item,
  busy,
  onPick,
}: {
  item: CalibrationItemOut
  busy: boolean
  onPick: (c: CalibrationCall) => void
}) {
  const decided = item.user_decision !== null
  return (
    <div role="group" aria-label={`Your call on ${item.title}`} className="inline-flex rounded-lg border border-line-strong">
      {CALLS.map((c) => (
        <button
          key={c.key}
          type="button"
          disabled={decided || busy}
          aria-pressed={item.user_decision === c.key}
          onClick={() => onPick(c.key)}
          className={cn(
            'min-h-9 px-3 text-[13px] font-medium outline-none first:rounded-l-lg last:rounded-r-lg focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-default',
            item.user_decision === c.key
              ? 'bg-primary text-primary-foreground'
              : 'bg-surface text-text-2 enabled:hover:bg-muted disabled:opacity-60',
          )}
        >
          {c.label}
        </button>
      ))}
    </div>
  )
}

function Row({ item, busy, onPick }: { item: CalibrationItemOut; busy: boolean; onPick: (c: CalibrationCall) => void }) {
  return (
    <tr className="border-t border-line align-top">
      <td className="max-w-md px-3 py-3">
        <p className="font-medium text-ink">{item.title}</p>
        {item.journal && <p className="text-xs text-text-2">{item.journal}</p>}
        {item.abstract && (
          <details className="mt-1">
            <summary className="cursor-pointer text-xs text-primary">Read the abstract</summary>
            <p className="mt-1 text-[13px] text-text-2">{item.abstract}</p>
          </details>
        )}
      </td>
      <td className="px-3 py-3">
        <CallControl item={item} busy={busy} onPick={onPick} />
      </td>
      <td className="px-3 py-3">
        {item.model_decision === null ? (
          <span className="text-[13px] text-text-2">Hidden until you decide</span>
        ) : item.model_decision === 'error' ? (
          <span className="text-[13px] text-text-2">Model could not assess this one</span>
        ) : (
          <div className="space-y-1">
            <DecisionBadge
              decision={item.model_decision as ScreeningDecision}
              confidence={item.model_confidence ?? undefined}
              size="sm"
            />
            {item.model_reasoning && <p className="max-w-xs text-xs text-text-2">{item.model_reasoning}</p>}
          </div>
        )}
      </td>
      <td className="px-3 py-3 whitespace-nowrap">
        {item.agrees === null ? (
          <span className="text-text-2" aria-label={item.model_decision === 'error' ? 'Not compared' : undefined}>
            —
          </span>
        ) : item.agrees ? (
          <span className="font-medium text-include-fg">✓ Agree</span>
        ) : (
          <span className="font-medium text-uncertain-fg">⚠ Differs</span>
        )}
      </td>
    </tr>
  )
}

export function CalibratePage() {
  const { projectId = '' } = useParams()
  const base = `/projects/${projectId}`
  const [params, setParams] = useSearchParams()

  const { data: project } = useProject(projectId)
  const { data: criteria } = useCriteria(projectId)
  const { data: rounds, isLoading: roundsLoading } = useCalibrationRounds(projectId)
  const roundId = params.get('round') ?? rounds?.find((r) => r.status === 'open')?.id ?? rounds?.[0]?.id ?? null
  const { data: round, isLoading: roundLoading, isError } = useCalibrationRound(projectId, roundId)
  const start = useStartCalibration(projectId)
  const decide = useDecideCalibrationItem(projectId, roundId ?? '')

  async function draw() {
    try {
      const r = await start.mutateAsync(10)
      setParams({ round: r.id })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Couldn't draw a sample. Nothing was changed.")
    }
  }

  async function pick(itemId: string, decision: CalibrationCall) {
    try {
      await decide.mutateAsync({ itemId, decision })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Couldn't save your call. Try again.")
    }
  }

  const articleCount = project?.article_count ?? 0
  const noCriteria = !!project && !criteria
  const summary = round?.summary
  const worst = summary?.disagreement_criteria[0]
  const outdated = !!round && !!criteria && round.criteria_id !== criteria.id

  return (
    <div className="max-w-5xl">
      <PageHeader
        title="Calibrate on a sample"
        description="Make your own call on a few articles first, then see how the model compares. Fix unclear criteria before you screen everything."
      />

      {roundsLoading || (roundId && roundLoading) ? (
        <Skeleton className="h-64" />
      ) : noCriteria ? (
        <EmptyState
          icon={FlaskConical}
          title="Save your criteria first"
          description="Calibration compares you and the model on the same criteria."
          actions={
            <Button asChild>
              <Link to={`${base}/criteria`}>Write criteria</Link>
            </Button>
          }
        />
      ) : articleCount === 0 ? (
        <EmptyState
          icon={FlaskConical}
          title="There are no articles to calibrate on yet"
          description="Search a database or upload your references first."
          actions={
            <Button asChild>
              <Link to={`${base}/search`}>Find articles</Link>
            </Button>
          }
        />
      ) : !round || isError ? (
        <EmptyState
          icon={FlaskConical}
          title="Try your criteria on 10 articles"
          description="You decide each article first. The model's call stays hidden until you have, so you cannot be swayed. Nothing here counts as a screening result."
          actions={
            <Button onClick={draw} disabled={start.isPending} className="min-h-11">
              {start.isPending ? 'Drawing sample…' : 'Calibrate on 10 articles'}
            </Button>
          }
        />
      ) : (
        <div className="space-y-4">
          {outdated && (
            <Banner tone="info" title="Your criteria changed since this sample">
              This round used version {round.criteria_version}. Draw new articles to test version{' '}
              {criteria?.version}.
            </Banner>
          )}

          {summary && (
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <StatCard label="Agreement" value={`${summary.agreement} of ${summary.total}`} tone="include" />
                <StatCard label="Cohen's kappa" value={formatKappa(summary.kappa)} hint={kappaBandLabel(summary.kappa)} />
                <StatCard
                  label="Disagreements"
                  value={summary.disagreements}
                  tone={summary.disagreements > 0 ? 'uncertain' : 'default'}
                />
              </div>
              {summary.errors > 0 && (
                <Banner tone="info" title={`The model could not assess ${summary.errors} of ${summary.total + summary.errors}`}>
                  Those articles are left out of the agreement and kappa above. Draw a new sample to
                  test them again.
                </Banner>
              )}
              {worst && (
                <Banner
                  tone="warning"
                  title={`Most disagreements involve ${worst.criterion_id}`}
                  action={
                    <Button asChild size="sm" variant="outline">
                      <Link to={`${base}/criteria`}>Edit {worst.criterion_id}</Link>
                    </Button>
                  }
                >
                  “{worst.text}” was unmet or unclear in {worst.count}{' '}
                  {worst.count === 1 ? 'article' : 'articles'} where you and the model differed. Making it
                  more specific usually helps.
                </Banner>
              )}
            </>
          )}

          <div className="overflow-x-auto rounded-xl border border-line bg-surface">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <caption className="sr-only">Calibration sample, criteria version {round.criteria_version}</caption>
              <thead className="text-xs text-text-2">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Article</th>
                  <th scope="col" className="px-3 py-2 font-medium">Your call</th>
                  <th scope="col" className="px-3 py-2 font-medium">Model</th>
                  <th scope="col" className="px-3 py-2 font-medium">Match</th>
                </tr>
              </thead>
              <tbody>
                {round.items.map((item) => (
                  <Row key={item.id} item={item} busy={decide.isPending} onPick={(c) => pick(item.id, c)} />
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-[13px] text-text-2" role="status">
            {round.decided} of {round.sample_size} decided · criteria version {round.criteria_version}
          </p>

          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={draw} disabled={start.isPending} className="min-h-11">
              {start.isPending ? 'Drawing sample…' : 'Draw 10 new articles'}
            </Button>
            {summary && (
              <Button asChild variant="outline" className="min-h-11">
                <Link to={`${base}/criteria`}>Edit criteria, then re-calibrate</Link>
              </Button>
            )}
            <Button asChild className="min-h-11">
              <Link to={`${base}/screening`}>Looks right: screen all {articleCount.toLocaleString()}</Link>
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
