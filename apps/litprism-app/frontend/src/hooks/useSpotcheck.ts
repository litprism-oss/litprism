import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { SpotcheckVerdictRequest } from '@/lib/types'

export function useSpotcheckSummary(projectId: string) {
  return useQuery({
    queryKey: ['spotcheck', projectId],
    queryFn: () => api.screeningResults.spotcheckSummary(projectId),
    enabled: !!projectId,
  })
}

export function useSpotcheckVerdict(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ articleId, ...body }: SpotcheckVerdictRequest & { articleId: string }) =>
      api.screeningResults.spotcheck(projectId, articleId, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['spotcheck', projectId] })
      qc.invalidateQueries({ queryKey: ['screeningResults', projectId] })
      qc.invalidateQueries({ queryKey: ['prisma', projectId] })
      qc.invalidateQueries({ queryKey: ['activity', projectId] })
    },
  })
}
