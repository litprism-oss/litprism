import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { NotificationContent } from '@/components/layout/NotificationBell'
import type { NotificationOut } from '@/lib/types'

const base: NotificationOut = {
  id: '1',
  project_id: 'p',
  kind: 'fulltext_done',
  title: 'Full texts fetched: 48 of 60 found',
  body: '48 found, 12 not available.',
  link: '/projects/p/fulltext',
  created_at: new Date().toISOString(),
  read_at: null,
}

describe('NotificationContent', () => {
  it('marks unread items with a dot and bold title', () => {
    const html = renderToStaticMarkup(<NotificationContent n={base} />)
    expect(html).toContain('aria-label="Unread"')
    expect(html).toContain('font-semibold')
    expect(html).toContain('Full texts fetched: 48 of 60 found')
  })
  it('shows read items without the dot', () => {
    const html = renderToStaticMarkup(
      <NotificationContent n={{ ...base, read_at: new Date().toISOString() }} />,
    )
    expect(html).not.toContain('Unread')
  })
})
