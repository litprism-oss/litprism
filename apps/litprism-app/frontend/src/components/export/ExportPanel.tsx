import { useState } from 'react'
import { Copy, Download } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { useMethodsText } from '@/hooks/usePrisma'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface ExportFormat {
  label: string
  description: string
  format: string
  ext: string
}

interface ExportGroup {
  heading: string
  formats: ExportFormat[]
}

const EXPORT_GROUPS: ExportGroup[] = [
  {
    heading: 'References',
    formats: [
      { label: 'RIS', description: 'For Zotero, EndNote and Mendeley.', format: 'ris', ext: 'ris' },
      { label: 'NBIB', description: 'PubMed format.', format: 'nbib', ext: 'nbib' },
      { label: 'CSV', description: 'Opens in Excel, with your decisions.', format: 'csv', ext: 'csv' },
      { label: 'JSON', description: 'For scripts and other tools.', format: 'json', ext: 'json' },
      {
        label: 'ASReview',
        description: 'Include and exclude labels, for active-learning tools.',
        format: 'asreview',
        ext: 'xlsx',
      },
    ],
  },
  {
    heading: 'Reporting',
    formats: [
      {
        label: 'PRISMA-S',
        description: 'Table of every search: strategy, filters, dates and sources (.docx).',
        format: 'prisma-s',
        ext: 'docx',
      },
      {
        label: 'Audit log',
        description:
          'Every screening decision with its model, prompt version, criteria version and who changed it (.csv).',
        format: 'audit-log',
        ext: 'csv',
      },
    ],
  },
]

interface ExportPanelProps {
  projectId: string
  projectName?: string
}

function MethodsTextCard({ projectId }: { projectId: string }) {
  const { data, isLoading, error } = useMethodsText(projectId)

  async function copy() {
    if (!data) return
    try {
      await navigator.clipboard.writeText(data.text)
      toast.success('Methods text copied.')
    } catch {
      toast.error('Could not copy. Select the text and copy it by hand.')
    }
  }

  // Highlight each [PLACEHOLDER] so it is obvious what the author must still fill in.
  const parts = (data?.text ?? '').split(/(\[[^\]]+\])/g)

  return (
    <section className="rounded-xl border border-line bg-surface p-4" aria-labelledby="methods-text-h">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 id="methods-text-h" className="text-base font-semibold text-ink">
          Methods text: how AI was used
        </h2>
        <Button variant="outline" size="sm" onClick={copy} disabled={!data}>
          <Copy aria-hidden="true" /> Copy
        </Button>
      </div>
      {isLoading && <p className="text-[13px] text-text-2">Drafting…</p>}
      {error && <p className="text-[13px] text-text-2">Couldn't draft the methods text. Try again later.</p>}
      {data && (
        <div className="space-y-2 text-[13px] leading-relaxed text-ink" data-testid="methods-text">
          {parts.map((part, i) =>
            data.placeholders.includes(part) ? (
              <mark key={i} className="rounded bg-uncertain-bg px-0.5 font-semibold text-uncertain-fg">
                {part}
              </mark>
            ) : (
              <span key={i} className="whitespace-pre-line">
                {part}
              </span>
            ),
          )}
        </div>
      )}
      <p className="mt-2 text-xs text-text-2">
        Drafted from your project's real settings, in line with RAISE. Fill in anything in brackets.
      </p>
    </section>
  )
}

export function ExportPanel({ projectId, projectName = 'results' }: ExportPanelProps) {
  const [loading, setLoading] = useState<string | null>(null)

  async function handleDownload(format: string, ext: string) {
    if (loading) return
    setLoading(format)
    try {
      const blob = await api.export_.download(projectId, format)
      const slug = (projectName || 'litprism').toLowerCase().replace(/\s+/g, '-')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `litprism-${slug}-${format}.${ext}`
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Download failed. Nothing was changed; try again.')
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      {EXPORT_GROUPS.map((group) => (
        <section key={group.heading} className="rounded-xl border border-line bg-surface p-4">
          <h2 className="mb-2 text-base font-semibold text-ink">{group.heading}</h2>
          <ul className="divide-y divide-line">
            {group.formats.map(({ label, description, format, ext }) => (
              <li key={format} className="flex flex-wrap items-center gap-3 py-2.5">
                <Badge variant="secondary" className="w-20 justify-center">
                  {label}
                </Badge>
                <p className="min-w-0 flex-1 basis-48 text-[13px] text-text-2">{description}</p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleDownload(format, ext)}
                  disabled={loading !== null}
                  aria-label={`Download ${label}`}
                >
                  <Download aria-hidden="true" />
                  {loading === format ? 'Downloading…' : 'Download'}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <MethodsTextCard projectId={projectId} />
    </div>
  )
}
