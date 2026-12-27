import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { CalibrationCall } from '@/lib/types'

export function useCalibrationRounds(projectId: string) {
  return useQuery({
    queryKey: ['calibration', projectId],
    queryFn: () => api.calibration.list(projectId),
    enabled: !!projectId,
    retry: false,
  })
}

export function useCalibrationRound(projectId: string, roundId: string | null) {
  return useQuery({
    queryKey: ['calibration', projectId, roundId],
    queryFn: () => api.calibration.get(projectId, roundId as string),
    enabled: !!projectId && !!roundId,
  })
}

export function useStartCalibration(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (sampleSize: number) => api.calibration.start(projectId, sampleSize),
    onSuccess: (round) => {
      qc.setQueryData(['calibration', projectId, round.id], round)
      qc.invalidateQueries({ queryKey: ['calibration', projectId] })
      qc.invalidateQueries({ queryKey: ['activity', projectId] })
    },
  })
}

export function useDecideCalibrationItem(projectId: string, roundId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { itemId: string; decision: CalibrationCall }) =>
      api.calibration.decide(projectId, roundId, v.itemId, v.decision),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['calibration', projectId] })
      qc.invalidateQueries({ queryKey: ['activity', projectId] })
    },
  })
}
