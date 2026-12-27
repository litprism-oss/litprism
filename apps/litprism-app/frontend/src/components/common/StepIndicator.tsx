import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'

/** Numbered progress through a short form, e.g. the new-review wizard. */
export function StepIndicator({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="mb-6 flex items-center gap-2" aria-label="Steps">
      {steps.map((label, i) => {
        const n = i + 1
        const done = n < current
        const active = n === current
        return (
          <li
            key={label}
            aria-current={active ? 'step' : undefined}
            className="flex items-center gap-2 last:flex-none [&:not(:last-child)]:flex-1"
          >
            <span
              className={cn(
                'flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold',
                done || active ? 'bg-primary text-primary-foreground' : 'bg-muted text-text-2',
              )}
            >
              {done ? <Check className="size-4" aria-hidden="true" /> : n}
            </span>
            <span
              className={cn(
                'text-[13px]',
                active ? 'font-semibold text-ink' : 'text-text-2',
                !active && 'max-sm:sr-only',
              )}
            >
              {label}
              {done && <span className="sr-only"> (done)</span>}
            </span>
            {n < steps.length && (
              <span className={cn('h-px min-w-4 flex-1', done ? 'bg-primary' : 'bg-line')} aria-hidden="true" />
            )}
          </li>
        )
      })}
    </ol>
  )
}
