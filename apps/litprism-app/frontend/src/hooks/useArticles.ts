import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'

export function useArticles(
  projectId: string,
  params?: {
    source_query_id?: string
    upload_record_id?: string
    enrichment_status?: string
    missing?: string
    view?: string
    q?: string
    source?: string
    year?: number
    page?: number
    page_size?: number
  },
) {
  return useQuery({
    queryKey: ['articles', projectId, params],
    queryFn: () => api.articles.list(projectId, params),
    enabled: !!projectId,
    placeholderData: keepPreviousData,
  })
}

export function useArticleCounts(projectId: string) {
  return useQuery({
    queryKey: ['articleCounts', projectId],
    queryFn: () => api.articles.counts(projectId),
    enabled: !!projectId,
  })
}

export function useDuplicates(projectId: string, page: number, enabled: boolean) {
  return useQuery({
    queryKey: ['duplicates', projectId, page],
    queryFn: () => api.articles.duplicates(projectId, page),
    enabled: !!projectId && enabled,
    placeholderData: keepPreviousData,
  })
}
