import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ListChecks } from 'lucide-react'
import { useScreeningRuns } from '@/hooks/useScreening'
import { useSearchProgress } from '@/hooks/useSearchProgress'
import { useCriteria, useCriteriaCheck, useCriteriaHistory } from '@/hooks/useCriteria'
import { useStaleCount } from '@/hooks/useCriteria'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { EmptyState } from '@/components/common/EmptyState'
import { Skeleton } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { ScreeningSetupForm } from '@/components/screening/ScreeningSetupForm'
import { ScreeningProgress } from '@/components/screening/ScreeningProgress'
import { ScreeningRunList } from '@/components/screening/ScreeningRunList'

export function ScreeningPage() {
  const { projectId = '' } = useParams()
  const { data: runs, isLoading, error } = useScreeningRuns(projectId)
  const { data: active } = useCriteria(projectId)
  const { data: history } = useCriteriaHistory(projectId)
  const { data: stale } = useStaleCount(projectId)
  const { events } = useSearchProgress(projectId)
  const { data: check, isSuccess: checkLoaded } = useCriteriaCheck(projectId, active?.id)
  const [skipCheck, setSkipCheck] = useState(false)

  const screeningEvents = events.filter(
    (e) =>
      e.event === 'screening_progress' ||
      e.event === 'screening_complete' ||
      e.event === 'screening_error',
  )

  const latest = runs
    ?.filter((r) => r.stage === 'abstract')
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())[0]
  const version = history?.find((c) => c.id === latest?.criteria_id)?.version
  const inFlight = !!latest && ['pending', 'running', 'paused', 'cancelled', 'failed'].includes(latest.status)
  const noArticles = stale?.total_articles === 0

  return (
    <div>
      <PageHeader
        title="Screen abstracts"
        description="The model reads each title and abstract against your criteria and quotes the text it relied on. Then you decide the uncertain ones."
      />
      {isLoading ? (
        <Skeleton className="h-64" />
      ) : error ? (
        <Banner tone="error" title="Couldn't load your screening runs">
          {error.message}. Nothing was changed. Reload the page to try again.
        </Banner>
      ) : noArticles ? (
        <EmptyState
          icon={ListChecks}
          title="There are no articles to screen yet"
          description="Search a database or upload your references first. Then come back to screen them."
          actions={
            <Button asChild>
              <Link to={`/projects/${projectId}/search`}>Find articles</Link>
            </Button>
          }
        />
      ) : latest && inFlight ? (
        <ScreeningProgress projectId={projectId} run={latest} events={screeningEvents} criteriaVersion={version} />
      ) : (
        <div className="space-y-4">
          {!latest && active && checkLoaded && check === null && !skipCheck && (
            <Banner
              tone="info"
              title="Check your criteria for unclear wording first?"
              action={
                <span className="flex gap-2">
                  <Button asChild size="sm">
                    <Link to={`/projects/${projectId}/criteria?check=1`}>Check now</Link>
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setSkipCheck(true)}>
                    Skip
                  </Button>
                </span>
              }
            >
              It often prevents missed studies.
            </Banner>
          )}
          {!latest && (
            <Banner
              tone="info"
              title="Try your criteria on a small sample first"
              action={
                <Button asChild size="sm" variant="outline">
                  <Link to={`/projects/${projectId}/calibrate`}>Calibrate criteria</Link>
                </Button>
              }
            >
              Make your own call on 10 articles, then compare with the model before screening everything.
            </Banner>
          )}
          {latest && (
            <>
              <ScreeningProgress projectId={projectId} run={latest} events={screeningEvents} criteriaVersion={version} />
              {active && active.id !== latest.criteria_id && (
                <Banner tone="info" title="Your criteria changed since this run">
                  Screen the articles that have no decision under version {active.version} below. Earlier
                  decisions are kept.
                </Banner>
              )}
            </>
          )}
          {(!latest || (active && active.id !== latest.criteria_id) || (stale?.unscreened ?? 0) > 0) && (
            <ScreeningSetupForm projectId={projectId} />
          )}
        </div>
      )}
      <ScreeningRunList projectId={projectId} />
    </div>
  )
}
