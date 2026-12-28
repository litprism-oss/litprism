import type { ArticleWithResult } from '@/lib/types'

export type ResultsTab = 'review' | 'include' | 'exclude' | 'overridden' | 'error' | 'spotcheck'

export const TAB_LABELS: Record<ResultsTab, string> = {
  review: 'To review',
  include: 'Include',
  exclude: 'Exclude',
  overridden: 'Overridden',
  error: 'Errors',
  spotcheck: 'Spot-check',
}

export const TAB_ORDER: ResultsTab[] = ['review', 'include', 'exclude', 'spotcheck', 'overridden', 'error']

export function inTab(a: ArticleWithResult, tab: ResultsTab): boolean {
  const r = a.screening_result
  if (!r) return false
  switch (tab) {
    case 'review':
      return r.decision === 'uncertain'
    case 'include':
      return r.decision === 'include'
    case 'exclude':
      return r.decision === 'exclude'
    case 'overridden':
      return r.human_override
    case 'error':
      return r.decision === 'error'
    case 'spotcheck':
      // The sample still to check; checked ones leave the list (and count in the tab chip).
      return r.spotcheck && r.spotcheck_verdict === null
  }
}

export function countTabs(items: ArticleWithResult[]): Record<ResultsTab, number> {
  const out = { review: 0, include: 0, exclude: 0, overridden: 0, error: 0, spotcheck: 0 }
  for (const a of items) for (const t of TAB_ORDER) if (inTab(a, t)) out[t]++
  return out
}

/** "4 met · 1 unclear", from the model's per-criterion verdicts. */
export function criteriaSummary(a: ArticleWithResult): string {
  const hits = a.screening_result?.criteria_hits ?? []
  if (hits.length === 0) return 'No criteria checked'
  const met = hits.filter((h) => h.assessment === 'confirmed').length
  const unclear = hits.filter((h) => h.assessment === 'unassessable').length
  const notMet = hits.length - met - unclear
  return [`${met} met`, notMet ? `${notMet} not met` : '', unclear ? `${unclear} unclear` : '']
    .filter(Boolean)
    .join(' · ')
}

export function filterAndSort(
  items: ArticleWithResult[],
  tab: ResultsTab,
  query: string,
  sort: 'confidence' | 'confidence-desc' | 'title',
): ArticleWithResult[] {
  const q = query.trim().toLowerCase()
  const out = items.filter(
    (a) => inTab(a, tab) && (!q || a.title.toLowerCase().includes(q) || (a.pmid ?? '').includes(q)),
  )
  const conf = (a: ArticleWithResult) => a.screening_result?.confidence ?? 0
  out.sort((a, b) =>
    sort === 'title'
      ? a.title.localeCompare(b.title)
      : sort === 'confidence'
        ? conf(a) - conf(b)
        : conf(b) - conf(a),
  )
  return out
}
