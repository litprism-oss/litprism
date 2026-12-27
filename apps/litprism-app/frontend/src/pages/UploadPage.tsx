import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { FileUp } from 'lucide-react'
import { SampleData } from '@/components/SampleData'
import { useUploadDryRun, useUploadFile, useUploads } from '@/hooks/useUpload'
import { useMe } from '@/hooks/useMe'
import { UploadDropzone } from '@/components/upload/UploadDropzone'
import { formatSize } from '@/lib/upload'
import { UploadCheckCard } from '@/components/upload/UploadCheckCard'
import { UploadHistory } from '@/components/upload/UploadHistory'
import { Banner } from '@/components/common/Banner'
import { EmptyState } from '@/components/common/EmptyState'
import { PageHeader } from '@/components/common/PageHeader'
import { SkeletonTable } from '@/components/common/Skeleton'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'

const GUEST_LIMIT_BYTES = 5 * 1024 * 1024

const SOURCE_OPTIONS = [
  'PubMed (web interface)',
  'Scopus',
  'Web of Science',
  'Embase',
  'Cochrane Library',
  'CINAHL',
  'PsycINFO',
  'ClinicalTrials.gov',
  'Manual search',
  'Other',
]

const selectClass =
  'h-10 w-full rounded-md border border-input bg-surface px-3 text-sm text-ink focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

function todayISO() {
  return new Date().toISOString().slice(0, 10)
}

export function UploadPage() {
  const { projectId = '' } = useParams()
  const [file, setFile] = useState<File | null>(null)
  const [sourceLabel, setSourceLabel] = useState(SOURCE_OPTIONS[0])
  const [searchDate, setSearchDate] = useState(todayISO())
  const [searchStrategy, setSearchStrategy] = useState('')
  const [limitsApplied, setLimitsApplied] = useState('')

  const { data: me } = useMe()
  const dryRun = useUploadDryRun(projectId)
  const uploadFile = useUploadFile(projectId)
  const { data: uploads = [], isLoading: loadingUploads } = useUploads(projectId)

  const isGuest = me?.is_anonymous ?? false
  const tooBigForGuest = isGuest && !!file && file.size > GUEST_LIMIT_BYTES

  const reset = () => {
    setFile(null)
    dryRun.reset()
    setSearchStrategy('')
    setLimitsApplied('')
    setSearchDate(todayISO())
  }

  const choose = (f: File) => {
    dryRun.reset()
    setFile(f)
    if (isGuest && f.size > GUEST_LIMIT_BYTES) return
    dryRun.mutate(f)
  }

  const handleImport = () => {
    if (!file) return
    const formData = new FormData()
    formData.append('file', file)
    if (sourceLabel) formData.append('source_label', sourceLabel)
    if (searchDate) formData.append('search_date', searchDate)
    if (searchStrategy.trim()) formData.append('search_strategy_used', searchStrategy.trim())
    if (limitsApplied.trim()) formData.append('limits_applied', limitsApplied.trim())

    uploadFile.mutate(formData, {
      onSuccess: (data) => {
        toast.success(
          `Imported ${data.new_articles.toLocaleString()} new records. ${data.duplicates_found.toLocaleString()} duplicates were merged.`,
        )
        reset()
      },
      onError: (err) => {
        toast.error(`The import failed and nothing was added: ${err instanceof Error ? err.message : 'unknown error'}`)
      },
    })
  }

  return (
    <div className="max-w-3xl">
      <PageHeader
        title="Upload results"
        description="Add references you exported from another database. We check the file first, and nothing is saved until you import."
        back={{ label: 'Back to find articles', to: `/projects/${projectId}/search` }}
      />

      <div className="flex flex-col gap-5">
        {!file && <UploadDropzone onFile={choose} />}

        {file && tooBigForGuest && (
          <Banner
            tone="locked"
            title={`This file is ${formatSize(file.size)}. Guests can upload up to 5 MB`}
            action={
              <button type="button" className="font-semibold underline" onClick={reset}>
                Choose another file
              </button>
            }
          >
            Sign in to upload larger files. Nothing was uploaded.
          </Banner>
        )}

        {file && dryRun.isPending && (
          <div>
            <p role="status" className="mb-2 text-[13px] text-text-2">
              Checking {file.name}…
            </p>
            <SkeletonTable rows={3} />
          </div>
        )}

        {file && dryRun.isError && (
          <Banner
            tone="error"
            title="We couldn't read this file"
            action={
              <button type="button" className="font-semibold underline" onClick={reset}>
                Choose another file
              </button>
            }
          >
            {dryRun.error.message} Nothing was imported. For a CSV, make sure the first row has
            column names such as Title, Abstract, DOI and Authors.
          </Banner>
        )}

        {file && dryRun.data && (
          <UploadCheckCard
            file={file}
            check={dryRun.data}
            importing={uploadFile.isPending}
            onImport={handleImport}
            onCancel={reset}
          >
            <fieldset className="grid gap-3 border-t border-line pt-4 sm:grid-cols-2">
              <legend className="mb-2 text-[13px] font-semibold text-ink">
                Where did this come from?
              </legend>
              <div>
                <Label htmlFor="upload-source" className="mb-1 block text-[13px] text-text-2">
                  Source database
                </Label>
                <select
                  id="upload-source"
                  className={selectClass}
                  value={sourceLabel}
                  onChange={(e) => setSourceLabel(e.target.value)}
                >
                  {SOURCE_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label htmlFor="upload-date" className="mb-1 block text-[13px] text-text-2">
                  Date searched
                </Label>
                <Input
                  id="upload-date"
                  type="date"
                  value={searchDate}
                  onChange={(e) => setSearchDate(e.target.value)}
                />
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="upload-strategy" className="mb-1 block text-[13px] text-text-2">
                  Search string you ran (optional)
                </Label>
                <Textarea
                  id="upload-strategy"
                  value={searchStrategy}
                  onChange={(e) => setSearchStrategy(e.target.value)}
                  placeholder="Paste the query exactly as you ran it"
                  className="min-h-16"
                />
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="upload-limits" className="mb-1 block text-[13px] text-text-2">
                  Limits applied (optional)
                </Label>
                <Textarea
                  id="upload-limits"
                  value={limitsApplied}
                  onChange={(e) => setLimitsApplied(e.target.value)}
                  placeholder="Date, language, document type…"
                  className="min-h-11"
                />
              </div>
            </fieldset>
          </UploadCheckCard>
        )}

        <section aria-labelledby="earlier-uploads">
          <h2 id="earlier-uploads" className="mb-2 text-base font-semibold text-ink">
            Earlier uploads
          </h2>
          {loadingUploads ? (
            <SkeletonTable rows={2} />
          ) : uploads.length === 0 ? (
            <EmptyState
              icon={FileUp}
              title="No uploads yet"
              description={
                <>
                  Files you import appear here. Prefer to search inside LitPrism?{' '}
                  <Link to={`/projects/${projectId}/search`} className="font-semibold text-primary underline">
                    Find articles
                  </Link>
                </>
              }
            />
          ) : (
            <UploadHistory projectId={projectId} uploads={uploads} />
          )}
        </section>

        <SampleData />
      </div>
    </div>
  )
}
