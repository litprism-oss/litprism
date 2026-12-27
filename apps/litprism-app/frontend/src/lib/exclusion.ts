import type { ExclusionReason } from './types'

export const EXCLUSION_REASONS: { value: ExclusionReason; label: string }[] = [
  { value: 'wrong_population', label: 'Wrong population' },
  { value: 'wrong_intervention', label: 'Wrong intervention' },
  { value: 'wrong_comparator', label: 'Wrong comparator' },
  { value: 'wrong_outcome', label: 'Wrong outcome' },
  { value: 'wrong_study_design', label: 'Wrong study design' },
  { value: 'wrong_publication_type', label: 'Wrong publication type' },
  { value: 'duplicate_report', label: 'Duplicate report' },
  { value: 'not_in_language', label: 'Not in an eligible language' },
  { value: 'other', label: 'Other' },
]

/** Readable name for a reason key, including "unspecified" (no reason recorded). */
export function reasonLabel(key: string): string {
  if (key === 'unspecified') return 'No reason recorded'
  return EXCLUSION_REASONS.find((r) => r.value === key)?.label ?? key.replace(/_/g, ' ')
}

/** Reasons sorted by count, biggest first. */
export function sortedReasons(byReason: Record<string, number>): [string, number][] {
  return Object.entries(byReason).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
}
