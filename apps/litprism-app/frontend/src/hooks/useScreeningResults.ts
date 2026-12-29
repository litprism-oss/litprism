import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ArticleWithResult, ExclusionReason, ScreeningDecision } from '@/lib/types'

export function useScreeningResults(
  projectId: string,
  params?: {
    run_id?: string
    criteria_id?: string
    stage?: 'abstract' | 'fulltext'
    decision?: ScreeningDecision
    fulltext_candidate?: boolean
    page?: number
    page_size?: number
  },
  options?: { refetchInterval?: number | false },
) {
  return useQuery({
    queryKey: ['screeningResults', projectId, params],
    queryFn: () => api.screeningResults.list(projectId, params),
    enabled: !!projectId,
    refetchInterval: options?.refetchInterval,
  })
}

const PAGE = 200
/** Runaway guard only (20,000 rows). Below it, every page is fetched; above it the page warns. */
const MAX_PAGES = 100

type ListPage = { items: ArticleWithResult[]; total: number }

/**
 * Fetch pages until `items.length >= total`, so no result is dropped silently. `total` is the
 * server's count; when fewer items came back (the guard, or an empty page) the caller shows a
 * warning instead of pretending the list is complete.
 */
export async function fetchAllResults(
  fetchPage: (page: number, pageSize: number) => Promise<ListPage>,
  pageSize = PAGE,
  maxPages = MAX_PAGES,
): Promise<{ items: ArticleWithResult[]; total: number }> {
  const items: ArticleWithResult[] = []
  let total = 0
  for (let page = 1; page <= maxPages; page++) {
    const res = await fetchPage(page, pageSize)
    total = res.total
    items.push(...res.items)
    if (items.length >= res.total || res.items.length === 0) break
  }
  return { items, total: Math.max(total, items.length) }
}

/** Every article with its result for one run, fetched page by page, so the Results page can
 *  filter, search and count tabs without more requests. */
export function useAllScreeningResults(projectId: string, runId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['screeningResults', projectId, 'all', runId],
    enabled: !!projectId && enabled,
    queryFn: () =>
      fetchAllResults((page, page_size) =>
        api.screeningResults.list(projectId, { run_id: runId, page, page_size }),
      ),
  })
}

export function useOverrideDecision(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      articleId,
      decision,
      note,
      exclusionReason,
      resultId,
    }: {
      articleId: string
      resultId?: string
      decision: ScreeningDecision
      note?: string
      exclusionReason?: ExclusionReason
    }) =>
      api.screeningResults.override(projectId, articleId, {
        decision,
        note,
        exclusion_reason: exclusionReason,
        result_id: resultId,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['screeningResults', projectId] })
      qc.invalidateQueries({ queryKey: ['prisma', projectId] })
    },
  })
}
