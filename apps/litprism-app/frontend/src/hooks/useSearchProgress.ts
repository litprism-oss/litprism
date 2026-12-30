import { useEffect, useRef, useState } from 'react'
import type { ScreeningProgressEvent } from '@/lib/types'
import { getAccessToken } from '@/lib/supabase'
import { useRefreshNotifications } from '@/hooks/useNotifications'

export interface SearchProgressEvent {
  event: 'search_progress' | 'search_complete' | 'search_error' | 'search_source_error'
  source?: string
  fetched?: number
  total?: number
  total_articles?: number
  duplicates_removed?: number
  failed_sources?: Record<string, string>
  message?: string
}

export type ProgressEvent = SearchProgressEvent | ScreeningProgressEvent

export function useSearchProgress(projectId: string | null) {
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const [isConnected, setIsConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const refreshNotifications = useRefreshNotifications()

  useEffect(() => {
    if (!projectId) return
    const WS_URL = import.meta.env.VITE_WS_URL ?? 'ws://localhost:8000'
    const ws = new WebSocket(`${WS_URL}/ws/${projectId}`)
    wsRef.current = ws
    ws.onopen = () => {
      setIsConnected(true)
      // The server expects the access token as the first message when auth is on.
      void getAccessToken().then((token) => {
        if (token && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ token }))
      })
    }
    ws.onclose = () => setIsConnected(false)
    ws.onmessage = (e) => {
      const data = JSON.parse(e.data) as ProgressEvent
      setEvents((prev) => [...prev, data])
      // A finished task has just written a notification; fetch it now instead of in 30 s.
      if (/complete/.test(String(data.event))) void refreshNotifications()
    }
    return () => {
      ws.close()
      setIsConnected(false)
    }
  }, [projectId, refreshNotifications])

  const clearEvents = () => setEvents([])
  return { events, isConnected, clearEvents }
}
