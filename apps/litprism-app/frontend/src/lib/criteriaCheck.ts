import type { CriteriaIssue } from '@/lib/types'

export interface CriteriaLists {
  inclusion: string[]
  exclusion: string[]
}

/** Replace the criterion an issue is about by the chosen wording. Null if it isn't there any more. */
export function applyRewrite(
  criteria: CriteriaLists,
  criterion: string,
  rewrite: string,
): CriteriaLists | null {
  const target = criterion.trim()
  const swap = (list: string[]) => list.map((c) => (c.trim() === target ? rewrite.trim() : c))
  const inclusion = swap(criteria.inclusion)
  const exclusion = swap(criteria.exclusion)
  const changed =
    inclusion.some((c, i) => c !== criteria.inclusion[i]) ||
    exclusion.some((c, i) => c !== criteria.exclusion[i])
  return changed ? { inclusion, exclusion } : null
}

export function issueKey(issue: CriteriaIssue): string {
  return `${issue.kind}:${issue.criterion}`
}

export const KIND_LABEL: Record<CriteriaIssue['kind'], string> = {
  ambiguous: 'Could be read two ways',
  overlapping: 'Overlaps another criterion',
  contradictory: 'Conflicts with another criterion',
  not_checkable_from_abstract: "Hard to judge from an abstract",
  missing_definition: 'A key term is not defined',
}
