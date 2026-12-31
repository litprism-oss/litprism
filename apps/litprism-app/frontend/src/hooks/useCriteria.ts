import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { CriteriaCreate } from '@/lib/types'

export function useCriteria(projectId: string) {
  return useQuery({
    queryKey: ['criteria', projectId],
    queryFn: () => api.criteria.get(projectId),
    enabled: !!projectId,
  })
}

export function useCriteriaHistory(projectId: string) {
  return useQuery({
    queryKey: ['criteria', projectId, 'history'],
    queryFn: () => api.criteria.history(projectId),
    enabled: !!projectId,
  })
}

export function useStaleCount(projectId: string) {
  return useQuery({
    queryKey: ['criteria', projectId, 'stale-count'],
    queryFn: () => api.criteria.staleCount(projectId),
    enabled: !!projectId,
    retry: false,
  })
}

/** The stored check of the active criteria; none (404) is a normal answer, not an error. */
export function useCriteriaCheck(projectId: string, activeCriteriaId?: string) {
  return useQuery({
    queryKey: ['criteria', projectId, 'check', activeCriteriaId],
    queryFn: async () => {
      try {
        return await api.criteria.getCheck(projectId)
      } catch {
        return null
      }
    },
    enabled: !!projectId && !!activeCriteriaId,
    retry: false,
  })
}

export function useRunCriteriaCheck(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.criteria.runCheck(projectId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['criteria', projectId, 'check'] }),
  })
}

export function useCreateCriteria(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: CriteriaCreate) =>
      api.criteria.create(projectId, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['criteria', projectId] })
      qc.invalidateQueries({ queryKey: ['projects', projectId] })
    },
  })
}
