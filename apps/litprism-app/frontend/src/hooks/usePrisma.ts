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
