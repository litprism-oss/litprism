import { useState } from 'react'
import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Banner } from '@/components/common/Banner'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { DecisionBadge } from './DecisionBadge'
import { CriteriaHitRow } from './CriteriaHitRow'
import { EXCLUSION_REASONS, reasonLabel } from '@/lib/exclusion'
import type { ArticleWithResult, ExclusionReason, ScreeningDecision } from '@/lib/types'

interface Props {
  article: ArticleWithResult
  pending: boolean
  onDecide: (
    decision: Exclude<ScreeningDecision, 'error'>,
    note: string,
    exclusionReason?: ExclusionReason,
  ) => void
  /** Full-text stage: the reason form is open (Exclude was chosen). Owned by the page so the E key can open it. */
  excluding?: boolean
  onExcludingChange?: (open: boolean) => void
  /** Spot-check mode: confirm the model's exclusion, or move the article to include. */
  onSpotcheck?: (verdict: 'confirmed' | 'overturned', note: string) => void
  /** Phone only: go back to the list. */
  onBack?: () => void
}

/** The evidence for one article and the three decisions. */
export function ResultDetail({ article, pending, onDecide, excluding = false, onExcludingChange, onSpotcheck, onBack }: Props) {
  const result = article.screening_result
  const [note, setNote] = useState('')
  const [reason, setReason] = useState<ExclusionReason | ''>(result?.suggested_reason ?? '')
  if (!result) return null

  const fulltext = result.stage === 'fulltext'
  const suggested = result.suggested_reason
  const decide = (d: Exclude<ScreeningDecision, 'error'>, exclusionReason?: ExclusionReason) => {
    onDecide(d, note.trim(), exclusionReason)
    setNote('')
    onExcludingChange?.(false)
  }
  const failed = result.decision === 'error'

  const spotButtons = onSpotcheck && (
    <div className="grid grid-cols-2 gap-2">
      <Button className="min-h-11" variant="outline" disabled={pending} onClick={() => { onSpotcheck('confirmed', note.trim()); setNote('') }} aria-keyshortcuts="E">
        Confirm exclude
      </Button>
      <Button className="min-h-11" disabled={pending} onClick={() => { onSpotcheck('overturned', note.trim()); setNote('') }} aria-keyshortcuts="I">
        Should be included
      </Button>
    </div>
  )

  const buttons = (
    <div className="grid grid-cols-3 gap-2">
      <Button className="min-h-11" disabled={pending} onClick={() => decide('include')} aria-keyshortcuts="I">
        Include
      </Button>
      <Button className="min-h-11" variant="outline" disabled={pending} onClick={() => (fulltext ? onExcludingChange?.(true) : decide('exclude'))} aria-keyshortcuts="E">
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

        {fulltext && result.exclusion_reason && (
          <p className="mt-3 text-[13px] text-text-2">
            <span className="font-semibold text-ink">Reason for excluding: </span>
            {reasonLabel(result.exclusion_reason)}
          </p>
        )}

        {result.human_note && (
          <p className="mt-3 rounded-lg bg-muted px-3 py-2 text-[13px] text-ink">
            <span className="font-semibold">Your note: </span>
            {result.human_note}
          </p>
        )}

        {!failed && fulltext && excluding && (
          <div className="mt-4 rounded-lg border border-line-strong bg-muted p-3" role="group" aria-labelledby="reason-h">
            <label id="reason-h" htmlFor="exclusion-reason" className="mb-1 block text-[13px] font-medium text-ink">
              Reason for excluding <span className="text-error-fg">(required)</span>
            </label>
            <select
              id="exclusion-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value as ExclusionReason | '')}
              className="min-h-11 w-full rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink"
            >
              <option value="">Choose a reason…</option>
              {EXCLUSION_REASONS.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                  {r.value === suggested ? ' (suggested)' : ''}
                </option>
              ))}
            </select>
            {suggested && (
              <p className="mt-1 text-xs text-text-2">
                Suggested by the model from the first criterion not met. Change it if you disagree.
              </p>
            )}
            <div className="mt-2 flex gap-2">
              <Button className="min-h-11" disabled={pending || !reason} onClick={() => reason && decide('exclude', reason)}>
                Save exclusion
              </Button>
              <Button className="min-h-11" variant="ghost" onClick={() => onExcludingChange?.(false)}>
                Cancel
              </Button>
            </div>
            {reason === 'other' && !note.trim() && (
              <p className="mt-2 text-xs text-text-2">Tip: say what the reason was in the note below.</p>
            )}
          </div>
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
          {spotButtons ?? (fulltext && excluding ? null : buttons)}
          {onSpotcheck && (
            <p className="mt-2 text-xs text-text-3">
              Spot-check: <kbd>E</kbd> confirm the exclusion · <kbd>I</kbd> should be included.
            </p>
          )}
          <p className="mt-2 hidden text-xs text-text-3 md:block">
            Keyboard: <kbd>J</kbd>/<kbd>K</kbd> next or previous · <kbd>I</kbd> include · <kbd>E</kbd> exclude · <kbd>F</kbd> send to full text · <kbd>/</kbd> search
          </p>
          {!onSpotcheck && <p className="mt-2 text-xs text-text-3">“Full text” keeps it as uncertain so you can read the full paper.</p>}
          <p className="mt-2 text-xs text-text-3" data-testid="audit-footer">
            {result.model_used}
            {result.prompt_version ? ` · prompt v${result.prompt_version}` : ''}
            {result.seed !== null && result.seed !== undefined
              ? ` · ${result.temperature === null ? 'default temperature' : `temperature ${result.temperature}`}, seed ${result.seed}`
              : ''}
            {result.criteria_version ? ` · criteria v${result.criteria_version}` : ''} recorded
          </p>
        </div>
      )}
    </article>
  )
}
