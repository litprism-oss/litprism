import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { Download, History } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { cn, formatDateTime } from '@/lib/utils'
import type { ActivityFilter } from '@/lib/types'
import { useActivity } from '@/hooks/useActivity'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { ActivityKindBadge, InitialsAvatar } from '@/components/common/ActivityKindBadge'
import { Button } from '@/components/ui/button'

const FILTERS: { key: ActivityFilter; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'overrides', label: 'Overrides' },
  { key: 'criteria', label: 'Criteria' },
  { key: 'runs', label: 'Runs' },
]

function detailLine(detail: Record<string, unknown> | null): string | null {
  const note = detail?.note
  return typeof note === 'string' && note ? `Note: ${note}` : null
}

export function ActivityPage() {
  const { projectId = '' } = useParams()
  const [filter, setFilter] = useState<ActivityFilter>('all')
  const { data, isLoading, isError, refetch, fetchNextPage, hasNextPage, isFetchingNextPage } =
    useActivity(projectId, filter)
  const [exporting, setExporting] = useState(false)

  const events = data?.pages.flatMap((p) => p.items) ?? []

  async function exportLog() {
    setExporting(true)
    try {
      const blob = await api.export_.download(projectId, 'audit-log')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'litprism-audit-log.csv'
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Download failed. Try again.')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="max-w-4xl">
      <PageHeader
        title="Activity log"
        description="Everything that changed in this review, and who did it. Entries cannot be edited or deleted."
        actions={
          <Button variant="outline" onClick={exportLog} disabled={exporting}>
            <Download aria-hidden="true" />
            {exporting ? 'Preparing…' : 'Export log'}
          </Button>
        }
      />

      <div role="group" aria-label="Filter activity" className="mb-4 flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            aria-pressed={filter === f.key}
            onClick={() => setFilter(f.key)}
            className={cn(
              'min-h-9 rounded-full border px-3.5 text-[13px] font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring',
              filter === f.key
                ? 'border-primary bg-accent-soft text-primary'
                : 'border-line-strong bg-surface text-text-2 hover:bg-muted',
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      {isLoading && (
        <div role="status" aria-label="Loading activity" className="flex flex-col gap-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      )}

      {isError && (
        <Banner
          tone="error"
          title="Could not load the activity log"
          action={
            <Button size="sm" variant="outline" onClick={() => refetch()}>
              Try again
            </Button>
          }
        >
          Nothing was changed. Check your connection and try again.
        </Banner>
      )}

      {!isLoading && !isError && events.length === 0 && (
        <EmptyState
          icon={History}
          title="Nothing here yet"
          description={
            filter === 'all'
              ? 'Saving criteria, running a search or screening, and changing a decision will show up here.'
              : 'No entries of this type yet. Choose All to see everything.'
          }
        />
      )}

      {events.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-left text-[13px]">
            <caption className="sr-only">Activity log, newest first</caption>
            <thead className="border-b border-line text-xs text-text-2">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">When</th>
                <th scope="col" className="px-3 py-2 font-semibold">Who</th>
                <th scope="col" className="px-3 py-2 font-semibold">Type</th>
                <th scope="col" className="px-3 py-2 font-semibold">What happened</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {events.map((ev) => {
                const extra = detailLine(ev.detail)
                return (
                  <tr key={ev.id} className="align-top">
                    <td className="px-3 py-2.5 whitespace-nowrap text-text-2">{formatDateTime(ev.created_at)}</td>
                    <td className="px-3 py-2.5">
                      <InitialsAvatar initials={ev.user_initials} name={ev.user_name} />
                    </td>
                    <td className="px-3 py-2.5">
                      <ActivityKindBadge kind={ev.kind} />
                    </td>
                    <td className="px-3 py-2.5 text-ink">
                      {ev.summary}
                      {extra && <p className="mt-0.5 text-text-2">{extra}</p>}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {hasNextPage && (
        <div className="mt-4 flex justify-center">
          <Button variant="outline" onClick={() => fetchNextPage()} disabled={isFetchingNextPage}>
            {isFetchingNextPage ? 'Loading…' : 'Show older entries'}
          </Button>
        </div>
      )}
    </div>
  )
}
