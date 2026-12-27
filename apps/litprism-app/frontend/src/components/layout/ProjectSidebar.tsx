import type { ReactElement } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import {
  Check,
  Download,
  History,
  LayoutDashboard,
  Library,
  ListChecks,
  Upload,
  type LucideIcon,
} from 'lucide-react'
import { useProject } from '@/hooks/useProjects'
import { useWorkflow } from '@/hooks/useWorkflow'
import { cn } from '@/lib/utils'
import type { StepKey, StepState, StepStatus } from '@/lib/workflow'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'

/** Extra routes that belong to a step besides its own page. */
const STEP_ROUTES: Record<StepKey, string[]> = {
  protocol: ['/criteria'],
  find: ['/search'],
  screen: ['/screening', '/calibrate'],
  fulltext: ['/fulltext'],
  report: ['/prisma'],
}

interface Tool {
  key: string
  label: string
  path: string
  icon: LucideIcon
  /** False until the page exists (Activity log ships in Session 18.1). */
  ready: boolean
}

const TOOLS: Tool[] = [
  { key: 'articles', label: 'All articles', path: '/articles', icon: Library, ready: true },
  { key: 'upload', label: 'Uploads', path: '/upload', icon: Upload, ready: true },
  { key: 'export', label: 'Export', path: '/export', icon: Download, ready: true },
  { key: 'label-check', label: 'Check my labels', path: '/label-check', icon: ListChecks, ready: true },
  { key: 'activity', label: 'Activity log', path: '/activity', icon: History, ready: false },
]

const itemBase =
  'flex items-center gap-3 rounded-md text-sm no-underline outline-none focus-visible:ring-2 focus-visible:ring-ring'

function itemClass(active: boolean, collapsed: boolean) {
  return cn(
    itemBase,
    collapsed ? 'size-10 justify-center' : 'min-h-9 px-3 py-1.5',
    active ? 'bg-accent font-semibold text-include-fg' : 'text-text-2 hover:bg-muted hover:text-ink',
  )
}

function StatusDot({ status, index }: { status: StepStatus; index: number }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums',
        status === 'done' && 'bg-primary text-primary-foreground',
        status === 'current' && 'border-2 border-primary bg-surface text-primary',
        status === 'todo' && 'border border-line-strong bg-muted text-text-3',
      )}
    >
      {status === 'done' ? <Check className="size-3.5" strokeWidth={3} /> : index + 1}
    </span>
  )
}

const STATUS_TEXT: Record<StepStatus, string> = {
  done: 'done',
  current: 'current step',
  todo: 'to do',
}

/** Wraps a rail item in a tooltip; in the full sidebar it renders the item as is. */
function WithTooltip({
  collapsed,
  label,
  children,
}: {
  collapsed: boolean
  label: string
  children: ReactElement
}) {
  if (!collapsed) return children
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent side="right">{label}</TooltipContent>
    </Tooltip>
  )
}

function StepLink({
  step,
  index,
  active,
  collapsed,
}: {
  step: StepState
  index: number
  active: boolean
  collapsed: boolean
}) {
  return (
    <li>
      <WithTooltip collapsed={collapsed} label={`${step.label} · ${step.detail}`}>
        <Link
          to={step.to}
          aria-current={active ? 'page' : undefined}
          aria-label={collapsed ? `${index + 1}. ${step.label}: ${step.detail}` : undefined}
          className={cn(itemClass(active, collapsed), !collapsed && 'items-start py-2')}
        >
          <StatusDot status={step.status} index={index} />
          {!collapsed && (
            <span className="min-w-0 flex-1">
              <span className="block truncate leading-6">{step.label}</span>
              <span className="block truncate text-xs font-normal text-text-3">
                <span className="sr-only">{STATUS_TEXT[step.status]}: </span>
                {step.detail}
              </span>
              {step.progress !== undefined && (
                <span
                  role="progressbar"
                  aria-label={`${step.label} progress`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={step.progress}
                  className="mt-1.5 block h-1 overflow-hidden rounded-full bg-muted"
                >
                  {/* width is the only dynamic value here */}
                  <span
                    className="block h-full rounded-full bg-primary"
                    style={{ width: `${step.progress}%` }}
                  />
                </span>
              )}
            </span>
          )}
        </Link>
      </WithTooltip>
    </li>
  )
}

function Eyebrow({ children, collapsed }: { children: string; collapsed: boolean }) {
  if (collapsed) return <div className="mx-auto my-2 h-px w-6 bg-line" aria-hidden="true" />
  return (
    <p className="px-3 pt-4 pb-1 text-xs font-semibold tracking-[0.04em] text-text-3 uppercase">
      {children}
    </p>
  )
}

interface ProjectSidebarProps {
  /** Desktop icon rail (56 px) instead of the full 248 px sidebar. */
  collapsed?: boolean
  className?: string
}

export function ProjectSidebar({ collapsed = false, className }: ProjectSidebarProps) {
  const { projectId = '' } = useParams<{ projectId: string }>()
  const { pathname } = useLocation()
  const validProject = !!projectId && projectId !== 'new'
  const { data: project } = useProject(validProject ? projectId : '')
  const { steps } = useWorkflow(validProject ? projectId : '')

  if (!validProject) return null

  const base = `/projects/${projectId}`
  const under = (path: string) => pathname === base + path || pathname.startsWith(`${base}${path}/`)
  const overviewActive = pathname === base || pathname === `${base}/`

  return (
    <TooltipProvider delayDuration={200}>
      <nav
        aria-label="Project"
        className={cn(
          'flex h-full flex-col overflow-y-auto bg-surface py-3',
          collapsed ? 'items-center px-2' : 'px-3',
          className,
        )}
      >
        <ul className={cn('flex flex-col gap-0.5', collapsed && 'items-center')}>
          <li>
            <WithTooltip collapsed={collapsed} label="Overview">
              <Link
                to={base}
                aria-current={overviewActive ? 'page' : undefined}
                aria-label={collapsed ? 'Overview' : undefined}
                className={itemClass(overviewActive, collapsed)}
              >
                <LayoutDashboard className="size-4 shrink-0" aria-hidden="true" />
                {!collapsed && 'Overview'}
              </Link>
            </WithTooltip>
          </li>
        </ul>

        <Eyebrow collapsed={collapsed}>Workflow</Eyebrow>
        <ol className={cn('flex flex-col gap-0.5', collapsed && 'items-center')}>
          {steps
            ? steps.map((step, i) => (
                <StepLink
                  key={step.key}
                  step={step}
                  index={i}
                  collapsed={collapsed}
                  active={STEP_ROUTES[step.key].some(under)}
                />
              ))
            : [0, 1, 2, 3, 4].map((i) => (
                <li
                  key={i}
                  aria-hidden="true"
                  className={cn(
                    'animate-pulse rounded-md bg-muted',
                    collapsed ? 'size-10' : 'my-1 h-10',
                  )}
                />
              ))}
        </ol>

        <div className={cn('my-3 h-px bg-line', collapsed ? 'w-6' : 'mx-3')} aria-hidden="true" />

        <Eyebrow collapsed={collapsed}>Tools</Eyebrow>
        <ul className={cn('flex flex-col gap-0.5', collapsed && 'items-center')}>
          {TOOLS.filter((t) => t.ready).map((tool) => {
            const active = under(tool.path)
            const count =
              tool.key === 'articles' && project ? project.article_count.toLocaleString() : null
            const Icon = tool.icon
            return (
              <li key={tool.key}>
                <WithTooltip
                  collapsed={collapsed}
                  label={count ? `${tool.label} (${count})` : tool.label}
                >
                  <Link
                    to={base + tool.path}
                    aria-current={active ? 'page' : undefined}
                    aria-label={collapsed ? tool.label : undefined}
                    className={itemClass(active, collapsed)}
                  >
                    <Icon className="size-4 shrink-0" aria-hidden="true" />
                    {!collapsed && <span className="min-w-0 flex-1 truncate">{tool.label}</span>}
                    {!collapsed && count && (
                      <span className="text-xs font-normal text-text-3 tabular-nums">{count}</span>
                    )}
                  </Link>
                </WithTooltip>
              </li>
            )
          })}
        </ul>
      </nav>
    </TooltipProvider>
  )
}
