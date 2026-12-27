import type { CalibrationRoundOut } from '@/lib/types'

/** Plain-words reading of Cohen's kappa. */
export function kappaBandLabel(kappa: number | null): string {
  if (kappa === null) return 'Not enough answers yet'
  if (kappa < 0.4) return 'Poor agreement'
  if (kappa < 0.6) return 'Moderate agreement'
  if (kappa < 0.8) return 'Good agreement'
  return 'Very good agreement'
}

export function formatKappa(kappa: number | null): string {
  return kappa === null ? '—' : kappa.toFixed(2)
}

/** The most recent finished round, for the workflow detail "Calibrated · κ 0.62". */
export function latestCompleteRound(rounds: CalibrationRoundOut[] | undefined) {
  return [...(rounds ?? [])]
    .filter((r) => r.status === 'complete')
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())[0]
}
