import { describe, expect, it } from 'vitest'
import { diffCriteria } from './criteriaDiff'

describe('diffCriteria', () => {
  it('splits criteria into added, removed and unchanged', () => {
    const d = diffCriteria(['Adults', 'RCT'], ['Adults', 'Cohort study'])
    expect(d.added).toEqual(['Cohort study'])
    expect(d.removed).toEqual(['RCT'])
    expect(d.unchanged).toEqual(['Adults'])
  })

  it('ignores surrounding whitespace', () => {
    const d = diffCriteria(['Adults '], [' Adults'])
    expect(d.added).toEqual([])
    expect(d.removed).toEqual([])
  })
})
