import type { NotificationOut } from '@/lib/types'

/** "just now", "5 min ago", "3 h ago", "2 d ago": when a notification arrived. */
export function timeAgo(iso: string, now: Date = new Date()): string {
  const seconds = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 1000))
  if (seconds < 60) return 'just now'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  return `${Math.floor(hours / 24)} d ago`
}

/** The browser tab title: "(2) LitPrism" while something is unread. */
export function tabTitle(unread: number): string {
  return unread > 0 ? `(${unread}) LitPrism` : 'LitPrism'
}

/** "9+" past nine, so the badge never grows wider than the bell. */
export function badgeLabel(unread: number): string {
  return unread > 9 ? '9+' : String(unread)
}

/** Unread items that were not in the previous list: what to toast. Empty on the first load. */
export function newArrivals(previousIds: Set<string> | null, items: NotificationOut[]): NotificationOut[] {
  if (previousIds === null) return []
  return items.filter((n) => !n.read_at && !previousIds.has(n.id))
}
