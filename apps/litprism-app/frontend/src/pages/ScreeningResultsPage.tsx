import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { SearchX } from 'lucide-react'
import { toast } from 'sonner'
import { useScreeningRuns } from '@/hooks/useScreening'
import { usePrismaCounts } from '@/hooks/usePrisma'
import { sortedReasons, reasonLabel } from '@/lib/exclusion'
import type { ExclusionReason } from '@/lib/types'
import { useAllScreeningResults, useOverrideDecision } from '@/hooks/useScreeningResults'
import { useSpotcheckSummary, useSpotcheckVerdict } from '@/hooks/useSpotcheck'
import { pct } from '@/lib/spotcheck'
import { useCriteriaHistory } from '@/hooks/useCriteria'
import { useIsMobile } from '@/hooks/useIsMobile'
import { api } from '@/lib/api'
import { TAB_LABELS, TAB_ORDER, countTabs, criteriaSummary, filterAndSort, type ResultsTab } from '@/lib/results'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { EmptyState } from '@/components/common/EmptyState'
import { SkeletonTable } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { DecisionBadge } from '@/components/screening/DecisionBadge'
import { ResultDetail } from '@/components/screening/ResultDetail'
import { cn } from '@/lib/utils'

type Sort = 'confidence' | 'confidence-desc' | 'title'

export function ScreeningResultsPage() {
  const { projectId = '' } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const isMobile = useIsMobile()
  const base = `/projects/${projectId}`

  const { data: runs } = useScreeningRuns(projectId)
  const { data: history } = useCriteriaHistory(projectId)
  const runId = params.get('run_id')
  const run = runId
    ? runs?.find((r) => r.id === runId)
    : [...(runs ?? [])]
        .filter((r) => r.stage === 'abstract' && r.screened_count > 0)
        .sort((a, b) => b.created_at.localeCompare(a.created_at))[0]
  const version = history?.find((c) => c.id === run?.criteria_id)?.version

  const { data: loaded, isLoading, error } = useAllScreeningResults(projectId, run?.id, !!runs)
  const items = loaded?.items
  const incomplete = loaded !== undefined && loaded.items.length < loaded.total
  const override = useOverrideDecision(projectId)
  const spotcheckMutation = useSpotcheckVerdict(projectId)
  const { data: spot } = useSpotcheckSummary(projectId)

  const initialTab = params.get('tab') as ResultsTab | null
  const [tab, setTab] = useState<ResultsTab>(initialTab && TAB_ORDER.includes(initialTab) ? initialTab : 'review')
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<Sort>('confidence')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  // The article whose exclusion-reason form is open (tied to an id, so moving away closes it).
  const [excludingId, setExcludingId] = useState<string | null>(null)
  const searchRef = useRef<HTMLInputElement>(null)

  const counts = useMemo(() => countTabs(items ?? []), [items])
  // The spot-check sample of this run: the tab shows "checked / sample".
  const sample = useMemo(() => (items ?? []).filter((a) => a.screening_result?.spotcheck), [items])
  const checked = sample.filter((a) => a.screening_result?.spotcheck_verdict).length
  const tabs = TAB_ORDER.filter((t) => t !== 'spotcheck' || sample.length > 0)
  const spotchecking = tab === 'spotcheck'
  const list = useMemo(() => filterAndSort(items ?? [], tab, query, sort), [items, tab, query, sort])
  // On desktop something is always selected; on a phone the list is shown until the user picks.
  const selected = list.find((a) => a.id === selectedId) ?? (isMobile ? undefined : list[0])
  const excluding = !!selected && excludingId === selected.id
  const setExcluding = (open: boolean) => setExcludingId(open && selected ? selected.id : null)

  const retry = useMutation({
    mutationFn: () => api.screening.retryFailed(projectId, run!.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['screeningRuns', projectId] })
      qc.invalidateQueries({ queryKey: ['screeningResults', projectId] })
      toast.success('Retrying the failed articles.')
      navigate(`${base}/screening`)
    },
    onError: (e) => toast.error(e.message),
  })
  const resume = useMutation({
    mutationFn: () => api.screening.resume(projectId, run!.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['screeningRuns', projectId] })
      navigate(`${base}/screening`)
    },
    onError: (e) => toast.error(e.message),
  })

  function decide(decision: 'include' | 'exclude' | 'uncertain', note: string, exclusionReason?: ExclusionReason) {
    if (!selected || override.isPending) return
    // Full-text exclusions need a reason: open the reason form instead of saving blindly.
    if (decision === 'exclude' && selected.screening_result?.stage === 'fulltext' && !exclusionReason) {
      setExcluding(true)
      return
    }
    const idx = list.findIndex((a) => a.id === selected.id)
    const next = list[idx + 1] ?? list[idx - 1]
    override.mutate(
      {
        articleId: selected.id,
        resultId: selected.screening_result?.id,
        decision,
        note: note || undefined,
        exclusionReason,
      },
      {
        onSuccess: () => {
          toast.success(`Marked as ${decision === 'uncertain' ? 'needs full text' : decision}.`)
          setExcluding(false)
          setSelectedId(isMobile ? null : (next?.id ?? null))
        },
        onError: (e) => toast.error(`${e.message}. Your decision was not saved.`),
      },
    )
  }

  function verdict(v: 'confirmed' | 'overturned', note: string) {
    if (!selected || spotcheckMutation.isPending) return
    const idx = list.findIndex((a) => a.id === selected.id)
    const next = list[idx + 1] ?? list[idx - 1]
    spotcheckMutation.mutate(
      { articleId: selected.id, verdict: v, note: note || undefined },
      {
        onSuccess: () => {
          toast.success(v === 'confirmed' ? 'Exclusion confirmed.' : 'Moved to include.')
          setSelectedId(isMobile ? null : (next?.id ?? null))
        },
        onError: (e) => toast.error(`${e.message}. Your check was not saved.`),
      },
    )
  }

  // Keyboard shortcuts, active only on this page and never while typing.
  const keys = useRef({ list, selected, decide, verdict, spotchecking })
  useEffect(() => {
    keys.current = { list, selected, decide, verdict, spotchecking }
  })
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const el = e.target as HTMLElement | null
      if (el?.closest('input, textarea, select, [contenteditable="true"], [role="dialog"]')) return
      const { list, selected, decide, verdict, spotchecking } = keys.current
      const i = selected ? list.findIndex((a) => a.id === selected.id) : -1
      const k = e.key.toLowerCase()
      if (k === '/') {
        e.preventDefault()
        searchRef.current?.focus()
      } else if (k === 'j' && list.length) setSelectedId(list[Math.min(i + 1, list.length - 1)].id)
      else if (k === 'k' && list.length) setSelectedId(list[Math.max(i - 1, 0)].id)
      else if (k === 'i' && selected) {
        if (spotchecking) verdict('overturned', '')
        else decide('include', '')
      }
      else if (k === 'e' && selected) {
        if (spotchecking) verdict('confirmed', '')
        else decide('exclude', '')
      }
      else if (k === 'f' && selected && !spotchecking) decide('uncertain', '')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const paused = run && (run.status === 'paused' || run.status === 'cancelled')
  const screened = run?.screened_count ?? 0

  if (runs && !run) {
    return (
      <div>
        <PageHeader title="Review results" />
        <EmptyState
          icon={SearchX}
          title="Nothing to review yet"
          description="Results appear here after the model has screened some articles."
          actions={
            <Button asChild>
              <Link to={`${base}/screening`}>Go to screening</Link>
            </Button>
          }
        />
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title="Review results"
        description={
          <>
            {screened.toLocaleString()} of {(run?.total_articles ?? 0).toLocaleString()} screened
            {version != null && ` · criteria v${version}`}. The model is reviewer 1; you are reviewer 2.
          </>
        }
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`${base}/label-check`}>Check against my labels</Link>
            </Button>
            <Button asChild variant="outline">
              <Link to={`${base}/export`}>Export</Link>
            </Button>
          </>
        }
      />

      {paused && (
        <div className="mb-4">
          <Banner
            tone="warning"
            title="This run was paused"
            action={
              <Button size="sm" onClick={() => resume.mutate()} disabled={resume.isPending}>
                {resume.isPending ? 'Resuming…' : 'Resume screening'}
              </Button>
            }
          >
            {screened.toLocaleString()} of {run.total_articles.toLocaleString()} articles have a decision.
            The rest have none yet and are not excluded.
          </Banner>
        </div>
      )}

      {incomplete && loaded && (
        <div className="mb-4">
          <Banner tone="warning" title="Not every result is shown">
            Showing the first {loaded.items.length.toLocaleString()} of {loaded.total.toLocaleString()}; counts
            may be incomplete. Export the results for the full list.
          </Banner>
        </div>
      )}

      {run?.stage === 'fulltext' && <ReasonsSoFar projectId={projectId} />}

      <div role="tablist" aria-label="Results" className="mb-4 flex gap-1 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <button
            key={t}
            role="tab"
            type="button"
            id={`tab-${t}`}
            aria-selected={tab === t}
            aria-controls="results-panel"
            tabIndex={tab === t ? 0 : -1}
            onClick={() => {
              setTab(t)
              setSelectedId(null)
            }}
            onKeyDown={(e) => {
              const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
              if (!d) return
              const next = tabs[(tabs.indexOf(t) + d + tabs.length) % tabs.length]
              setTab(next)
              setSelectedId(null)
              document.getElementById(`tab-${next}`)?.focus()
            }}
            className={cn(
              'min-h-11 shrink-0 cursor-pointer border-b-2 px-3 text-sm font-medium whitespace-nowrap outline-none focus-visible:ring-2 focus-visible:ring-ring',
              tab === t ? 'border-primary text-primary' : 'border-transparent text-text-2 hover:text-ink',
            )}
          >
            {TAB_LABELS[t]}{' '}
            <span className="tabular-nums">
              ({t === 'spotcheck' ? `${checked.toLocaleString()} / ${sample.length.toLocaleString()}` : (counts[t] ?? 0).toLocaleString()})
            </span>
          </button>
        ))}
      </div>

      <div id="results-panel" role="tabpanel" aria-labelledby={`tab-${tab}`}>
        {tab === 'review' && counts.review > 0 && (
          <p className="mb-3 text-[13px] text-text-2">
            The model was unsure about these. They are kept, not excluded, until you decide.
          </p>
        )}
        {spotchecking && (
          <div className="mb-4">
            <Banner tone="info" title={`Spot-check: ${checked.toLocaleString()} of ${sample.length.toLocaleString()} checked`}>
              A random sample of what the model excluded. Open each one and confirm the exclusion, or
              move it to include if the model got it wrong.
              {spot?.checked ? ` So far ${spot.overturned.toLocaleString()} of ${spot.checked.toLocaleString()} were wrong (${pct(spot.estimated_miss_rate)}).` : ''}
            </Banner>
            {spot?.advice === 'expand_sample' && (
              <div className="mt-3">
                <Banner tone="warning" title="The model may be missing too many">
                  {pct(spot.estimated_miss_rate)} of the checked excludes were wrong. Consider checking more
                  of the excluded articles in the Exclude tab, or tightening your criteria and screening
                  again.
                </Banner>
              </div>
            )}
          </div>
        )}
        {tab === 'error' && counts.error > 0 && run?.status !== 'running' && run?.status !== 'pending' && (
          <div className="mb-4">
            <Banner
              tone="error"
              title={`${counts.error.toLocaleString()} ${counts.error === 1 ? 'article' : 'articles'} could not be screened`}
              action={
                <Button size="sm" onClick={() => retry.mutate()} disabled={retry.isPending}>
                  {retry.isPending ? 'Retrying…' : 'Retry failed'}
                </Button>
              }
            >
              This is usually a rate limit. They have no decision yet. Retrying only re-sends these.
            </Banner>
          </div>
        )}

        {isLoading || !runs ? (
          <SkeletonTable rows={6} />
        ) : error ? (
          <Banner tone="error" title="Couldn't load the results">
            {error.message}. Your decisions are safe. Reload the page to try again.
          </Banner>
        ) : isMobile && selected ? (
          <ResultDetail key={selected.id} article={selected} pending={override.isPending || spotcheckMutation.isPending} onDecide={decide} onSpotcheck={spotchecking ? verdict : undefined} excluding={excluding} onExcludingChange={setExcluding} onBack={() => setSelectedId(null)} />
        ) : (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
            <section aria-label="Articles">
              <div className="mb-3 flex flex-wrap gap-2">
                <div className="min-w-0 flex-1 basis-48">
                  <label htmlFor="results-search" className="sr-only">Search titles</label>
                  <Input id="results-search" ref={searchRef} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search titles  ( / )" className="min-h-10" />
                </div>
                <div>
                  <label htmlFor="results-sort" className="sr-only">Sort by</label>
                  <select id="results-sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)} className="min-h-10 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink">
                    <option value="confidence">Lowest confidence first</option>
                    <option value="confidence-desc">Highest confidence first</option>
                    <option value="title">Title A–Z</option>
                  </select>
                </div>
              </div>
              {list.length === 0 ? (
                <EmptyState
                  icon={SearchX}
                  title={query ? 'No titles match your search' : tab === 'review' ? 'Nothing left to review' : spotchecking ? 'Spot-check done' : 'Nothing here'}
                  description={query ? 'Try fewer words.' : tab === 'review' ? 'Every uncertain article has a decision. Well done.' : spotchecking ? 'Every article in the sample has been checked.' : 'No articles have this decision.'}
                />
              ) : (
                <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface">
                  {list.map((a) => {
                    const r = a.screening_result!
                    const on = selected?.id === a.id
                    return (
                      <li key={a.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedId(a.id)}
                          aria-current={on ? 'true' : undefined}
                          className={cn('block min-h-14 w-full cursor-pointer px-4 py-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring', on ? 'bg-accent' : 'hover:bg-muted')}
                        >
                          <span className="line-clamp-2 text-sm font-medium text-ink">{a.title}</span>
                          <span className="mt-1.5 flex flex-wrap items-center gap-2">
                            <DecisionBadge decision={r.decision} confidence={r.decision === 'error' ? undefined : r.confidence} human_override={r.human_override} size="sm" />
                            <span className="text-xs text-text-2">{criteriaSummary(a)}</span>
                          </span>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>
            {!isMobile && (
              <div className="min-w-0">
                {selected ? (
                  <ResultDetail key={selected.id} article={selected} pending={override.isPending || spotcheckMutation.isPending} onDecide={decide} onSpotcheck={spotchecking ? verdict : undefined} excluding={excluding} onExcludingChange={setExcluding} />
                ) : (
                  <p className="rounded-xl border border-dashed border-line-strong p-6 text-center text-text-2">Pick an article to see the evidence.</p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

/** Side card on full-text runs: how many were excluded for each reason so far. */
function ReasonsSoFar({ projectId }: { projectId: string }) {
  const { data } = usePrismaCounts(projectId)
  const reasons = sortedReasons(data?.fulltext_excluded_by_reason ?? {})
  if (reasons.length === 0) return null
  return (
    <section aria-labelledby="reasons-h" className="mb-4 rounded-xl border border-line bg-surface p-4">
      <h2 id="reasons-h" className="mb-2 text-xs font-semibold tracking-[0.04em] text-text-2 uppercase">
        Exclusion reasons so far
      </h2>
      <ul className="grid gap-x-6 gap-y-1 text-[13px] sm:grid-cols-2">
        {reasons.map(([key, n]) => (
          <li key={key} className="flex justify-between gap-2">
            <span className="text-ink">{reasonLabel(key)}</span>
            <span className="font-semibold text-ink tabular-nums">{n.toLocaleString()}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
