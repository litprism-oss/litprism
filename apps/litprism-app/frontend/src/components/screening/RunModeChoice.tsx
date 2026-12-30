import { RUN_MODE_OPTIONS } from '@/lib/batch'
import type { RunMode } from '@/lib/types'

interface Props {
  value: RunMode
  onChange: (mode: RunMode) => void
  /** From `GET /me`: the configured model can run as a batch. Batch is not offered otherwise. */
  supported: boolean
  /** Why batch is unavailable for this choice (e.g. the strategy needs two rounds). */
  unavailableReason?: string
  disabled?: boolean
}

/** "Now" or "Batch", one sentence each. Renders nothing when the server cannot batch. */
export function RunModeChoice({ value, onChange, supported, unavailableReason, disabled }: Props) {
  if (!supported) return null
  return (
    <fieldset className="mt-5 border-t border-line pt-4" disabled={disabled}>
      <legend className="font-semibold text-ink">When do you need the results?</legend>
      <div className="mt-2 space-y-2">
        {RUN_MODE_OPTIONS.map((o) => {
          const off = o.value === 'batch' && !!unavailableReason
          return (
            <label
              key={o.value}
              className={`flex min-h-11 cursor-pointer items-start gap-2 text-[13px] ${off ? 'opacity-60' : ''}`}
            >
              <input
                type="radio"
                name="run-mode"
                className="mt-1"
                value={o.value}
                checked={value === o.value && !off}
                disabled={off}
                onChange={() => onChange(o.value)}
              />
              <span>
                <span className="font-medium text-ink">{o.label}</span>
                <span className="block text-text-2">{off ? unavailableReason : o.hint}</span>
              </span>
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
