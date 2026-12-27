import { useRef, useState } from 'react'
import { FileUp } from 'lucide-react'
import { ACCEPTED_EXTENSIONS, getExtension } from '@/lib/upload'
import { cn } from '@/lib/utils'

interface UploadDropzoneProps {
  onFile: (file: File) => void
  disabled?: boolean
}

export function UploadDropzone({ onFile, disabled }: UploadDropzoneProps) {
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const handleFile = (file: File | undefined) => {
    if (!file) return
    const ext = getExtension(file.name)
    if (!ACCEPTED_EXTENSIONS.includes(ext)) {
      setError(`We can't read "${ext}" files. Use one of: ${ACCEPTED_EXTENSIONS.join(', ')}.`)
      return
    }
    setError(null)
    onFile(file)
  }

  return (
    <div>
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          handleFile(e.dataTransfer.files[0])
        }}
        className={cn(
          'flex min-h-40 w-full flex-col items-center justify-center rounded-xl border-2 border-dashed bg-surface px-5 py-8 text-center transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:opacity-50',
          dragging ? 'border-primary bg-accent' : 'border-line-strong hover:bg-accent/50',
        )}
      >
        <FileUp className="mb-2 size-6 text-text-2" aria-hidden="true" />
        <span className="font-semibold text-ink">Drop a file here, or choose one</span>
        <span className="mt-1 text-[13px] text-text-2">
          RIS, NBIB / MEDLINE (.txt), BibTeX, CSV or Excel. Exported from PubMed, Scopus, Web of
          Science, Embase and similar.
        </span>
      </button>

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_EXTENSIONS.join(',')}
        className="hidden"
        aria-label="Choose a file of references"
        onChange={(e) => {
          handleFile(e.target.files?.[0])
          e.target.value = ''
        }}
      />

      {error && (
        <p role="alert" className="mt-2 text-[13px] text-error-fg">
          {error}
        </p>
      )}
    </div>
  )
}
