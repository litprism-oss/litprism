import { useLocation } from 'react-router-dom'
import { ExternalLink, X } from 'lucide-react'
import { useUIStore } from '@/store/useUIStore'
import { GUIDE_CONTENT, type GuideEntry } from '@/lib/guideContent'
import { useIsMobile } from '@/hooks/useIsMobile'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'

function routeToKey(pathname: string): string {
  if (pathname.includes('/criteria')) return 'criteria'
  if (pathname.includes('/search')) return 'search'
  if (pathname.includes('/upload')) return 'upload'
  if (pathname.includes('/articles')) return 'articles'
  if (pathname.includes('/screening/results')) return 'screening/results'
  if (pathname.includes('/screening')) return 'screening'
  if (pathname.includes('/fulltext')) return 'fulltext'
  if (pathname.includes('/export')) return 'export'
  if (pathname.includes('/prisma')) return 'prisma'
  return 'overview'
}

function GuideBody({ content }: { content: GuideEntry }) {
  return (
    <>
      {content.sections.map((s) => (
        <section key={s.heading} className="border-t border-line pt-3 first:border-t-0 first:pt-0">
          <h3 className="text-sm font-semibold text-ink">{s.heading}</h3>
          <p className="mt-1 text-[13px] leading-relaxed text-text-2">{s.body}</p>
        </section>
      ))}
      {content.links?.map((l) => (
        <a
          key={l.url}
          href={l.url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 rounded-sm text-[13px] font-medium text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          {l.label}
          <ExternalLink className="size-3.5" aria-hidden="true" />
        </a>
      ))}
    </>
  )
}

const eyebrow = 'text-xs font-semibold tracking-[0.04em] text-text-3 uppercase'

export function GuidancePanel() {
  const { guideEnabled, setGuideEnabled, mobileGuideOpen, setMobileGuideOpen } = useUIStore()
  const { pathname } = useLocation()
  const isMobile = useIsMobile()

  const content = GUIDE_CONTENT[routeToKey(pathname)]
  if (!content) return null

  // Phone: a slide-over opened from the header's Guide button.
  if (isMobile) {
    return (
      <Sheet open={mobileGuideOpen} onOpenChange={setMobileGuideOpen}>
        <SheetContent side="right" className="flex w-[min(340px,92vw)] flex-col gap-3 overflow-y-auto">
          <p className={eyebrow}>Methodology guide</p>
          <SheetTitle className="text-base font-semibold text-ink">{content.title}</SheetTitle>
          <SheetDescription className="sr-only">
            How this step fits a systematic review
          </SheetDescription>
          <GuideBody content={content} />
        </SheetContent>
      </Sheet>
    )
  }

  // Desktop: a side panel toggled by the header's Guide button.
  if (!guideEnabled) return null
  return (
    <aside
      aria-label="Methodology guide"
      className="flex w-[280px] shrink-0 flex-col gap-3 overflow-y-auto border-l border-line bg-surface px-5 py-6"
    >
      <div className="flex items-center justify-between">
        <p className={eyebrow}>Methodology guide</p>
        <button
          type="button"
          onClick={() => setGuideEnabled(false)}
          aria-label="Close guide"
          className="-mr-2 inline-flex size-8 cursor-pointer items-center justify-center rounded-md text-text-2 outline-none hover:bg-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-ring"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </div>
      <h2 className="text-base font-semibold text-ink">{content.title}</h2>
      <GuideBody content={content} />
    </aside>
  )
}
