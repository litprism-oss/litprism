import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Lock } from 'lucide-react'
import { toast } from 'sonner'
import {
  useSearchRuns,
  useCreateSearchRun,
  useUpdateSearchRun,
  useExecuteSearch,
  useSearchPreview,
} from '@/hooks/useSearchRuns'
import { useSearchProgress, type SearchProgressEvent } from '@/hooks/useSearchProgress'
import { useProject } from '@/hooks/useProjects'
import { ConceptBlocks } from '@/components/search/ConceptBlocks'
import { EMPTY_TERMS, parsePico, termsToQuery, type PICOTerms, type Source } from '@/lib/search'
import { QueryPreview } from '@/components/search/QueryPreview'
import { FilterPanel, type SearchFilters } from '@/components/search/FilterPanel'
import { SourceSelector } from '@/components/search/SourceSelector'
import { SearchScopePreview } from '@/components/search/SearchScopePreview'
import { SearchProgress } from '@/components/search/SearchProgress'
import { Banner } from '@/components/common/Banner'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import type { SearchPreviewResponse } from '@/lib/types'

type Mode = 'pico' | 'freetext'
type PageState = 'building' | 'running' | 'complete'

function runErrorMessage(err: unknown): string {
  const message = err instanceof Error ? err.message : 'Something went wrong.'
  if (/429|too many|rate/i.test(message)) {
    return 'A source is limiting how fast we can ask. Wait a minute, then run the search again. Nothing was lost.'
  }
  return message
}

export function SearchPage() {
  const { projectId = '' } = useParams()

  const [mode, setMode] = useState<Mode>('pico')
  const [terms, setTerms] = useState<PICOTerms>(EMPTY_TERMS)
  const [freeText, setFreeText] = useState('')
  const [filters, setFilters] = useState<SearchFilters>({})
  const [selectedSources, setSelectedSources] = useState<Source[]>(['pubmed', 'europepmc', 'semanticscholar'])
  const [pageState, setPageState] = useState<PageState>('building')
  const [draftRunId, setDraftRunId] = useState<string | null>(null)
  const [activeRunId, setActiveRunId] = useState<string | null>(null)
  const [previewData, setPreviewData] = useState<SearchPreviewResponse | null>(null)
  const [previewError, setPreviewError] = useState<Error | null>(null)
  const [startedAt, setStartedAt] = useState<Date | null>(null)

  const hasInitialized = useRef(false)
  const lastSavedQuery = useRef<string | null>(null)
  const previewSeq = useRef(0)

  const { data: project } = useProject(projectId)
  const { data: searchRunsData } = useSearchRuns(projectId)
  const createRun = useCreateSearchRun(projectId)
  const updateRun = useUpdateSearchRun(projectId, draftRunId ?? '')
  const executeSearch = useExecuteSearch(projectId, draftRunId ?? '')
  const previewMutation = useSearchPreview(projectId)
  const { events, clearEvents } = useSearchProgress(projectId)

  // Restore the form from an existing draft, once. Done during render, as React recommends
  // for state that follows other data. With no saved query, start from the review's PICO.
  const [restored, setRestored] = useState(false)
  if (!restored && searchRunsData && project) {
    setRestored(true)
    const draft = searchRunsData.find((r) => r.status === 'draft')
    if (draft) {
      setDraftRunId(draft.id)
      if (draft.query_natural) {
        setMode('freetext')
        setFreeText(draft.query_natural)
      } else {
        setTerms(parsePico(project.description))
      }
      if (draft.filters) setFilters(draft.filters as SearchFilters)
      if (draft.sources?.length) setSelectedSources(draft.sources as Source[])
    } else {
      setTerms(parsePico(project.description))
    }
  }

  // A search that is already running (the page was reloaded) shows its progress.
  const lockedRun = searchRunsData?.find((r) => r.status === 'locked')
  if (restored && pageState === 'building' && lockedRun) {
    setPageState('running')
    setActiveRunId(lockedRun.id)
    setStartedAt(lockedRun.locked_at ? new Date(lockedRun.locked_at) : null)
  }

  // Remember what the draft holds, or create a draft if there is none
  useEffect(() => {
    if (!searchRunsData || !project || hasInitialized.current) return
    hasInitialized.current = true

    const draft = searchRunsData.find((r) => r.status === 'draft')
    if (draft) {
      if (draft.query_natural) lastSavedQuery.current = draft.query_natural
    } else {
      createRun
        .mutateAsync({ review_type: project.review_type, sources: selectedSources })
        .then((newRun) => {
          setDraftRunId(newRun.id)
          lastSavedQuery.current = ''
        })
        .catch(() => {})
    }
  }, [searchRunsData, project]) // eslint-disable-line react-hooks/exhaustive-deps

  const currentQuery = mode === 'freetext' ? freeText : termsToQuery(terms)

  // Debounced save on query/filter changes
  useEffect(() => {
    if (!draftRunId || pageState !== 'building') return
    if (currentQuery === lastSavedQuery.current) return

    const timer = setTimeout(() => {
      lastSavedQuery.current = currentQuery
      if (mode === 'freetext') {
        updateRun.mutate({ query_natural: currentQuery, query_final: currentQuery, filters: filters as Record<string, unknown> })
      } else {
        updateRun.mutate({ query_natural: currentQuery, filters: filters as Record<string, unknown> })
      }
    }, 500)
    return () => clearTimeout(timer)
  }, [currentQuery, mode, filters, draftRunId]) // eslint-disable-line react-hooks/exhaustive-deps

  // Save sources immediately when selection changes
  useEffect(() => {
    if (!draftRunId || pageState !== 'building') return
    updateRun.mutate({ sources: selectedSources })
  }, [selectedSources, draftRunId]) // eslint-disable-line react-hooks/exhaustive-deps

  // Derive the displayed PubMed query
  const draftRun = searchRunsData?.find((r) => r.id === draftRunId)
  const canonicalQuery =
    mode === 'freetext' ? currentQuery || null : (draftRun?.query_generated ?? draftRun?.query_final ?? null)

  const runPreview = useCallback(() => {
    if (!canonicalQuery) return
    const seq = ++previewSeq.current
    setPreviewError(null)
    previewMutation.mutate(
      { query_final: canonicalQuery, filters: filters as Record<string, unknown>, sources: selectedSources },
      {
        onSuccess: (data) => {
          if (seq === previewSeq.current) setPreviewData(data)
        },
        onError: (err) => {
          if (seq === previewSeq.current) setPreviewError(err instanceof Error ? err : new Error('Preview failed'))
        },
      },
    )
  }, [canonicalQuery, filters, selectedSources, previewMutation])

  // Keep the estimate live: re-run it shortly after the query, filters or sources settle.
  const filtersKey = JSON.stringify(filters)
  const sourcesKey = selectedSources.join(',')
  useEffect(() => {
    if (pageState !== 'building' || !canonicalQuery) return
    const timer = setTimeout(runPreview, 1000)
    return () => clearTimeout(timer)
  }, [canonicalQuery, filtersKey, sourcesKey, pageState]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleExecute = useCallback(() => {
    if (!draftRunId) return
    clearEvents()
    executeSearch.mutate(undefined, {
      onSuccess: () => {
        setActiveRunId(draftRunId)
        setStartedAt(new Date())
        setPageState('running')
      },
    })
  }, [draftRunId, clearEvents, executeSearch])

  const handleSaveDraft = () => {
    if (!draftRunId) return
    lastSavedQuery.current = currentQuery
    updateRun.mutate(
      {
        query_natural: currentQuery,
        ...(mode === 'freetext' ? { query_final: currentQuery } : {}),
        filters: filters as Record<string, unknown>,
        sources: selectedSources,
      },
      {
        onSuccess: () => toast.success('Draft saved'),
        onError: (err) => toast.error(`The draft wasn't saved: ${err.message}`),
      },
    )
  }

  const handleNewSearch = async () => {
    if (!project) return
    try {
      const run = await createRun.mutateAsync({ review_type: project.review_type, sources: selectedSources })
      lastSavedQuery.current = ''
      setDraftRunId(run.id)
      setActiveRunId(null)
      clearEvents()
      setPageState('building')
    } catch (err) {
      toast.error(`We couldn't start a new search: ${err instanceof Error ? err.message : 'unknown error'}`)
    }
  }

  const handleEditAsText = () => {
    if (canonicalQuery) setFreeText(canonicalQuery)
    setMode('freetext')
  }

  if (pageState === 'running' || pageState === 'complete') {
    const estimates = Object.fromEntries(
      (previewData?.sources ?? []).map((s) => [s.source, s.estimated_count]),
    )
    return (
      <div className="max-w-3xl">
        <PageHeader
          title={pageState === 'complete' ? 'Search finished' : 'Search running'}
          description="Each source is searched with the query you built. Duplicates are merged afterwards."
        />
        <SearchProgress
          events={events.filter(
            (e): e is SearchProgressEvent =>
              e.event === 'search_progress' ||
              e.event === 'search_complete' ||
              e.event === 'search_error' ||
              e.event === 'search_source_error',
          )}
          startedAt={startedAt ?? new Date()}
          projectId={projectId}
          run={searchRunsData?.find((r) => r.id === activeRunId)}
          estimates={estimates}
          onComplete={() => setPageState('complete')}
          onNewSearch={() => void handleNewSearch()}
        />
        {pageState === 'complete' && (
          <div className="mt-4">
            <Button asChild variant="outline">
              <Link to={`/projects/${projectId}/calibrate`}>Calibrate criteria</Link>
            </Button>
          </div>
        )}
      </div>
    )
  }

  const canExecute = !!draftRunId && !!canonicalQuery && !executeSearch.isPending
  const estimateLabel = previewData ? ` · ≈ ${previewData.total_estimated.toLocaleString()} records` : ''

  return (
    <div>
      <PageHeader
        title="Find articles"
        description="Put each idea in its own block. Words inside a block are alternatives (OR); blocks are combined (AND)."
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-5">
          <Tabs value={mode} onValueChange={(v) => setMode(v as Mode)}>
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <TabsList className="h-auto flex-wrap">
                <TabsTrigger value="pico" className="min-h-9">Build from PICO</TabsTrigger>
                <TabsTrigger value="freetext" className="min-h-9">Write my own query</TabsTrigger>
              </TabsList>
              <Link
                to={`/projects/${projectId}/upload`}
                className="inline-flex min-h-9 items-center rounded-md px-3 text-sm font-medium text-primary underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                Upload results instead
              </Link>
            </div>

            <TabsContent value="pico" className="mt-0">
              <ConceptBlocks terms={terms} onChange={setTerms} />
            </TabsContent>
            <TabsContent value="freetext" className="mt-0">
              <label htmlFor="own-query" className="mb-1 block text-[13px] text-text-2">
                Your query, in PubMed syntax
              </label>
              <Textarea
                id="own-query"
                value={freeText}
                onChange={(e) => setFreeText(e.target.value)}
                placeholder='e.g. ("Crohn disease"[MeSH]) AND probiotic*[tiab]'
                className="min-h-28 bg-surface font-mono text-sm"
              />
            </TabsContent>
          </Tabs>

          <QueryPreview
            canonicalQuery={canonicalQuery}
            mode={mode}
            translations={previewData?.query_translations}
            onEditAsText={handleEditAsText}
          />
        </div>

        <aside className="flex flex-col gap-5" aria-label="Search settings">
          <SourceSelector
            selected={selectedSources}
            onChange={setSelectedSources}
            estimate={previewData ?? undefined}
            estimating={previewMutation.isPending}
          />
          <SearchScopePreview
            data={previewData ?? undefined}
            isLoading={previewMutation.isPending}
            error={previewError}
            onRefresh={runPreview}
            canRefresh={!!canonicalQuery}
          />
          <FilterPanel filters={filters} onChange={setFilters} />

          <section aria-labelledby="run-heading" className="rounded-xl border border-line bg-surface p-4">
            <h2 id="run-heading" className="mb-1 text-base font-semibold text-ink">
              Run the search
            </h2>
            <p className="mb-3 text-[13px] text-text-2">
              Running locks this search: the query, filters, sources and date are saved so your
              PRISMA-S report can quote them. To change anything later, run a new search.
            </p>
            {executeSearch.isError && (
              <div className="mb-3">
                <Banner tone="error" title="The search didn't start">
                  {runErrorMessage(executeSearch.error)}
                </Banner>
              </div>
            )}
            <Button className="min-h-11 w-full" onClick={handleExecute} disabled={!canExecute}>
              <Lock aria-hidden="true" />
              {executeSearch.isPending ? 'Starting…' : `Run search${estimateLabel}`}
            </Button>
            {!canonicalQuery && (
              <p className="mt-2 text-xs text-text-2">Add at least one search term to run the search.</p>
            )}
            <Button
              variant="outline"
              className="mt-2 min-h-11 w-full"
              onClick={handleSaveDraft}
              disabled={!draftRunId || updateRun.isPending}
            >
              Save as draft
            </Button>
          </section>
        </aside>
      </div>
    </div>
  )
}
