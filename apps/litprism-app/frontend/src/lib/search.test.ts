import { describe, expect, it } from 'vitest'
import { EMPTY_TERMS, parsePico, termsToQuery } from './search'

describe('parsePico', () => {
  it('reads the lines the new-review wizard saves', () => {
    const terms = parsePico(
      'Population: Crohn disease, IBD\nIntervention: probiotic or Lactobacillus\nComparison: placebo\nStudy designs: randomized controlled trial',
    )
    expect(terms.population).toEqual(['Crohn disease', 'IBD'])
    expect(terms.intervention).toEqual(['probiotic', 'Lactobacillus'])
    expect(terms.comparator).toEqual(['placebo'])
    expect(terms.outcome).toEqual([])
    expect(terms.design).toEqual(['randomized controlled trial'])
  })

  it('returns empty blocks without a description', () => {
    expect(parsePico(null)).toEqual(EMPTY_TERMS)
  })
})

describe('termsToQuery', () => {
  it('joins terms with commas and blocks with spaces, skipping empty blocks', () => {
    const q = termsToQuery({ ...EMPTY_TERMS, population: ['Crohn disease', 'IBD'], outcome: ['remission'] })
    expect(q).toBe('Crohn disease, IBD remission')
  })
})
