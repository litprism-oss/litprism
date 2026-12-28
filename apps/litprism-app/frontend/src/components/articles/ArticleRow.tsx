import { useState } from 'react'
import { ChevronDown, ChevronRight, ExternalLink } from 'lucide-react'
import type { ArticleOut } from '@/lib/types'
import { DecisionBadge } from '@/components/screening/DecisionBadge'
import { ARTICLE_SOURCE_LABELS as SOURCE_LABELS } from '@/lib/search'
import { cn } from '@/lib/utils'

function formatAuthors(authors: ArticleOut['authors']): string {
  if (!authors || authors.length === 0) return ''
  const names = authors.slice(0, 3).map((a) => {
    const fore = a.fore_name ? a.fore_name[0] + ' ' : ''
    return `${fore}${a.last_name}`
  })
  return authors.length > 3 ? names.join(', ') + ' et al.' : names.join(', ')
}

export function ArticleRow({ article }: { article: ArticleOut }) {
  const [expanded, setExpanded] = useState(false)

  const year = article.publication_year ?? (article.pub_date ? article.pub_date.slice(0, 4) : null)
  const meta = [formatAuthors(article.authors), article.journal, year].filter(Boolean).join(' · ')
  const hasAbstract = !!article.abstract?.trim()
  const Chevron = expanded ? ChevronDown : ChevronRight

  return (
    <tr className="border-b border-line align-top last:border-b-0 hover:bg-accent/40">
      <td className="min-w-72 px-4 py-3">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
          className="flex min-h-8 w-full items-start gap-1.5 rounded-sm text-left font-medium text-ink focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <Chevron className="mt-1 size-4 shrink-0 text-text-3" aria-hidden="true" />
          <span>{article.title}</span>
        </button>
        {meta && <p className="mt-0.5 pl-5.5 text-[13px] text-text-2">{meta}</p>}
        <div className="mt-1 flex flex-wrap gap-3 pl-5.5 text-xs">
          {article.pmid && (
            <a
              href={`https://pubmed.ncbi.nlm.nih.gov/${article.pmid}/`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-primary underline-offset-2 hover:underline"
            >
              PMID {article.pmid}
              <ExternalLink className="size-3" aria-hidden="true" />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          )}
          {article.doi && (
            <a
              href={`https://doi.org/${article.doi}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-primary underline-offset-2 hover:underline"
            >
              DOI
              <ExternalLink className="size-3" aria-hidden="true" />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          )}
        </div>
        {expanded && (
          <p
            className={cn(
              'mt-2 ml-5.5 border-t border-line pt-2 text-[13px] leading-relaxed',
              hasAbstract ? 'text-text-2' : 'text-text-3 italic',
            )}
          >
            {hasAbstract ? article.abstract : 'No abstract available.'}
          </p>
        )}
      </td>
      <td className="px-4 py-3">
        <span className="inline-flex rounded-full bg-muted px-2 py-0.5 text-xs whitespace-nowrap text-text-2">
          {SOURCE_LABELS[article.source] ?? article.source}
        </span>
      </td>
      <td className="px-4 py-3">
        <span
          className={cn(
            'inline-flex rounded-full px-2 py-0.5 text-xs whitespace-nowrap',
            hasAbstract ? 'bg-muted text-text-2' : 'bg-uncertain-bg text-uncertain-fg',
          )}
        >
          {hasAbstract ? 'Has abstract' : 'No abstract'}
        </span>
      </td>
      <td className="px-4 py-3">
        {article.decision ? (
          <DecisionBadge decision={article.decision} size="sm" />
        ) : (
          <span className="text-xs text-text-3">Not screened</span>
        )}
      </td>
    </tr>
  )
}
