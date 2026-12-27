import { describe, expect, it } from 'vitest'
import { workflowSteps, type WorkflowInput } from '@/lib/workflow'
import { nextAction } from '@/lib/nextAction'

type Run = NonNullable<WorkflowInput['screeningRuns']>[number]

const project = (over: Partial<WorkflowInput['project']> = {}): WorkflowInput['project'] => ({
  id: 'p1',
  article_count: 0,
  screened_count: 0,
  included_count: 0,
  has_criteria: false,
  ...over,
})

const criteria = { version: 2, inclusion: ['a', 'b', 'c'], exclusion: ['d', 'e', 'f', 'g', 'h'] }

const run = (over: Partial<Run> = {}): Run => ({
  stage: 'abstract',
  status: 'completed',
  total_articles: 100,
  screened_count: 100,
  included_count: 20,
  created_at: '2026-12-01T00:00:00Z',
  ...over,
})

const statuses = (input: WorkflowInput) =>
  Object.fromEntries(workflowSteps(input).map((s) => [s.key, s.status]))

describe('workflowSteps', () => {
  it('starts a new empty review at Question & criteria', () => {
    const steps = workflowSteps({ project: project() })
    expect(steps.map((s) => s.key)).toEqual(['protocol', 'find', 'screen', 'fulltext', 'report'])
    expect(steps.map((s) => s.status)).toEqual(['current', 'todo', 'todo', 'todo', 'todo'])
    expect(steps[0].detail).toBe('Draft from your question')
    expect(steps[0].to).toBe('/projects/p1/criteria')
  })

  it('marks criteria done with version and rule count, then Find is current', () => {
    const steps = workflowSteps({ project: project({ has_criteria: true }), criteria })
    expect(steps[0]).toMatchObject({ status: 'done', detail: 'Criteria v2 · 8 rules' })
    expect(steps[1].status).toBe('current')
  })

  it('keeps Find current while a search is running', () => {
    const s = statuses({
      project: project({ has_criteria: true, article_count: 50 }),
      criteria,
      searching: true,
    })
    expect(s.find).toBe('current')
    expect(workflowSteps({ project: project(), searching: true })[1].detail).toBe('Searching…')
  })

  it('keeps steps already done as done even when criteria are missing (older reviews)', () => {
    const s = statuses({ project: project({ article_count: 120 }) })
    expect(s).toMatchObject({ protocol: 'current', find: 'done', screen: 'todo' })
  })

  it('makes Screen current with progress from the active run', () => {
    const steps = workflowSteps({
      project: project({ has_criteria: true, article_count: 200, screened_count: 50 }),
      criteria,
      screeningRuns: [run({ status: 'running', total_articles: 200, screened_count: 50 })],
    })
    expect(steps[2]).toMatchObject({ status: 'current', progress: 25, detail: '50 of 200 screened' })
    expect(steps[0].progress).toBeUndefined()
  })

  it('makes Full text current once articles are included at the abstract stage', () => {
    const steps = workflowSteps({
      project: project({ has_criteria: true, article_count: 100, screened_count: 100, included_count: 20 }),
      criteria,
      screeningRuns: [
        run(),
        run({ stage: 'fulltext', status: 'running', total_articles: 20, screened_count: 5, created_at: '2026-12-02T00:00:00Z' }),
      ],
    })
    expect(steps[2].status).toBe('done')
    expect(steps[3]).toMatchObject({ status: 'current', detail: '5 of 20 assessed', progress: 25 })
    expect(steps[4].status).toBe('todo')
  })

  it('makes Report current when screening is complete, and never done', () => {
    const steps = workflowSteps({
      project: project({ has_criteria: true, article_count: 100, screened_count: 100, included_count: 20 }),
      criteria,
      screeningRuns: [
        run(),
        run({ stage: 'fulltext', total_articles: 20, screened_count: 20, created_at: '2026-12-02T00:00:00Z' }),
      ],
    })
    expect(steps.map((s) => s.status)).toEqual(['done', 'done', 'done', 'done', 'current'])
  })

  it('skips Full text when nothing was included at abstract screening', () => {
    const s = statuses({
      project: project({ has_criteria: true, article_count: 30, screened_count: 30 }),
      criteria,
      screeningRuns: [run({ total_articles: 30, screened_count: 30, included_count: 0 })],
    })
    expect(s).toMatchObject({ screen: 'done', fulltext: 'done', report: 'current' })
  })
})

describe('nextAction', () => {
  const ready = { has_criteria: true, article_count: 100 }

  it('asks for criteria first, then articles', () => {
    expect(nextAction({ project: project() })).toMatchObject({
      label: 'Write your criteria',
      path: '/projects/p1/criteria',
    })
    expect(nextAction({ project: project({ has_criteria: true }) })).toMatchObject({
      label: 'Find articles',
      path: '/projects/p1/search',
    })
  })

  it('points at search progress while searching', () => {
    expect(nextAction({ project: project({ has_criteria: true }), searching: true }).label).toBe(
      'View search progress',
    )
  })

  it('starts screening when articles and criteria exist', () => {
    expect(nextAction({ project: project(ready) })).toMatchObject({
      label: 'Start screening',
      path: '/projects/p1/screening',
    })
  })

  it('asks to review uncertain articles before full text', () => {
    const p = project({ ...ready, screened_count: 100, included_count: 10 })
    expect(nextAction({ project: p, screeningRuns: [run()], uncertain: 1234 }).label).toBe(
      `Review ${(1234).toLocaleString()} uncertain`,
    )
    expect(nextAction({ project: p, screeningRuns: [run()] })).toMatchObject({
      label: 'Get full texts',
      path: '/projects/p1/fulltext',
    })
  })

  it('ends at the PRISMA flow', () => {
    const p = project({ ...ready, screened_count: 100 })
    expect(nextAction({ project: p, screeningRuns: [run({ included_count: 0 })] })).toMatchObject({
      label: 'View PRISMA flow',
      path: '/projects/p1/prisma',
    })
  })
})

describe('full text covers include and uncertain articles', () => {
  const done = { has_criteria: true, article_count: 100, screened_count: 100 }
  const eligibility = (candidates_total: number, assessed = 0) => ({ candidates_total, assessed })

  it('0 included / 40 uncertain: Full text is the current step and next action', () => {
    const input = {
      project: project({ ...done, included_count: 0 }),
      criteria,
      screeningRuns: [run({ included_count: 0 })],
      fulltextEligibility: eligibility(40, 4),
    }
    const steps = workflowSteps(input)
    expect(steps[3]).toMatchObject({ status: 'current', detail: '4 of 40 assessed' })
    expect(nextAction(input)).toMatchObject({ label: 'Get full texts', path: '/projects/p1/fulltext' })
  })

  it('30 included / 0 uncertain: still goes to full text', () => {
    const input = {
      project: project({ ...done, included_count: 30 }),
      criteria,
      screeningRuns: [run({ included_count: 30 })],
      fulltextEligibility: eligibility(30),
    }
    expect(workflowSteps(input)[3]).toMatchObject({ status: 'current', detail: '0 of 30 assessed' })
    expect(nextAction(input).key).toBe('fulltext')
  })

  it('nothing to assess: the step is done and the next action is the report', () => {
    const input = {
      project: project({ ...done, included_count: 0 }),
      criteria,
      screeningRuns: [run({ included_count: 0 })],
      fulltextEligibility: eligibility(0),
    }
    expect(workflowSteps(input)[3]).toMatchObject({ status: 'done', detail: 'No articles to assess' })
    expect(nextAction(input).key).toBe('report')
  })

  it('takes the count from the eligibility endpoint, not from included_count', () => {
    const input = {
      project: project({ ...done, included_count: 99 }),
      criteria,
      screeningRuns: [run({ included_count: 99 })],
      fulltextEligibility: eligibility(7, 2),
    }
    expect(workflowSteps(input)[3].detail).toBe('2 of 7 assessed')
  })
})
