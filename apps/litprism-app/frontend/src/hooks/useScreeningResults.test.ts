import { describe, expect, it, vi } from 'vitest'
import { fetchAllResults } from '@/hooks/useScreeningResults'
import type { ArticleWithResult } from '@/lib/types'

const rows = (from: number, count: number) =>
  Array.from({ length: count }, (_, i) => ({ id: `a${from + i}` }) as ArticleWithResult)

/** A fake server with `total` results, `pageSize` per page. */
const server = (total: number) =>
  vi.fn(async (page: number, pageSize: number) => {
    const start = (page - 1) * pageSize
    return { items: rows(start, Math.max(0, Math.min(pageSize, total - start))), total }
  })

describe('fetchAllResults', () => {
  it('pages past 5,000 results until everything is loaded', async () => {
    const fetchPage = server(5_450)
    const res = await fetchAllResults(fetchPage, 200)
    expect(res.items).toHaveLength(5_450)
    expect(res.total).toBe(5_450)
    expect(fetchPage).toHaveBeenCalledTimes(28) // 27 full pages + 1 partial
  })

  it('stops at once when everything fits on one page', async () => {
    const fetchPage = server(3)
    const res = await fetchAllResults(fetchPage, 200)
    expect(res.items).toHaveLength(3)
    expect(fetchPage).toHaveBeenCalledTimes(1)
  })

  it('reports the real total when the runaway guard stops it early', async () => {
    const res = await fetchAllResults(server(1_000), 100, 4)
    expect(res.items).toHaveLength(400)
    expect(res.total).toBe(1_000) // the page shows "first 400 of 1,000"
  })

  it('does not loop forever on an empty page', async () => {
    const fetchPage = vi.fn(async () => ({ items: [], total: 50 }))
    const res = await fetchAllResults(fetchPage, 200)
    expect(res.items).toHaveLength(0)
    expect(fetchPage).toHaveBeenCalledTimes(1)
  })
})
