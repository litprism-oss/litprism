import { useRef, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

interface ConfirmDialogProps {
  open: boolean
  title: string
  description: ReactNode
  confirmLabel: string
  tone?: 'danger'
  onConfirm: () => void
  /** Called by Cancel, the close button, Escape and a click outside. */
  onCancel: () => void
  pending?: boolean
  /** Why the action cannot be done. Shown in the dialog, and hides the confirm button. */
  blockedReason?: string
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  tone,
  onConfirm,
  onCancel,
  pending = false,
  blockedReason,
}: ConfirmDialogProps) {
  // There is no DialogTrigger, so remember what to give the focus back to.
  const opener = useRef<HTMLElement | null>(null)

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next && !pending) onCancel()
      }}
    >
      <DialogContent
        className="max-w-[calc(100%-2rem)] rounded-xl sm:max-w-md sm:rounded-xl"
        onOpenAutoFocus={() => {
          opener.current = document.activeElement as HTMLElement | null
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          opener.current?.focus()
        }}
      >
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        {blockedReason && (
          <p
            role="alert"
            className="rounded-md border border-error-line bg-error-bg px-3 py-2 text-[13px] text-error-fg"
          >
            {blockedReason}
          </p>
        )}
        <DialogFooter className="gap-2 sm:space-x-0">
          <Button variant="outline" className="h-11" onClick={onCancel} disabled={pending}>
            {blockedReason ? 'Close' : 'Cancel'}
          </Button>
          {!blockedReason && (
            <Button
              variant={tone === 'danger' ? 'destructive' : 'default'}
              className="h-11"
              onClick={onConfirm}
              disabled={pending}
            >
              {pending ? 'Working…' : confirmLabel}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
