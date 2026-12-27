import { cn } from '@/lib/utils'
import { Skeleton } from './Skeleton'

const TONES = {
  default: 'text-ink',
  include: 'text-include-fg',
  exclude: 'text-exclude-fg',
  uncertain: 'text-uncertain-fg',
  error: 'text-error-fg',
}

interface StatCardProps {
  label: string
  value?: number | string
  hint?: string
  tone?: keyof typeof TONES
}

export function StatCard({ label, value, hint, tone = 'default' }: StatCardProps) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <p className="mb-1.5 text-xs text-text-2">{label}</p>
      {value === undefined ? (
        <Skeleton className="h-7 w-16" />
      ) : (
        <p className={cn('text-[28px] leading-none font-bold tabular-nums', TONES[tone])}>
          {typeof value === 'number' ? value.toLocaleString() : value}
        </p>
      )}
      {hint && <p className="mt-1.5 text-xs text-text-2">{hint}</p>}
    </div>
  )
}
