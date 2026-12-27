import { useId, useState } from 'react'
import { Plus, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

export interface SearchFilters {
  date_from?: string
  date_to?: string
  languages?: string[]
  pub_types?: string[]
  species?: string[]
}

interface FilterPanelProps {
  filters: SearchFilters
  onChange: (filters: SearchFilters) => void
}

type TagField = 'languages' | 'pub_types' | 'species'

const SUGGESTED_LANGUAGES = ['English', 'French', 'German', 'Spanish', 'Chinese']
const SUGGESTED_PUB_TYPES = [
  'Clinical Trial',
  'Randomized Controlled Trial',
  'Review',
  'Systematic Review',
  'Meta-Analysis',
  'Observational Study',
]
const SUGGESTED_SPECIES = ['Human', 'Animal']

function TagField({
  label,
  note,
  tags,
  suggestions,
  onChange,
}: {
  label: string
  note?: string
  tags: string[]
  suggestions: string[]
  onChange: (tags: string[]) => void
}) {
  const id = useId()
  const [draft, setDraft] = useState('')

  const commit = (value: string) => {
    const v = value.trim()
    if (v && !tags.includes(v)) onChange([...tags, v])
    setDraft('')
  }

  return (
    <div>
      <Label htmlFor={id} className="mb-1 block text-[13px] text-text-2">
        {label}
        {note && <span className="ml-1 text-xs text-text-3">{note}</span>}
      </Label>
      {tags.length > 0 && (
        <ul className="mb-1.5 flex flex-wrap gap-1.5">
          {tags.map((t) => (
            <li
              key={t}
              className="inline-flex items-center gap-1 rounded-full border border-line-strong bg-muted py-0.5 pr-1 pl-3 text-[13px] text-ink"
            >
              {t}
              <button
                type="button"
                aria-label={`Remove ${t} from ${label}`}
                onClick={() => onChange(tags.filter((x) => x !== t))}
                className="inline-flex size-6 items-center justify-center rounded-full hover:bg-line focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <Input
          id={id}
          list={`${id}-options`}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              commit(draft)
            }
          }}
          placeholder="Type or pick one"
        />
        <datalist id={`${id}-options`}>
          {suggestions
            .filter((s) => !tags.includes(s))
            .map((s) => (
              <option key={s} value={s} />
            ))}
        </datalist>
        <Button type="button" variant="outline" disabled={!draft.trim()} onClick={() => commit(draft)}>
          <Plus aria-hidden="true" />
          Add
        </Button>
      </div>
    </div>
  )
}

export function FilterPanel({ filters, onChange }: FilterPanelProps) {
  const set = (patch: Partial<SearchFilters>) => onChange({ ...filters, ...patch })
  const setTags = (field: TagField) => (tags: string[]) => set({ [field]: tags })

  return (
    <section aria-labelledby="filters-heading" className="rounded-xl border border-line bg-surface p-4">
      <h2 id="filters-heading" className="mb-3 text-base font-semibold text-ink">
        Filters
      </h2>
      <div className="flex flex-col gap-4">
        <fieldset>
          <legend className="mb-1 text-[13px] text-text-2">Years</legend>
          <div className="flex items-center gap-2">
            <Input
              aria-label="From year"
              inputMode="numeric"
              maxLength={4}
              value={filters.date_from ?? ''}
              onChange={(e) => set({ date_from: e.target.value.replace(/\D/g, '') })}
              placeholder="2015"
              className="w-24"
            />
            <span className="text-[13px] text-text-2">to</span>
            <Input
              aria-label="To year"
              inputMode="numeric"
              maxLength={4}
              value={filters.date_to ?? ''}
              onChange={(e) => set({ date_to: e.target.value.replace(/\D/g, '') })}
              placeholder={new Date().getFullYear().toString()}
              className="w-24"
            />
          </div>
        </fieldset>
        <TagField
          label="Language"
          tags={filters.languages ?? []}
          suggestions={SUGGESTED_LANGUAGES}
          onChange={setTags('languages')}
        />
        <TagField
          label="Publication types"
          tags={filters.pub_types ?? []}
          suggestions={SUGGESTED_PUB_TYPES}
          onChange={setTags('pub_types')}
        />
        <TagField
          label="Species"
          note="PubMed only"
          tags={filters.species ?? []}
          suggestions={SUGGESTED_SPECIES}
          onChange={setTags('species')}
        />
      </div>
    </section>
  )
}
