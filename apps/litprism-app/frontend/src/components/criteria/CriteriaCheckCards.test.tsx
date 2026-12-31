import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { CriteriaCheckCards } from './CriteriaCheckCards'
import type { CriteriaIssue } from '@/lib/types'

const issue: CriteriaIssue = {
  criterion: 'Controlled study (or a comparative observational study)',
  kind: 'ambiguous',
  question: 'Does a single cohort comparing two treatments count?',
  options: [
    { label: 'Yes, count it', rewrite: 'x' },
    { label: 'No', rewrite: 'y' },
  ],
  severity: 'high',
}

describe('CriteriaCheckCards', () => {
  it('shows the quoted criterion, the question and every answer', () => {
    const html = renderToStaticMarkup(<CriteriaCheckCards issues={[issue]} />)
    expect(html).toContain('comparative observational study')
    expect(html).toContain('single cohort')
    expect(html).toContain('Yes, count it')
    expect(html).toContain('Keep as is')
    expect(html).not.toContain('Use this wording') // nothing chosen yet
  })
  it('says so when nothing is unclear', () => {
    expect(renderToStaticMarkup(<CriteriaCheckCards issues={[]} />)).toContain('No unclear criteria')
  })
})
