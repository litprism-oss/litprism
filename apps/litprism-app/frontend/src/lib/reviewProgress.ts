import { workflowSteps } from '@/lib/workflow'
import { nextAction } from '@/lib/nextAction'
import type { ProjectOut } from '@/lib/types'

export interface ReviewProgress {
  /** 1-based number of the current step; 5 when everything before the report is done. */
  stepNumber: number
  stepLabel: string
  percent: number
  attention: { text: string; tone: 'uncertain' | 'include' } | null
}

/**
 * Where a review stands, from the counts on `ProjectOut` alone (the dashboard does not load
 * criteria or runs for every card).
 */
export function reviewProgress(project: ProjectOut, searching = false): ReviewProgress {
  const steps = workflowSteps({ project, searching })
  const done = steps.filter((s) => s.status === 'done').length
  const current = steps.findIndex((s) => s.status === 'current')
  const idx = current === -1 ? steps.length - 1 : current
  const percent = Math.round((done / steps.length) * 100)

  let attention: ReviewProgress['attention'] = null
  if (project.uncertain_count > 0) {
    attention = { text: `${project.uncertain_count.toLocaleString()} uncertain to review`, tone: 'uncertain' }
  } else if (nextAction({ project, searching }).key === 'report' && project.article_count > 0) {
    attention = { text: 'Ready to export', tone: 'include' }
  }

  return { stepNumber: idx + 1, stepLabel: steps[idx].label, percent, attention }
}
