import { toast } from 'sonner'
import { useBenchmarks, useStartBenchmark } from '@/hooks/useBenchmarks'
import type { BenchmarkDatasetOut } from '@/lib/types'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { ProgressBar } from '@/components/common/ProgressBar'
import { Button } from '@/components/ui/button'

const pct = (v: number | null | undefined) => (v == null ? 'n/a' : `${(v * 100).toFixed(1)}%`)

function Metric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="rounded-lg bg-muted p-3">
      <p className="text-xs text-text-2">{label}</p>
      <p className="text-[22px] font-bold tabular-nums">{value}</p>
      <p className="text-xs text-text-2">{hint}</p>
    </div>
  )
}

function DatasetCard({ ds, busy }: { ds: BenchmarkDatasetOut; busy: boolean }) {
  const start = useStartBenchmark()
  const run = ds.latest_run
  const running = run?.status === 'pending' || run?.status === 'running'
  const m = run?.status === 'completed' ? run.metrics : null

  return (
    <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <div>
        <h2 className="text-base font-semibold">{ds.name}</h2>
        <p className="text-text-2">{ds.description}</p>
        <p className="mt-1.5 text-xs text-text-2">
          {ds.record_count} real records · {ds.relevant_count} relevant
        </p>
      </div>

      <details>
        <summary className="cursor-pointer text-[13px]">Source and criteria</summary>
        {ds.source && <p className="mt-1.5 text-xs text-text-2">{ds.source}</p>}
        {ds.slug === 'wilson-disease' && (
          <p className="mt-1.5 text-xs">
            <a href="/samples/records.ris" download className="text-primary underline">
              Download the sample files
            </a>{' '}
            <span className="text-text-2">(records, criteria and labels, for another tool)</span>
          </p>
        )}
        <ul className="mt-1.5 list-disc pl-5 text-xs">
          {ds.criteria.inclusion.map((c) => (
            <li key={c}>Include: {c}</li>
          ))}
          {ds.criteria.exclusion.map((c) => (
            <li key={c}>Exclude: {c}</li>
          ))}
        </ul>
      </details>

      {running && run && (
        <div>
          <ProgressBar
            value={run.total ? (run.processed / run.total) * 100 : 0}
            label="Benchmark progress"
          />
          <p className="mt-1.5 text-xs text-text-2" role="status">
            {run.status === 'pending'
              ? 'Waiting for a worker…'
              : `Screening ${run.processed} of ${run.total}…`}
          </p>
        </div>
      )}

      {run?.status === 'failed' && (
        <Banner tone="error" title="The last run failed">
          {run.error ?? 'No details were recorded.'} You can run it again.
        </Banner>
      )}

      {m && (
        <>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(130px,1fr))] gap-2">
            <Metric label="Recall" value={pct(m.recall)} hint="Of the relevant records, how many the AI kept. Higher is safer." />
            <Metric label="Precision" value={pct(m.precision)} hint="Of the records the AI kept, how many were really relevant." />
            <Metric label="Work saved" value={pct(m.work_saved)} hint="Share of records the AI set aside, so nobody has to read them." />
          </div>

          <div className="rounded-lg bg-muted p-3 text-[13px] leading-[1.7]">
            <p className="mb-1 font-semibold">In plain words</p>
            <p>
              The AI kept {m.kept ?? '?'} of {m.n} records for a person to read and set the rest aside.
              {m.relevant > 0 && (
                <> Of the {m.relevant} records the review authors included, it kept {m.relevant - m.missed} and {m.missed === 0 ? 'missed none' : `missed ${m.missed}`}.</>
              )}
              {(m.uncertain ?? 0) > 0 && <> {m.uncertain} were &quot;uncertain&quot; (the abstract did not settle it), which are kept for a person to check.</>}
            </p>
          </div>

          {(m.missed_records?.length ?? 0) > 0 && (
            <div>
              <h3 className="mb-1.5 text-[13px] font-semibold">
                {m.missed === 1 ? 'The relevant record the AI excluded' : `Relevant records the AI excluded (${m.missed})`}
              </h3>
              <ul className="flex list-disc flex-col gap-2 pl-5 text-xs">
                {m.missed_records!.map((r) => (
                  <li key={r.title}>
                    <span className="font-semibold">{r.title}</span>
                    {r.reasoning && <span className="text-text-2"> — AI reason: {r.reasoning}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {m.missed > 0 && !m.missed_records && (
            <p className="text-xs text-text-2">
              {m.missed} relevant record{m.missed === 1 ? ' was' : 's were'} excluded. Run again to see which.
            </p>
          )}
          <p className="text-xs text-text-2">
            {m.errors > 0 && `${m.errors} could not be screened. `}
            {run?.model_used && `Model: ${run.model_used}.`}
          </p>
        </>
      )}

      <Button
        className="min-h-11"
        onClick={() => start.mutate(ds.slug, { onError: (e) => toast.error(e.message) })}
        disabled={running || busy || start.isPending}
      >
        {running ? 'Running…' : run ? 'Run again' : 'Run benchmark'}
      </Button>
    </section>
  )
}

export function BenchmarksPage() {
  const { data, isLoading, isError } = useBenchmarks()
  const anyRunning = !!data?.some((d) => ['pending', 'running'].includes(d.latest_run?.status ?? ''))

  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <PageHeader
        title="Benchmarks"
        description="Pick a published systematic review. LitPrism screens a sample of its real records with the current AI model and compares the result with the review authors' own inclusion decisions. The samples have more relevant records than a real search, so read recall as the main number. One benchmark runs at a time; each uses LLM calls."
      />
      <details className="rounded-xl border border-line bg-surface p-4">
        <summary className="cursor-pointer text-sm font-semibold">How to read the results</summary>
        <div className="mt-2 space-y-2 text-[13px] leading-[1.7]">
          <p>
            <b>Recall</b>: of the papers that belong in the review, how many did the AI keep? 100% means it
            missed none. This matters most, because a paper dropped here is lost. Aim for 95% or more.
          </p>
          <p>
            <b>Precision</b>: of the papers the AI kept, how many really belong? Low precision just means
            extra papers for you to read and discard. It is the cheaper mistake.
          </p>
          <p>
            <b>Work saved</b>: the share of papers the AI set aside, so a person never has to read them.
          </p>
          <p>
            <b>Uncertain</b>: the abstract did not give enough to decide. These count as kept, never as
            excluded. A good result has high recall and a fair amount of work saved.
          </p>
        </div>
      </details>
      {isLoading && <Skeleton className="h-40" />}
      {isError && (
        <Banner tone="error" title="Couldn't load the benchmarks">
          Nothing was changed. Refresh the page to try again.
        </Banner>
      )}
      {data?.map((ds) => (
        <DatasetCard key={ds.slug} ds={ds} busy={anyRunning} />
      ))}
    </div>
  )
}
