import { reviewFacts, type WorkflowInput } from '@/lib/workflow'

export type NextActionKey =
  | 'criteria'
  | 'searching'
  | 'find'
  | 'screening'
  | 'screen'
  | 'uncertain'
  | 'fulltext'
  | 'report'

export interface NextAction {
  key: NextActionKey
  label: string
  path: string
}

export interface NextActionInput extends WorkflowInput {
  /** Articles whose latest decision is "uncertain". */
  uncertain?: number
}

/** The single most useful next step for a review, from its real state, in workflow order. */
export function nextAction(input: NextActionInput): NextAction {
  const { project } = input
  const base = `/projects/${project.id}`
  const f = reviewFacts(input)
  const uncertain = input.uncertain ?? 0

  if (!f.hasCriteria) return { key: 'criteria', label: 'Write your criteria', path: `${base}/criteria` }
  if (f.searching) return { key: 'searching', label: 'View search progress', path: `${base}/search` }
  if (!f.hasArticles) return { key: 'find', label: 'Find articles', path: `${base}/search` }
  if (f.activeAbstract) return { key: 'screening', label: 'View screening progress', path: `${base}/screening` }
  if (!f.abstractComplete) {
    return {
      key: 'screen',
      label: project.screened_count > 0 ? 'Continue screening' : 'Start screening',
      path: `${base}/screening`,
    }
  }
  if (uncertain > 0) {
    return { key: 'uncertain', label: `Review ${uncertain.toLocaleString()} uncertain`, path: `${base}/screening/results` }
  }
  if (f.fulltextCandidates > 0 && !f.fulltextComplete) {
    return { key: 'fulltext', label: 'Get full texts', path: `${base}/fulltext` }
  }
  return { key: 'report', label: 'View PRISMA flow', path: `${base}/prisma` }
}
