import { describe, expect, it } from 'vitest'
import { applyRewrite } from './criteriaCheck'

const criteria = { inclusion: ['Adults', 'Controlled study'], exclusion: ['Animal study'] }

describe('applyRewrite', () => {
  it('replaces the criterion in the inclusion list', () => {
    const out = applyRewrite(criteria, 'Controlled study', 'Controlled study, incl. one cohort')
    expect(out?.inclusion).toEqual(['Adults', 'Controlled study, incl. one cohort'])
    expect(out?.exclusion).toEqual(['Animal study'])
  })
  it('replaces in the exclusion list and ignores whitespace', () => {
    const out = applyRewrite(criteria, ' Animal study ', 'Animal or in vitro study')
    expect(out?.exclusion).toEqual(['Animal or in vitro study'])
  })
  it('returns null when the criterion is gone', () => {
    expect(applyRewrite(criteria, 'Something else', 'x')).toBeNull()
  })
})
