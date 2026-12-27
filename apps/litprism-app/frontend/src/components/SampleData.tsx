import { Download } from 'lucide-react'

const FILES = [
  { file: 'records.ris', label: 'Records (.ris)', note: 'Upload this first' },
  { file: 'criteria.json', label: 'Criteria (.json)', note: 'Copy into the Criteria step' },
  { file: 'labels.csv', label: 'Labels (.csv)', note: 'For "Check my labels"' },
  { file: 'records.csv', label: 'Records + labels (.csv)', note: 'For the benchmark' },
]

/** Synthetic practice review, served from /samples, so anyone can try the whole flow. */
export function SampleData() {
  return (
    <section className="rounded-xl border border-line bg-surface p-4">
      <h2 className="mb-1 text-base font-semibold text-ink">
        New to systematic reviews? Try a sample review
      </h2>
      <p className="mb-3 text-text-2">
        150 real records from a published review on Wilson disease therapies (29 relevant), with the
        review authors&apos; decisions. Upload the .ris, screen it with the criteria, then compare
        with the labels. Source and licence (CC-BY 4.0): see the Benchmarks page.
      </p>
      <ul className="flex flex-col gap-2">
        {FILES.map(({ file, label, note }) => (
          <li key={file}>
            <a
              href={`/samples/${file}`}
              download
              className="flex min-h-11 items-center justify-between gap-3 rounded-lg border border-line-strong px-3.5 text-[13px] text-ink hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              <span className="inline-flex items-center gap-2">
                <Download className="size-4" aria-hidden="true" />
                {label}
              </span>
              <span className="text-xs text-text-2">{note}</span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  )
}
