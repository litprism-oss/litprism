import { describe, expect, it } from 'vitest'
import { reasonLabel, sortedReasons } from './exclusion'

describe('exclusion reasons', () => {
  it('labels known, unspecified and unknown keys', () => {
    expect(reasonLabel('wrong_outcome')).toBe('Wrong outcome')
    expect(reasonLabel('unspecified')).toBe('No reason recorded')
    expect(reasonLabel('some_new_one')).toBe('some new one')
  })
  it('sorts by count then name', () => {
    expect(sortedReasons({ b: 1, a: 1, c: 3 })).toEqual([['c', 3], ['a', 1], ['b', 1]])
  })
})
