import { useCallback, useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { newArrivals, tabTitle } from '@/lib/notifications'
import type { NotificationSettingsIn } from '@/lib/types'

const KEY = ['notifications'] as const

/**
 * The bell's notifications, refreshed every 30 s. A notice that arrives while the app is open
 * shows a toast, and the unread count goes into the browser tab title.
 */
export function useNotifications() {
  const query = useQuery({ queryKey: KEY, queryFn: api.notifications.list, refetchInterval: 30_000 })
  const seen = useRef<Set<string> | null>(null)
  const items = query.data?.items
  const unread = query.data?.unread_count ?? 0

  useEffect(() => {
    if (!items) return
    for (const n of newArrivals(seen.current, items)) toast(n.title, { description: n.body })
    seen.current = new Set(items.map((n) => n.id))
  }, [items])

  useEffect(() => {
    document.title = tabTitle(unread)
    return () => {
      document.title = 'LitPrism'
    }
  }, [unread])

  return query
}

/** Asks for a fresh list now, e.g. when a project WebSocket reports a finished task. */
export function useRefreshNotifications() {
  const qc = useQueryClient()
  return useCallback(() => qc.invalidateQueries({ queryKey: KEY }), [qc])
}

export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.notifications.markRead,
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

export function useMarkAllRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.notifications.readAll,
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

export function useNotificationSettings(enabled = true) {
  return useQuery({
    queryKey: ['notification-settings'],
    queryFn: api.notifications.getSettings,
    enabled,
  })
}

export function useSaveNotificationSettings() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: NotificationSettingsIn) => api.notifications.putSettings(body),
    onSuccess: (data) => qc.setQueryData(['notification-settings'], data),
  })
}

export function useSendTestEmail() {
  return useMutation({ mutationFn: api.notifications.sendTest })
}
