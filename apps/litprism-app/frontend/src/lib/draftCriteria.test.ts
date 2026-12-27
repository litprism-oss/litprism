import { describe, expect, it } from 'vitest'
import { DEFAULT_EXCLUSION, draftCriteria } from '@/lib/draftCriteria'

describe('draftCriteria', () => {
  it('turns each filled PICO field into one inclusion criterion', () => {
    const out = draftCriteria({
      population: 'adults with Crohn’s disease',
      intervention: 'probiotics',
      comparison: 'placebo',
      outcome: 'remission',
      studyDesigns: 'randomised controlled trials',
    })
    expect(out.inclusion).toEqual([
      'Population: adults with Crohn’s disease',
      'Intervention or exposure: probiotics',
      'Compared with: placebo',
      'Reports the outcome: remission',
      'Study design: randomised controlled trials',
    ])
  })

  it('skips empty and whitespace-only fields', () => {
    const out = draftCriteria({ population: 'children', intervention: '  ', outcome: '' })
    expect(out.inclusion).toEqual(['Population: children'])
  })

  it('trims text and trailing punctuation', () => {
    expect(draftCriteria({ population: '  adults. ' }).inclusion).toEqual(['Population: adults'])
  })

  it('always adds the default exclusion, even with no PICO', () => {
    const out = draftCriteria({})
    expect(out.inclusion).toEqual([])
    expect(out.exclusion).toEqual([DEFAULT_EXCLUSION])
  })
})
