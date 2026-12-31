/** Pacing: AI calls leave at the model's requests-per-minute limit, which sets the run time. */

/** Minutes for `calls` AI calls at `rpm` per minute; null when the model is unpaced. */
export function paceMinutes(calls: number, rpm: number | null | undefined): number | null {
  if (!rpm || rpm <= 0 || calls <= 0) return null
  return Math.max(1, Math.ceil(calls / rpm))
}

function minutesLabel(minutes: number): string {
  if (minutes < 60) return `${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return `${hours} h${rest ? ` ${rest} min` : ''}`
}

/**
 * "About 110 AI calls · about 11 minutes at this model's limit of 10 per minute."
 * Null when the model is unpaced (the limit is unknown).
 */
export function paceEstimate(calls: number, rpm: number | null | undefined): string | null {
  const minutes = paceMinutes(calls, rpm)
  if (minutes === null) return null
  return `About ${calls.toLocaleString()} AI calls · about ${minutesLabel(minutes)} at this model's limit of ${rpm} per minute.`
}
