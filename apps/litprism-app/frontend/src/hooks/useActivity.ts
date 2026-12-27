import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ActivityFilter } from '@/lib/types'

/** Project history, newest first, loaded a page at a time. */
export function useActivity(projectId: string, kind: ActivityFilter = 'all') {
  return useInfiniteQuery({
    queryKey: ['activity', projectId, kind],
    queryFn: ({ pageParam }) => api.activity.list(projectId, { kind, before: pageParam, limit: 50 }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_before,
    enabled: !!projectId,
  })
}

/** The few latest events, for the overview card. */
export function useRecentActivity(projectId: string, limit = 4) {
  return useQuery({
    queryKey: ['activity', projectId, 'recent', limit],
    queryFn: () => api.activity.list(projectId, { limit }),
    enabled: !!projectId,
  })
}
