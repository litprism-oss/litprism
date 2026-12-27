/**
 * Drafts starting eligibility criteria from the PICO question. Deterministic string templates:
 * no model is called, and the user edits the result before it is saved.
 */

export interface PicoInput {
  population?: string
  intervention?: string
  comparison?: string
  outcome?: string
  studyDesigns?: string
}

export interface DraftCriteria {
  inclusion: string[]
  exclusion: string[]
}

export const DEFAULT_EXCLUSION = 'Conference abstract, editorial, letter or protocol only'

const clean = (v: string | undefined) => (v ?? '').trim().replace(/[.;\s]+$/, '')

export function draftCriteria(pico: PicoInput): DraftCriteria {
  const inclusion: string[] = []
  const population = clean(pico.population)
  const intervention = clean(pico.intervention)
  const comparison = clean(pico.comparison)
  const outcome = clean(pico.outcome)
  const designs = clean(pico.studyDesigns)

  if (population) inclusion.push(`Population: ${population}`)
  if (intervention) inclusion.push(`Intervention or exposure: ${intervention}`)
  if (comparison) inclusion.push(`Compared with: ${comparison}`)
  if (outcome) inclusion.push(`Reports the outcome: ${outcome}`)
  if (designs) inclusion.push(`Study design: ${designs}`)

  return { inclusion, exclusion: [DEFAULT_EXCLUSION] }
}
