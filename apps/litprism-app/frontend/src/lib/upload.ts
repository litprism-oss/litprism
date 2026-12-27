export const ACCEPTED_EXTENSIONS = ['.ris', '.nbib', '.txt', '.bib', '.csv', '.xlsx', '.pdf']

export function getExtension(filename: string): string {
  return '.' + filename.split('.').pop()!.toLowerCase()
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

