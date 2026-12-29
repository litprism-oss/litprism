import { describe, expect, it } from 'vitest'
import { runProgress } from './progress'

describe('runProgress', () => {
  it('caps a count above the total', () => {
    expect(runProgress(252, 150)).toEqual({ done: 150, total: 150, pct: 100 })
    expect(runProgress(50, 2)).toEqual({ done: 2, total: 2, pct: 100 })
  })
  it('reports a normal run unchanged', () => {
    expect(runProgress(75, 150)).toEqual({ done: 75, total: 150, pct: 50 })
  })
  it('handles an empty run', () => {
    expect(runProgress(0, 0)).toEqual({ done: 0, total: 0, pct: 0 })
  })
})
