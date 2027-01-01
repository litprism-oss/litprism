import { toast } from 'sonner'
import { CriteriaCheckCards } from '@/components/criteria/CriteriaCheckCards'
import { CriteriaDiff } from '@/components/benchmarks/CriteriaDiff'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { useBenchmarkCriteriaCheck } from '@/hooks/useBenchmarks'
import {
  MAX_LABEL,
  cleanCriteria,
  draftFrom,
  draftProblem,
  isPublished,
  replaceCriterion,
  type CriteriaDraft,
} from '@/lib/benchmarkCriteria'
import type { BenchmarkCriteria, CriteriaIssue } from '@/lib/types'
import { useBenchmarkDraftStore } from '@/store/useBenchmarkDraftStore'

interface Props {
  slug: string
  published: BenchmarkCriteria
  disabled?: boolean
}

type Kind = 'inclusion' | 'exclusion'

/** "Try reworded criteria": edit the wording the AI screens with; the dataset's labels never change. */
export function CriteriaVariantEditor({ slug, published, disabled }: Props) {
  const draft = useBenchmarkDraftStore((s) => s.drafts[slug])
  const setDraft = useBenchmarkDraftStore((s) => s.setDraft)
  const clearDraft = useBenchmarkDraftStore((s) => s.clearDraft)
  const check = useBenchmarkCriteriaCheck()

  if (!draft) {
    return (
      <Button
        type="button"
        variant="link"
        className="h-auto p-0 text-xs"
        disabled={disabled}
        onClick={() => setDraft(slug, draftFrom(published))}
      >
        Try reworded criteria
      </Button>
    )
  }

  const update = (next: CriteriaDraft) => {
    setDraft(slug, next)
    check.reset() // the findings belong to the old wording
  }
  const setRow = (kind: Kind, i: number, text: string) =>
    update({ ...draft, [kind]: draft[kind].map((c, j) => (j === i ? text : c)) })
  const removeRow = (kind: Kind, i: number) => update({ ...draft, [kind]: draft[kind].filter((_, j) => j !== i) })
  const addRow = (kind: Kind) => update({ ...draft, [kind]: [...draft[kind], ''] })

  const problem = draftProblem(draft)
  const same = isPublished(draft, published)
  const useWording = (issue: CriteriaIssue, rewrite: string) => {
    setDraft(slug, replaceCriterion(draft, issue.criterion, rewrite)) // keep the findings shown
  }

  const rows = (kind: Kind, title: string) => (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1 text-[13px] font-semibold">{title}</legend>
      {draft[kind].map((text, i) => (
        <div key={`${kind}-${i}`} className="flex items-start gap-2">
          <Textarea
            aria-label={`${title} ${i + 1}`}
            className="min-h-16 text-xs"
            value={text}
            maxLength={1000}
            disabled={disabled}
            onChange={(e) => setRow(kind, i, e.target.value)}
          />
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="min-h-11"
            aria-label={`Remove ${title.toLowerCase()} ${i + 1}`}
            disabled={disabled}
            onClick={() => removeRow(kind, i)}
          >
            Remove
          </Button>
        </div>
      ))}
      <div>
        <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={() => addRow(kind)}>
          Add {kind === 'inclusion' ? 'an inclusion' : 'an exclusion'} criterion
        </Button>
      </div>
    </fieldset>
  )

  return (
    <div className="mt-2 flex flex-col gap-3 rounded-lg border border-line bg-muted/40 p-3">
      <p className="text-xs text-text-2">
        Reword the criteria the AI screens with. The dataset&apos;s labels do not change, so the score shows
        whether your wording helps. Nothing here is saved to the dataset.
      </p>
      {rows('inclusion', 'Inclusion criterion')}
      {rows('exclusion', 'Exclusion criterion')}
      <label className="flex flex-col gap-1 text-[13px] sm:max-w-sm">
        <span className="font-semibold">Label</span>
        <Input
          className="min-h-11"
          value={draft.label}
          maxLength={MAX_LABEL}
          placeholder="e.g. I3 includes treatment cohorts"
          disabled={disabled}
          onChange={(e) => setDraft(slug, { ...draft, label: e.target.value })}
        />
      </label>
      {problem ? (
        <p className="text-xs text-error-fg" role="status">
          {problem}
        </p>
      ) : same ? (
        <p className="text-xs text-text-2" role="status">
          Same as the published wording: a run uses the published criteria.
        </p>
      ) : (
        <div>
          <p className="mb-1 text-[13px] font-semibold">Changes from the published wording</p>
          <CriteriaDiff published={published} used={cleanCriteria(draft)} />
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={check.isPending || !!problem}
          onClick={() =>
            check.mutate(
              { slug, criteria: cleanCriteria(draft) },
              { onError: (e) => toast.error(e.message) },
            )
          }
        >
          {check.isPending ? 'Checking…' : 'Check these criteria'}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={disabled}
          onClick={() => {
            clearDraft(slug)
            check.reset()
          }}
        >
          Discard wording
        </Button>
      </div>
      {check.data && (
        <CriteriaCheckCards issues={check.data.issues} onUse={useWording} />
      )}
    </div>
  )
}
