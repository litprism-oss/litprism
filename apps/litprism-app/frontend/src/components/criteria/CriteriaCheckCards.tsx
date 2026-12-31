import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { KIND_LABEL, issueKey } from '@/lib/criteriaCheck'
import type { CriteriaIssue } from '@/lib/types'

interface Props {
  issues: CriteriaIssue[]
  /** Omit for a read-only list (benchmarks): the options show, nothing can be saved. */
  onUse?: (issue: CriteriaIssue, rewrite: string) => Promise<void> | void
  disabledReason?: string | null
  saving?: boolean
}

export function CriteriaCheckCards({ issues, onUse, disabledReason, saving }: Props) {
  const [dismissed, setDismissed] = useState<Set<string>>(new Set())
  const [chosen, setChosen] = useState<Record<string, number>>({})
  const shown = issues.filter((i) => !dismissed.has(issueKey(i)))

  if (issues.length === 0) {
    return (
      <p className="text-[13px] text-text-2" role="status">
        No unclear criteria found. Your wording looks clear.
      </p>
    )
  }
  if (shown.length === 0) {
    return (
      <p className="text-[13px] text-text-2" role="status">
        All points handled.
      </p>
    )
  }

  return (
    <ul className="space-y-3">
      {shown.map((issue) => {
        const key = issueKey(issue)
        const pick = chosen[key]
        const option = pick === undefined ? null : issue.options[pick]
        return (
          <li key={key} className="rounded-xl border border-line bg-surface p-4">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span
                className={
                  issue.severity === 'high'
                    ? 'rounded-full bg-uncertain-bg px-2 py-0.5 font-medium text-uncertain-fg'
                    : 'rounded-full bg-muted px-2 py-0.5 text-text-2'
                }
              >
                {issue.severity === 'high' ? 'Likely to change decisions' : 'Minor'}
              </span>
              <span className="text-text-2">{KIND_LABEL[issue.kind]}</span>
            </div>
            <blockquote className="mt-2 border-l-2 border-line-strong pl-3 text-[13px] text-ink">
              {issue.criterion}
            </blockquote>
            <p className="mt-2 text-sm font-medium text-ink">{issue.question}</p>
            <div className="mt-2 flex flex-wrap gap-2" role="group" aria-label="Answers">
              {issue.options.map((o, i) => (
                <Button
                  key={o.label}
                  type="button"
                  size="sm"
                  variant={pick === i ? 'default' : 'outline'}
                  aria-pressed={pick === i}
                  onClick={() => setChosen({ ...chosen, [key]: i })}
                >
                  {o.label}
                </Button>
              ))}
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setDismissed(new Set(dismissed).add(key))}
              >
                Keep as is
              </Button>
            </div>
            {option && (
              <div className="mt-3 space-y-1 text-[13px]">
                <p className="rounded-md bg-error-bg px-2 py-1 text-error-fg line-through">
                  {issue.criterion}
                </p>
                <p className="rounded-md bg-accent-soft px-2 py-1 text-include-fg">{option.rewrite}</p>
                {onUse && (
                  <div className="pt-1">
                    <Button
                      type="button"
                      size="sm"
                      disabled={saving || !!disabledReason}
                      onClick={async () => {
                        await onUse(issue, option.rewrite)
                        setDismissed((d) => new Set(d).add(key))
                      }}
                    >
                      {saving ? 'Saving…' : 'Use this wording'}
                    </Button>
                    {disabledReason && <p className="mt-1 text-xs text-text-2">{disabledReason}</p>}
                  </div>
                )}
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
