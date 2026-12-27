import { useProject } from '@/hooks/useProjects'
import { useCriteria } from '@/hooks/useCriteria'
import { useSearchRuns } from '@/hooks/useSearchRuns'
import { useScreeningRuns } from '@/hooks/useScreening'
import { useFulltextStatus } from '@/hooks/useFulltext'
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
  // Full-text counts only matter once something was included at the abstract stage.
  const { data: rounds } = useCalibrationRounds(projectId)
  const { data: fulltext } = useFulltextStatus(projectId, (project?.included_count ?? 0) > 0)

  if (!project) return { steps: undefined, input: undefined, isLoading }

  const input: WorkflowInput = {
    project,
    criteria: criteria ?? null,
    searching: searchRuns?.some((r) => r.status === 'locked') ?? false,
    screeningRuns: screeningRuns ?? [],
    fulltext: fulltext ?? null,
    calibration: latestCompleteRound(rounds) ?? null,
  }
  return { steps: workflowSteps(input), input, isLoading }
}
