import type { ReviewType } from '@/lib/types'

export interface SpotcheckOption {
  key: string
  label: string
  rate: number
  min: number
}

export const SPOTCHECK_OPTIONS: SpotcheckOption[] = [
  { key: 'off', label: 'Off', rate: 0, min: 0 },
  { key: '5', label: '5 % of excludes, at least 25', rate: 0.05, min: 25 },
  { key: '10', label: '10 % of excludes, at least 50', rate: 0.1, min: 50 },
  { key: '20', label: '20 % of excludes, at least 50', rate: 0.2, min: 50 },
]

/** The option LitPrism recommends for a review type (mirrors the backend defaults). */
export function recommendedSpotcheck(reviewType: ReviewType | string | undefined): string {
  if (reviewType === 'systematic') return '10'
  if (reviewType === 'scoping') return '5'
  return 'off'
}

export const pct = (x: number | null | undefined) =>
  x == null ? '–' : `${(x * 100).toLocaleString(undefined, { maximumFractionDigits: 1 })} %`
