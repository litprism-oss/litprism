/** The AI provider's daily limit: what we tell people when a run pauses, and the pre-run warning. */

/** "09:00" for the instant, in the viewer's own time zone. */
function clock(when: Date): string {
  return when.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
}

/** "14 h", "40 min", "under a minute": how long until `when`. */
export function untilLabel(when: Date, now: Date = new Date()): string {
  const minutes = Math.round((when.getTime() - now.getTime()) / 60000)
  if (minutes < 1) return 'under a minute'
  if (minutes < 60) return `${minutes} min`
  const hours = Math.round(minutes / 60)
  return `${hours} h`
}

/** The amber status line of a run paused at the daily limit. */
export function pausedMessage(resumeAt: string | null, now: Date = new Date()): string {
  const base = "Paused: the AI's daily free limit is reached."
  if (!resumeAt) return `${base} LitPrism continues by itself.`
  const when = new Date(resumeAt)
  return `${base} Continues by itself at ${clock(when)} (in ${untilLabel(when, now)}).`
}

/** True for a run paused by the daily limit (a pause by a person has no reason). */
export function isDailyPause(run: { status: string; paused_reason: string | null }): boolean {
  return run.status === 'paused' && run.paused_reason === 'daily_limit'
}

/**
 * Shown when a run needs more AI calls than are left today; null when it fits or the number
 * of calls left is unknown. The run still starts and continues tomorrow.
 */
export function preRunWarning(estimatedCalls: number | null, callsLeft: number | null): string | null {
  if (estimatedCalls == null || callsLeft == null || estimatedCalls <= callsLeft) return null
  return `This run needs about ${estimatedCalls.toLocaleString()} AI calls; about ${callsLeft.toLocaleString()} are left today. It will pause when the limit is reached and continue tomorrow.`
}
