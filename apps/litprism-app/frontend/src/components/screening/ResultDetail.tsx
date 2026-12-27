import { useState } from 'react'
import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Banner } from '@/components/common/Banner'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { DecisionBadge } from './DecisionBadge'
import { CriteriaHitRow } from './CriteriaHitRow'
import type { ArticleWithResult, ScreeningDecision } from '@/lib/types'

interface Props {
  article: ArticleWithResult
  pending: boolean
  onDecide: (decision: Exclude<ScreeningDecision, 'error'>, note: string) => void
  /** Phone only: go back to the list. */
  onBack?: () => void
}

/** The evidence for one article and the three decisions. */
export function ResultDetail({ article, pending, onDecide, onBack }: Props) {
  const result = article.screening_result
  const [note, setNote] = useState('')
  if (!result) return null

  const decide = (d: Exclude<ScreeningDecision, 'error'>) => {
    onDecide(d, note.trim())
    setNote('')
  }
  const failed = result.decision === 'error'

  const buttons = (
    <div className="grid grid-cols-3 gap-2">
      <Button className="min-h-11" disabled={pending} onClick={() => decide('include')} aria-keyshortcuts="I">
        Include
      </Button>
      <Button className="min-h-11" variant="outline" disabled={pending} onClick={() => decide('exclude')} aria-keyshortcuts="E">
        Exclude
      </Button>
      <Button className="min-h-11" variant="outline" disabled={pending} onClick={() => decide('uncertain')} aria-keyshortcuts="F">
        Full text
      </Button>
    </div>
  )

  return (
    <article aria-label="Selected article" className="rounded-xl border border-line bg-surface">
      <div className="p-5">
        {onBack && (
          <Button variant="ghost" size="sm" className="-ml-3 mb-2" onClick={onBack}>
            <ArrowLeft aria-hidden="true" />
            Back to the list
          </Button>
        )}
        <h2 className="text-lg leading-snug font-semibold text-ink">{article.title}</h2>
        <p className="mt-1 flex flex-wrap items-center gap-x-3 text-[13px] text-text-2">
          {article.pmid && (
            <a href={`https://pubmed.ncbi.nlm.nih.gov/${article.pmid}/`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary underline">
              PMID {article.pmid}
              <ExternalLink className="size-3" aria-hidden="true" />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          )}
          {article.doi && (
            <a href={`https://doi.org/${article.doi}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary underline">
              DOI
              <ExternalLink className="size-3" aria-hidden="true" />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          )}
          {article.journal && <span>{article.journal}</span>}
          {article.publication_year && <span>{article.publication_year}</span>}
        </p>

        <div className="mt-3 flex items-center gap-2">
          <DecisionBadge decision={result.decision} confidence={failed ? undefined : result.confidence} human_override={result.human_override} />
          {result.human_override && <span className="text-xs text-text-2">Decided by you</span>}
        </div>

        <div className="mt-3">
          <Banner tone={failed ? 'error' : result.decision === 'uncertain' ? 'warning' : 'info'} title={failed ? 'The model could not screen this article' : 'Why the model decided this'}>
            {result.reasoning || 'No reason was recorded.'}
          </Banner>
        </div>

        {result.criteria_hits.length > 0 && (
          <section className="mt-4" aria-labelledby="hits-h">
            <h3 id="hits-h" className="text-xs font-semibold tracking-[0.04em] text-text-2 uppercase">
              Criteria and evidence
            </h3>
            <ul>
              {result.criteria_hits.map((hit, i) => (
                <CriteriaHitRow key={i} hit={hit} />
              ))}
            </ul>
          </section>
        )}

        {article.abstract && (
          <details className="mt-3">
            <summary className="cursor-pointer text-[13px] font-medium text-primary">Read the abstract</summary>
            <p className="mt-2 text-[13px] leading-relaxed text-text-2">{article.abstract}</p>
          </details>
        )}

        {result.human_note && (
          <p className="mt-3 rounded-lg bg-muted px-3 py-2 text-[13px] text-ink">
            <span className="font-semibold">Your note: </span>
            {result.human_note}
          </p>
        )}

        {!failed && (
          <div className="mt-4">
            <label htmlFor="override-note" className="mb-1 block text-[13px] font-medium text-ink">
              Note (optional)
            </label>
            <Textarea id="override-note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} placeholder="Why you decided this. Saved with your decision." />
          </div>
        )}
      </div>

      {!failed && (
        <div className="sticky bottom-0 rounded-b-xl border-t border-line bg-surface p-3">
          {buttons}
          <p className="mt-2 hidden text-xs text-text-3 md:block">
            Keyboard: <kbd>J</kbd>/<kbd>K</kbd> next or previous · <kbd>I</kbd> include · <kbd>E</kbd> exclude · <kbd>F</kbd> send to full text · <kbd>/</kbd> search
          </p>
          <p className="mt-2 text-xs text-text-3">“Full text” keeps it as uncertain so you can read the full paper.</p>
          <p className="mt-2 text-xs text-text-3" data-testid="audit-footer">
            {result.model_used}
            {result.prompt_version ? ` · prompt v${result.prompt_version}` : ''}
            {result.criteria_version ? ` · criteria v${result.criteria_version}` : ''} recorded
          </p>
        </div>
      )}
    </article>
  )
}
