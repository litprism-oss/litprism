import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { Banner } from '@/components/common/Banner'
import { Button } from '@/components/ui/button'
import { SkeletonText } from '@/components/common/Skeleton'
import type { SearchPreviewResponse } from '@/lib/types'
import { SOURCE_LABELS, type Source } from '@/lib/search'

interface SearchScopePreviewProps {
  data: SearchPreviewResponse | undefined
  isLoading: boolean
  error: Error | null
  onRefresh: () => void
  canRefresh: boolean
}

const SHOW_LIMIT = 3

/** Expected size of the search, plus a few sample titles so the user can sanity-check it. */
export function SearchScopePreview({ data, isLoading, error, onRefresh, canRefresh }: SearchScopePreviewProps) {
  const [showAll, setShowAll] = useState(false)
  const sample = data?.sources.find((s) => s.sample_titles.length > 0)
  const titles = sample?.sample_titles ?? []

  return (
    <section aria-labelledby="scope-heading" className="rounded-xl border border-line bg-surface p-4">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 id="scope-heading" className="text-base font-semibold text-ink">
          Expected results
        </h2>
        <Button variant="ghost" size="sm" onClick={onRefresh} disabled={!canRefresh || isLoading}>
          <RefreshCw className={isLoading ? 'animate-spin motion-reduce:animate-none' : ''} aria-hidden="true" />
          {isLoading ? 'Estimating…' : 'Refresh estimate'}
        </Button>
      </div>

      {isLoading && !data ? (
        <div role="status" aria-label="Estimating results">
          <SkeletonText lines={3} />
        </div>
      ) : error && !data ? (
        <Banner tone="warning" title="We couldn't estimate the results">
          {error.message} You can still run the search; this only affects the preview.
        </Banner>
      ) : data ? (
        <>
          <p className="text-2xl font-bold tabular-nums text-ink">≈ {data.total_estimated.toLocaleString()}</p>
          <p className="text-[13px] text-text-2">
            records before duplicates. Repeats across sources are merged after the search, so you
            will keep fewer.
          </p>
          {titles.length > 0 && (
            <div className="mt-3 border-t border-line pt-3">
              <p className="mb-1 text-xs font-semibold text-text-2">
                Sample titles ({SOURCE_LABELS[sample!.source as Source] ?? sample!.source})
              </p>
              <ul className="list-disc space-y-1 pl-5 text-[13px] text-text-2">
                {(showAll ? titles : titles.slice(0, SHOW_LIMIT)).map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
              {titles.length > SHOW_LIMIT && (
                <Button variant="link" size="sm" className="px-0" onClick={() => setShowAll((v) => !v)}>
                  {showAll ? 'Show fewer' : `Show ${titles.length - SHOW_LIMIT} more`}
                </Button>
              )}
            </div>
          )}
        </>
      ) : (
        <p className="text-[13px] text-text-2">
          Add search terms and we will estimate how many records each source holds.
        </p>
      )}
    </section>
  )
}
