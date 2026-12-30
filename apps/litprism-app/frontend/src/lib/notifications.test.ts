import { describe, expect, it } from 'vitest'
import { badgeLabel, newArrivals, tabTitle, timeAgo } from '@/lib/notifications'
import type { NotificationOut } from '@/lib/types'

const n = (id: string, read_at: string | null = null): NotificationOut => ({
  id,
  project_id: null,
  kind: 'screening_done',
  title: id,
  body: '',
  link: '/',
  created_at: '2026-12-30T10:00:00Z',
  read_at,
})

describe('notification helpers', () => {
  it('puts the unread count in the tab title', () => {
    expect(tabTitle(0)).toBe('LitPrism')
    expect(tabTitle(2)).toBe('(2) LitPrism')
  })
  it('caps the badge at 9+', () => {
    expect(badgeLabel(3)).toBe('3')
    expect(badgeLabel(12)).toBe('9+')
  })
  it('says how long ago in plain words', () => {
    const now = new Date('2026-12-30T12:00:00Z')
    expect(timeAgo('2026-12-30T11:59:40Z', now)).toBe('just now')
    expect(timeAgo('2026-12-30T11:55:00Z', now)).toBe('5 min ago')
    expect(timeAgo('2026-12-30T09:00:00Z', now)).toBe('3 h ago')
    expect(timeAgo('2026-12-28T12:00:00Z', now)).toBe('2 d ago')
  })
  it('toasts only unread notices that are new since the last poll', () => {
    expect(newArrivals(null, [n('a')])).toEqual([])
    const out = newArrivals(new Set(['a']), [n('a'), n('b'), n('c', '2026-12-30T10:01:00Z')])
    expect(out.map((x) => x.id)).toEqual(['b'])
  })
})
