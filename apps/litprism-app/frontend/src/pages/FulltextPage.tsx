import { Link, useParams } from 'react-router-dom'
import { FileSearch } from 'lucide-react'
import { useProject } from '@/hooks/useProjects'
import { useScreeningResults } from '@/hooks/useScreeningResults'
import { useFulltextStatus } from '@/hooks/useFulltext'
import { Banner } from '@/components/common/Banner'
import { StatCard } from '@/components/common/StatCard'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Skeleton } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { NeedsPdfTable } from '@/components/fulltext/NeedsPdfTable'
import { FulltextRetrievalPanel } from '@/components/fulltext/FulltextRetrievalPanel'

/** Full text step: retrieval stats, what needs the user, then full-text screening. */
export function FulltextPage() {
  const { projectId = '' } = useParams()
  const base = `/projects/${projectId}`
  const { data: project, isLoading } = useProject(projectId)
  const { data: uncertainData } = useScreeningResults(projectId, {
    decision: 'uncertain',
    page: 1,
    page_size: 1,
  })

  const { data: status } = useFulltextStatus(projectId)
  const needYou = status ? status.unavailable + status.error : undefined
  const notRetrievable = status?.not_retrievable ?? 0

  const header = (
    <PageHeader
      title="Full text"
      description="Get the full text of articles kept at abstract screening, then screen them against your criteria."
    />
  )

  if (isLoading) {
    return (
      <div>
        {header}
        <Skeleton className="h-20" />
      </div>
    )
  }

  if (!project || project.screened_count === 0) {
    return (
      <div>
        {header}
        <EmptyState
          icon={FileSearch}
          title="Screen abstracts first"
          description="Full texts are fetched for the articles kept at abstract screening: included or uncertain. Nothing has been screened yet."
          actions={
            <Button asChild>
              <Link to={`${base}/screening`}>Go to screening</Link>
            </Button>
          }
        />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {header}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <StatCard label="Sought" value={status?.total} hint="Articles kept at abstract screening" />
        <StatCard label="Retrieved" value={status?.retrieved} tone="include" hint="Open-access full text found" />
        <StatCard
          label="Need you"
          value={needYou}
          tone={needYou ? 'uncertain' : 'default'}
          hint="Paywalled or not found"
        />
      </div>
      {notRetrievable > 0 && (
        <p className="text-[13px] text-text-2">
          {notRetrievable.toLocaleString()} marked not retrievable. They are reported as such in the PRISMA flow.
        </p>
      )}
      {needYou !== undefined && needYou > 0 && (
        <Banner tone="info" title={`${needYou.toLocaleString()} articles need a PDF from you`}>
          Some full texts are behind a paywall or could not be found. They stay in the review as
          uncertain: read them through your library and decide on the{' '}
          <Link to={`${base}/screening/results`} className="font-medium underline">
            results page
          </Link>
          .
        </Banner>
      )}
      <FulltextRetrievalPanel projectId={projectId} uncertainCount={uncertainData?.total ?? 0} />
      <NeedsPdfTable projectId={projectId} />
      <p className="text-[13px] text-text-2">
        Decisions from full-text screening appear in{' '}
        <Link to={`${base}/screening/results`} className="font-medium text-primary hover:underline">
          screening results
        </Link>
        .
      </p>
    </div>
  )
}
