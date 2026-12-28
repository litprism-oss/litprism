import { Link } from 'react-router-dom'
import { ReviewTypeBadge } from '@/components/projects/ReviewTypeBadge'
import { ProgressBar } from '@/components/common/ProgressBar'
import { Skeleton } from '@/components/common/Skeleton'
import { reviewProgress } from '@/lib/reviewProgress'
import { cn } from '@/lib/utils'
import type { ProjectOut } from '@/lib/types'

const ATTENTION = {
  uncertain: 'bg-uncertain-bg text-uncertain-fg',
  include: 'bg-include-bg text-include-fg',
}

function created(iso: string): string {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000))
  if (mins < 60) return mins <= 1 ? 'Created just now' : `Created ${mins} min ago`
  const hours = Math.round(mins / 60)
  if (hours < 24) return `Created ${hours} h ago`
  return `Created ${new Date(iso).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })}`
}

export function ProjectCardSkeleton() {
  return (
    <div className="rounded-xl border border-line bg-surface p-4" aria-hidden="true">
      <Skeleton className="mb-3 h-5 w-20" />
      <Skeleton className="mb-4 h-5 w-3/4" />
      <Skeleton className="mb-2 h-3.5 w-1/2" />
      <Skeleton className="h-2 w-full" />
    </div>
  )
}

export function ProjectCard({ project }: { project: ProjectOut }) {
  const progress = reviewProgress(project)

  return (
    <Link
      to={`/projects/${project.id}`}
      className="block rounded-xl border border-line bg-surface p-4 transition-colors hover:border-line-strong focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        <ReviewTypeBadge type={project.review_type} />
        <span className="text-xs text-text-3">{created(project.created_at)}</span>
      </div>
      <h2 className="mb-3 text-base leading-snug font-semibold text-ink">{project.name}</h2>
      <div className="mb-1.5 flex items-baseline justify-between gap-2 text-[13px] text-text-2">
        <span>
          Step {progress.stepNumber} of 5 · {progress.stepLabel}
        </span>
        <span className="tabular-nums">{progress.percent}%</span>
      </div>
      <ProgressBar value={progress.percent} label={`${project.name} progress`} />
      {progress.attention && (
        <span
          className={cn(
            'mt-3 inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold',
            ATTENTION[progress.attention.tone],
          )}
        >
          {progress.attention.text}
        </span>
      )}
    </Link>
  )
}
