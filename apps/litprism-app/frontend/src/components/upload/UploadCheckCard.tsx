import type { ReactNode } from 'react'
import { Banner } from '@/components/common/Banner'
import { ProgressBar } from '@/components/common/ProgressBar'
import { Button } from '@/components/ui/button'
import type { UploadDryRunOut } from '@/lib/types'
import { formatSize } from '@/lib/upload'

interface UploadCheckCardProps {
  file: File
  check: UploadDryRunOut
  importing: boolean
  onImport: () => void
  onCancel: () => void
  /** Room for the "Where did this come from?" fields. */
  children?: ReactNode
}

function Coverage({ label, count, total }: { label: string; count: number; total: number }) {
  const pct = total ? (count / total) * 100 : 0
  return (
    <div>
      <div className="mb-1 flex justify-between text-[13px]">
        <span className="text-ink">{label}</span>
        <span className="tabular-nums text-text-2">
          {count.toLocaleString()} of {total.toLocaleString()} ({Math.round(pct)}%)
        </span>
      </div>
      <ProgressBar value={pct} label={`${label} found in records`} />
    </div>
  )
}

/** Result of the dry run: what the file holds, nothing saved yet. */
export function UploadCheckCard({
  file,
  check,
  importing,
  onImport,
  onCancel,
  children,
}: UploadCheckCardProps) {
  const total = check.total_parsed
  const missingAbstracts = total - check.has_abstract

  return (
    <section aria-labelledby="check-heading" className="rounded-xl border border-line bg-surface p-5">
      <p className="text-xs font-semibold tracking-wide text-text-2 uppercase">Checked, not imported yet</p>
      <h2 id="check-heading" className="mt-1 text-lg font-semibold text-ink">
        {file.name}
      </h2>
      <p className="mb-4 text-[13px] text-text-2">
        {formatSize(file.size)} · {total.toLocaleString()} records found
      </p>

      {total === 0 ? (
        <Banner tone="warning" title="We found no records in this file">
          Check that you exported references (not a summary), then choose the file again.
        </Banner>
      ) : (
        <>
          <div className="mb-4 grid gap-3 sm:grid-cols-2">
            <Coverage label="Title" count={check.has_title} total={total} />
            <Coverage label="Abstract" count={check.has_abstract} total={total} />
            <Coverage label="DOI" count={check.has_doi} total={total} />
            <Coverage label="Authors" count={check.has_authors} total={total} />
          </div>

          <div className="mb-4 flex flex-col gap-2">
            {missingAbstracts > 0 && (
              <Banner tone="info" title={`${missingAbstracts.toLocaleString()} records have no abstract`}>
                We will try to fetch them from PubMed, Europe PMC and Semantic Scholar after you
                import. Any we can&apos;t find are kept and checked at full text.
              </Banner>
            )}
            <Banner tone="info" title="Duplicates are linked, not lost">
              Records you already have (same DOI, PubMed ID or a near-identical title) are merged
              on import and listed under &quot;Duplicates merged&quot;.
            </Banner>
          </div>

          {check.sample_titles.length > 0 && (
            <div className="mb-4">
              <p className="mb-1 text-[13px] font-semibold text-ink">First records in the file</p>
              <ul className="list-disc space-y-0.5 pl-5 text-[13px] text-text-2">
                {check.sample_titles.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      {children}

      <div className="mt-5 flex flex-wrap gap-2">
        <Button className="min-h-11" disabled={importing || total === 0} onClick={onImport}>
          {importing ? 'Importing…' : `Import ${total.toLocaleString()} records`}
        </Button>
        <Button variant="ghost" className="min-h-11" disabled={importing} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </section>
  )
}
