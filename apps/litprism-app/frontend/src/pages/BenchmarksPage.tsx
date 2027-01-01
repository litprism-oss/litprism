import { useState } from 'react'
import { toast } from 'sonner'
import {
  useBenchmarkCompare,
  useBenchmarks,
  useCancelBenchmark,
  useResumeBenchmark,
  useStartBenchmark,
} from '@/hooks/useBenchmarks'
import { paceEstimate } from '@/lib/pacing'
import { isDailyPause, pausedMessage, preRunWarning } from '@/lib/quota'
import {
  STRATEGIES,
  bestBalanceKey,
  REPEAT_OPTIONS,
  estimatedCalls,
  formatDuration,
  formatRange,
  groupByDataset,
  isEscalation,
  rowKey,
  rowLabel,
  sentToStronger,
  strategyName,
} from '@/lib/benchmarkCompare'
import { CriteriaVariantEditor } from '@/components/benchmarks/CriteriaVariantEditor'
import { CriteriaDiff } from '@/components/benchmarks/CriteriaDiff'
import { draftProblem, isPublished, variantFields, variantName } from '@/lib/benchmarkCriteria'
import { useBenchmarkDraftStore } from '@/store/useBenchmarkDraftStore'
import type { BenchmarkCompareRow, BenchmarkCriteria, BenchmarkDatasetOut, BenchmarkStrategy, RunMode } from '@/lib/types'
import { useAiQuota, useMe } from '@/hooks/useMe'
import { useBenchmarkCriteriaCheck } from '@/hooks/useBenchmarks'
import { CriteriaCheckCards } from '@/components/criteria/CriteriaCheckCards'
import { RunModeChoice } from '@/components/screening/RunModeChoice'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { Skeleton } from '@/components/common/Skeleton'
import { ProgressBar } from '@/components/common/ProgressBar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { LeaveNote } from '@/components/common/LeaveNote'
import { StrongerModelField } from '@/components/benchmarks/StrongerModelField'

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
  const resume = useResumeBenchmark()
  const cancel = useCancelBenchmark()
  const [strategy, setStrategy] = useState<BenchmarkStrategy>('baseline')
  const [model, setModel] = useState('')
  const { data: aiQuota } = useAiQuota(model)
  const [stronger, setStronger] = useState('')
  const { data: me } = useMe()
  const [mode, setMode] = useState<RunMode>('live')
  const [repeats, setRepeats] = useState(1)
  const info = STRATEGIES.find((s) => s.value === strategy)!
  const calls = estimatedCalls(ds.records_with_abstract, strategy, repeats)
  const escalating = isEscalation(strategy)
  const strongerModel = stronger.trim() || ds.default_escalation_model || ''
  const run = ds.latest_run
  const criteriaCheck = useBenchmarkCriteriaCheck()
  const draft = useBenchmarkDraftStore((st) => st.drafts[ds.slug])
  const chosenVariant = useBenchmarkDraftStore((st) => st.useVariant[ds.slug] ?? false)
  const setUseVariant = useBenchmarkDraftStore((st) => st.setUseVariant)
  // A variant can be chosen only while it is valid and really differs from the published wording.
  const variantUsable = !!draft && !draftProblem(draft) && !isPublished(draft, ds.criteria)
  const useVariant = chosenVariant && variantUsable
  const running = run?.status === 'pending' || run?.status === 'running'
  const dailyPause = !!run && isDailyPause(run)
  const paced = paceEstimate(calls, aiQuota?.rpm_limit)
  const warning = preRunWarning(calls, aiQuota?.daily_calls_left ?? null)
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
        <div className="mt-2">
          <Button
            type="button"
            variant="link"
            className="h-auto p-0 text-xs"
            disabled={criteriaCheck.isPending}
            onClick={() => criteriaCheck.mutate({ slug: ds.slug }, { onError: (e) => toast.error(e.message) })}
          >
            {criteriaCheck.isPending ? 'Checking…' : 'Check these criteria'}
          </Button>
          {criteriaCheck.data && (
            <div className="mt-2">
              <CriteriaCheckCards issues={criteriaCheck.data.issues} />
            </div>
          )}
        </div>
        <div className="mt-2">
          <CriteriaVariantEditor slug={ds.slug} published={ds.criteria} disabled={running} />
        </div>
      </details>

      {running && run?.mode === 'batch' && (
        <div>
          <p className="text-[13px] text-text-2" role="status">
            {run.batch_submitted_at
              ? `Sent to Google's batch service · submitted ${new Date(run.batch_submitted_at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}${run.batch_checked_at ? ` · last checked ${new Date(run.batch_checked_at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })} (every 5 minutes)` : ''}. Usually a few hours, at most 24 hours.`
              : 'Sending your records to Google…'}
          </p>
          <LeaveNote />
        </div>
      )}

      {running && run && run.mode !== 'batch' && (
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
          <LeaveNote />
        </div>
      )}

      {dailyPause && run && (
        <Banner
          tone="warning"
          title="Paused by the AI's daily limit"
          action={
            <div className="flex gap-2">
              <Button
                className="min-h-11"
                onClick={() => resume.mutate(run.id, { onError: (e) => toast.error(e.message) })}
                disabled={resume.isPending}
              >
                Try now
              </Button>
              <Button
                variant="outline"
                className="min-h-11"
                onClick={() => cancel.mutate(run.id, { onError: (e) => toast.error(e.message) })}
                disabled={cancel.isPending}
              >
                Cancel
              </Button>
            </div>
          }
        >
          {pausedMessage(run.resume_at)} {run.processed} of {run.total} records are done and kept.
        </Banner>
      )}

      {run?.status === 'failed' && (
        <Banner tone="error" title="The last run failed">
          {run.error ?? 'No details were recorded.'} You can run it again.
        </Banner>
      )}

      {m && run?.criteria && (
        <div className="rounded-lg bg-muted p-3">
          <p className="mb-1.5 text-[13px] font-semibold">
            Criteria used: {variantName(run.criteria_label)}
          </p>
          <CriteriaDiff published={ds.criteria} used={run.criteria} />
        </div>
      )}

      {m && (
        <>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(130px,1fr))] gap-2">
            <Metric label="Recall" value={formatRange(m.recall, m.recall_min, m.recall_max, run?.repeats ?? 1)} hint="Of the relevant records, how many the AI kept. Higher is safer." />
            <Metric label="Precision" value={formatRange(m.precision, m.precision_min, m.precision_max, run?.repeats ?? 1)} hint="Of the records the AI kept, how many were really relevant." />
            <Metric label="Work saved" value={formatRange(m.work_saved, m.work_saved_min, m.work_saved_max, run?.repeats ?? 1)} hint="Share of records the AI set aside, so nobody has to read them." />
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
          {run && run.repeats > 1 && run.repeat_metrics && (
            <div>
              <h3 className="mb-1.5 text-[13px] font-semibold">Each pass</h3>
              <table className="w-full max-w-md text-left text-xs">
                <thead className="text-text-2">
                  <tr>
                    <th className="py-1 pr-2 font-medium">Pass</th>
                    <th className="px-2 font-medium">Recall</th>
                    <th className="px-2 font-medium">Precision</th>
                    <th className="px-2 font-medium">Work saved</th>
                    <th className="px-2 font-medium">Errors</th>
                  </tr>
                </thead>
                <tbody>
                  {run.repeat_metrics.map((p, i) => (
                    <tr key={i} className="border-t border-line">
                      <td className="py-1 pr-2">{i + 1}</td>
                      <td className="px-2 tabular-nums">{pct(p.recall)}</td>
                      <td className="px-2 tabular-nums">{pct(p.precision)}</td>
                      <td className="px-2 tabular-nums">{pct(p.work_saved)}</td>
                      <td className="px-2 tabular-nums">{p.errors}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {(m.unstable_records?.length ?? 0) > 0 && (
            <div>
              <h3 className="mb-1.5 text-[13px] font-semibold">Missed in some passes, not others</h3>
              <p className="mb-1 text-xs text-text-2">These records show where the model is unstable.</p>
              <ul className="flex list-disc flex-col gap-1 pl-5 text-xs">
                {m.unstable_records!.map((r) => (
                  <li key={r.title}>
                    <span className="font-semibold">{r.title}</span>
                    <span className="text-text-2"> — missed in {r.missed_in} of {r.passes} passes</span>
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
            {run && `Strategy: ${strategyName(run.strategy)}. `}
            {run?.model_used && `Model: ${run.model_used}. `}
            {run?.escalation_model && `Stronger model: ${run.escalation_model}${run.escalated != null ? ` (asked about ${run.escalated} records)` : ''}. `}
            {run && run.excluded_from_scoring > 0 && `${run.excluded_from_scoring} example records were shown to the AI and left out of the scores.`}
          </p>
        </>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-[13px]">
          <span className="font-semibold">Strategy</span>
          <select
            className="min-h-11 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink"
            value={strategy}
            onChange={(e) => setStrategy(e.target.value as BenchmarkStrategy)}
            disabled={running}
          >
            {STRATEGIES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
          <span className="text-xs text-text-2">{info.blurb}</span>
        </label>
        <label className="flex flex-col gap-1 text-[13px]">
          <span className="font-semibold">Model (optional)</span>
          <Input
            className="min-h-11"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder="The server's default model"
            disabled={running}
          />
          <span className="text-xs text-text-2">Same provider as the default; type another model name.</span>
        </label>
        <StrongerModelField
          strategy={strategy}
          value={stronger}
          onChange={setStronger}
          serverDefault={ds.default_escalation_model}
          disabled={running}
        />
      </div>

      <label className="flex flex-col gap-1 text-[13px] sm:max-w-xs">
        <span className="font-semibold">Repeat</span>
        <select
          className="min-h-11 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink"
          value={mode === 'batch' ? 1 : repeats}
          onChange={(e) => setRepeats(Number(e.target.value))}
          disabled={running || mode === 'batch'}
        >
          {REPEAT_OPTIONS.map((n) => (
            <option key={n} value={n}>
              {n === 1 ? '1 time' : `${n} times`}
            </option>
          ))}
        </select>
        <span className="text-xs text-text-2">
          Repeating shows how much results vary between runs. 3 is a good default for comparing strategies.
          {mode === 'batch' && ' Not available for batch runs.'}
        </span>
      </label>

      <label className="flex flex-col gap-1 text-[13px] sm:max-w-xs">
        <span className="font-semibold">Criteria</span>
        <select
          className="min-h-11 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink"
          value={useVariant ? 'variant' : 'published'}
          onChange={(e) => setUseVariant(ds.slug, e.target.value === 'variant')}
          disabled={running}
        >
          <option value="published">Published</option>
          {variantUsable && <option value="variant">{draft.label.trim() || 'Reworded criteria'}</option>}
        </select>
        <span className="text-xs text-text-2">
          {variantUsable
            ? 'Your reworded criteria from “Source and criteria”. Scores are compared with the same labels.'
            : 'Reword them under “Source and criteria” to try another wording.'}
        </span>
      </label>

      <RunModeChoice
        value={mode}
        onChange={setMode}
        supported={me?.batch_supported ?? false}
        unavailableReason={escalating ? 'Strategies that ask a stronger model run now, not as a batch.' : undefined}
        disabled={running}
      />

      <Button
        className="min-h-11"
        onClick={() =>
          start.mutate(
            {
              slug: ds.slug,
              strategy,
              model: model.trim() || null,
              escalation_model: escalating ? strongerModel || null : null,
              mode: me?.batch_supported && !escalating ? mode : 'live',
              repeats: mode === 'batch' && me?.batch_supported && !escalating ? 1 : repeats,
              ...variantFields(draft, useVariant, ds.criteria),
            },
            { onError: (e) => toast.error(e.message) },
          )
        }
        disabled={running || dailyPause || busy || start.isPending || (escalating && !strongerModel)}
      >
        {running
          ? 'Running…'
          : `Run ${(info.short ?? info.label).toLowerCase()} · about ${calls.toLocaleString()} AI calls${escalating ? ', plus one stronger-model call per unsure record' : ''}`}
      </Button>
      {paced && mode === 'live' && !running && (
        <p className="text-[13px] text-text-2" role="status">
          {paced}
        </p>
      )}
      {warning && mode === 'live' && (
        <p role="status" className="text-xs text-uncertain-fg">
          {warning}
        </p>
      )}
      {escalating && !strongerModel && (
        <p className="text-xs text-text-2">Type a stronger model to run this strategy.</p>
      )}
    </section>
  )
}

function CriteriaCell({ row, published }: { row: BenchmarkCompareRow; published: BenchmarkCriteria | undefined }) {
  if (!row.criteria_label) return <span className="text-text-2">Published</span>
  return (
    <span className="group relative inline-block">
      <span
        tabIndex={0}
        className="cursor-help rounded-full bg-primary/10 px-2 py-0.5 font-semibold text-primary underline decoration-dotted"
      >
        {row.criteria_label}
      </span>
      {row.criteria && published && (
        <span
          role="tooltip"
          className="invisible absolute left-0 top-full z-10 mt-1 w-80 max-w-[80vw] rounded-lg border border-line bg-surface p-2 shadow-lg group-focus-within:visible group-hover:visible"
        >
          <span className="mb-1 block text-xs font-semibold">Changed from the published wording</span>
          <CriteriaDiff published={published} used={row.criteria} />
        </span>
      )}
    </span>
  )
}

function CompareSection({
  anyRunning,
  datasets,
}: {
  anyRunning: boolean
  datasets: BenchmarkDatasetOut[]
}) {
  const { data } = useBenchmarkCompare(anyRunning)
  const [variantsOnly, setVariantsOnly] = useState(false)
  const hasVariants = !!data?.some((r) => r.criteria_label)
  const groups = groupByDataset(variantsOnly ? (data ?? []).filter((r) => r.criteria_label) : (data ?? []))
  if (groups.length === 0) return null
  return (
    <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <div>
        <h2 className="text-base font-semibold">Compare strategies</h2>
        <p className="text-xs text-text-2">
          Recall matters most: a missed study cannot be found again later. &quot;Best balance&quot; is the
          best recall among strategies that set aside at least 30% of the records. For repeated runs the
          scores are mean (min–max) and the lowest recall of any pass is used, to be conservative.
          Nothing is adopted automatically.
        </p>
      </div>
      {hasVariants && (
        <div>
          <Button
            type="button"
            size="sm"
            variant={variantsOnly ? 'default' : 'outline'}
            aria-pressed={variantsOnly}
            onClick={() => setVariantsOnly(!variantsOnly)}
          >
            Variants only
          </Button>
        </div>
      )}
      {groups.map((g) => {
        const published = datasets.find((d) => d.slug === g.slug)?.criteria
        const best = bestBalanceKey(g.rows)
        return (
          <div key={g.slug} className="overflow-x-auto">
            <h3 className="mb-1.5 text-[13px] font-semibold">{g.name}</h3>
            <table className="w-full min-w-[840px] text-left text-xs">
              <thead className="text-text-2">
                <tr>
                  <th className="py-1 pr-2 font-medium">Strategy</th>
                  <th className="px-2 font-medium">Criteria</th>
                  <th className="px-2 font-medium">Recall</th>
                  <th className="px-2 font-medium">Precision</th>
                  <th className="px-2 font-medium">Work saved</th>
                  <th className="px-2 font-medium">Errors</th>
                  <th className="px-2 font-medium">AI calls</th>
                  <th className="px-2 font-medium">Sent to stronger model</th>
                  <th className="px-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {g.rows.map((r) => (
                  <tr key={rowKey(r)} className="border-t border-line">
                    <td className="py-1.5 pr-2">
                      <span className="font-semibold">
                        {rowLabel(r)}
                      </span>
                      {r.repeats <= 1 && <span className="ml-2 text-text-2">1 run</span>}
                      {best === rowKey(r) && (
                        <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 font-semibold text-primary">
                          Best balance
                        </span>
                      )}
                    </td>
                    <td className="px-2">
                      <CriteriaCell row={r} published={published} />
                    </td>
                    <td className="px-2 tabular-nums">{formatRange(r.metrics.recall, r.metrics.recall_min, r.metrics.recall_max, r.repeats)}</td>
                    <td className="px-2 tabular-nums">{formatRange(r.metrics.precision, r.metrics.precision_min, r.metrics.precision_max, r.repeats)}</td>
                    <td className="px-2 tabular-nums">{formatRange(r.metrics.work_saved, r.metrics.work_saved_min, r.metrics.work_saved_max, r.repeats)}</td>
                    <td className="px-2 tabular-nums">{r.metrics.errors}</td>
                    <td className="px-2 tabular-nums">{r.calls.toLocaleString()}</td>
                    <td className="px-2 tabular-nums">{sentToStronger(r)}</td>
                    <td className="px-2 tabular-nums">{formatDuration(r.duration_seconds)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      })}
    </section>
  )
}

export function BenchmarksPage() {
  const { data, isLoading, isError } = useBenchmarks()
  const anyRunning = !!data?.some((d) => ['pending', 'running', 'paused'].includes(d.latest_run?.status ?? ''))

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
      <CompareSection anyRunning={anyRunning} datasets={data ?? []} />
    </div>
  )
}
