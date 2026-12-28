import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ProjectCreate, ProjectOut, ProjectUpdate, SampleProjectCreate } from '@/lib/types'

export function useProjects() {
  return useQuery({ queryKey: ['projects'], queryFn: api.projects.list })
}

export function useProject(id: string) {
  return useQuery({
    queryKey: ['projects', id],
    queryFn: () => api.projects.get(id),
    enabled: !!id,
  })
}

export function useCreateProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ProjectCreate) => api.projects.create(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['projects'] }),
  })
}

/** One-click sample review: returns the existing sample unless `fresh` is set. */
export function useCreateSampleProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: SampleProjectCreate) => api.projects.createSample(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['projects'] }),
  })
}

export function useUpdateProject(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ProjectUpdate) => api.projects.update(id, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['projects', id] })
    },
  })
}

export function useDeleteProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.projects.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['projects'] }),
  })
}

/**
 * Creates a project and, when given, its first criteria version. If saving the criteria fails
 * the project still exists; `criteriaError` says so, so the page can send the user on anyway.
 */
export function useCreateReview() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({
      project,
      criteria,
    }: {
      project: ProjectCreate
      criteria?: { inclusion: string[]; exclusion: string[] }
    }): Promise<{ project: ProjectOut; criteriaError: string | null }> => {
      const created = await api.projects.create(project)
      if (!criteria) return { project: created, criteriaError: null }
      try {
        await api.criteria.create(created.id, criteria)
        return { project: created, criteriaError: null }
      } catch (err) {
        return {
          project: created,
          criteriaError: err instanceof Error ? err.message : 'Could not save criteria',
        }
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['projects'] }),
  })
}
