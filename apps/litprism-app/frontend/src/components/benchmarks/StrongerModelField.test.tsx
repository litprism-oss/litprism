import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { StrongerModelField } from '@/components/benchmarks/StrongerModelField'
import type { BenchmarkStrategy } from '@/lib/types'

const render = (strategy: BenchmarkStrategy, serverDefault: string | null = null) =>
  renderToStaticMarkup(
    <StrongerModelField strategy={strategy} value="" onChange={() => {}} serverDefault={serverDefault} />,
  )

describe('StrongerModelField', () => {
  it('appears only for the escalation strategies', () => {
    expect(render('escalate')).toContain('Stronger model')
    expect(render('two-pass-escalate')).toContain('Stronger model')
    for (const s of ['baseline', 'two-pass', 'per-criterion', 'few-shot'] as const) {
      expect(render(s)).toBe('')
    }
  })
  it('shows the server default as the placeholder', () => {
    expect(render('escalate', 'gemini-pro')).toContain('placeholder="gemini-pro"')
  })
})
