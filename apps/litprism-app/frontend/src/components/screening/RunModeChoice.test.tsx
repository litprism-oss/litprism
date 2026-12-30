import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { RunModeChoice } from '@/components/screening/RunModeChoice'

const render = (props: Partial<Parameters<typeof RunModeChoice>[0]> = {}) =>
  renderToStaticMarkup(
    <RunModeChoice value="live" onChange={() => {}} supported {...props} />,
  )

describe('RunModeChoice', () => {
  it('offers Now and Batch when the server supports batch', () => {
    const html = render()
    expect(html).toContain('Now')
    expect(html).toContain('Batch: cheaper, results within 24 hours')
  })
  it('hides the Batch option (the whole choice) when the model does not support it', () => {
    expect(render({ supported: false })).toBe('')
  })
  it('explains why Batch is off for a strategy that cannot batch', () => {
    const html = render({ unavailableReason: 'Needs two rounds, so it runs now.' })
    expect(html).toContain('Needs two rounds, so it runs now.')
    expect(html).toContain('disabled')
  })
})
