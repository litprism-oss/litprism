import { useState } from 'react'
import { Plus, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { BLOCKS, splitTerms, type PICOTerms } from '@/lib/search'

function Block({
  block,
  terms,
  onChange,
}: {
  block: (typeof BLOCKS)[number]
  terms: string[]
  onChange: (terms: string[]) => void
}) {
  const [draft, setDraft] = useState('')
  const inputId = `block-${block.key}`

  const commit = () => {
    const added = splitTerms(draft).filter((t) => !terms.includes(t))
    if (added.length) onChange([...terms, ...added])
    setDraft('')
  }

  return (
    <section aria-labelledby={`${inputId}-title`} className="rounded-xl border border-line bg-surface p-4">
      <div className="mb-2 flex flex-wrap items-baseline gap-x-2">
        <h3 id={`${inputId}-title`} className="text-sm font-semibold text-ink">
          {block.label}
        </h3>
        {block.optional && <span className="text-xs text-text-3">optional</span>}
        <span className="text-[13px] text-text-2">{block.hint}</span>
      </div>

      {terms.length > 0 && (
        <ul className="mb-2 flex flex-wrap gap-1.5" aria-label={`${block.label} terms`}>
          {terms.map((t) => (
            <li
              key={t}
              className="inline-flex items-center gap-1 rounded-full border border-accent-soft-2 bg-accent-soft py-0.5 pr-1 pl-3 text-[13px] text-include-fg"
            >
              {t}
              <button
                type="button"
                aria-label={`Remove ${t} from ${block.label}`}
                onClick={() => onChange(terms.filter((x) => x !== t))}
                className="inline-flex size-6 items-center justify-center rounded-full hover:bg-accent-soft-2 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="flex gap-2">
        <label htmlFor={inputId} className="sr-only">
          Add a term or synonym to {block.label}
        </label>
        <Input
          id={inputId}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              commit()
            }
          }}
          placeholder={terms.length ? '+ synonym' : `e.g. ${block.example}`}
        />
        <Button type="button" variant="outline" onClick={commit} disabled={!draft.trim()}>
          <Plus aria-hidden="true" />
          Add
        </Button>
      </div>
    </section>
  )
}

interface ConceptBlocksProps {
  terms: PICOTerms
  onChange: (terms: PICOTerms) => void
}

/** One card per concept. Terms inside a block are alternatives (OR); blocks combine with AND. */
export function ConceptBlocks({ terms, onChange }: ConceptBlocksProps) {
  return (
    <div>
      {BLOCKS.map((block, i) => (
        <div key={block.key}>
          {i > 0 && (
            <div className="flex items-center gap-3 py-2" aria-hidden="true">
              <div className="h-px flex-1 bg-line" />
              <span className="rounded-full bg-muted px-2.5 py-0.5 text-xs font-semibold text-text-2">AND</span>
              <div className="h-px flex-1 bg-line" />
            </div>
          )}
          <Block
            block={block}
            terms={terms[block.key]}
            onChange={(next) => onChange({ ...terms, [block.key]: next })}
          />
        </div>
      ))}
    </div>
  )
}
