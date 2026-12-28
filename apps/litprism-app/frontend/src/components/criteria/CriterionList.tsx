import { useId, useRef } from 'react'
import { Plus, X } from 'lucide-react'
import { Button } from '@/components/ui/button'

interface CriterionListProps {
  title: string
  prefix: 'I' | 'E'
  items: string[]
  onChange: (items: string[]) => void
  /** Index of an item that is empty after a save attempt. */
  invalidIndex?: number | null
}

/** One column of criteria: id chip, editable text, remove button. */
export function CriterionList({ title, prefix, items, onChange, invalidIndex }: CriterionListProps) {
  const listRef = useRef<HTMLUListElement>(null)
  const headingId = useId()
  const noun = prefix === 'I' ? 'inclusion' : 'exclusion'

  function update(index: number, value: string) {
    onChange(items.map((item, i) => (i === index ? value : item)))
  }

  function add() {
    onChange([...items, ''])
    // Focus the new input once it has rendered.
    requestAnimationFrame(() => {
      const inputs = listRef.current?.querySelectorAll<HTMLInputElement>('input')
      inputs?.[inputs.length - 1]?.focus()
    })
  }

  return (
    <section aria-labelledby={headingId} className="rounded-xl border border-line bg-surface p-4">
      <h2 id={headingId} className="mb-3 text-base font-semibold text-ink">
        {title}
      </h2>
      {items.length === 0 && (
        <p className="mb-3 text-[13px] text-text-2">
          {prefix === 'I'
            ? 'Add at least one. An article must meet every one of these to be included.'
            : 'Optional. An article that meets any of these is excluded.'}
        </p>
      )}
      <ul ref={listRef} className="space-y-2">
        {items.map((item, i) => {
          const errorId = `${headingId}-err-${i}`
          const invalid = invalidIndex === i
          return (
            <li key={i} className="flex items-start gap-2">
              <span
                aria-hidden="true"
                className="mt-2 inline-flex h-6 min-w-8 items-center justify-center rounded-md bg-muted px-1.5 text-xs font-semibold text-text-2 tabular-nums"
              >
                {prefix}
                {i + 1}
              </span>
              <div className="min-w-0 flex-1">
                <input
                  value={item}
                  aria-label={`${prefix === 'I' ? 'Inclusion' : 'Exclusion'} criterion ${prefix}${i + 1}`}
                  aria-invalid={invalid || undefined}
                  aria-describedby={invalid ? errorId : undefined}
                  onChange={(e) => update(i, e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      add()
                    }
                  }}
                  placeholder={
                    prefix === 'I' ? 'e.g. Adults aged 18 or over' : 'e.g. Animal or in-vitro studies'
                  }
                  className="min-h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-sm text-ink outline-none placeholder:text-text-3 focus-visible:ring-2 focus-visible:ring-ring aria-invalid:border-error-line"
                />
                {invalid && (
                  <p id={errorId} className="mt-1 text-xs text-error-fg">
                    Write the criterion, or remove this row.
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => onChange(items.filter((_, idx) => idx !== i))}
                aria-label={`Remove ${noun} criterion ${prefix}${i + 1}`}
                className="inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-md text-text-3 outline-none hover:bg-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </li>
          )
        })}
      </ul>
      <Button type="button" variant="ghost" size="sm" className="mt-3 text-primary" onClick={add}>
        <Plus aria-hidden="true" />
        Add {noun} criterion
      </Button>
    </section>
  )
}
