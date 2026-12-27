import { cn } from '@/lib/utils'
import type { ScreeningDecision } from '@/lib/types'

const DECISIONS: Record<ScreeningDecision, { label: string; className: string }> = {
  include:   { label: 'Include',   className: 'bg-include-bg text-include-fg' },
  exclude:   { label: 'Exclude',   className: 'bg-exclude-bg text-exclude-fg' },
  uncertain: { label: 'Uncertain', className: 'bg-uncertain-bg text-uncertain-fg' },
  error:     { label: 'Failed',    className: 'bg-error-bg text-error-fg' },
}

interface DecisionBadgeProps {
  decision: ScreeningDecision
  /** 0–1, shown as a percentage when given. */
  confidence?: number
  human_override?: boolean
  size?: 'sm' | 'md'
}

export function DecisionBadge({
  decision,
  confidence,
  human_override = false,
  size = 'md',
}: DecisionBadgeProps) {
  const { label, className } = DECISIONS[decision]

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full font-medium whitespace-nowrap',
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-xs',
        className,
      )}
    >
      {label}
      {confidence !== undefined && (
        <span className="tabular-nums">· {Math.round(confidence * 100)}%</span>
      )}
      {human_override && <span title="Human override">✎</span>}
    </span>
  )
}
