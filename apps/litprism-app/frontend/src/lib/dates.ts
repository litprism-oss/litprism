/**
 * Date-only values ("YYYY-MM-DD", e.g. when a database was searched) are calendar dates, not
 * instants. `new Date('2026-12-27')` is midnight UTC, which reads as the 26th west of
 * Greenwich, so format the parts directly and never convert time zones.
 */
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "27 Dec 2026" for "2026-12-27" (any time part is ignored). Unparseable input comes back as is. */
export function formatDateOnly(value: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value)
  if (!m) return value
  const month = MONTHS[Number(m[2]) - 1]
  if (!month) return value
  return `${Number(m[3])} ${month} ${m[1]}`
}

/** Today's calendar date in the user's own time zone, as "YYYY-MM-DD". */
export function localDateISO(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}
