import { useParams } from 'react-router-dom'
import { History } from 'lucide-react'
import { useCriteriaHistory } from '@/hooks/useCriteria'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { CriteriaVersionHistory } from '@/components/criteria/CriteriaVersionHistory'

/** Every saved version of the criteria. Temporary wrapper; redesigned in Session 17.5. */
export function CriteriaHistoryPage() {
  const { projectId = '' } = useParams()
  const { data: history, isLoading, error } = useCriteriaHistory(projectId)
  const base = `/projects/${projectId}`

  return (
    <div>
      <PageHeader
        title="Criteria versions"
        description="Each save creates a new version. Earlier versions are kept for the audit trail."
        back={{ label: 'Criteria', to: `${base}/criteria` }}
      />
      {isLoading ? (
        <Skeleton className="h-32" />
      ) : error ? (
        <Banner tone="error" title="Couldn't load the criteria versions">
          {error.message}. Nothing was changed. Reload the page to try again.
        </Banner>
      ) : !history || history.length === 0 ? (
        <EmptyState
          icon={History}
          title="No criteria saved yet"
          description="Versions appear here once you save your inclusion and exclusion criteria."
        />
      ) : (
        <div className="rounded-xl border border-line bg-surface px-5 py-3">
          <CriteriaVersionHistory versions={history} />
        </div>
      )}
    </div>
  )
}
