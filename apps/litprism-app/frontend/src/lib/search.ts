export type BlockKey = 'population' | 'intervention' | 'comparator' | 'outcome' | 'design'
export type PICOTerms = Record<BlockKey, string[]>

export const EMPTY_TERMS: PICOTerms = {
  population: [],
  intervention: [],
  comparator: [],
  outcome: [],
  design: [],
}

export const BLOCKS: { key: BlockKey; label: string; hint: string; example: string; optional?: boolean }[] = [
  { key: 'population', label: 'Population', hint: 'Who or what condition is studied', example: 'Crohn disease' },
  { key: 'intervention', label: 'Intervention', hint: 'The treatment or exposure', example: 'probiotic' },
  { key: 'comparator', label: 'Comparison', hint: 'What it is compared with', example: 'placebo', optional: true },
  { key: 'outcome', label: 'Outcome', hint: 'What was measured', example: 'remission', optional: true },
  { key: 'design', label: 'Study design', hint: 'Types of study to keep', example: 'randomized controlled trial', optional: true },
]

/** Same text the search saved before blocks existed: terms by comma, blocks by space. */
export function termsToQuery(terms: PICOTerms): string {
  return BLOCKS.map((b) => terms[b.key].join(', '))
    .filter(Boolean)
    .join(' ')
}

export const splitTerms = (text: string) =>
  text
    .split(/[,;\n]|\s+or\s+/i)
    .map((t) => t.trim().replace(/\.$/, ''))
    .filter(Boolean)

/** Reads the "Population: …" lines the new-review wizard saves in the project description. */
export function parsePico(description: string | null | undefined): PICOTerms {
  const terms: PICOTerms = { ...EMPTY_TERMS }
  if (!description) return terms
  const map: Record<string, BlockKey> = {
    population: 'population',
    intervention: 'intervention',
    comparison: 'comparator',
    outcome: 'outcome',
    'study designs': 'design',
  }
  for (const line of description.split('\n')) {
    const m = /^([A-Za-z ]+):\s*(.+)$/.exec(line.trim())
    const key = m && map[m[1].toLowerCase()]
    if (key) terms[key] = splitTerms(m[2])
  }
  return terms
}

export const SOURCES = ['pubmed', 'europepmc', 'semanticscholar'] as const
export type Source = (typeof SOURCES)[number]

export const SOURCE_LABELS: Record<Source, string> = {
  pubmed: 'PubMed',
  europepmc: 'Europe PMC',
  semanticscholar: 'Semantic Scholar',
}

export const ARTICLE_SOURCE_LABELS: Record<string, string> = {
  pubmed: 'PubMed',
  europepmc: 'Europe PMC',
  semanticscholar: 'Semantic Scholar',
  upload: 'Upload',
}

