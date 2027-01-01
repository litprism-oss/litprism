import { changedCount, diffLines } from '@/lib/benchmarkCriteria'
import type { BenchmarkCriteria } from '@/lib/types'

interface Props {
  published: BenchmarkCriteria
  used: BenchmarkCriteria
  /** Show unchanged lines too (default: only the changed ones). */
  all?: boolean
}

/** The wording a run used against the published wording; changed lines are marked. */
export function CriteriaDiff({ published, used, all = false }: Props) {
  const lines = diffLines(published, used)
  const shown = all ? lines : lines.filter((l) => l.status !== 'same')
  if (changedCount(lines) === 0) {
    return <p className="text-xs text-text-2">Same as the published wording.</p>
  }
  return (
    <ul className="flex flex-col gap-1 text-xs">
      {shown.map((l, i) => (
        <li
          key={`${l.kind}-${i}-${l.text}`}
          className={
            l.status === 'changed'
              ? 'rounded-md bg-accent-soft px-2 py-1 text-include-fg'
              : l.status === 'removed'
                ? 'rounded-md bg-error-bg px-2 py-1 text-error-fg line-through'
                : 'px-2 py-1 text-text-2'
          }
        >
          <span className="sr-only">
            {l.status === 'changed' ? 'Changed: ' : l.status === 'removed' ? 'Replaced: ' : ''}
          </span>
          <span aria-hidden="true">{l.status === 'changed' ? '+ ' : l.status === 'removed' ? '− ' : '  '}</span>
          {l.kind === 'include' ? 'Include' : 'Exclude'}: {l.text}
        </li>
      ))}
    </ul>
  )
}
