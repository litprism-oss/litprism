import type {
  FulltextScreeningEligibilityOut,
  FulltextStatusOut,
  ProjectOut,
  ScreeningRunOut,
} from '@/lib/types'

/**
 * Where a review stands, step by step, in the order systematic reviews are run:
 * Question & criteria → Find articles → Screen abstracts → Full text → Report.
 * Pure functions so the sidebar, overview and phone tab bar agree, and so they can be tested.
 */

export type StepKey = 'protocol' | 'find' | 'screen' | 'fulltext' | 'report'
export type StepStatus = 'done' | 'current' | 'todo'

export interface StepState {
  key: StepKey
  label: string
  to: string
  status: StepStatus
  detail: string
  /** 0–100, only while a run for this step is active. */
  progress?: number
}

export interface WorkflowInput {
  project: Pick<
    ProjectOut,
    'id' | 'article_count' | 'screened_count' | 'included_count' | 'has_criteria'
  > &
    Partial<Pick<ProjectOut, 'uncertain_count'>>
  /** The active criteria version, if any. */
  criteria?: { version: number; inclusion: string[]; exclusion: string[] } | null
  /** True while a search run is executing (status `locked`). */
  searching?: boolean
  screeningRuns?: Pick<
    ScreeningRunOut,
    'stage' | 'status' | 'total_articles' | 'screened_count' | 'included_count' | 'created_at'
  >[]
  fulltext?: FulltextStatusOut | null
  /**
   * Articles that go to full text (abstract include or uncertain, active criteria) and how many
   * are assessed. This, not `included_count`, drives the Full text step.
   */
  fulltextEligibility?: Pick<FulltextScreeningEligibilityOut, 'candidates_total' | 'assessed'> | null
  /** Kappa of the latest finished calibration round, if any. */
  calibration?: { kappa: number | null } | null
}

const ACTIVE = new Set(['pending', 'running'])

type Run = NonNullable<WorkflowInput['screeningRuns']>[number]

function latest(runs: Run[]): Run | undefined {
  return [...runs].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  )[0]
}

const pct = (done: number, total: number) =>
  total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0

const n = (v: number) => v.toLocaleString()

/** Facts about the review that both `workflowSteps` and `nextAction` need. */
export function reviewFacts(input: WorkflowInput) {
  const { project } = input
  const runs = input.screeningRuns ?? []
  const abstractRuns = runs.filter((r) => r.stage === 'abstract')
  const fulltextRuns = runs.filter((r) => r.stage === 'fulltext')
  const activeAbstract = abstractRuns.find((r) => ACTIVE.has(r.status))
  const activeFulltext = fulltextRuns.find((r) => ACTIVE.has(r.status))

  const hasCriteria = !!input.criteria || project.has_criteria
  const hasArticles = project.article_count > 0
  const abstractComplete =
    hasArticles && !activeAbstract && project.screened_count >= project.article_count

  // Included at the abstract stage: the latest finished abstract run says so directly;
  // otherwise fall back to the project's count (latest decision per article).
  const lastAbstract = latest(abstractRuns.filter((r) => r.status === 'completed'))
  const includedAtAbstract = lastAbstract?.included_count ?? project.included_count

  const lastFulltext = activeFulltext ?? latest(fulltextRuns)
  // Before the eligibility counts load (or on the dashboard, which loads none), estimate from
  // the project's own counts: every include and uncertain article goes to full text.
  const fulltextCandidates =
    input.fulltextEligibility?.candidates_total ??
    (abstractComplete ? project.included_count + (project.uncertain_count ?? 0) : 0)
  const fulltextTotal = fulltextCandidates
  const fulltextAssessed = input.fulltextEligibility?.assessed ?? lastFulltext?.screened_count ?? 0
  const fulltextComplete =
    !!lastFulltext &&
    lastFulltext.status === 'completed' &&
    fulltextAssessed >= lastFulltext.total_articles

  return {
    hasCriteria,
    hasArticles,
    searching: !!input.searching,
    activeAbstract,
    activeFulltext,
    abstractComplete,
    includedAtAbstract,
    fulltextCandidates,
    fulltextTotal,
    fulltextAssessed,
    fulltextComplete,
  }
}

export function workflowSteps(input: WorkflowInput): StepState[] {
  const { project, criteria } = input
  const base = `/projects/${project.id}`
  const f = reviewFacts(input)

  // protocol
  const rules = criteria ? criteria.inclusion.length + criteria.exclusion.length : 0
  const protocol = {
    done: f.hasCriteria,
    detail: criteria
      ? `Criteria v${criteria.version} · ${rules} ${rules === 1 ? 'rule' : 'rules'}`
      : f.hasCriteria
        ? 'Criteria saved'
        : 'Draft from your question',
  }

  // find
  const find = {
    done: f.hasArticles && !f.searching,
    detail: f.searching
      ? 'Searching…'
      : f.hasArticles
        ? `${n(project.article_count)} ${project.article_count === 1 ? 'article' : 'articles'}`
        : 'Search databases or upload',
  }

  // screen
  const abstractRun = f.activeAbstract
  const screen = {
    done: f.abstractComplete,
    progress: abstractRun ? pct(abstractRun.screened_count, abstractRun.total_articles) : undefined,
    detail: abstractRun
      ? `${n(abstractRun.screened_count)} of ${n(abstractRun.total_articles)} screened`
      : f.abstractComplete
        ? `${n(project.screened_count)} screened · ${n(f.includedAtAbstract)} included`
        : !f.hasCriteria || !f.hasArticles
          ? 'Needs criteria and articles'
          : project.screened_count > 0
            ? `${n(project.screened_count)} of ${n(project.article_count)} screened`
            : input.calibration
              ? `Calibrated · κ ${input.calibration.kappa === null ? '—' : input.calibration.kappa.toFixed(2)}`
              : 'Not started',
  }

  // fulltext
  const ftRun = f.activeFulltext
  const fulltext = {
    // Nothing reached full text: the step has no work once abstract screening is finished.
    done: f.abstractComplete && (f.fulltextCandidates === 0 || f.fulltextComplete),
    progress: ftRun ? pct(ftRun.screened_count, ftRun.total_articles) : undefined,
    detail:
      f.fulltextCandidates > 0
        ? `${n(f.fulltextAssessed)} of ${n(f.fulltextCandidates)} assessed`
        : f.abstractComplete
          ? 'No articles to assess'
          : 'After abstract screening',
  }

  const report = {
    done: false, // always available, never "finished"
    detail: f.abstractComplete ? 'PRISMA flow and exports' : 'Builds as you go',
  }

  const raw: (Omit<StepState, 'status'> & { done: boolean })[] = [
    { key: 'protocol', label: 'Question & criteria', to: `${base}/criteria`, ...protocol },
    { key: 'find', label: 'Find articles', to: `${base}/search`, ...find },
    { key: 'screen', label: 'Screen abstracts', to: `${base}/screening`, ...screen },
    { key: 'fulltext', label: 'Full text', to: `${base}/fulltext`, ...fulltext },
    { key: 'report', label: 'Report', to: `${base}/prisma`, ...report },
  ]

  // Done steps stay done (an older review may have articles before criteria). The first
  // step that is not done is current; every other open step is still to do.
  const firstOpen = raw.findIndex((s) => !s.done)
  return raw.map(({ done, ...step }, i) => {
    const status: StepStatus = done ? 'done' : i === firstOpen ? 'current' : 'todo'
    const out: StepState = { ...step, status }
    if (out.progress === undefined) delete out.progress
    return out
  })
}
