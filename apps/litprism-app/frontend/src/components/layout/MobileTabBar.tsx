import { Link, useLocation, useParams } from 'react-router-dom'
import { FileText, LayoutDashboard, Library, ListChecks, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

interface Tab {
  key: string
  label: string
  path: string
  icon: LucideIcon
  /** Other routes that light this tab. */
  also?: string[]
}

const TABS: Tab[] = [
  { key: 'overview', label: 'Overview', path: '', icon: LayoutDashboard },
  { key: 'screen', label: 'Screen', path: '/screening', icon: ListChecks, also: ['/calibrate', '/fulltext'] },
  { key: 'articles', label: 'Articles', path: '/articles', icon: Library },
  { key: 'report', label: 'Report', path: '/prisma', icon: FileText, also: ['/export'] },
]

/** Phone navigation. The full workflow and tools are in the menu opened from the header. */
export function MobileTabBar() {
  const { projectId } = useParams<{ projectId: string }>()
  const { pathname } = useLocation()
  if (!projectId || projectId === 'new') return null

  const base = `/projects/${projectId}`
  const under = (path: string) => pathname === base + path || pathname.startsWith(`${base}${path}/`)
  const isActive = (tab: Tab) =>
    tab.path === ''
      ? pathname === base || pathname === `${base}/`
      : [tab.path, ...(tab.also ?? [])].some(under)

  return (
    <nav
      aria-label="Review sections"
      className="grid h-16 shrink-0 grid-cols-4 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)]"
    >
      {TABS.map((tab) => {
        const active = isActive(tab)
        const Icon = tab.icon
        return (
          <Link
            key={tab.key}
            to={base + tab.path}
            aria-current={active ? 'page' : undefined}
            className={cn(
              'flex flex-col items-center justify-center gap-1 text-xs no-underline outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset',
              active ? 'font-semibold text-primary' : 'text-text-2',
            )}
          >
            <Icon className="size-5" aria-hidden="true" />
            {tab.label}
          </Link>
        )
      })}
    </nav>
  )
}
