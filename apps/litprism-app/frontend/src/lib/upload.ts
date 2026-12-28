import { localDateISO } from '@/lib/dates'

export const ACCEPTED_EXTENSIONS = ['.ris', '.nbib', '.txt', '.bib', '.csv', '.xlsx', '.pdf']

export function getExtension(filename: string): string {
  return '.' + filename.split('.').pop()!.toLowerCase()
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}


export const DATABASE_OPTIONS = [
  'PubMed',
  'MEDLINE',
  'Embase',
  'Scopus',
  'Web of Science',
  'CINAHL',
  'PsycINFO',
  'Cochrane Library',
  'ClinicalTrials.gov',
]

export const OTHER = '__other__'

export interface SourceDetails {
  database: string
  platform: string
  dateSearched: string
  searchString: string
}

export const EMPTY_SOURCE: SourceDetails = {
  database: '',
  platform: '',
  dateSearched: '',
  searchString: '',
}

/** Today's local calendar date (`YYYY-MM-DD`), not the UTC date. */
export function todayISO(now: Date = new Date()) {
  return localDateISO(now)
}
