import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CircleCheck, Circle, Download, Printer } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { cn, formatCount } from '@/lib/utils'
import { reasonLabel, sortedReasons } from '@/lib/exclusion'
import type { PRISMAFlowCounts } from '@/lib/types'
import { usePrismaCounts } from '@/hooks/usePrisma'
import { useFulltextStatus } from '@/hooks/useFulltext'
import { useStaleCount } from '@/hooks/useCriteria'
import { useSpotcheckSummary } from '@/hooks/useSpotcheck'
import { pct } from '@/lib/spotcheck'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { Button } from '@/components/ui/button'

function FlowBox({
  label,
  count,
  sub,
  tone = 'main',
}: {
  label: string
  count: number | null
  sub?: string
  tone?: 'main' | 'side' | 'final' | 'pending'
}) {
  return (
    <div
      className={cn(
        'rounded-lg border px-3 py-2.5',
        tone === 'main' && 'border-primary/40 bg-accent-soft',
        tone === 'final' && 'border-primary bg-accent-soft-2',
        tone === 'side' && 'border-line-strong bg-surface',
        tone === 'pending' && 'border-dashed border-line-strong bg-muted',
      )}
    >
      <p className="text-xs text-text-2">{label}</p>
      <p className="text-lg font-bold text-ink tabular-nums">
        {count === null ? 'n = –' : `n = ${formatCount(count)}`}
      </p>
      {sub && <p className="text-xs text-text-2">{sub}</p>}
    </div>
  )
}

const Arrow = () => (
  <div className="flex justify-center py-1 text-text-3 md:justify-start md:pl-10" aria-hidden="true">
    ↓
  </div>
)

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-surface p-4">
      <h2 className="mb-3 text-xs font-semibold tracking-[0.04em] text-text-2 uppercase">{title}</h2>
      {children}
    </section>
  )
}

function Row({ main, side }: { main: ReactNode; side?: ReactNode }) {
  return (
    <div className="grid items-start gap-3 md:grid-cols-[1fr_1fr]">
      {main}
      {side ?? <div />}
    </div>
  )
}

function Diagram({ counts }: { counts: PRISMAFlowCounts }) {
  const identified = counts.db_records + counts.other_records
  const pending = counts.fulltext_assessed === null
  const reasons = sortedReasons(counts.fulltext_excluded_by_reason ?? {})

  return (
    <div className="flex flex-col gap-3" id="prisma-diagram">
      <Section title="Identification">
        <Row
          main={
            <FlowBox
              label="Records identified"
              count={identified}
              sub={`${formatCount(counts.db_records)} from databases · ${formatCount(counts.other_records)} from uploads`}
            />
          }
          side={<FlowBox tone="side" label="Duplicates removed" count={counts.duplicates_removed} />}
        />
      </Section>
      <Section title="Screening">
        <Row
          main={<FlowBox label="Records screened" count={counts.records_screened} sub="Titles and abstracts" />}
          side={
            <FlowBox
              tone="side"
              label="Records excluded"
              count={counts.excluded_screening}
              sub={`${formatCount(counts.uncertain)} uncertain ones are kept for full text`}
            />
          }
        />
        <Arrow />
        <Row
          main={
            <FlowBox
              tone={counts.reports_sought > 0 ? 'main' : 'pending'}
              label="Reports sought for retrieval"
              count={counts.reports_sought > 0 ? counts.reports_sought : null}
              sub={counts.reports_sought > 0 ? 'Articles sent to full-text review' : 'Appears once articles go to full text'}
            />
          }
          side={
            <FlowBox
              tone={counts.reports_sought > 0 ? 'side' : 'pending'}
              label="Reports not retrieved"
              count={counts.reports_sought > 0 ? counts.reports_not_retrieved : null}
            />
          }
        />
        <Arrow />
        <Row
          main={
            <FlowBox
              tone={pending ? 'pending' : 'main'}
              label="Assessed at full text"
              count={counts.fulltext_assessed}
              sub={pending ? 'Appears once full texts are screened' : undefined}
            />
          }
          side={
            <FlowBox
              tone={pending ? 'pending' : 'side'}
              label="Reports excluded"
              count={counts.fulltext_excluded}
              sub={pending ? undefined : 'With a reason each, listed below'}
            />
          }
        />
      </Section>
      {reasons.length > 0 && (
        <Section title="Reports excluded, with reasons">
          <ul className="divide-y divide-line text-[13px]" data-testid="prisma-reasons">
            {reasons.map(([key, n]) => (
              <li key={key} className="flex justify-between gap-2 py-1.5">
                <span className="text-ink">{reasonLabel(key)}</span>
                <span className="font-semibold text-ink tabular-nums">n = {formatCount(n)}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title="Included">
        <FlowBox tone="final" label="Studies included in review" count={counts.studies_included} />
      </Section>
    </div>
  )
}

function Check({ ok, children }: { ok: boolean | undefined; children: ReactNode }) {
  const Icon = ok ? CircleCheck : Circle
  return (
    <li className="flex items-start gap-2 text-[13px]">
      <Icon
        className={cn('mt-0.5 size-4 shrink-0', ok ? 'text-primary' : 'text-text-3')}
        aria-hidden="true"
      />
      <span className="text-ink">
        <span className="sr-only">{ok ? 'Done: ' : 'To do: '}</span>
        {children}
      </span>
    </li>
  )
}

export function PRISMAPage() {
  const { projectId = '' } = useParams()
  const base = `/projects/${projectId}`
  const { data: counts, isLoading, error, refetch } = usePrismaCounts(projectId)
  const { data: fulltext } = useFulltextStatus(projectId)
  const { data: stale } = useStaleCount(projectId)
  const { data: spot } = useSpotcheckSummary(projectId)

  async function downloadPrismaS() {
    try {
      const blob = await api.export_.download(projectId, 'prisma-s')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'prisma-s.docx'
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Download failed. Try again.')
    }
  }

  return (
    <div>
      <PageHeader
        title="PRISMA flow"
        description="The PRISMA 2020 flow diagram for your review. It updates as you search, upload and screen."
        actions={
          <>
            <Button variant="outline" onClick={() => window.print()}>
              <Printer aria-hidden="true" /> Print or save as PDF
            </Button>
            <Button variant="outline" onClick={downloadPrismaS}>
              <Download aria-hidden="true" /> PRISMA-S table (.docx)
            </Button>
          </>
        }
      />

      {isLoading && (
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-28" />
          <Skeleton className="h-40" />
          <Skeleton className="h-20" />
        </div>
      )}

      {error && (
        <Banner
          tone="error"
          title="Couldn't load the flow counts"
          action={
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Try again
            </Button>
          }
        >
          Nothing was lost. Check your connection and try again.
        </Banner>
      )}

      {spot?.advice === 'expand_sample' && (
        <div className="mb-4">
          <Banner
            tone="warning"
            title="Check more of the model's excludes"
            action={
              <Button asChild size="sm" variant="outline">
                <Link to={`${base}/screening/results?tab=exclude`}>Open excludes</Link>
              </Button>
            }
          >
            {pct(spot.estimated_miss_rate)} of the {formatCount(spot.checked)} spot-checked excludes were
            wrong (95 % interval {pct(spot.ci_low)} to {pct(spot.ci_high)}). That is high enough to
            suggest checking a larger sample.
          </Banner>
        </div>
      )}

      {counts && (
        <div className="grid items-start gap-4 lg:grid-cols-[1fr_300px]">
          <Diagram counts={counts} />
          <aside className="rounded-xl border border-line bg-surface p-4">
            <h2 className="mb-3 text-base font-semibold text-ink">Before you publish</h2>
            <ul className="flex flex-col gap-2.5">
              <Check ok={counts.uncertain === 0 && counts.records_screened > 0}>
                Every uncertain article has your decision
                {counts.uncertain > 0 && (
                  <>
                    {' '}
                    (<Link className="text-primary underline" to={`${base}/screening/results`}>
                      {formatCount(counts.uncertain)} left
                    </Link>
                    )
                  </>
                )}
              </Check>
              <Check ok={fulltext ? fulltext.pending === 0 && fulltext.total > 0 : undefined}>
                Full texts retrieved
                {fulltext && fulltext.unavailable > 0 && (
                  <> ({formatCount(fulltext.unavailable)} need a PDF from you)</>
                )}
              </Check>
              {spot?.enabled && spot.sample_size > 0 && (
                <Check ok={spot.checked >= spot.sample_size}>
                  Spot-check of excludes done ({formatCount(spot.checked)} of {formatCount(spot.sample_size)})
                  {spot.checked < spot.sample_size && (
                    <>
                      {' '}
                      (<Link className="text-primary underline" to={`${base}/screening/results?tab=spotcheck`}>
                        continue
                      </Link>
                      )
                    </>
                  )}
                </Check>
              )}
              <Check ok={stale ? stale.stale_results === 0 : undefined}>
                No results out of date with your criteria
                {stale && stale.stale_results > 0 && <> ({formatCount(stale.stale_results)} to re-screen)</>}
              </Check>
            </ul>
          </aside>
        </div>
      )}
    </div>
  )
}
