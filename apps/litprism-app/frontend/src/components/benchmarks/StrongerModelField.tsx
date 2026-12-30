import { isEscalation } from '@/lib/benchmarkCompare'
import type { BenchmarkStrategy } from '@/lib/types'
import { Input } from '@/components/ui/input'

/** The stronger model that re-asks unsure records. Shown only for the escalation strategies. */
export function StrongerModelField({
  strategy,
  value,
  onChange,
  serverDefault,
  disabled,
}: {
  strategy: BenchmarkStrategy
  value: string
  onChange: (v: string) => void
  serverDefault: string | null
  disabled?: boolean
}) {
  if (!isEscalation(strategy)) return null
  return (
    <label className="flex flex-col gap-1 text-[13px] sm:col-span-2">
      <span className="font-semibold">Stronger model</span>
      <Input
        className="min-h-11"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={serverDefault ?? 'e.g. a Pro model your key can use'}
        disabled={disabled}
      />
      <span className="text-xs text-text-2">
        Asked again about unsure records. It must differ from the model above.
      </span>
    </label>
  )
}
