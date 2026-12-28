import type { ProjectOut } from '@/lib/types'

export const SAMPLE_SLUG = 'wilson-disease'

export type SampleCardState =
  | { kind: 'none' }
  | { kind: 'existing'; project: ProjectOut }

/** The newest review made from the sample dataset, if the user has one. */
export function sampleCardState(projects: ProjectOut[] | undefined): SampleCardState {
  const mine = (projects ?? [])
    .filter((p) => p.sample_slug === SAMPLE_SLUG)
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
  return mine.length > 0 ? { kind: 'existing', project: mine[0] } : { kind: 'none' }
}

export interface SampleStep {
  key: 'criteria' | 'screen' | 'compare'
  title: string
  done: boolean
}

/** The three guide steps and whether each is done, from data the Overview already loads. */
export function sampleGuideSteps(input: {
  hasCriteria: boolean
  screenedCount: number
  compared: boolean
}): SampleStep[] {
  return [
    { key: 'criteria', title: 'Read the criteria', done: input.hasCriteria && input.screenedCount > 0 },
    { key: 'screen', title: 'Screen the 150 abstracts', done: input.screenedCount > 0 },
    { key: 'compare', title: "Compare with the authors' decisions", done: input.compared },
  ]
}

const dismissKey = (projectId: string) => `litprism:sample-guide-dismissed:${projectId}`
const comparedKey = (projectId: string) => `litprism:sample-compared:${projectId}`

export function isGuideDismissed(projectId: string): boolean {
  try {
    return localStorage.getItem(dismissKey(projectId)) === '1'
  } catch {
    return false
  }
}

export function setGuideDismissed(projectId: string, dismissed: boolean) {
  try {
    if (dismissed) localStorage.setItem(dismissKey(projectId), '1')
    else localStorage.removeItem(dismissKey(projectId))
  } catch {
    /* storage unavailable: the guide simply stays visible */
  }
}

export function hasCompared(projectId: string): boolean {
  try {
    return localStorage.getItem(comparedKey(projectId)) === '1'
  } catch {
    return false
  }
}

export function markCompared(projectId: string) {
  try {
    localStorage.setItem(comparedKey(projectId), '1')
  } catch {
    /* ignore */
  }
}
