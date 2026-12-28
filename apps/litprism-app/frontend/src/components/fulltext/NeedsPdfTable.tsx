import { useState } from 'react'
import { toast } from 'sonner'
import { useScreeningResults } from '@/hooks/useScreeningResults'
import { useSetFulltextStatus } from '@/hooks/useFulltext'
import { Button } from '@/components/ui/button'

type View = 'need' | 'not_retrievable'

/** Articles whose full text could not be fetched: mark them not retrievable, or undo that. */
export function NeedsPdfTable({ projectId }: { projectId: string }) {
  const [view, setView] = useState<View>('need')
  const { data } = useScreeningResults(projectId, { fulltext_candidate: true, page: 1, page_size: 200 })
  const setStatus = useSetFulltextStatus(projectId)

  const articles = data?.items ?? []
  const need = articles.filter((a) => a.fulltext_status === 'unavailable' || a.fulltext_status === 'error')
  const gone = articles.filter((a) => a.fulltext_status === 'not_retrievable')
  const rows = view === 'need' ? need : gone
  if (need.length === 0 && gone.length === 0) return null

  function act(articleId: string, status: 'not_retrievable' | 'pending') {
    setStatus.mutate(
      { articleId, status },
      {
        onSuccess: () =>
          toast.success(status === 'not_retrievable' ? 'Marked as not retrievable.' : 'Moved back to the queue.'),
        onError: (e) => toast.error(e.message),
      },
    )
  }

  return (
    <section aria-labelledby="needpdf-h" className="rounded-xl border border-line bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 id="needpdf-h" className="text-base font-semibold text-ink">
          Full texts we could not get
        </h2>
        <div role="group" aria-label="Show" className="flex gap-1">
          {(
            [
              ['need', `Need a PDF (${need.length})`],
              ['not_retrievable', `Not retrievable (${gone.length})`],
            ] as const
          ).map(([v, label]) => (
            <Button key={v} size="sm" variant={view === v ? 'default' : 'outline'} aria-pressed={view === v} onClick={() => setView(v)}>
              {label}
            </Button>
          ))}
        </div>
      </div>
      {rows.length === 0 ? (
        <p className="px-4 py-6 text-center text-[13px] text-text-2">Nothing here.</p>
      ) : (
        <ul className="divide-y divide-line">
          {rows.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <span className="min-w-0 flex-1 basis-60 text-sm text-ink">{a.title}</span>
              {view === 'need' ? (
                <Button size="sm" variant="outline" className="min-h-11" disabled={setStatus.isPending} onClick={() => act(a.id, 'not_retrievable')}>
                  Not retrievable
                </Button>
              ) : (
                <Button size="sm" variant="ghost" className="min-h-11" disabled={setStatus.isPending} onClick={() => act(a.id, 'pending')}>
                  Undo
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      <p className="border-t border-line px-4 py-2 text-xs text-text-3">
        Not retrievable articles are counted in the PRISMA flow as reports not retrieved.
      </p>
    </section>
  )
}
