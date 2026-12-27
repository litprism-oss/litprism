import { Checkbox } from '@/components/ui/checkbox'
import { Skeleton } from '@/components/common/Skeleton'
import { SOURCES, SOURCE_LABELS, type Source } from '@/lib/search'
import type { SearchPreviewResponse } from '@/lib/types'

interface SourceSelectorProps {
  selected: Source[]
  onChange: (selected: Source[]) => void
  estimate?: SearchPreviewResponse
  estimating: boolean
}

export function SourceSelector({ selected, onChange, estimate, estimating }: SourceSelectorProps) {
  const toggle = (source: Source) => {
    if (selected.includes(source)) {
      if (selected.length === 1) return // keep at least one
      onChange(selected.filter((s) => s !== source))
    } else {
      onChange([...selected, source])
    }
  }

  return (
    <section aria-labelledby="sources-heading" className="rounded-xl border border-line bg-surface p-4">
      <h2 id="sources-heading" className="mb-2 text-base font-semibold text-ink">
        Sources
      </h2>
      <ul className="divide-y divide-line">
        {SOURCES.map((source) => {
          const active = selected.includes(source)
          const row = estimate?.sources.find((s) => s.source === source)
          const id = `source-${source}`
          return (
            <li key={source} className="flex min-h-11 items-center gap-3 py-2">
              <Checkbox
                id={id}
                checked={active}
                disabled={active && selected.length === 1}
                onCheckedChange={() => toggle(source)}
              />
              <label htmlFor={id} className="flex-1 text-sm text-ink">
                {SOURCE_LABELS[source]}
              </label>
              {active &&
                (estimating && !row ? (
                  <Skeleton className="h-4 w-14" />
                ) : row?.error ? (
                  <span className="text-xs text-uncertain-fg" title={row.error}>
                    No estimate
                  </span>
                ) : row ? (
                  <span className="text-sm tabular-nums text-text-2">
                    ≈ {row.estimated_count.toLocaleString()}
                  </span>
                ) : null)}
            </li>
          )
        })}
      </ul>
      {selected.length === 1 && (
        <p className="mt-1 text-xs text-text-2">Keep at least one source selected.</p>
      )}
    </section>
  )
}
