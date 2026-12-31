import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { Clock, FileText, ListChecks } from 'lucide-react'
import { toast } from 'sonner'
import { useCriteria, useStaleCount } from '@/hooks/useCriteria'
import { useArticles } from '@/hooks/useArticles'
import { useStartScreening } from '@/hooks/useScreening'
import { useProject } from '@/hooks/useProjects'
import { useAiQuota, useMe } from '@/hooks/useMe'
import { paceEstimate } from '@/lib/pacing'
import { preRunWarning } from '@/lib/quota'
import { RunModeChoice } from './RunModeChoice'
import { SPOTCHECK_OPTIONS, recommendedSpotcheck } from '@/lib/spotcheck'
import { api } from '@/lib/api'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { DecisionBadge } from './DecisionBadge'
import { CriteriaHitRow } from './CriteriaHitRow'
import type { CriteriaHitOut, RunMode, ScreeningPreviewResult } from '@/lib/types'

const asHit = (h: ScreeningPreviewResult['criteria_hits'][number]): CriteriaHitOut => ({
  ...h,
  quote_location: null,
})

function PreviewCard({ result, title }: { result: ScreeningPreviewResult; title: string }) {
  return (
    <li className="rounded-xl border border-line bg-surface p-4">
      <p className="font-medium text-ink">{title}</p>
      <div className="mt-2">
        <DecisionBadge decision={result.decision} confidence={result.confidence} />
      </div>
      <p className="mt-2 text-[13px] text-text-2">{result.reasoning}</p>
      {result.criteria_hits.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-[13px] text-primary">
            Show the evidence ({result.criteria_hits.length})
          </summary>
          <ul className="mt-1">
            {result.criteria_hits.map((hit, i) => (
              <CriteriaHitRow key={i} hit={asHit(hit)} />
            ))}
          </ul>
        </details>
      )}
    </li>
  )
}

/** Step 1 of a run: confirm what will be screened, then start. */
export function ScreeningSetupForm({ projectId }: { projectId: string }) {
  const base = `/projects/${projectId}`
  const { data: criteria, isLoading } = useCriteria(projectId)
  const { data: stale } = useStaleCount(projectId)
  const { data: articlesPage } = useArticles(projectId, { page: 1, page_size: 50 })
  const startScreening = useStartScreening(projectId)
  const { data: aiQuota } = useAiQuota()
  const [preview, setPreview] = useState<ScreeningPreviewResult[] | null>(null)
  const { data: project } = useProject(projectId)
  const recommended = recommendedSpotcheck(project?.review_type)
  const [chosen, setChosen] = useState<string | null>(null)
  const { data: me } = useMe()
  const batchSupported = me?.batch_supported ?? false
  const [mode, setMode] = useState<RunMode>('live')
  const runMode: RunMode = batchSupported ? mode : 'live'
  const spot = SPOTCHECK_OPTIONS.find((o) => o.key === (chosen ?? recommended)) ?? SPOTCHECK_OPTIONS[0]

  const previewMutation = useMutation({
    mutationFn: async () => {
      if (!criteria || !articlesPage) throw new Error('Missing criteria or articles')
      const pool = [...articlesPage.items].sort(() => Math.random() - 0.5).slice(0, 5)
      return api.screening.preview(projectId, {
        criteria: { inclusion: criteria.inclusion, exclusion: criteria.exclusion },
        articles: pool.map((a) => ({ id: a.id, title: a.title, abstract: a.abstract })),
      })
    },
    onSuccess: setPreview,
    onError: (err) => toast.error(err.message),
  })

  if (isLoading) {
    return <Skeleton className="h-64" />
  }
  if (!criteria || criteria.inclusion.length === 0) {
    return (
      <Banner
        tone="warning"
        title="Write your criteria first"
        action={
          <Button asChild size="sm">
            <Link to={`${base}/criteria`}>Go to criteria</Link>
          </Button>
        }
      >
        The model needs your inclusion and exclusion criteria to screen. Nothing has been sent yet.
      </Banner>
    )
  }

  const total = stale?.total_articles ?? articlesPage?.total ?? 0
  const toScreen = stale?.unscreened ?? total
  const outOfDate = stale?.stale_results ?? 0
  const minutes = Math.max(1, Math.ceil(toScreen / 60))
  const paced = paceEstimate(toScreen, aiQuota?.rpm_limit)

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
      <section aria-labelledby="which-h" className="rounded-xl border border-line bg-surface p-5">
        <h2 id="which-h" className="text-lg font-semibold text-ink">
          Which articles?
        </h2>
        <p className="mt-1 text-[13px] text-text-2">
          LitPrism screens every article that has no decision under the current criteria. Decisions you
          already made or changed are never overwritten.
        </p>
        <dl className="mt-4 divide-y divide-line rounded-lg border border-line">
          <div className="flex items-center justify-between px-4 py-3">
            <dt>Not screened with version {criteria.version}</dt>
            <dd className="font-semibold tabular-nums">{toScreen.toLocaleString()}</dd>
          </div>
          <div className="flex items-center justify-between px-4 py-3">
            <dt className="text-text-2">
              Of these, decided earlier with an older version of the criteria
            </dt>
            <dd className="tabular-nums text-text-2">{outOfDate.toLocaleString()}</dd>
          </div>
          <div className="flex items-center justify-between px-4 py-3">
            <dt className="text-text-2">All articles in this review</dt>
            <dd className="tabular-nums text-text-2">{total.toLocaleString()}</dd>
          </div>
        </dl>
        <p className="mt-3 text-[13px] text-text-2">
          Stage: <strong className="text-ink">Abstracts</strong> · Criteria:{' '}
          <strong className="text-ink">version {criteria.version}</strong> (
          {criteria.inclusion.length} include, {criteria.exclusion.length} exclude) ·{' '}
          <Link to={`${base}/criteria`} className="text-primary underline">
            Change criteria
          </Link>
        </p>

        <div className="mt-5 border-t border-line pt-4">
          <label htmlFor="spotcheck" className="font-semibold text-ink">
            Human spot-check
          </label>
          <p className="mt-1 text-[13px] text-text-2">
            With the model as one reviewer, you check a random sample of what it excluded. After
            screening you confirm each one or move it to include, and the review reports how many were
            wrong.
          </p>
          <select
            id="spotcheck"
            value={spot.key}
            onChange={(e) => setChosen(e.target.value)}
            className="mt-2 min-h-11 w-full rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink sm:w-auto"
          >
            {SPOTCHECK_OPTIONS.map((o) => (
              <option key={o.key} value={o.key}>
                {o.label}
                {o.key === recommended ? ' (recommended)' : ''}
              </option>
            ))}
          </select>
        </div>

        <RunModeChoice value={mode} onChange={setMode} supported={batchSupported} />

        <div className="mt-5 border-t border-line pt-4">
          <h3 className="font-semibold text-ink">Not sure the criteria work yet?</h3>
          <p className="mt-1 text-[13px] text-text-2">
            Try them on 5 random articles first. Nothing is saved.
          </p>
          <Button
            variant="outline"
            className="mt-2 min-h-11"
            disabled={previewMutation.isPending || !articlesPage?.items.length}
            onClick={() => {
              setPreview(null)
              previewMutation.mutate()
            }}
          >
            {previewMutation.isPending ? 'Trying 5 articles…' : 'Try on 5 articles'}
          </Button>
          {preview && (
            <ul className="mt-4 space-y-3" aria-label="Preview results">
              {preview.map((r) => (
                <PreviewCard
                  key={r.article_id}
                  result={r}
                  title={articlesPage?.items.find((a) => a.id === r.article_id)?.title ?? 'Article'}
                />
              ))}
            </ul>
          )}
        </div>
      </section>

      <aside aria-label="Before you start" className="h-fit rounded-xl border border-line bg-surface p-5">
        <p className="text-xs font-semibold tracking-[0.04em] text-text-2 uppercase">Before you start</p>
        <ul className="mt-3 space-y-3 text-[13px] text-text-2">
          <li className="flex gap-2">
            <ListChecks className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {toScreen.toLocaleString()} {toScreen === 1 ? 'article' : 'articles'} will be sent to the
            model.
          </li>
          <li className="flex gap-2">
            <Clock className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {runMode === 'batch'
              ? 'Usually a few hours, at most 24 hours. You can leave; we will notify you when it is done.'
              : `${paced ?? `About ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}.`} You can leave this page; it keeps going.`}
          </li>
          <li className="flex gap-2">
            <FileText className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            For every article we keep the decision, a quote from the abstract and the criteria version.
            Unsure articles are kept for you.
          </li>
        </ul>
        {runMode === 'live' && preRunWarning(toScreen, aiQuota?.daily_calls_left ?? null) && (
          <p role="status" className="mt-3 text-[13px] text-uncertain-fg">
            {preRunWarning(toScreen, aiQuota?.daily_calls_left ?? null)}
          </p>
        )}
        {startScreening.isError && (
          <p role="alert" className="mt-3 text-[13px] text-error-fg">
            {startScreening.error.message}. Nothing was started.
          </p>
        )}
        <Button
          className="mt-4 min-h-11 w-full"
          disabled={startScreening.isPending || toScreen === 0}
          onClick={() =>
            startScreening.mutate({ spotcheck_rate: spot.rate, spotcheck_min: spot.min, mode: runMode })
          }
        >
          {startScreening.isPending
            ? 'Starting…'
            : `${runMode === 'batch' ? 'Start batch of' : 'Start screening'} ${toScreen.toLocaleString()}`}
        </Button>
        {toScreen === 0 && (
          <p className="mt-2 text-[13px] text-text-2">Every article already has a decision.</p>
        )}
      </aside>
    </div>
  )
}
