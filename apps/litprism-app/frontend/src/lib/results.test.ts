import { describe, expect, it } from 'vitest'
import { countTabs, criteriaSummary, filterAndSort } from './results'
import type { ArticleWithResult } from './types'

function art(id: string, decision: string, confidence: number, extra: object = {}): ArticleWithResult {
  return {
    id,
    title: `Title ${id}`,
    pmid: null,
    screening_result: {
      decision,
      confidence,
      criteria_hits: [],
      human_override: false,
      ...extra,
    },
  } as unknown as ArticleWithResult
}

const items = [
  art('a', 'uncertain', 0.6),
  art('b', 'include', 0.95),
  art('c', 'exclude', 0.9, { human_override: true }),
  art('d', 'uncertain', 0.4),
  art('e', 'error', 0),
]

describe('results helpers', () => {
  it('counts every tab', () => {
    expect(countTabs(items)).toEqual({ review: 2, include: 1, exclude: 1, overridden: 1, error: 1 })
  })

  it('sorts lowest confidence first', () => {
    expect(filterAndSort(items, 'review', '', 'confidence').map((a) => a.id)).toEqual(['d', 'a'])
  })

  it('searches titles', () => {
    expect(filterAndSort(items, 'review', 'title a', 'title').map((a) => a.id)).toEqual(['a'])
  })

  it('summarises criteria verdicts', () => {
    const a = art('x', 'include', 1)
    a.screening_result!.criteria_hits = [
      { assessment: 'confirmed' },
      { assessment: 'confirmed' },
      { assessment: 'unassessable' },
    ] as never
    expect(criteriaSummary(a)).toBe('2 met · 1 unclear')
  })
})
