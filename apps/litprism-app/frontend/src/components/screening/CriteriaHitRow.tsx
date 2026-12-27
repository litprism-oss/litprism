import { Check, CircleHelp, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { CriteriaAssessment, CriteriaHitOut } from '@/lib/types'

const ASSESSMENT: Record<
  CriteriaAssessment,
  { icon: typeof Check; label: string; className: string }
> = {
  confirmed: { icon: Check, label: 'Met', className: 'text-include-fg' },
  refuted: { icon: X, label: 'Not met', className: 'text-exclude-fg' },
  unassessable: { icon: CircleHelp, label: 'Unclear', className: 'text-uncertain-fg' },
}

/** One criterion with the model's verdict and the quote it relied on. */
export function CriteriaHitRow({ hit }: { hit: CriteriaHitOut }) {
  const { icon: Icon, label, className } = ASSESSMENT[hit.assessment]

  return (
    <li className="flex gap-3 border-b border-line py-3 last:border-b-0">
      <Icon className={cn('mt-0.5 size-4 shrink-0', className)} aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-[13px] text-ink">
          <span className="mr-2 text-xs text-text-2">
            {hit.criterion_type === 'inclusion' ? 'Include if' : 'Exclude if'}
          </span>
          {hit.criterion}
        </p>
        <p className={cn('text-xs font-semibold', className)}>{label}</p>
        {hit.supporting_quote && (
          <blockquote className="mt-1 border-l-2 border-line-strong pl-3 text-[13px] text-text-2 italic">
            “{hit.supporting_quote}”
            {hit.quote_location && (
              <span className="ml-2 text-xs not-italic text-text-3">from the {hit.quote_location}</span>
            )}
          </blockquote>
        )}
        {hit.assessment === 'unassessable' && hit.unassessable_reason && (
          <p className="mt-1 text-[13px] text-uncertain-fg">{hit.unassessable_reason}</p>
        )}
      </div>
    </li>
  )
}
