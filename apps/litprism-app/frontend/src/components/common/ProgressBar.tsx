import { cn } from '@/lib/utils'

const TONES = {
  include: 'fill-primary',
  exclude: 'fill-text-3',
  uncertain: 'fill-uncertain-bar',
}

interface ProgressBarProps {
  /** 0–100. Ignored for drawing when `segments` is given. */
  value: number
  /** Stacked parts, each a percentage of the whole bar. */
  segments?: { tone: keyof typeof TONES; value: number }[]
  label?: string
  className?: string
}

const clamp = (n: number) => Math.min(100, Math.max(0, n || 0))

export function ProgressBar({ value, segments, label = 'Progress', className }: ProgressBarProps) {
  const parts = segments ?? [{ tone: 'include' as const, value }]

  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clamp(value))}
      className={cn('h-2 w-full overflow-hidden rounded-full bg-muted', className)}
    >
      <svg className="block size-full" aria-hidden="true">
        {parts.map((part, i) => {
          const start = parts.slice(0, i).reduce((sum, p) => sum + clamp(p.value), 0)
          return (
            <rect
              key={part.tone}
              x={`${clamp(start)}%`}
              width={`${Math.min(clamp(part.value), 100 - clamp(start))}%`}
              height="100%"
              className={TONES[part.tone]}
            />
          )
        })}
      </svg>
    </div>
  )
}
