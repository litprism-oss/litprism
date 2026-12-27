import { useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { Upload } from 'lucide-react'
import { api } from '@/lib/api'
import type { LabelCheckOut } from '@/lib/types'
import { SampleData } from '@/components/SampleData'
import { PageHeader } from '@/components/common/PageHeader'
import { Banner } from '@/components/common/Banner'
import { StatCard } from '@/components/common/StatCard'
import { Button } from '@/components/ui/button'

const pct = (v: number | null) => (v == null ? 'n/a' : `${(v * 100).toFixed(1)}%`)
const n = (v: number) => v.toLocaleString()

/** Rebuild the 2×2 table from the rates the API returns; null when it can't be known. */
function confusion(r: LabelCheckOut) {
  if (r.recall == null || r.precision == null || r.precision === 0) return null
  const tp = Math.round(r.recall * r.relevant)
  const kept = Math.round(tp / r.precision)
  const fp = kept - tp
  const irrelevant = r.matched - r.relevant
  return { tp, fn: r.missed, fp, tn: Math.max(0, irrelevant - fp) }
}

export function LabelCheckPage() {
  const { projectId = '' } = useParams()
  const input = useRef<HTMLInputElement>(null)
  const [result, setResult] = useState<LabelCheckOut | null>(null)
  const mutation = useMutation({
    mutationFn: (file: File) => api.screening.labelCheck(projectId, file),
    onSuccess: setResult,
  })
  const matrix = result ? confusion(result) : null

  return (
    <div className="max-w-3xl space-y-4">
      <PageHeader
        title="Check my labels"
        description="Upload your own include/exclude decisions to see how many relevant articles the AI would have missed. Nothing is re-screened, so it is instant and costs no credits."
      />

      <section className="rounded-xl border border-line bg-surface p-4">
        <p className="mb-3">
          Columns: <b>title</b> (or <b>doi</b>) and a label column named <b>label</b>,{' '}
          <b>label_included</b>, <b>included</b> or <b>decision</b>. Use 1 / yes / include for
          relevant articles and 0 / no / exclude for the rest.
        </p>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          hidden
          aria-label="Choose a CSV file of your labels"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) mutation.mutate(f)
            e.target.value = ''
          }}
        />
        <Button className="min-h-11" onClick={() => input.current?.click()} disabled={mutation.isPending}>
          <Upload aria-hidden="true" />
          {mutation.isPending ? 'Comparing…' : 'Choose CSV file'}
        </Button>
        {mutation.isError && (
          <div className="mt-3">
            <Banner tone="error" title="Couldn't compare your labels">
              {mutation.error.message} Your screening results were not changed.
            </Banner>
          </div>
        )}
      </section>

      <SampleData />

      {result && (
        <div className="space-y-4" aria-live="polite">
          <p className="text-text-2">
            {n(result.matched)} of {n(result.uploaded)} rows matched a screened article
            {result.unmatched > 0 && ` (${n(result.unmatched)} not found in this review)`}.{' '}
            {n(result.relevant)} are relevant by your labels.
          </p>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard
              label="Sensitivity"
              value={pct(result.recall)}
              hint="Your relevant articles the AI kept (include or uncertain)."
            />
            <StatCard
              label="Specificity"
              value={pct(result.specificity)}
              hint="Your irrelevant articles the AI excluded."
            />
            <StatCard
              label="Precision"
              value={pct(result.precision)}
              hint="Kept articles you also marked relevant."
            />
            <StatCard
              label="Work saved"
              value={pct(result.work_saved)}
              hint="Articles you did not need to read."
            />
          </div>

          {matrix && (
            <section className="rounded-xl border border-line bg-surface p-4">
              <h2 className="mb-2 text-base font-semibold text-ink">Your labels vs the AI</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-[13px] tabular-nums">
                  <thead>
                    <tr className="text-left text-text-2">
                      <th className="py-1.5 pr-3 font-medium" scope="col">
                        <span className="sr-only">Your label</span>
                      </th>
                      <th className="px-3 py-1.5 font-medium" scope="col">AI kept</th>
                      <th className="px-3 py-1.5 font-medium" scope="col">AI excluded</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="border-t border-line">
                      <th className="py-2 pr-3 text-left font-medium" scope="row">Relevant</th>
                      <td className="px-3 py-2">{n(matrix.tp)}</td>
                      <td className="px-3 py-2 font-semibold text-uncertain-fg">{n(matrix.fn)} missed</td>
                    </tr>
                    <tr className="border-t border-line">
                      <th className="py-2 pr-3 text-left font-medium" scope="row">Not relevant</th>
                      <td className="px-3 py-2">{n(matrix.fp)}</td>
                      <td className="px-3 py-2">{n(matrix.tn)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="rounded-xl border border-line bg-surface p-4">
            <h2 className="text-base font-semibold text-ink">
              {result.missed === 0
                ? 'The AI excluded none of your relevant articles'
                : `${n(result.missed)} relevant ${result.missed === 1 ? 'article was' : 'articles were'} excluded by the AI`}
            </h2>
            {result.missed_titles.length > 0 && (
              <ul className="mt-2 list-disc space-y-1 pl-5">
                {result.missed_titles.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            )}
            {result.missed > result.missed_titles.length && (
              <p className="mt-2 text-xs text-text-2">Showing the first {result.missed_titles.length}.</p>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
