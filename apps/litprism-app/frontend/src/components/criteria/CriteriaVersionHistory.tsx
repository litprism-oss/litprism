import { diffCriteria } from '@/lib/criteriaDiff'
import type { CriteriaOut } from '@/lib/types'

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

function DiffGroup({ title, previous, current }: { title: string; previous: string[]; current: string[] }) {
  const diff = diffCriteria(previous, current)
  if (diff.added.length + diff.removed.length + diff.unchanged.length === 0) return null
  return (
    <div className="mt-4">
      <h3 className="mb-2 text-xs font-semibold tracking-[0.04em] text-text-2 uppercase">{title}</h3>
      <ul className="space-y-2">
        {diff.removed.map((c) => (
          <li key={`r-${c}`} className="flex flex-wrap items-baseline gap-2">
            <span className="rounded-full bg-exclude-bg px-2 py-0.5 text-xs font-medium text-exclude-fg">
              Removed
            </span>
            <span className="text-text-2 line-through">{c}</span>
          </li>
        ))}
        {diff.added.map((c) => (
          <li key={`a-${c}`} className="flex flex-wrap items-baseline gap-2">
            <span className="rounded-full bg-include-bg px-2 py-0.5 text-xs font-medium text-include-fg">
              Added
            </span>
            <span className="font-medium text-ink">{c}</span>
          </li>
        ))}
      </ul>
      {diff.unchanged.length > 0 && (
        <p className="mt-2 text-[13px] text-text-2">
          Unchanged: {diff.unchanged.join(' · ')}
        </p>
      )}
    </div>
  )
}

/** Shows what one version changed compared with the version before it. */
export function CriteriaVersionDetail({
  version,
  previous,
}: {
  version: CriteriaOut
  previous: CriteriaOut | undefined
}) {
  return (
    <div>
      <h2 className="text-lg font-semibold text-ink">
        Version {version.version}
        {version.superseded_at === null && (
          <span className="ml-2 rounded-full bg-accent-soft-2 px-2 py-0.5 align-middle text-xs font-medium text-include-fg">
            Active
          </span>
        )}
      </h2>
      <p className="text-[13px] text-text-2">
        Saved {formatDate(version.created_at)}
        {previous ? ` · changes compared with version ${previous.version}` : ' · the first version'}
      </p>
      <DiffGroup title="Include if all are true" previous={previous?.inclusion ?? []} current={version.inclusion} />
      <DiffGroup title="Exclude if any is true" previous={previous?.exclusion ?? []} current={version.exclusion} />
      {previous && version.uncertain_threshold !== previous.uncertain_threshold && (
        <p className="mt-4 text-[13px] text-text-2">
          Uncertain threshold changed from {Math.round(previous.uncertain_threshold * 100)}% to{' '}
          {Math.round(version.uncertain_threshold * 100)}%.
        </p>
      )}
    </div>
  )
}
