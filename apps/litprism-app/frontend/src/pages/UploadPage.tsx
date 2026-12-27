import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { FileUp } from 'lucide-react'
import { SampleData } from '@/components/SampleData'
import { useUploadDryRun, useUploadFile, useUploads } from '@/hooks/useUpload'
import { useMe } from '@/hooks/useMe'
import { UploadDropzone } from '@/components/upload/UploadDropzone'
import { EMPTY_SOURCE, formatSize, todayISO, type SourceDetails } from '@/lib/upload'
import { UploadCheckCard } from '@/components/upload/UploadCheckCard'
import { UploadHistory } from '@/components/upload/UploadHistory'
import { Banner } from '@/components/common/Banner'
import { EmptyState } from '@/components/common/EmptyState'
import { PageHeader } from '@/components/common/PageHeader'
import { SkeletonTable } from '@/components/common/Skeleton'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { UploadSourceFields } from '@/components/upload/UploadSourceFields'

const GUEST_LIMIT_BYTES = 5 * 1024 * 1024

export function UploadPage() {
  const { projectId = '' } = useParams()
  const [file, setFile] = useState<File | null>(null)
  const [source, setSource] = useState<SourceDetails>({ ...EMPTY_SOURCE, dateSearched: todayISO() })
  const [limitsApplied, setLimitsApplied] = useState('')

  const { data: me } = useMe()
  const dryRun = useUploadDryRun(projectId)
  const uploadFile = useUploadFile(projectId)
  const { data: uploads = [], isLoading: loadingUploads } = useUploads(projectId)

  const missingDetails =
    !source.database.trim() || !source.platform.trim() || !source.dateSearched || !source.searchString.trim()
  const isGuest = me?.is_anonymous ?? false
  const tooBigForGuest = isGuest && !!file && file.size > GUEST_LIMIT_BYTES

  const reset = () => {
    setFile(null)
    dryRun.reset()
    setLimitsApplied('')
    setSource({ ...EMPTY_SOURCE, dateSearched: todayISO() })
  }

  const choose = (f: File) => {
    dryRun.reset()
    setFile(f)
    if (isGuest && f.size > GUEST_LIMIT_BYTES) return
    dryRun.mutate(f, {
      onSuccess: (check) =>
        setSource((prev) => ({ ...prev, database: check.suggested_source ?? prev.database })),
    })
  }

  const handleImport = () => {
    if (!file) return
    const formData = new FormData()
    formData.append('file', file)
    if (source.database.trim()) formData.append('source_label', source.database.trim())
    if (source.platform.trim()) formData.append('platform', source.platform.trim())
    if (source.dateSearched) formData.append('date_searched', source.dateSearched)
    if (source.searchString.trim()) formData.append('search_strategy_used', source.searchString.trim())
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
              <div className="sm:col-span-2">
                <UploadSourceFields idPrefix="upload" value={source} onChange={setSource} />
              </div>
              {missingDetails && (
                <div className="sm:col-span-2">
                  <Banner tone="info" title="Some details are missing">
                    Missing details show as ‘not recorded’ in your PRISMA-S table.
                  </Banner>
                </div>
              )}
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
