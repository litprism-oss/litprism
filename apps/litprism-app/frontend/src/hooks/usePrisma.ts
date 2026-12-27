import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'

/** PRISMA flow counts: identified, duplicates removed, screened, included. */
export function usePrismaCounts(projectId: string) {
  return useQuery({
    queryKey: ['prisma', projectId],
    queryFn: () => api.prisma.counts(projectId),
    enabled: !!projectId,
    refetchInterval: 30_000,
  })
}

/** Methods paragraph on how AI was used, drafted from the project's real settings. */
export function useMethodsText(projectId: string) {
  return useQuery({
    queryKey: ['methodsText', projectId],
    queryFn: () => api.prisma.methodsText(projectId),
    enabled: !!projectId,
  })
}

/** Pre-publish checklist with a fix link for each open item. */
export function useReportReadiness(projectId: string) {
  return useQuery({
    queryKey: ['reportReadiness', projectId],
    queryFn: () => api.prisma.readiness(projectId),
    enabled: !!projectId,
    refetchInterval: 30_000,
  })
}
