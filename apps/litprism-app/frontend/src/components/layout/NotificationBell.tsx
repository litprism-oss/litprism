import { useState } from 'react'
import { Bell } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useActiveTasks } from '@/hooks/useActiveTasks'
import { RunningTaskContent } from '@/components/layout/RunningTasks'
import { runningLabel } from '@/lib/tasks'
import { useMarkAllRead, useMarkRead, useNotifications } from '@/hooks/useNotifications'
import { badgeLabel, timeAgo } from '@/lib/notifications'
import type { NotificationOut } from '@/lib/types'
import { cn } from '@/lib/utils'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

/** What one notification looks like: dot for unread, title, numbers, how long ago. */
export function NotificationContent({ n }: { n: NotificationOut }) {
  const unread = !n.read_at
  return (
    <>
      <span
        className={cn('mt-1.5 size-2 shrink-0 rounded-full', unread ? 'bg-primary' : 'bg-transparent')}
        aria-label={unread ? 'Unread' : undefined}
      />
      <span className="min-w-0 flex-1">
        <span className={cn('block text-sm text-ink', unread && 'font-semibold')}>{n.title}</span>
        <span className="block text-[13px] text-text-2">{n.body}</span>
        <span className="block text-xs text-text-3">{timeAgo(n.created_at)}</span>
      </span>
    </>
  )
}

/** The bell in the top bar: unread badge and the latest notifications. */
export function NotificationBell({ className }: { className?: string }) {
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const { data } = useNotifications()
  const { tasks } = useActiveTasks(menuOpen)
  const running = tasks.length
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const items = data?.items ?? []
  const unread = data?.unread_count ?? 0

  const open = (n: NotificationOut) => {
    if (!n.read_at) markRead.mutate(n.id)
    navigate(n.link)
  }

  return (
    <DropdownMenu open={menuOpen} onOpenChange={setMenuOpen}>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label={
            [
              unread ? `Notifications, ${unread} unread` : 'Notifications',
              running ? runningLabel(running) : '',
            ]
              .filter(Boolean)
              .join(', ')
          }
          className={cn('relative', className)}
        >
          {running > 0 && (
            <>
              <span
                data-running-ring
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 rounded-full border-2 border-primary/25 border-t-primary motion-safe:animate-spin motion-reduce:hidden"
              />
              <span
                data-running-dot
                aria-hidden="true"
                className="pointer-events-none absolute bottom-1 right-1 size-2 rounded-full bg-primary motion-safe:hidden"
              />
            </>
          )}
          <Bell className="size-5" aria-hidden="true" />
          {unread > 0 && (
            <span className="absolute right-1 top-1 flex min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-semibold leading-4 text-primary-foreground">
              {badgeLabel(unread)}
            </span>
          )}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="max-h-[70vh] w-80 overflow-y-auto">
        {running > 0 && (
          <>
            <DropdownMenuLabel>Running now</DropdownMenuLabel>
            {tasks.map((t) => (
              <DropdownMenuItem
                key={`${t.kind}:${t.run_id ?? t.project_id}`}
                onSelect={() => navigate(t.link)}
                className="cursor-pointer items-start gap-2 whitespace-normal py-2"
              >
                <RunningTaskContent t={t} />
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
          </>
        )}
        <div className="flex items-center justify-between pr-2">
          <DropdownMenuLabel>Notifications</DropdownMenuLabel>
          {unread > 0 && (
            <button
              type="button"
              onClick={() => markAll.mutate()}
              className="cursor-pointer rounded-sm text-xs font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
            >
              Mark all as read
            </button>
          )}
        </div>
        <DropdownMenuSeparator />
        {items.length === 0 ? (
          <p className="px-3 py-4 text-[13px] text-text-2">
            Nothing yet. We&apos;ll tell you here when a long task finishes.
          </p>
        ) : (
          items.map((n) => (
            <DropdownMenuItem
              key={n.id}
              onSelect={() => open(n)}
              className="cursor-pointer items-start gap-2 whitespace-normal py-2"
            >
              <NotificationContent n={n} />
            </DropdownMenuItem>
          ))
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
