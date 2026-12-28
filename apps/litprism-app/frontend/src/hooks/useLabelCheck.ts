import { useMutation } from '@tanstack/react-query'
import { api } from '@/lib/api'

/** Compare the AI's decisions with labels from the reviewer's own CSV. */
export function useLabelCheckFile(projectId: string) {
  return useMutation({ mutationFn: (file: File) => api.screening.labelCheck(projectId, file) })
}

/** Compare with the authors' decisions bundled with a sample review (no upload). */
export function useCompareSampleLabels(projectId: string) {
  return useMutation({ mutationFn: () => api.screening.labelCheckSample(projectId) })
}
