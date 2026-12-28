import { useProject } from '@/hooks/useProjects'
import { useCriteria } from '@/hooks/useCriteria'
import { useSearchRuns } from '@/hooks/useSearchRuns'
import { useScreeningRuns } from '@/hooks/useScreening'
import { useFulltextEligibility, useFulltextStatus } from '@/hooks/useFulltext'
import { useCalibrationRounds } from '@/hooks/useCalibration'
import { latestCompleteRound } from '@/lib/calibration'
import { workflowSteps, type StepState, type WorkflowInput } from '@/lib/workflow'

/** The review's five workflow steps, built from the hooks the pages already use. */
export function useWorkflow(projectId: string): {
  steps: StepState[] | undefined
  input: WorkflowInput | undefined
  isLoading: boolean
} {
  const { data: project, isLoading } = useProject(projectId)
  const { data: criteria } = useCriteria(projectId)
  const { data: searchRuns } = useSearchRuns(projectId)
  const { data: screeningRuns } = useScreeningRuns(projectId)
  const { data: rounds } = useCalibrationRounds(projectId)
  // Full text covers every article that passed abstract screening (include and uncertain), so
  // load its counts as soon as abstract screening has any result, not only when something
  // was included.
  const hasResults = (project?.screened_count ?? 0) > 0
  const { data: fulltext } = useFulltextStatus(projectId, hasResults)
  const { data: fulltextEligibility } = useFulltextEligibility(projectId, hasResults)

  if (!project) return { steps: undefined, input: undefined, isLoading }

  const input: WorkflowInput = {
    project,
    criteria: criteria ?? null,
    searching: searchRuns?.some((r) => r.status === 'locked') ?? false,
    screeningRuns: screeningRuns ?? [],
    fulltext: fulltext ?? null,
    fulltextEligibility: fulltextEligibility ?? null,
    calibration: latestCompleteRound(rounds) ?? null,
  }
  return { steps: workflowSteps(input), input, isLoading }
}
