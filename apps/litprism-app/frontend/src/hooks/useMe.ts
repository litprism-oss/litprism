import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'

/** The signed-in user (`GET /me`): guest or member, name and email for the account menu. */
export function useMe() {
  return useQuery({ queryKey: ['me'], queryFn: api.me.get, staleTime: 5 * 60_000 })
}

/**
 * How many AI calls are left today (null when the server doesn't know the daily limit), and the
 * model's requests-per-minute limit (the given model, else the default one).
 */
export function useAiQuota(model?: string) {
  const name = model?.trim() || undefined
  return useQuery({
    queryKey: ['me', 'ai-quota', name ?? null],
    queryFn: () => api.me.aiQuota(name),
    staleTime: 60_000,
  })
}
