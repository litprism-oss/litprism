import { Link } from 'react-router-dom'
import { useRecentActivity } from '@/hooks/useActivity'
import { formatDateTime } from '@/lib/utils'
import { InitialsAvatar } from '@/components/common/ActivityKindBadge'

/** Overview card: the four latest events and a link to the whole log. */
export function RecentActivity({ projectId }: { projectId: string }) {
  const { data, isLoading, isError } = useRecentActivity(projectId, 4)
  const events = data?.items ?? []

  if (isError || (!isLoading && events.length === 0)) return null

  return (
    <section className="mt-6 rounded-xl border border-line bg-surface p-4" aria-labelledby="recent-activity-h">
      <h2 id="recent-activity-h" className="mb-2 text-base font-semibold text-ink">
        Recent activity
      </h2>
      {isLoading ? (
        <p role="status" className="text-[13px] text-text-2">
          Loading…
        </p>
      ) : (
        <ul className="divide-y divide-line">
          {events.map((ev) => (
            <li key={ev.id} className="flex items-start gap-3 py-2">
              <InitialsAvatar initials={ev.user_initials} name={ev.user_name} />
              <div className="min-w-0 flex-1">
                <p className="text-[13px] text-ink">{ev.summary}</p>
                <p className="text-xs text-text-3">{formatDateTime(ev.created_at)}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
      <Link
        to={`/projects/${projectId}/activity`}
        className="mt-2 inline-flex min-h-9 items-center text-[13px] font-medium text-primary underline"
      >
        See the full activity log
      </Link>
    </section>
  )
}
