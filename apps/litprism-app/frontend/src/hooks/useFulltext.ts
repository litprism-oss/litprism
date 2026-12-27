import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'

/** Full-text retrieval counts; polls while retrieval is still running. */
export function useFulltextStatus(projectId: string, enabled = true) {
  return useQuery({
    queryKey: ['fulltextStatus', projectId],
    queryFn: () => api.fulltext.status(projectId),
    enabled: !!projectId && enabled,
    refetchInterval: (query) => ((query.state.data?.pending ?? 0) > 0 ? 5000 : false),
  })
}

export function useRetrieveFulltext(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.fulltext.trigger(projectId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['fulltextStatus', projectId] }),
  })
}

export function useFulltextEligibility(projectId: string, enabled = true) {
  return useQuery({
    queryKey: ['fulltextEligibility', projectId],
    queryFn: () => api.screening.fulltextEligibility(projectId),
    enabled: !!projectId && enabled,
  })
}
