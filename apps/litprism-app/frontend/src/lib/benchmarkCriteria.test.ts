import { describe, expect, it } from 'vitest'
import {
  changedCount,
  cleanCriteria,
  diffLines,
  draftFrom,
  draftProblem,
  isPublished,
  replaceCriterion,
  variantFields,
} from '@/lib/benchmarkCriteria'

const published = { inclusion: ['I1', 'I2', 'I3'], exclusion: ['E1'] }

describe('draft editor', () => {
  it('is prefilled with the published criteria', () => {
    const d = draftFrom(published)
    expect(d).toEqual({ ...published, label: '' })
    d.inclusion.push('x')
    expect(published.inclusion).toHaveLength(3) // a copy, not the published list
  })

  it('"Use this wording" replaces exactly one criterion', () => {
    const d = replaceCriterion(draftFrom(published), ' I3 ', 'I3 reworded')
    expect(d.inclusion).toEqual(['I1', 'I2', 'I3 reworded'])
    expect(d.exclusion).toEqual(['E1'])
  })

  it('needs an inclusion criterion and drops empty rows', () => {
    expect(draftProblem({ inclusion: ['  '], exclusion: [] })).toMatch(/at least one/)
    expect(draftProblem({ inclusion: ['a'.repeat(1001)], exclusion: [] })).toMatch(/1,000/)
    expect(draftProblem(published)).toBeNull()
    expect(cleanCriteria({ inclusion: [' a ', ''], exclusion: ['  '] })).toEqual({ inclusion: ['a'], exclusion: [] })
  })
})

describe('diffLines', () => {
  it('marks the reworded line as changed and the published one as removed', () => {
    const used = { inclusion: ['I1', 'I2', 'I3 reworded'], exclusion: ['E1'] }
    const lines = diffLines(published, used)
    expect(changedCount(lines)).toBe(2)
    expect(lines.find((l) => l.text === 'I3 reworded')?.status).toBe('changed')
    expect(lines.find((l) => l.text === 'I3')?.status).toBe('removed')
    expect(lines.find((l) => l.text === 'I1')?.status).toBe('same')
  })
  it('marks nothing for identical wording', () => {
    expect(changedCount(diffLines(published, published))).toBe(0)
  })
})

describe('variantFields (the run request)', () => {
  const changed = { ...draftFrom(published), inclusion: ['I1', 'I2', 'new'], label: ' My wording ' }
  it('carries criteria only when the variant is chosen', () => {
    expect(variantFields(changed, false, published)).toEqual({})
    expect(variantFields(undefined, true, published)).toEqual({})
    expect(variantFields(changed, true, published)).toEqual({
      criteria: { inclusion: ['I1', 'I2', 'new'], exclusion: ['E1'] },
      criteria_label: 'My wording',
    })
  })
  it('sends nothing when the wording equals the published one or is invalid', () => {
    expect(isPublished(draftFrom(published), published)).toBe(true)
    expect(variantFields(draftFrom(published), true, published)).toEqual({})
    expect(variantFields({ ...changed, inclusion: [] }, true, published)).toEqual({})
  })
  it('omits an empty label so the server names it', () => {
    expect(variantFields({ ...changed, label: ' ' }, true, published).criteria_label).toBeUndefined()
  })
})
