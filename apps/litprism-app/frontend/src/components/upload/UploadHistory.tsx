import { Link } from 'react-router-dom'
import type { UploadRecordOut } from '@/lib/types'
import { formatDate } from '@/lib/utils'

interface UploadHistoryProps {
  projectId: string
  uploads: UploadRecordOut[]
}

export function UploadHistory({ projectId, uploads }: UploadHistoryProps) {
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full border-collapse text-left text-sm">
        <caption className="sr-only">Earlier uploads</caption>
        <thead>
          <tr className="border-b border-line bg-muted text-xs text-text-2">
            <th scope="col" className="px-4 py-2 font-semibold">File</th>
            <th scope="col" className="px-4 py-2 font-semibold">Source</th>
            <th scope="col" className="px-4 py-2 text-right font-semibold">Records</th>
            <th scope="col" className="px-4 py-2 font-semibold">Added</th>
          </tr>
        </thead>
        <tbody>
          {uploads.map((u) => (
            <tr key={u.id} className="border-b border-line last:border-b-0">
              <td className="px-4 py-3">
                <Link
                  to={`/projects/${projectId}/articles?upload_record_id=${u.id}`}
                  className="font-medium text-primary underline-offset-2 hover:underline"
                >
                  {u.filename}
                </Link>
              </td>
              <td className="px-4 py-3 text-text-2">{u.source_label ?? 'Not given'}</td>
              <td className="px-4 py-3 text-right tabular-nums">
                {u.record_count.toLocaleString()}
              </td>
              <td className="px-4 py-3 whitespace-nowrap text-text-2">{formatDate(u.uploaded_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
