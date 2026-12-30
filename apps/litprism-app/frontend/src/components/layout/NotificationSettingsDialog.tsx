import { useState } from 'react'
import { toast } from 'sonner'
import {
  useNotificationSettings,
  useSaveNotificationSettings,
  useSendTestEmail,
} from '@/hooks/useNotifications'
import type { EmailNotifications, NotificationSettingsOut } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

const EMAIL_CHOICES: { value: EmailNotifications; label: string }[] = [
  { value: 'long', label: 'When long tasks finish (over 5 minutes)' },
  { value: 'all', label: 'For every task' },
  { value: 'off', label: 'Never' },
]

function SettingsForm({ saved, onDone }: { saved: NotificationSettingsOut; onDone: () => void }) {
  const save = useSaveNotificationSettings()
  const test = useSendTestEmail()
  const [email, setEmail] = useState(saved.notify_email ?? '')
  const [mode, setMode] = useState<EmailNotifications>(saved.email_notifications)

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    save.mutate(
      { notify_email: email.trim() || null, email_notifications: mode },
      {
        onSuccess: () => {
          toast.success('Notification settings saved')
          onDone()
        },
        onError: (err) => toast.error(err.message),
      },
    )
  }

  // The test email goes to the saved address, so save the form first.
  const sendTest = () =>
    save.mutate(
      { notify_email: email.trim() || null, email_notifications: mode },
      {
        onSuccess: () =>
          test.mutate(undefined, {
            onSuccess: (r) => toast.success(r.message),
            onError: (err) => toast.error(err.message),
          }),
        onError: (err) => toast.error(err.message),
      },
    )

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="space-y-1.5">
        <Label htmlFor="notify-email">Email address</Label>
        <Input
          id="notify-email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder={saved.account_email ?? 'you@example.org'}
        />
        <p className="text-xs text-text-3">
          Leave it empty to use {saved.account_email ?? 'your account email'}.
        </p>
      </div>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-ink">Email me</legend>
        <RadioGroup value={mode} onValueChange={(v) => setMode(v as EmailNotifications)}>
          {EMAIL_CHOICES.map((c) => (
            <div key={c.value} className="flex items-center gap-2">
              <RadioGroupItem value={c.value} id={`email-${c.value}`} />
              <Label htmlFor={`email-${c.value}`} className="font-normal">
                {c.label}
              </Label>
            </div>
          ))}
        </RadioGroup>
      </fieldset>
      {!saved.email_configured && (
        <p className="rounded-md bg-muted px-3 py-2 text-[13px] text-text-2" role="status">
          Email isn&apos;t set up on this server yet. You&apos;ll still see notifications in the bell.
        </p>
      )}
      <DialogFooter className="gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={sendTest}
          disabled={!saved.email_configured || save.isPending || test.isPending}
        >
          {test.isPending ? 'Sending…' : 'Send a test email'}
        </Button>
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : 'Save'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function NotificationSettingsDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { data, isError } = useNotificationSettings(open)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Notifications</DialogTitle>
          <DialogDescription>
            Choose how we tell you when screening, full-text or benchmark tasks finish.
          </DialogDescription>
        </DialogHeader>
        {data ? (
          <SettingsForm saved={data} onDone={() => onOpenChange(false)} />
        ) : (
          <p className="text-sm text-text-2" role="status">
            {isError ? "We couldn't load your settings. Close this and try again." : 'Loading…'}
          </p>
        )}
      </DialogContent>
    </Dialog>
  )
}
