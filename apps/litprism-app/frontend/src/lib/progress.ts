/** Progress of a screening run, never above 100%: counters can only lag, not exceed the total. */
export function runProgress(screened: number, total: number): { done: number; total: number; pct: number } {
  const safeTotal = Math.max(0, total)
  const done = Math.min(Math.max(0, screened), safeTotal)
  const pct = safeTotal > 0 ? Math.min(100, Math.round((done / safeTotal) * 100)) : 0
  return { done, total: safeTotal, pct }
}
