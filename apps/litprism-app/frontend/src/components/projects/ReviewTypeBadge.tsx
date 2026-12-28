import { REVIEW_TYPE_LABELS } from '@/lib/reviewTypes'
import type { ReviewType } from '@/lib/types'

export function ReviewTypeBadge({ type }: { type: ReviewType }) {
  return (
    <span className="inline-flex items-center rounded-full bg-accent-soft-2 px-2.5 py-0.5 text-xs font-semibold text-include-fg">
      {REVIEW_TYPE_LABELS[type]}
    </span>
  )
}
