import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useUpdateUpload } from '@/hooks/useUpload'
import type { UploadRecordOut } from '@/lib/types'
import type { SourceDetails } from '@/lib/upload'
import { UploadSourceFields } from './UploadSourceFields'

interface Props {
  projectId: string
  upload: UploadRecordOut | null
  onClose: () => void
}

function initial(u: UploadRecordOut): SourceDetails {
  return {
    database: u.source_label ?? '',
    platform: u.platform ?? '',
    dateSearched: u.date_searched ?? '',
    searchString: u.search_strategy_used ?? '',
  }
}

function Form({ projectId, upload, onClose }: Props & { upload: UploadRecordOut }) {
  const [value, setValue] = useState(() => initial(upload))
  const update = useUpdateUpload(projectId)

  const save = () => {
    update.mutate(
      {
        uploadId: upload.id,
        body: {
          source_label: value.database.trim() || null,
          platform: value.platform.trim() || null,
          date_searched: value.dateSearched || null,
          search_strategy_used: value.searchString.trim() || null,
        },
      },
      {
        onSuccess: () => {
          toast.success('Source details saved.')
          onClose()
        },
        onError: (err) => toast.error(err instanceof Error ? err.message : 'Could not save.'),
      },
    )
  }

  return (
    <>
      <UploadSourceFields idPrefix="edit-upload" value={value} onChange={setValue} />
      <DialogFooter>
        <Button variant="ghost" onClick={onClose} disabled={update.isPending}>
          Cancel
        </Button>
        <Button onClick={save} disabled={update.isPending}>
          {update.isPending ? 'Saving…' : 'Save'}
        </Button>
      </DialogFooter>
    </>
  )
}

/** Fill in or fix where an earlier upload came from (PRISMA-S details). */
export function EditUploadDialog({ projectId, upload, onClose }: Props) {
  return (
    <Dialog open={!!upload} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Where did this come from?</DialogTitle>
          <DialogDescription>{upload?.filename}</DialogDescription>
        </DialogHeader>
        {upload && <Form key={upload.id} projectId={projectId} upload={upload} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}
