import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ArticleOut } from '@/lib/types'
import { cn } from '@/lib/utils'

function tone(count: number, total: number): string {
  if (total === 0 || count / total > 0.9) return 'text-include-fg'
  return count / total >= 0.5 ? 'text-uncertain-fg' : 'text-error-fg'
}

interface ArticleQualityBannerProps {
  filename: string
  articles: ArticleOut[]
  projectId: string
  uploadRecordId?: string
}

/** How complete the records of one upload are. */
export function ArticleQualityBanner({
  filename,
  articles,
  projectId,
  uploadRecordId,
}: ArticleQualityBannerProps) {
  const { data: enrichment } = useQuery({
    queryKey: ['enrichment', projectId, uploadRecordId],
    queryFn: () => api.enrichment.status(projectId, uploadRecordId),
    refetchInterval: (query) => ((query.state.data?.pending ?? 0) > 0 ? 5000 : false),
    enabled: !!uploadRecordId,
  })

  const total = enrichment?.total ?? articles.length
  const enrichableTotal = enrichment ? enrichment.total - enrichment.skipped : null
  const hasAbstract = enrichment?.has_abstract ?? articles.filter((a) => a.abstract?.trim()).length
  const baseQs = uploadRecordId ? `?upload_record_id=${uploadRecordId}` : '?'

  const fields = [
    { label: 'title', param: 'title', count: enrichment?.has_title ?? articles.filter((a) => a.title?.trim()).length },
    { label: 'authors', param: 'authors', count: enrichment?.has_authors ?? articles.filter((a) => a.authors?.length > 0).length },
    { label: 'DOI', param: 'doi', count: enrichment?.has_doi ?? articles.filter((a) => a.doi?.trim()).length },
  ]

  return (
    <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border border-line bg-surface px-4 py-3 text-[13px]">
      <span className="font-semibold text-ink">
        {filename} · {total.toLocaleString()} unique articles
      </span>

      {enrichment && enrichableTotal !== null && enrichableTotal > 0 && enrichment.pending > 0 ? (
        <span role="status" className="text-uncertain-fg">
          Fetching abstracts… {enrichment.enriched.toLocaleString()} of{' '}
          {enrichableTotal.toLocaleString()}
        </span>
      ) : (
        <span className={tone(hasAbstract, total)}>
          {total - hasAbstract > 0
            ? `${(total - hasAbstract).toLocaleString()} missing abstract`
            : `${hasAbstract.toLocaleString()} with abstract`}
        </span>
      )}

      {fields.map(({ label, param, count }) => {
        const missing = total - count
        return (
          <span key={label} className={cn(tone(count, total))}>
            {missing > 0 ? (
              <Link to={`${baseQs}&missing=${param}`} className="underline underline-offset-2">
                {missing.toLocaleString()} missing {label}
              </Link>
            ) : (
              `${count.toLocaleString()} with ${label}`
            )}
          </span>
        )
      })}

      {enrichment && enrichment.pending === 0 && enrichment.not_found > 0 && (
        <p className="w-full text-text-2">
          <Link
            to={`?upload_record_id=${uploadRecordId}&enrichment_status=not_found`}
            className="underline underline-offset-2"
          >
            {enrichment.not_found.toLocaleString()} article{enrichment.not_found !== 1 ? 's' : ''}
          </Link>{' '}
          could not be filled in: no abstract was found in PubMed, Europe PMC or Semantic Scholar.
          They are kept and checked at full text during screening.
        </p>
      )}
    </div>
  )
}
