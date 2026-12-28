import { Badge } from '@/components/ui/badge'

const LABELS: Record<string, string> = {
  'project.created': 'Review',
  'criteria.saved': 'Criteria',
  'search.locked': 'Search',
  'upload.imported': 'Upload',
  'upload.edited': 'Upload',
  'screening.started': 'Run',
  'screening.paused': 'Run',
  'screening.resumed': 'Run',
  'screening.cancelled': 'Run',
  'screening.completed': 'Run',
  'screening.failed': 'Run',
  'decision.overridden': 'Override',
  'fulltext.retrieved': 'Full text',
  'fulltext.status_changed': 'Full text',
  'spotcheck.confirmed': 'Spot-check',
  'export.downloaded': 'Export',
  'calibration.started': 'Calibrate',
  'calibration.completed': 'Calibrate',
}

export function ActivityKindBadge({ kind }: { kind: string }) {
  return <Badge variant="secondary">{LABELS[kind] ?? 'Event'}</Badge>
}

/** Reviewer's initials in a small circle; a dash for system events. */
export function InitialsAvatar({ initials, name }: { initials: string | null; name: string | null }) {
  return (
    <span
      className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[11px] font-semibold text-primary"
      title={name ?? 'System'}
      aria-label={name ?? 'System'}
    >
      {initials ?? '·'}
    </span>
  )
}
