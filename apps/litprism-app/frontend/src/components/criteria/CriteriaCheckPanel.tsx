import { useEffect, useRef } from 'react'
import { toast } from 'sonner'
import { Banner } from '@/components/common/Banner'
import { Button } from '@/components/ui/button'
import { CriteriaCheckCards } from '@/components/criteria/CriteriaCheckCards'
import { useCreateCriteria, useCriteriaCheck, useRunCriteriaCheck } from '@/hooks/useCriteria'
import { applyRewrite } from '@/lib/criteriaCheck'
import type { CriteriaIssue, CriteriaOut } from '@/lib/types'

interface Props {
  projectId: string
  active: CriteriaOut
  /** Unsaved edits in the editor: a rewrite is applied to the saved version, so ask to save first. */
  dirty: boolean
  autoRun?: boolean
}

export function CriteriaCheckPanel({ projectId, active, dirty, autoRun }: Props) {
  const { data: stored } = useCriteriaCheck(projectId, active.id)
  const run = useRunCriteriaCheck(projectId)
  const create = useCreateCriteria(projectId)
  const started = useRef(false)

  function check() {
    run.mutate(undefined, {
      onError: (err) => toast.error(err.message),
    })
  }

  useEffect(() => {
    if (autoRun && stored === null && !started.current) {
      started.current = true
      run.mutate(undefined, { onError: (err) => toast.error(err.message) })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoRun, stored])

  async function use(issue: CriteriaIssue, rewrite: string) {
    const next = applyRewrite(active, issue.criterion, rewrite)
    if (!next) {
      toast.error('That criterion has changed since the check. Run the check again.')
      return
    }
    try {
      const saved = await create.mutateAsync({ ...next, uncertain_threshold: active.uncertain_threshold })
      toast.success(`Saved as version ${saved.version}. Earlier versions are kept.`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Couldn't save the criteria. Nothing was changed.")
    }
  }

  const result = run.data && run.data.criteria_id === active.id ? run.data : stored

  return (
    <section aria-labelledby="check-h" className="rounded-xl border border-line bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="check-h" className="text-base font-semibold text-ink">
            Check criteria
          </h2>
          <p className="mt-1 text-[13px] text-text-2">
            Find unclear criteria before screening. One AI call; nothing changes until you choose a
            wording.
          </p>
        </div>
        <Button type="button" variant="outline" onClick={check} disabled={run.isPending}>
          {run.isPending ? 'Checking…' : result ? 'Check again' : 'Check criteria'}
        </Button>
      </div>
      {result && (
        <div className="mt-4">
          {result.issues.length > 0 && (
            <Banner tone="info" title={`${result.issues.length} to look at`}>
              Pick the answer that matches what you mean. You see the new wording before anything is saved.
            </Banner>
          )}
          <div className="mt-3">
            <CriteriaCheckCards
              key={result.id ?? 'none'}
              issues={result.issues}
              onUse={use}
              saving={create.isPending}
              disabledReason={dirty ? 'Save or discard your other edits first.' : null}
            />
          </div>
        </div>
      )}
    </section>
  )
}
