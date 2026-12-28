import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowRight, Pencil } from 'lucide-react'
import { useProject } from '@/hooks/useProjects'
import { useWorkflow } from '@/hooks/useWorkflow'
import { useScreeningResults } from '@/hooks/useScreeningResults'
import { useScreeningRuns } from '@/hooks/useScreening'
import { usePrismaCounts } from '@/hooks/usePrisma'
import { useSpotcheckSummary } from '@/hooks/useSpotcheck'
import { nextAction, type NextActionKey } from '@/lib/nextAction'
import { PageHeader } from '@/components/common/PageHeader'
import { StatCard } from '@/components/common/StatCard'
import { ProgressBar } from '@/components/common/ProgressBar'
import { Skeleton, SkeletonText } from '@/components/common/Skeleton'
import { Banner } from '@/components/common/Banner'
import { ReviewTypeBadge } from '@/components/projects/ReviewTypeBadge'
import { EditProjectDialog } from '@/components/projects/EditProjectDialog'
import { Button } from '@/components/ui/button'
import { SampleGuide } from '@/components/projects/SampleGuide'
import { RecentActivity } from '@/components/projects/RecentActivity'
import type { ScreeningRunOut } from '@/lib/types'

function eta(run: ScreeningRunOut): string | null {
  if (!run.started_at || run.screened_count < 5) return null
  const elapsed = (Date.now() - new Date(run.started_at).getTime()) / 1000
  const left = Math.round((elapsed / run.screened_count) * (run.total_articles - run.screened_count))
  if (!Number.isFinite(left) || left <= 0) return null
  if (left < 90) return 'about a minute left'
  return `about ${Math.round(left / 60).toLocaleString()} min left`
}

function OverviewSkeleton() {
  return (
    <div role="status" aria-label="Loading your review">
      <Skeleton className="mb-3 h-8 w-72" />
      <Skeleton className="mb-6 h-4 w-96 max-w-full" />
      <div className="mb-6 rounded-xl border border-line bg-surface p-5">
        <Skeleton className="mb-3 h-3 w-20" />
        <Skeleton className="mb-3 h-6 w-1/2" />
        <SkeletonText lines={2} className="mb-4" />
        <Skeleton className="h-11 w-44" />
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <StatCard key={i} label="" />
        ))}
      </div>
    </div>
  )
}

export function ProjectOverviewPage() {
  const { projectId = '' } = useParams<{ projectId: string }>()
  const [editing, setEditing] = useState(false)

  const { data: project, isLoading, isError } = useProject(projectId)
  const { input } = useWorkflow(projectId)
  const { data: prisma } = usePrismaCounts(projectId)
  const { data: runs } = useScreeningRuns(projectId)
  const { data: spot } = useSpotcheckSummary(projectId)

  const screenedCount = project?.screened_count ?? 0
  const { data: uncertainData } = useScreeningResults(projectId, {
    decision: 'uncertain',
    page: 1,
    page_size: 1,
  })
  const uncertain = screenedCount > 0 ? (uncertainData?.total ?? 0) : 0

  if (isLoading) return <OverviewSkeleton />
  if (isError || !project) {
    return (
      <Banner tone="error" title="We couldn't open this review">
        It may have been deleted, or your connection dropped. Nothing was changed.{' '}
        <Link to="/" className="font-semibold underline">
          Back to your reviews
        </Link>
      </Banner>
    )
  }

  const cta = input
    ? nextAction({ ...input, uncertain })
    : { key: 'criteria' as const, label: 'Write your criteria', path: `/projects/${project.id}/criteria` }

  const COPY: Record<NextActionKey, { title: string; body: string; secondary?: { label: string; to: string } }> = {
    criteria: {
      title: 'Write your eligibility criteria',
      body: 'Fix who and what counts before you search, as the Cochrane Handbook and PRISMA recommend. Screening checks every abstract against these rules.',
    },
    searching: {
      title: 'Your search is running',
      body: 'Results from each database are added as they arrive. You can leave this page.',
    },
    find: {
      title: 'Find your articles',
      body: 'Search PubMed, Europe PMC and Semantic Scholar, or upload a reference file you already have.',
      secondary: { label: 'Upload a file', to: `/projects/${project.id}/upload` },
    },
    screening: {
      title: 'Screening is running',
      body: 'Decisions appear as each abstract is checked. You can leave this page; it keeps going.',
    },
    screen: {
      title: 'Ready to screen',
      body: 'Each abstract is checked against every criterion, with a quote as evidence. Nothing is excluded without you being able to see and change it.',
      secondary: { label: 'Edit criteria', to: `/projects/${project.id}/criteria` },
    },
    uncertain: {
      title: `${uncertain.toLocaleString()} ${uncertain === 1 ? 'article is' : 'articles are'} uncertain`,
      body: 'The model could not decide from the abstract. They are kept, not rejected. Review them yourself, or go on to full text.',
      secondary: { label: 'Go to full text', to: `/projects/${project.id}/fulltext` },
    },
    fulltext: {
      title: 'Get the full texts',
      body: 'Retrieve the full text of every article that passed abstract screening (included and uncertain), then screen them.',
    },
    report: {
      title: 'Screening is complete',
      body: 'Check the PRISMA flow, then export your references and the PRISMA-S search record.',
      secondary: { label: 'Export', to: `/projects/${project.id}/export` },
    },
  }
  const copy = COPY[cta.key]

  const identified = prisma ? prisma.db_records + prisma.other_records : undefined
  const afterDuplicates =
    prisma && identified !== undefined ? identified - prisma.duplicates_removed : undefined

  const run = runs?.find((r) => r.status === 'running' || r.status === 'pending')
  const pctOf = (n: number, total: number) => (total > 0 ? (n / total) * 100 : 0)
  const runUncertain = run ? Math.min(project.uncertain_count, run.screened_count) : 0
  const runIncluded = run ? Math.min(run.included_count ?? project.included_count, run.screened_count) : 0
  const runExcluded = run ? Math.max(0, run.screened_count - runIncluded - runUncertain) : 0
  const runRemaining = run ? Math.max(0, run.total_articles - run.screened_count) : 0
  const etaText = run ? eta(run) : null

  return (
    <div>
      <PageHeader
        title={project.name}
        badge={<ReviewTypeBadge type={project.review_type} />}
        description={
          project.research_question ?? 'No research question yet. Add one with Edit project.'
        }
        actions={
          <Button variant="outline" className="min-h-9" onClick={() => setEditing(true)}>
            <Pencil aria-hidden="true" />
            Edit project
          </Button>
        }
      />

      {project.sample_slug && <SampleGuide project={project} />}

      <section
        aria-labelledby="next-step"
        className="mb-6 rounded-xl border border-accent-soft-2 bg-accent-soft p-5"
      >
        <p className="mb-1 text-xs font-semibold tracking-[0.04em] text-text-2 uppercase">
          Next step
        </p>
        <h2 id="next-step" className="text-xl font-semibold text-ink">
          {copy.title}
        </h2>
        <p className="mt-1 max-w-2xl text-text-2">{copy.body}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button asChild size="lg">
            <Link to={cta.path}>
              {cta.label}
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
          {copy.secondary && (
            <Button asChild variant="outline" size="lg">
              <Link to={copy.secondary.to}>{copy.secondary.label}</Link>
            </Button>
          )}
        </div>
      </section>

      <section aria-label="Review counts" className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Identified" value={identified ?? project.article_count} />
        <StatCard label="After duplicates" value={afterDuplicates ?? project.article_count} />
        <StatCard label="Screened" value={project.screened_count} />
        <StatCard label="Included so far" value={project.included_count} tone="include" />
      </section>

      {run && (
        <section aria-labelledby="run-heading" className="mb-6 rounded-xl border border-line bg-surface p-5">
          <h2 id="run-heading" className="mb-3 text-base font-semibold text-ink">
            Screening in progress
          </h2>
          <ProgressBar
            value={pctOf(run.screened_count, run.total_articles)}
            label="Screening progress"
            segments={[
              { tone: 'include', value: pctOf(runIncluded, run.total_articles) },
              { tone: 'exclude', value: pctOf(runExcluded, run.total_articles) },
              { tone: 'uncertain', value: pctOf(runUncertain, run.total_articles) },
            ]}
          />
          <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-text-2">
            <li>
              <span className="font-semibold text-include-fg tabular-nums">{runIncluded.toLocaleString()}</span> include
            </li>
            <li>
              <span className="font-semibold text-exclude-fg tabular-nums">{runExcluded.toLocaleString()}</span> exclude
            </li>
            <li>
              <span className="font-semibold text-uncertain-fg tabular-nums">{runUncertain.toLocaleString()}</span> uncertain
            </li>
            <li>
              <span className="font-semibold text-ink tabular-nums">{runRemaining.toLocaleString()}</span> remaining
            </li>
          </ul>
          <p role="status" className="mt-2 text-[13px] text-text-2">
            {run.screened_count.toLocaleString()} of {run.total_articles.toLocaleString()} screened
            {etaText ? `, ${etaText}` : ''}
            {run.error_count > 0
              ? `. ${run.error_count.toLocaleString()} could not be read and will be retried.`
              : ''}
          </p>
        </section>
      )}

      {spot?.enabled && spot.sample_size > 0 && (
        <section aria-labelledby="share-heading" className="mb-6 rounded-xl border border-line bg-surface p-5">
          <h2 id="share-heading" className="mb-1 text-base font-semibold text-ink">
            Your share of the work
          </h2>
          <p className="mb-3 text-[13px] text-text-2">
            You check a random sample of what the model excluded. You have checked{' '}
            <strong className="text-ink tabular-nums">
              {spot.checked.toLocaleString()} of {spot.sample_size.toLocaleString()}
            </strong>
            {spot.overturned > 0 && ` and moved ${spot.overturned.toLocaleString()} to include`}.
          </p>
          <ProgressBar
            value={(spot.checked / spot.sample_size) * 100}
            label="Spot-check progress"
          />
          {spot.checked < spot.sample_size && (
            <Button asChild variant="outline" className="mt-3 min-h-11">
              <Link to={`/projects/${project.id}/screening/results?tab=spotcheck`}>Continue spot-check</Link>
            </Button>
          )}
        </section>
      )}

      <RecentActivity projectId={projectId} />

      <EditProjectDialog
        key={`${project.name}|${project.research_question ?? ''}|${editing}`}
        project={project}
        open={editing}
        onOpenChange={setEditing}
      />
    </div>
  )
}
