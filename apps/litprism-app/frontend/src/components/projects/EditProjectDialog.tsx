import { useState } from 'react'
import { toast } from 'sonner'
import { useUpdateProject } from '@/hooks/useProjects'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { ProjectOut } from '@/lib/types'

export function EditProjectDialog({
  project,
  open,
  onOpenChange,
}: {
  project: ProjectOut
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { mutateAsync, isPending } = useUpdateProject(project.id)
  const [name, setName] = useState(project.name)
  const [question, setQuestion] = useState(project.research_question ?? '')

  async function save(e: React.FormEvent) {
    e.preventDefault()
    try {
      await mutateAsync({ name: name.trim(), research_question: question.trim() })
      toast.success('Project saved')
      onOpenChange(false)
    } catch (err) {
      toast.error(
        `We couldn't save your changes: ${err instanceof Error ? err.message : 'unknown error'}. Nothing was changed.`,
      )
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form onSubmit={save} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Edit project</DialogTitle>
            <DialogDescription>
              Change the name or the research question. Your articles and criteria are not affected.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-name" className="text-[13px] font-medium text-ink">
              Name
            </label>
            <Input
              id="edit-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="h-11"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-question" className="text-[13px] font-medium text-ink">
              Research question
            </label>
            <Textarea
              id="edit-question"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              rows={3}
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={isPending || !name.trim()}>
              {isPending ? 'Saving…' : 'Save'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
