export interface CriteriaDiff {
  added: string[]
  removed: string[]
  unchanged: string[]
}

const norm = (s: string) => s.trim()

/** Compare two lists of criteria by their text. */
export function diffCriteria(previous: string[], current: string[]): CriteriaDiff {
  const before = new Set(previous.map(norm))
  const after = new Set(current.map(norm))
  return {
    added: current.map(norm).filter((c) => !before.has(c)),
    removed: previous.map(norm).filter((c) => !after.has(c)),
    unchanged: current.map(norm).filter((c) => before.has(c)),
  }
}
