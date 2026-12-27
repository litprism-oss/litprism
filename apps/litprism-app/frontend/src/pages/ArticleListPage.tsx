import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Download, FileSearch, X } from 'lucide-react'
import { api } from '@/lib/api'
import { useSearchRuns } from '@/hooks/useSearchRuns'
import { useUploads } from '@/hooks/useUpload'
import { useArticleCounts, useArticles, useDuplicates } from '@/hooks/useArticles'
import { ArticleRow } from '@/components/articles/ArticleRow'
import { ARTICLE_SOURCE_LABELS as SOURCE_LABELS } from '@/lib/search'
import { ArticleQualityBanner } from '@/components/articles/ArticleQualityBanner'
import { Banner } from '@/components/common/Banner'
import { EmptyState } from '@/components/common/EmptyState'
import { PageHeader } from '@/components/common/PageHeader'
import { ProgressBar } from '@/components/common/ProgressBar'
import { SkeletonTable } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { formatDate } from '@/lib/utils'

const PAGE_SIZE = 50

type Tab = 'kept' | 'duplicates' | 'no_abstract' | 'not_screened'

const TABS: { value: Tab; label: string }[] = [
  { value: 'kept', label: 'Kept' },
  { value: 'duplicates', label: 'Duplicates merged' },
  { value: 'no_abstract', label: 'No abstract' },
  { value: 'not_screened', label: 'Not screened' },
]

const FILTER_NOTES: Record<string, string> = {
  not_found: 'Showing articles where the abstract could not be fetched',
  doi: 'Showing articles missing a DOI',
  title: 'Showing articles missing a title',
  authors: 'Showing articles missing authors',
}

const MATCH_LABELS: Record<string, string> = {
  doi: 'Same DOI',
  pmid: 'Same PubMed ID',
  fuzzy: 'Very similar title',
}

const selectClass =
  'h-10 w-full rounded-md border border-input bg-surface px-3 text-sm text-ink focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

function Pager({
  page,
  pageCount,
  total,
  onPage,
}: {
  page: number
  pageCount: number
  total: number
  onPage: (p: number) => void
}) {
  if (total === 0) return null
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center justify-between gap-3 text-[13px] text-text-2">
      <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </Button>
      <span className="tabular-nums">
        Page {page} of {pageCount} · {total.toLocaleString()} total
      </span>
      <Button
        variant="outline"
        size="sm"
        disabled={page >= pageCount}
        onClick={() => onPage(page + 1)}
      >
        Next
      </Button>
    </nav>
  )
}

export function ArticleListPage() {
  const { projectId = '' } = useParams<{ projectId: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [debounced, setDebounced] = useState('')
  const [source, setSource] = useState('')
  const [year, setYear] = useState('')

  const tab = (TABS.find((t) => t.value === searchParams.get('tab'))?.value ?? 'kept') as Tab
  const sourceQueryId = searchParams.get('source_query_id') ?? undefined
  const uploadRecordId = searchParams.get('upload_record_id') ?? undefined
  const enrichmentStatus = searchParams.get('enrichment_status') ?? undefined
  const missing = searchParams.get('missing') ?? undefined

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(query.trim())
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [query])

  const yearNumber = /^\d{4}$/.test(year) ? Number(year) : undefined

  const { data: searchRuns } = useSearchRuns(projectId)
  const { data: uploads } = useUploads(projectId)
  const { data: counts } = useArticleCounts(projectId)
  const { data: enrichment } = useQuery({
    queryKey: ['enrichment', projectId, undefined],
    queryFn: () => api.enrichment.status(projectId),
    refetchInterval: (q) => ((q.state.data?.pending ?? 0) > 0 ? 5000 : false),
    enabled: !!projectId,
  })

  const showingArticles = tab !== 'duplicates'
  const articles = useArticles(projectId, {
    source_query_id: sourceQueryId,
    upload_record_id: uploadRecordId,
    enrichment_status: enrichmentStatus,
    missing,
    view: tab,
    q: debounced || undefined,
    source: source || undefined,
    year: yearNumber,
    page,
    page_size: PAGE_SIZE,
  })
  const duplicates = useDuplicates(projectId, page, !showingArticles)

  const sourceQuery = sourceQueryId
    ? searchRuns?.flatMap((r) => r.source_queries).find((sq) => sq.id === sourceQueryId)
    : undefined
  const uploadRecord = uploadRecordId ? uploads?.find((u) => u.id === uploadRecordId) : undefined

  const active = showingArticles ? articles : duplicates
  const total = active.data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const filtering = !!(debounced || source || yearNumber)

  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    setSearchParams(next)
    setPage(1)
  }

  let title = 'All articles'
  let description: string | undefined = 'Every record found by your searches and uploads, with duplicates already merged.'
  if (sourceQuery) {
    title = `${SOURCE_LABELS[sourceQuery.source] ?? sourceQuery.source} · ${sourceQuery.result_count.toLocaleString()} articles`
    description = `Searched ${formatDate(sourceQuery.searched_at)}`
  } else if (uploadRecord) {
    title = `${uploadRecord.filename} · ${uploadRecord.record_count.toLocaleString()} records`
    description = `Uploaded ${formatDate(uploadRecord.uploaded_at)}`
  }

  const enrichableTotal = enrichment ? enrichment.total - enrichment.skipped : 0
  const filterNote = enrichmentStatus
    ? FILTER_NOTES.not_found
    : missing
      ? (FILTER_NOTES[missing] ?? `Showing articles missing ${missing}`)
      : null

  return (
    <div>
      <PageHeader
        title={title}
        description={description}
        actions={
          <Button variant="outline" asChild>
            <Link to={`/projects/${projectId}/export`}>
              <Download aria-hidden="true" />
              Export list
            </Link>
          </Button>
        }
      />

      {sourceQuery?.query_string && (
        <div className="mb-4 rounded-xl border border-line bg-surface p-4">
          <p className="mb-1 text-xs font-semibold tracking-wide text-text-2 uppercase">
            Query that was run
          </p>
          <div className="flex items-start gap-3">
            <p className="flex-1 font-mono text-xs break-all text-ink">{sourceQuery.query_string}</p>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void navigator.clipboard.writeText(sourceQuery.query_string)}
            >
              Copy
            </Button>
          </div>
        </div>
      )}

      {enrichment && enrichment.pending > 0 && !uploadRecordId && (
        <div className="mb-4">
          <Banner tone="info" title="Fetching missing abstracts">
            <p className="mb-2">
              {enrichment.enriched.toLocaleString()} of {enrichableTotal.toLocaleString()} done. You
              can keep working; articles without one are still kept.
            </p>
            <ProgressBar
              label="Abstracts fetched"
              value={enrichableTotal ? (enrichment.enriched / enrichableTotal) * 100 : 0}
            />
          </Banner>
        </div>
      )}

      {uploadRecord && articles.data && articles.data.items.length > 0 && (
        <ArticleQualityBanner
          filename={uploadRecord.filename}
          articles={articles.data.items}
          projectId={projectId}
          uploadRecordId={uploadRecordId}
        />
      )}

      {filterNote && (
        <div className="mb-4 flex items-center gap-2 rounded-lg border border-line bg-muted px-3 py-1.5 text-[13px] text-text-2">
          <span>{filterNote}</span>
          <Button
            variant="ghost"
            size="sm"
            className="ml-auto"
            onClick={() => setParam(enrichmentStatus ? 'enrichment_status' : 'missing', null)}
          >
            <X aria-hidden="true" />
            Clear filter
          </Button>
        </div>
      )}

      <Tabs
        value={tab}
        onValueChange={(v) => setParam('tab', v === 'kept' ? null : v)}
      >
        <TabsList className="mb-4 h-auto flex-wrap justify-start gap-1">
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value} className="min-h-9">
              {t.label}
              <span className="ml-1.5 tabular-nums text-text-3">
                {counts ? counts[t.value].toLocaleString() : '–'}
              </span>
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value={tab} className="mt-0">
          {showingArticles && (
            <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_12rem_8rem]">
              <div>
                <Label htmlFor="article-search" className="mb-1 block text-[13px] text-text-2">
                  Search titles and abstracts
                </Label>
                <Input
                  id="article-search"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="e.g. probiotic"
                />
              </div>
              <div>
                <Label htmlFor="article-source" className="mb-1 block text-[13px] text-text-2">
                  Source
                </Label>
                <select
                  id="article-source"
                  className={selectClass}
                  value={source}
                  onChange={(e) => {
                    setSource(e.target.value)
                    setPage(1)
                  }}
                >
                  <option value="">All sources</option>
                  {Object.entries(SOURCE_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label htmlFor="article-year" className="mb-1 block text-[13px] text-text-2">
                  Year
                </Label>
                <Input
                  id="article-year"
                  inputMode="numeric"
                  maxLength={4}
                  value={year}
                  onChange={(e) => {
                    setYear(e.target.value.replace(/\D/g, ''))
                    setPage(1)
                  }}
                  placeholder="e.g. 2021"
                />
              </div>
            </div>
          )}

          {active.isLoading ? (
            <SkeletonTable rows={6} />
          ) : active.isError ? (
            <Banner
              tone="error"
              title="We couldn't load the articles"
              action={
                <Button variant="outline" size="sm" onClick={() => void active.refetch()}>
                  Try again
                </Button>
              }
            >
              Nothing was changed. Check your connection and try again.
            </Banner>
          ) : showingArticles ? (
            articles.data && articles.data.items.length > 0 ? (
              <div className="overflow-x-auto rounded-xl border border-line bg-surface">
                <table className="w-full border-collapse text-left text-sm">
                  <caption className="sr-only">Articles</caption>
                  <thead>
                    <tr className="border-b border-line bg-muted text-xs text-text-2">
                      <th scope="col" className="px-4 py-2 font-semibold">Article</th>
                      <th scope="col" className="px-4 py-2 font-semibold">Found in</th>
                      <th scope="col" className="px-4 py-2 font-semibold">Abstract</th>
                      <th scope="col" className="px-4 py-2 font-semibold">Decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {articles.data.items.map((a) => (
                      <ArticleRow key={a.id} article={a} />
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState
                icon={FileSearch}
                title={filtering ? 'No articles match' : 'Nothing here yet'}
                description={
                  filtering
                    ? 'Try a different word, source or year, or clear the filters.'
                    : tab === 'kept'
                      ? 'Run a search or upload a file to add articles to this review.'
                      : 'No articles fall in this group.'
                }
                actions={
                  !filtering && tab === 'kept' ? (
                    <>
                      <Button asChild>
                        <Link to={`/projects/${projectId}/search`}>Find articles</Link>
                      </Button>
                      <Button variant="outline" asChild>
                        <Link to={`/projects/${projectId}/upload`}>Upload a file</Link>
                      </Button>
                    </>
                  ) : undefined
                }
              />
            )
          ) : duplicates.data && duplicates.data.items.length > 0 ? (
            <div className="overflow-x-auto rounded-xl border border-line bg-surface">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Duplicate records that were merged</caption>
                <thead>
                  <tr className="border-b border-line bg-muted text-xs text-text-2">
                    <th scope="col" className="px-4 py-2 font-semibold">Removed record</th>
                    <th scope="col" className="px-4 py-2 font-semibold">Kept instead</th>
                    <th scope="col" className="px-4 py-2 font-semibold">Why they match</th>
                  </tr>
                </thead>
                <tbody>
                  {duplicates.data.items.map((d) => (
                    <tr key={d.id} className="border-b border-line align-top last:border-b-0">
                      <td className="min-w-60 px-4 py-3 text-ink">{d.duplicate_title ?? 'Untitled record'}</td>
                      <td className="min-w-60 px-4 py-3 text-text-2">{d.kept_title ?? 'Untitled record'}</td>
                      <td className="px-4 py-3 whitespace-nowrap text-text-2">
                        {MATCH_LABELS[d.match_type] ?? d.match_type}
                        {d.similarity_score != null && (
                          <span className="tabular-nums"> · {Math.round(d.similarity_score * 100)}%</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              icon={FileSearch}
              title="No duplicates were found"
              description="When the same article turns up in more than one source, one copy is kept and the others are listed here."
            />
          )}

          <Pager page={page} pageCount={pageCount} total={total} onPage={setPage} />
        </TabsContent>
      </Tabs>
    </div>
  )
}
