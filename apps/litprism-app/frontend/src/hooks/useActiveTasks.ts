import { useEffect, useRef } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { finishedTasks } from '@/lib/tasks'
import type { ActiveTaskOut } from '@/lib/types'

const KEY = ['tasks', 'active'] as const

/**
 * What is running now, across all reviews. Polls every 10 s while something runs or the bell is
 * open, every 60 s otherwise. When a task drops off the list, its "finished" notice is probably
 * waiting, so refresh notifications and that review's data.
 */
export function useActiveTasks(popoverOpen = false) {
  const qc = useQueryClient()
  const previous = useRef<ActiveTaskOut[] | null>(null)
  const query = useQuery({
    queryKey: KEY,
    queryFn: api.tasks.active,
    refetchInterval: (q) => (popoverOpen || (q.state.data?.tasks.length ?? 0) > 0 ? 10_000 : 60_000),
  })
  const tasks = query.data?.tasks

  useEffect(() => {
    if (!tasks) return
    if (previous.current) {
      const done = finishedTasks(previous.current, tasks)
      if (done.length > 0) {
        qc.invalidateQueries({ queryKey: ['notifications'] })
        for (const t of done) {
          const id = t.project_id
          if (id) {
            qc.invalidateQueries({ predicate: (q) => q.queryKey.includes(id) })
          } else if (t.kind === 'benchmark') {
            qc.invalidateQueries({ queryKey: ['benchmarks'] })
          }
        }
      }
    }
    previous.current = tasks
  }, [tasks, qc])

  return { ...query, tasks: tasks ?? [] }
}
