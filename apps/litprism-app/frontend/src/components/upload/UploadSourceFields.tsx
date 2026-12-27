import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { DATABASE_OPTIONS, OTHER, type SourceDetails } from '@/lib/upload'

const selectClass =
  'h-10 w-full rounded-md border border-input bg-surface px-3 text-sm text-ink focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

interface Props {
  idPrefix: string
  value: SourceDetails
  onChange: (next: SourceDetails) => void
}

/** The PRISMA-S fields for one uploaded database export. All optional. */
export function UploadSourceFields({ idPrefix, value, onChange }: Props) {
  const known = DATABASE_OPTIONS.includes(value.database)
  const selectValue = known ? value.database : value.database === '' ? '' : OTHER
  const set = (patch: Partial<SourceDetails>) => onChange({ ...value, ...patch })

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div>
        <Label htmlFor={`${idPrefix}-db`} className="mb-1 block text-[13px] text-text-2">
          Database
        </Label>
        <select
          id={`${idPrefix}-db`}
          className={selectClass}
          value={selectValue}
          onChange={(e) => set({ database: e.target.value === OTHER ? ' ' : e.target.value })}
        >
          <option value="">Choose…</option>
          {DATABASE_OPTIONS.map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
          <option value={OTHER}>Other…</option>
        </select>
        {selectValue === OTHER && (
          <Input
            aria-label="Database name"
            className="mt-2"
            value={value.database.trim() === '' ? '' : value.database}
            onChange={(e) => set({ database: e.target.value || ' ' })}
            placeholder="Name of the database"
          />
        )}
      </div>
      <div>
        <Label htmlFor={`${idPrefix}-platform`} className="mb-1 block text-[13px] text-text-2">
          Platform
        </Label>
        <Input
          id={`${idPrefix}-platform`}
          value={value.platform}
          onChange={(e) => set({ platform: e.target.value })}
          placeholder="Ovid, EBSCOhost, Elsevier…"
        />
      </div>
      <div>
        <Label htmlFor={`${idPrefix}-date`} className="mb-1 block text-[13px] text-text-2">
          Date searched
        </Label>
        <Input
          id={`${idPrefix}-date`}
          type="date"
          value={value.dateSearched}
          onChange={(e) => set({ dateSearched: e.target.value })}
        />
      </div>
      <div className="sm:col-span-2">
        <Label htmlFor={`${idPrefix}-string`} className="mb-1 block text-[13px] text-text-2">
          Search string
        </Label>
        <Textarea
          id={`${idPrefix}-string`}
          value={value.searchString}
          onChange={(e) => set({ searchString: e.target.value })}
          placeholder="Paste the query exactly as you ran it"
          className="min-h-20 font-mono text-[13px]"
        />
      </div>
    </div>
  )
}
