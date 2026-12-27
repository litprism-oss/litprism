import { useEffect } from 'react'
import { Outlet, useLocation, useParams } from 'react-router-dom'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { TopNav } from '@/components/layout/TopNav'
import { ProjectSidebar } from '@/components/layout/ProjectSidebar'
import { GuidancePanel } from '@/components/layout/GuidancePanel'
import { MobileTabBar } from '@/components/layout/MobileTabBar'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'
import { useIsMobile } from '@/hooks/useIsMobile'
import { useUIStore } from '@/store/useUIStore'
import { cn } from '@/lib/utils'

export function AppLayout() {
  const { sidebarOpen, toggleSidebar, mobileNavOpen, setMobileNavOpen, setMobileGuideOpen } =
    useUIStore()
  const isMobile = useIsMobile()
  const { pathname } = useLocation()
  const { projectId } = useParams<{ projectId: string }>()
  const inProject = !!projectId && projectId !== 'new'

  // Close the slide-over panels whenever the user navigates.
  useEffect(() => {
    setMobileNavOpen(false)
    setMobileGuideOpen(false)
  }, [pathname, setMobileNavOpen, setMobileGuideOpen])

  const content = (
    <div className="mx-auto w-full max-w-[1200px]">
      <Outlet />
    </div>
  )

  if (isMobile) {
    return (
      <div className="flex h-dvh flex-col bg-page">
        <TopNav />
        <main className="flex-1 overflow-y-auto px-4 py-5">{content}</main>
        <MobileTabBar />

        {inProject && (
          <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
            <SheetContent side="left" className="w-[min(300px,85vw)] p-0 pt-10">
              <SheetTitle className="sr-only">Project navigation</SheetTitle>
              <SheetDescription className="sr-only">
                Workflow steps and tools for this review
              </SheetDescription>
              <ProjectSidebar />
            </SheetContent>
          </Sheet>
        )}

        <GuidancePanel />
      </div>
    )
  }

  return (
    <div className="flex h-screen flex-col bg-page">
      <TopNav />
      <div className="relative flex min-h-0 flex-1">
        {inProject && (
          <aside
            className={cn(
              'flex shrink-0 flex-col border-r border-line bg-surface transition-[width] duration-200',
              sidebarOpen ? 'w-[248px]' : 'w-14',
            )}
          >
            <ProjectSidebar collapsed={!sidebarOpen} className="min-h-0 flex-1" />
            <div className={cn('border-t border-line p-2', !sidebarOpen && 'flex justify-center')}>
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
                aria-expanded={sidebarOpen}
                className="inline-flex size-10 cursor-pointer items-center justify-center rounded-md text-text-2 outline-none hover:bg-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-ring"
              >
                {sidebarOpen ? (
                  <PanelLeftClose className="size-4" aria-hidden="true" />
                ) : (
                  <PanelLeftOpen className="size-4" aria-hidden="true" />
                )}
              </button>
            </div>
          </aside>
        )}

        <main className="min-w-0 flex-1 overflow-y-auto px-9 py-7">{content}</main>

        <GuidancePanel />
      </div>
    </div>
  )
}
