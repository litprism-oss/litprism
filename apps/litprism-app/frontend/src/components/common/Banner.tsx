import type { ReactNode } from 'react'
import { CircleAlert, Info, Lock, TriangleAlert } from 'lucide-react'
import { cn } from '@/lib/utils'

const TONES = {
  info: { icon: Info, className: 'border-accent-soft-2 bg-accent-soft text-include-fg' },
  warning: {
    icon: TriangleAlert,
    className: 'border-uncertain-bar/40 bg-uncertain-bg text-uncertain-fg',
  },
  error: { icon: CircleAlert, className: 'border-error-line bg-error-bg text-error-fg' },
  locked: { icon: Lock, className: 'border-line-strong bg-muted text-ink' },
}

interface BannerProps {
  tone: keyof typeof TONES
  title: string
  children: ReactNode
  action?: ReactNode
}

export function Banner({ tone, title, children, action }: BannerProps) {
  const { icon: Icon, className } = TONES[tone]

  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('flex flex-wrap items-start gap-3 rounded-lg border px-4 py-3', className)}
    >
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1 basis-52">
        <p className="font-semibold">{title}</p>
        <div className="text-[13px]">{children}</div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}
