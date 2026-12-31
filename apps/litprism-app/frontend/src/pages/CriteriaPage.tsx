import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { useCriteria, useCriteriaHistory, useCreateCriteria, useStaleCount } from '@/hooks/useCriteria'
import { useProject } from '@/hooks/useProjects'
import { CriteriaCheckPanel } from '@/components/criteria/CriteriaCheckPanel'
import { CriterionList } from '@/components/criteria/CriterionList'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'
import { RECOMMENDED_THRESHOLD } from '@/lib/reviewTypes'

export function CriteriaPage() {
  const { projectId = '' } = useParams()
  const base = `/projects/${projectId}`
  const [params] = useSearchParams()

  const { data: active, isLoading } = useCriteria(projectId)
  const { data: history } = useCriteriaHistory(projectId)
  const { data: stale } = useStaleCount(projectId)
  const { data: project } = useProject(projectId)
  const createCriteria = useCreateCriteria(projectId)

  const [inclusion, setInclusion] = useState<string[]>([])
  const [exclusion, setExclusion] = useState<string[]>([])
  const [threshold, setThreshold] = useState(0.9)
  const [dirty, setDirty] = useState(false)
  const [showErrors, setShowErrors] = useState(false)

  // Pre-fill from the active version on load and whenever a new version becomes active.
  const [loadedId, setLoadedId] = useState<string | null>(null)
  if (active && active.id !== loadedId) {
    setLoadedId(active.id)
    setInclusion(active.inclusion)
    setExclusion(active.exclusion)
    setThreshold(active.uncertain_threshold)
    setDirty(false)
    setShowErrors(false)
  }

  useEffect(() => {
    if (!dirty) return
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  const recommended = RECOMMENDED_THRESHOLD[project?.review_type ?? 'systematic']
  const nextVersion = (history?.reduce((m, c) => Math.max(m, c.version), 0) ?? 0) + 1
  const hasActive = !!active
  const emptyInclusion = inclusion.findIndex((s) => !s.trim())
  const emptyExclusion = exclusion.findIndex((s) => !s.trim())
  const noInclusion = inclusion.length === 0
  const problem = noInclusion
    ? 'Add at least one inclusion criterion.'
    : emptyInclusion >= 0 || emptyExclusion >= 0
      ? 'Fill in or remove the empty criteria.'
      : null
  const alreadyScreened = (stale?.total_articles ?? 0) - (stale?.unscreened ?? 0)

  function edit<T>(setter: (v: T) => void) {
    return (v: T) => {
      setter(v)
      setDirty(true)
    }
  }

  async function handleSave() {
    if (problem) {
      setShowErrors(true)
      return
    }
    try {
      await createCriteria.mutateAsync({
        inclusion: inclusion.map((s) => s.trim()),
        exclusion: exclusion.map((s) => s.trim()),
        uncertain_threshold: threshold,
      })
      toast.success(`Saved as version ${nextVersion}. Earlier versions are kept.`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Couldn't save the criteria. Nothing was changed.")
    }
  }

  if (isLoading) {
    return (
      <div role="status" aria-label="Loading criteria">
        <Skeleton className="mb-6 h-9 w-72" />
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-56" />
          <Skeleton className="h-56" />
        </div>
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title="Eligibility criteria"
        description="Say what makes an article belong in your review. The model checks each article against these, and shows the quote it relied on."
        badge={
          hasActive ? (
            <span className="rounded-full bg-accent-soft-2 px-2.5 py-1 text-xs font-medium text-include-fg">
              Version {active.version} · active
            </span>
          ) : undefined
        }
        actions={
          <>
            {hasActive && (
              <Button asChild variant="outline">
                <Link to={`${base}/criteria/history`}>Version history</Link>
              </Button>
            )}
            {hasActive && (project?.article_count ?? 0) > 0 && (
              <Button asChild variant="outline">
                <Link to={`${base}/calibrate`}>Calibrate on 10 articles</Link>
              </Button>
            )}
            <Button onClick={handleSave} disabled={createCriteria.isPending || (hasActive && !dirty)} className="min-h-11">
              {createCriteria.isPending ? 'Saving…' : hasActive ? `Save as version ${nextVersion}` : 'Save criteria'}
            </Button>
          </>
        }
      />

      <div className="space-y-4">
        {showErrors && problem && (
          <Banner tone="error" title="Can't save yet">
            {problem}
          </Banner>
        )}
        {hasActive && dirty && alreadyScreened > 0 && (
          <Banner tone="info" title={`${alreadyScreened.toLocaleString()} articles are already screened`}>
            Saving makes a new version. Those results stay, but they will be marked out of date until
            you re-screen them.
          </Banner>
        )}

        <div className="grid gap-4 lg:grid-cols-2">
          <CriterionList
            title="Include if all are true"
            prefix="I"
            items={inclusion}
            onChange={edit(setInclusion)}
            invalidIndex={showErrors && emptyInclusion >= 0 ? emptyInclusion : null}
          />
          <CriterionList
            title="Exclude if any is true"
            prefix="E"
            items={exclusion}
            onChange={edit(setExclusion)}
            invalidIndex={showErrors && emptyExclusion >= 0 ? emptyExclusion : null}
          />
        </div>

        {hasActive && (
          <CriteriaCheckPanel
            projectId={projectId}
            active={active}
            dirty={dirty}
            autoRun={params.get('check') === '1'}
          />
        )}

        <section aria-labelledby="threshold-h" className="rounded-xl border border-line bg-surface p-4">
          <h2 id="threshold-h" className="text-base font-semibold text-ink">
            When should the model say uncertain?
          </h2>
          <p className="mt-1 text-[13px] text-text-2">
            Uncertain articles are kept, never excluded. They wait for you. A higher setting sends
            more articles to you; a lower one lets the model decide more on its own.
          </p>
          <div className="mt-4 flex items-center gap-3">
            <span className="text-xs text-text-2">More automatic</span>
            <input
              type="range"
              min={0.5}
              max={1}
              step={0.05}
              value={threshold}
              aria-label="Confidence needed before the model decides on its own"
              aria-valuetext={`${Math.round(threshold * 100)} percent`}
              onChange={(e) => edit(setThreshold)(Number(e.target.value))}
              className="h-11 flex-1 cursor-pointer accent-primary"
            />
            <span className="text-xs text-text-2">Safer</span>
          </div>
          <p className="mt-1 text-[13px] text-text-2" role="status">
            Now: <strong className="text-ink tabular-nums">{Math.round(threshold * 100)}%</strong>{' '}
            confidence needed. Recommended for this kind of review:{' '}
            <strong className="text-ink tabular-nums">{Math.round(recommended * 100)}%</strong>.
            {Math.abs(threshold - recommended) > 0.001 && (
              <button
                type="button"
                onClick={() => edit(setThreshold)(recommended)}
                className="ml-2 cursor-pointer text-primary underline outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Use recommended
              </button>
            )}
          </p>
        </section>
      </div>
    </div>
  )
}
