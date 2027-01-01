import { diffCriteria } from '@/lib/criteriaDiff'
import type { BenchmarkCriteria } from '@/lib/types'

/** The reworded criteria being edited for one dataset, with its short name. */
export interface CriteriaDraft extends BenchmarkCriteria {
  label: string
}

export const MAX_LABEL = 80

export const draftFrom = (published: BenchmarkCriteria): CriteriaDraft => ({
  inclusion: [...published.inclusion],
  exclusion: [...published.exclusion],
  label: '',
})

const trimmed = (items: string[]) => items.map((c) => c.trim()).filter(Boolean)

/** The draft as it would be sent: empty rows dropped, text trimmed. */
export function cleanCriteria(draft: BenchmarkCriteria): BenchmarkCriteria {
  return { inclusion: trimmed(draft.inclusion), exclusion: trimmed(draft.exclusion) }
}

const sameList = (a: string[], b: string[]) => a.length === b.length && a.every((x, i) => x === b[i])

/** True when the wording equals the published criteria (the run then uses the published ones). */
export function isPublished(draft: BenchmarkCriteria, published: BenchmarkCriteria): boolean {
  const d = cleanCriteria(draft)
  const p = cleanCriteria(published)
  return sameList(d.inclusion, p.inclusion) && sameList(d.exclusion, p.exclusion)
}

/** Why a draft cannot be run, or null when it can. */
export function draftProblem(draft: BenchmarkCriteria): string | null {
  const c = cleanCriteria(draft)
  if (c.inclusion.length === 0) return 'Keep at least one inclusion criterion.'
  if ([...c.inclusion, ...c.exclusion].some((x) => x.length > 1000)) return 'A criterion is over 1,000 characters.'
  if (c.inclusion.length > 30 || c.exclusion.length > 30) return 'At most 30 criteria per list.'
  return null
}

/** Replace the criterion with this exact text (a check option's "Use this wording"). */
export function replaceCriterion(draft: CriteriaDraft, criterion: string, rewrite: string): CriteriaDraft {
  const target = criterion.trim()
  const swap = (list: string[]) => list.map((c) => (c.trim() === target ? rewrite : c))
  return { ...draft, inclusion: swap(draft.inclusion), exclusion: swap(draft.exclusion) }
}

/** The request fields for a run: only when the variant is chosen and really differs. */
export function variantFields(
  draft: CriteriaDraft | undefined,
  chosen: boolean,
  published: BenchmarkCriteria,
): { criteria?: BenchmarkCriteria; criteria_label?: string } {
  if (!draft || !chosen || draftProblem(draft) || isPublished(draft, published)) return {}
  const label = draft.label.trim()
  return { criteria: cleanCriteria(draft), ...(label ? { criteria_label: label } : {}) }
}

export interface DiffLine {
  kind: 'include' | 'exclude'
  text: string
  /** changed = new or reworded text; removed = a published line the variant dropped. */
  status: 'same' | 'changed' | 'removed'
}

/** Every line of the wording used, marked against the published wording; dropped lines last. */
export function diffLines(published: BenchmarkCriteria, used: BenchmarkCriteria): DiffLine[] {
  const lines: DiffLine[] = []
  for (const kind of ['include', 'exclude'] as const) {
    const key = kind === 'include' ? 'inclusion' : 'exclusion'
    const d = diffCriteria(published[key], used[key])
    const added = new Set(d.added)
    for (const text of used[key].map((c) => c.trim())) {
      lines.push({ kind, text, status: added.has(text) ? 'changed' : 'same' })
    }
    for (const text of d.removed) lines.push({ kind, text, status: 'removed' })
  }
  return lines
}

export const changedCount = (lines: DiffLine[]) => lines.filter((l) => l.status !== 'same').length

export const variantName = (label: string | null) => label ?? 'Published'
