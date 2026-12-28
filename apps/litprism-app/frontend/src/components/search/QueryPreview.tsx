import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { translateQuery } from '@/lib/utils'

interface QueryPreviewProps {
  canonicalQuery: string | null
  mode: 'pico' | 'freetext'
  /** Translations the server returned with the last estimate, keyed by source. */
  translations?: Record<string, string>
  onEditAsText?: () => void
}

async function copy(label: string, text: string) {
  await navigator.clipboard.writeText(text)
  toast.success(`Copied the ${label} query`)
}

export function QueryPreview({ canonicalQuery, mode, translations, onEditAsText }: QueryPreviewProps) {
  const [tab, setTab] = useState('pubmed')

  const heading = (
    <h2 className="text-base font-semibold text-ink">Query as it will run</h2>
  )

  if (!canonicalQuery) {
    return (
      <section className="rounded-xl border border-line bg-surface p-4">
        {heading}
        <p className="mt-1 text-[13px] text-text-2">
          Add your search terms above and the exact query for each source appears here.
        </p>
      </section>
    )
  }

  const hasFieldTags = /\[(tiab|MeSH|ti|ab|pt|la|au)\]/i.test(canonicalQuery)
  const sources = [
    { key: 'pubmed', label: 'PubMed', query: canonicalQuery },
    { key: 'europepmc', label: 'Europe PMC', query: translations?.europepmc ?? translateQuery(canonicalQuery, 'europepmc') },
    { key: 'semanticscholar', label: 'Semantic Scholar', query: translations?.semanticscholar ?? canonicalQuery },
  ]
  const others = [
    { key: 'scopus', label: 'Scopus', query: translateQuery(canonicalQuery, 'scopus') },
    { key: 'wos', label: 'Web of Science', query: translateQuery(canonicalQuery, 'wos') },
    { key: 'embase', label: 'Embase', query: translateQuery(canonicalQuery, 'embase') },
  ]

  return (
    <section className="rounded-xl border border-line bg-surface p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        {heading}
        {mode === 'pico' && onEditAsText && (
          <Button variant="ghost" size="sm" onClick={onEditAsText}>
            Edit as text
          </Button>
        )}
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="mb-3 h-auto flex-wrap justify-start">
          {sources.map((s) => (
            <TabsTrigger key={s.key} value={s.key} className="min-h-8">
              {s.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {sources.map((s) => (
          <TabsContent key={s.key} value={s.key} className="mt-0">
            <pre className="mb-2 max-h-40 overflow-auto rounded-lg bg-muted p-3 font-mono text-xs break-words whitespace-pre-wrap text-ink">
              {s.query}
            </pre>
            <Button variant="outline" size="sm" onClick={() => void copy(s.label, s.query)}>
              Copy
            </Button>
          </TabsContent>
        ))}
      </Tabs>

      {!hasFieldTags && (
        <p className="mt-3 text-[13px] text-text-2">
          This is a plain-text search. Add field tags like [tiab] or [MeSH] for a more precise query.
        </p>
      )}

      <details className="mt-3 text-[13px]">
        <summary className="min-h-8 cursor-pointer py-1 text-text-2">
          Running this elsewhere? Copy it for Scopus, Web of Science or Embase
        </summary>
        <ul className="mt-2 divide-y divide-line">
          {others.map((o) => (
            <li key={o.key} className="flex items-center gap-3 py-2">
              <span className="w-32 shrink-0 font-semibold text-ink">{o.label}</span>
              <code className="min-w-0 flex-1 truncate font-mono text-xs text-text-2" title={o.query}>
                {o.query}
              </code>
              <Button variant="outline" size="sm" onClick={() => void copy(o.label, o.query)}>
                Copy
                <span className="sr-only"> {o.label} query</span>
              </Button>
            </li>
          ))}
        </ul>
      </details>
    </section>
  )
}
