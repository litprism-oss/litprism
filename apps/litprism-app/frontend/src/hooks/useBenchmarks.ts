import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { BenchmarkCriteria, BenchmarkRunIn } from '@/lib/types'

export function useBenchmarks() {
  return useQuery({
    queryKey: ['benchmarks'],
    queryFn: api.benchmarks.list,
    // Poll while any run is in progress.
    refetchInterval: (query) =>
      query.state.data?.some((d) => ['pending', 'running', 'paused'].includes(d.latest_run?.status ?? ''))
        ? 3000
        : false,
  })
}

export function useStartBenchmark() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ slug, ...body }: BenchmarkRunIn & { slug: string }) =>
      api.benchmarks.start(slug, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['benchmarks'] })
      qc.invalidateQueries({ queryKey: ['benchmarks', 'compare'] })
    },
  })
}

export function useBenchmarkCriteriaCheck() {
  return useMutation({
    mutationFn: ({ slug, criteria }: { slug: string; criteria?: BenchmarkCriteria }) =>
      api.benchmarks.criteriaCheck(slug, criteria),
  })
}

export function useBenchmarkCompare(anyRunning: boolean) {
  return useQuery({
    queryKey: ['benchmarks', 'compare'],
    queryFn: api.benchmarks.compare,
    // A finished run adds a row: keep the table fresh while one is in progress.
    refetchInterval: anyRunning ? 5000 : false,
  })
}

export function useResumeBenchmark() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => api.benchmarks.resume(runId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['benchmarks'] }),
  })
}

export function useCancelBenchmark() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => api.benchmarks.cancel(runId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['benchmarks'] }),
  })
}
