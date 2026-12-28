import { describe, expect, it } from 'vitest'
import { sampleCardState, sampleGuideSteps } from '@/lib/sample'
import type { ProjectOut } from '@/lib/types'

const project = (id: string, sample_slug: string | null, created_at: string) =>
  ({ id, sample_slug, created_at }) as ProjectOut

describe('sampleCardState', () => {
  it('is "none" without a sample review', () => {
    expect(sampleCardState(undefined)).toEqual({ kind: 'none' })
    expect(sampleCardState([project('a', null, '2026-01-01')])).toEqual({ kind: 'none' })
  })

  it('picks the newest sample review', () => {
    const state = sampleCardState([
      project('old', 'wilson-disease', '2026-01-01T00:00:00Z'),
      project('plain', null, '2026-03-01T00:00:00Z'),
      project('new', 'wilson-disease', '2026-02-01T00:00:00Z'),
    ])
    expect(state.kind).toBe('existing')
    if (state.kind === 'existing') expect(state.project.id).toBe('new')
  })
})

describe('sampleGuideSteps', () => {
  const done = (s: ReturnType<typeof sampleGuideSteps>) => s.map((x) => x.done)

  it('starts with nothing done', () => {
    expect(done(sampleGuideSteps({ hasCriteria: true, screenedCount: 0, compared: false }))).toEqual([
      false,
      false,
      false,
    ])
  })

  it('ticks criteria and screening once results exist', () => {
    expect(done(sampleGuideSteps({ hasCriteria: true, screenedCount: 150, compared: false }))).toEqual([
      true,
      true,
      false,
    ])
  })

  it('ticks the comparison when it was done', () => {
    expect(done(sampleGuideSteps({ hasCriteria: true, screenedCount: 150, compared: true }))).toEqual([
      true,
      true,
      true,
    ])
  })
})
