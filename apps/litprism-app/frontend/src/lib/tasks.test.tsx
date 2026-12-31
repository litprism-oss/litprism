import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { RunningTaskContent } from '@/components/layout/RunningTasks'
import { etaLabel, finishedTasks, runningLabel, taskCounts, taskPercent } from '@/lib/tasks'
import type { ActiveTaskOut } from '@/lib/types'

const NOW = new Date('2026-12-30T10:10:00Z')
const base: ActiveTaskOut = {
  kind: 'screening',
  project_id: 'p',
  project_name: 'Statins review',
  title: 'Abstract screening',
  done: 82,
  total: 150,
  errors: 0,
  started_at: '2026-12-30T10:00:00Z',
  detail: null,
  link: '/projects/p/screening',
  run_id: 'r1',
  status: 'running',
  resume_at: null,
  rpm_limit: null,
}

describe('task progress', () => {
  it('counts and percent', () => {
    expect(taskCounts(base)).toBe('82 of 150')
    expect(Math.round(taskPercent(base)!)).toBe(55)
  })
  it('has no percent when the total is unknown', () => {
    expect(taskPercent({ done: null, total: null })).toBeNull()
    expect(taskCounts({ done: null, total: null })).toBeNull()
  })
  it('hides the estimate early', () => {
    expect(etaLabel({ ...base, done: 5 }, NOW)).toBeNull()
    expect(etaLabel(base, new Date('2026-12-30T10:00:20Z'))).toBeNull()
    expect(etaLabel({ ...base, started_at: null }, NOW)).toBeNull()
  })
  it('uses the per-minute limit when it is known', () => {
    // 68 records left at 10 per minute -> about 7 min, however fast it went so far
    expect(etaLabel({ ...base, rpm_limit: 10 }, NOW)).toBe('about 7 min left')
    // known from the first call: no waiting for 10 records and 30 s
    expect(etaLabel({ ...base, done: 0, rpm_limit: 10 }, new Date('2026-12-30T10:00:05Z'))).toBe(
      'about 15 min left',
    )
    expect(etaLabel({ ...base, done: 150, rpm_limit: 10 }, NOW)).toBeNull()
  })
  it('estimates from the rate since start', () => {
    // 82 records in 10 min -> 68 left ≈ 8.3 min
    expect(etaLabel(base, NOW)).toBe('about 8 min left')
  })
  it('labels the bell', () => {
    expect(runningLabel(1)).toBe('1 task running')
    expect(runningLabel(2)).toBe('2 tasks running')
  })
  it('finds tasks that disappeared', () => {
    const other = { ...base, run_id: 'r2' }
    expect(finishedTasks([base, other], [other])).toEqual([base])
  })
})

describe('RunningTaskContent', () => {
  it('shows project, title, counts and errors', () => {
    const html = renderToStaticMarkup(<RunningTaskContent t={{ ...base, errors: 3 }} now={NOW} />)
    expect(html).toContain('Statins review')
    expect(html).toContain('Abstract screening')
    expect(html).toContain('82 of 150 · about 8 min left')
    expect(html).toContain('3 records failed')
    expect(html).not.toContain('data-indeterminate')
  })
  it('uses an indeterminate bar when the total is null', () => {
    const html = renderToStaticMarkup(
      <RunningTaskContent t={{ ...base, done: null, total: null, detail: '3 records waiting' }} now={NOW} />,
    )
    expect(html).toContain('data-indeterminate')
    expect(html).toContain('3 records waiting')
    expect(html).not.toContain(' of ')
  })
  it('uses an indeterminate bar for batch runs', () => {
    const html = renderToStaticMarkup(
      <RunningTaskContent t={{ ...base, kind: 'batch_screening' }} now={NOW} />,
    )
    expect(html).toContain('data-indeterminate')
  })
})
