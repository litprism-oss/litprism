import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ArticleWithResult, ExclusionReason, ScreeningDecision } from '@/lib/types'

export function useScreeningResults(
  projectId: string,
  params?: {
    run_id?: string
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
const MAX_PAGES = 25

/** Every article with its result for one run, fetched page by page, so the Results page can
 *  filter, search and count tabs without more requests. */
export function useAllScreeningResults(projectId: string, runId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['screeningResults', projectId, 'all', runId],
    enabled: !!projectId && enabled,
    queryFn: async (): Promise<ArticleWithResult[]> => {
      const items: ArticleWithResult[] = []
      for (let page = 1; page <= MAX_PAGES; page++) {
        const res = await api.screeningResults.list(projectId, {
          run_id: runId,
          page,
          page_size: PAGE,
        })
        items.push(...res.items)
        if (items.length >= res.total || res.items.length === 0) break
      }
      return items
    },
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
