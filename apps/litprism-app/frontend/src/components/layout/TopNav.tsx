import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ChevronRight, CircleUser, HelpCircle, Menu, Plus, Triangle } from 'lucide-react'
import { toast } from 'sonner'
import { useUIStore } from '@/store/useUIStore'
import { useProject } from '@/hooks/useProjects'
import { useMe } from '@/hooks/useMe'
import { useIsMobile } from '@/hooks/useIsMobile'
import { supabase } from '@/lib/supabase'
import { cn } from '@/lib/utils'
import { NotificationBell } from '@/components/layout/NotificationBell'
import { NotificationSettingsDialog } from '@/components/layout/NotificationSettingsDialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

const iconButton =
  'inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-md text-text-2 outline-none hover:bg-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-ring'

function ProjectBreadcrumb({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId)
  if (!project) return null
  return (
    <>
      <ChevronRight className="mx-1 size-4 shrink-0 text-line-strong" aria-hidden="true" />
      <Link
        to={`/projects/${projectId}`}
        title={project.name}
        className="min-w-0 truncate rounded-sm text-sm font-medium text-ink no-underline outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
      >
        {project.name}
      </Link>
    </>
  )
}

/** Guests keep their work by linking a Google or GitHub account to the anonymous session. */
function SignInToSave() {
  const link = async (provider: 'google' | 'github') => {
    if (!supabase) return
    const { error } = await supabase.auth.linkIdentity({
      provider,
      options: { redirectTo: window.location.href },
    })
    if (error) toast.error(error.message)
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className="inline-flex min-h-8 cursor-pointer items-center rounded-md px-2 text-sm font-semibold text-primary outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
        >
          Sign in to save
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="font-normal text-text-2">
          Your reviews stay with you when you sign in.
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void link('google')}>Continue with Google</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void link('github')}>Continue with GitHub</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function TopNav() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { guideEnabled, toggleGuide, setMobileNavOpen, setMobileGuideOpen } = useUIStore()
  const isMobile = useIsMobile()
  const { data: me } = useMe()
  const [notifyOpen, setNotifyOpen] = useState(false)

  const projectId = pathname.match(/\/projects\/([^/]+)/)?.[1]
  const isInsideProject = !!projectId && projectId !== 'new'
  const isGuest = me?.is_anonymous ?? false
  const accountName = me?.display_name || me?.email || (isGuest ? 'Guest' : 'Your account')

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-line bg-surface px-3 md:px-5">
      <div className="flex min-w-0 flex-1 items-center">
        {isMobile && isInsideProject && (
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            aria-label="Open project menu"
            className={cn(iconButton, '-ml-1 mr-1')}
          >
            <Menu className="size-5" aria-hidden="true" />
          </button>
        )}
        <Link
          to="/"
          className="flex shrink-0 items-center gap-2 rounded-md text-base font-bold text-ink no-underline outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <Triangle className="size-5 fill-primary text-primary" aria-hidden="true" />
          <span className={cn(isMobile && isInsideProject && 'sr-only')}>LitPrism</span>
        </Link>
        {isInsideProject && <ProjectBreadcrumb projectId={projectId} />}
      </div>

      <div className="flex shrink-0 items-center gap-1 md:gap-2">
        {isGuest && (
          <div className="flex items-center gap-1">
            <span className="hidden text-sm text-text-2 md:inline">Guest session ·</span>
            <SignInToSave />
          </div>
        )}

        <button
          type="button"
          onClick={isMobile ? () => setMobileGuideOpen(true) : toggleGuide}
          aria-label={isMobile ? 'Open methodology guide' : 'Methodology guide'}
          aria-pressed={isMobile ? undefined : guideEnabled}
          className={cn(iconButton, !isMobile && guideEnabled && 'bg-accent text-include-fg')}
        >
          <HelpCircle className="size-5" aria-hidden="true" />
        </button>

        <NotificationBell className={iconButton} />

        {/* The dashboard has no button of its own until Session 17.3 */}
        {!isInsideProject && pathname !== '/projects/new' && (
          <Link
            to="/projects/new"
            className="inline-flex h-9 items-center gap-1 rounded-md bg-primary px-3 text-sm font-semibold whitespace-nowrap text-primary-foreground no-underline outline-none hover:bg-accent-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            <Plus className="size-4" aria-hidden="true" />
            New review
          </Link>
        )}

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button type="button" aria-label="Account menu" className={iconButton}>
              {me?.avatar_url ? (
                <img src={me.avatar_url} alt="" className="size-7 rounded-full" />
              ) : (
                <CircleUser className="size-5" aria-hidden="true" />
              )}
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel className="truncate">{accountName}</DropdownMenuLabel>
            {isGuest && (
              <p className="px-2 pb-1.5 text-xs text-text-3">Guest session: sign in to save</p>
            )}
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => navigate('/projects/new')}>New review</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => navigate('/')}>All reviews</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => navigate('/benchmarks')}>Benchmarks</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => setNotifyOpen(true)}>Notifications</DropdownMenuItem>
            {supabase && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={() => void supabase?.auth.signOut()}>
                  Sign out
                </DropdownMenuItem>
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      <NotificationSettingsDialog open={notifyOpen} onOpenChange={setNotifyOpen} />
    </header>
  )
}
