import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { History } from 'lucide-react'
import { useCriteriaHistory, useStaleCount } from '@/hooks/useCriteria'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { CriteriaVersionDetail } from '@/components/criteria/CriteriaVersionHistory'
import { cn } from '@/lib/utils'

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

/** Every saved version of the criteria, with what changed in each. */
export function CriteriaHistoryPage() {
  const { projectId = '' } = useParams()
  const { data: history, isLoading, error } = useCriteriaHistory(projectId)
  const { data: stale } = useStaleCount(projectId)
  const [picked, setPicked] = useState<number | null>(null)
  const base = `/projects/${projectId}`

  const versions = [...(history ?? [])].sort((a, b) => b.version - a.version)
  const selected = versions.find((v) => v.version === picked) ?? versions[0]
  const previous = selected ? versions.find((v) => v.version === selected.version - 1) : undefined

  return (
    <div>
      <PageHeader
        title="Criteria versions"
        description="Each save creates a new version. Earlier versions are kept for your audit trail."
        back={{ label: 'Criteria', to: `${base}/criteria` }}
      />
      {stale && stale.stale_results > 0 && (
        <div className="mb-4">
          <Banner
            tone="warning"
            title={`${stale.stale_results.toLocaleString()} results were made with an older version`}
            action={
              <Button asChild size="sm">
                <Link to={`${base}/screening`}>Re-screen {stale.stale_results.toLocaleString()}</Link>
              </Button>
            }
          >
            Nothing was deleted. Those decisions still stand until you re-screen those articles with
            version {stale.active_criteria_version}.
          </Banner>
        </div>
      )}
      {isLoading ? (
        <Skeleton className="h-48" />
      ) : error ? (
        <Banner tone="error" title="Couldn't load the criteria versions">
          {error.message}. Nothing was changed. Reload the page to try again.
        </Banner>
      ) : versions.length === 0 ? (
        <EmptyState
          icon={History}
          title="No criteria saved yet"
          description="Versions appear here once you save your inclusion and exclusion criteria."
          actions={
            <Button asChild>
              <Link to={`${base}/criteria`}>Write your criteria</Link>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-[240px_1fr]">
          <nav aria-label="Versions" className="rounded-xl border border-line bg-surface p-2">
            <ul>
              {versions.map((v) => (
                <li key={v.id}>
                  <button
                    type="button"
                    onClick={() => setPicked(v.version)}
                    aria-current={v.version === selected?.version ? 'true' : undefined}
                    className={cn(
                      'flex min-h-11 w-full cursor-pointer items-center justify-between rounded-lg px-3 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      v.version === selected?.version
                        ? 'bg-accent font-semibold text-include-fg'
                        : 'text-text-2 hover:bg-muted',
                    )}
                  >
                    <span>Version {v.version}</span>
                    <span className="text-xs text-text-3">
                      {v.superseded_at === null ? 'Active' : formatDate(v.created_at)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </nav>
          <div className="rounded-xl border border-line bg-surface p-5">
            {selected && <CriteriaVersionDetail version={selected} previous={previous} />}
          </div>
        </div>
      )}
    </div>
  )
}
