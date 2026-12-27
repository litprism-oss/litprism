import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'

export function useUploadFile(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (formData: FormData) => api.upload.upload(projectId, formData),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['uploads', projectId] })
      qc.invalidateQueries({ queryKey: ['projects', projectId] })
      qc.invalidateQueries({ queryKey: ['articles', projectId] })
      qc.invalidateQueries({ queryKey: ['articleCounts', projectId] })
    },
  })
}

export function useUploads(projectId: string) {
  return useQuery({
    queryKey: ['uploads', projectId],
    queryFn: () => api.upload.list(projectId),
    enabled: !!projectId,
  })
}

export function useUploadDryRun(projectId: string) {
  return useMutation({
    mutationFn: (file: File) => api.upload.dryRun(projectId, file),
  })
}
