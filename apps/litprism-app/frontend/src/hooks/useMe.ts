import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'

/** The signed-in user (`GET /me`): guest or member, name and email for the account menu. */
export function useMe() {
  return useQuery({ queryKey: ['me'], queryFn: api.me.get, staleTime: 5 * 60_000 })
}
