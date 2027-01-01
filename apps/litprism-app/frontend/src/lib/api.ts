import type {
  MeOut,
  ActiveTasksOut,
  NotificationListOut,
  NotificationOut,
  NotificationSettingsIn,
  NotificationSettingsOut,
  ProjectOut,
  ProjectCreate,
  SampleProjectCreate,
  ProjectUpdate,
  SearchRunOut,
  SearchRunCreate,
  SearchRunUpdate,
  SearchPreviewRequest,
  SearchPreviewResponse,
  ArticleListOut,
  ArticleWithResultListOut,
  UploadRecordOut,
  UploadPatch,
  UploadResponseOut,
  UploadDryRunOut,
  ArticleCountsOut,
  DuplicateListOut,
  PRISMAFlowCounts,
  MethodsText,
  ReadinessItem,
  CriteriaOut,
  CriteriaCheckOut,
  CriteriaCreate,
  StaleCountOut,
  ScreeningRunOut,
  ScreeningRunCreate,
  ScreeningPreviewResult,
  ScreeningResultOut,
  SpotcheckSummaryOut,
  SpotcheckVerdictRequest,
  ScreeningDecision,
  EnrichmentStatusOut,
  FulltextScreeningEligibilityOut,
  FulltextStatusOut,
  ExclusionReason,
  RetryFailedOut,
  LabelCheckOut,
  BenchmarkDatasetOut,
  BenchmarkRunOut,
  AiQuotaOut,
  BenchmarkRunIn,
  BenchmarkCriteria,
  BenchmarkCompareRow,
  ActivityEventListOut,
  CalibrationCall,
  CalibrationItemOut,
  CalibrationRoundDetail,
  CalibrationRoundOut,
  ActivityFilter,
} from '@/lib/types'
import { getAccessToken } from '@/lib/supabase'

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

/** fetch against the API with the user's access token attached (when logged in). */
export async function authFetch(path: string, options?: RequestInit): Promise<Response> {
  const token = await getAccessToken()
  return fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: {
      ...options?.headers,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  })
}

/** The backend's `detail` is a string, or `{ error, message }` for upload problems. */
export function errorMessage(body: unknown, fallback = 'Request failed'): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  const message = (detail as { message?: unknown } | undefined)?.message
  return typeof message === 'string' ? message : fallback
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await authFetch(path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options?.headers },
  })
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(errorMessage(error))
  }
  // 204 No Content (the delete routes) has no body to parse
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  me: {
    get: () => request<MeOut>('/me'),
    aiQuota: (model?: string) =>
      request<AiQuotaOut>(model ? `/me/ai-quota?model=${encodeURIComponent(model)}` : '/me/ai-quota'),
  },
  tasks: {
    active: () => request<ActiveTasksOut>('/tasks/active'),
  },
  notifications: {
    list: () => request<NotificationListOut>('/notifications'),
    markRead: (id: string) => request<NotificationOut>(`/notifications/${id}/read`, { method: 'POST' }),
    readAll: () => request<void>('/notifications/read-all', { method: 'POST' }),
    getSettings: () => request<NotificationSettingsOut>('/me/notification-settings'),
    putSettings: (body: NotificationSettingsIn) =>
      request<NotificationSettingsOut>('/me/notification-settings', {
        method: 'PUT',
        body: JSON.stringify(body),
      }),
    sendTest: () =>
      request<{ message: string }>('/me/notification-settings/test', { method: 'POST' }),
  },
  benchmarks: {
    list: () => request<BenchmarkDatasetOut[]>('/benchmarks'),
    start: (slug: string, body: BenchmarkRunIn) =>
      request<BenchmarkRunOut>(`/benchmarks/${slug}/run`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    /** No body checks the published criteria; a body checks that reworded variant. */
    criteriaCheck: (slug: string, criteria?: BenchmarkCriteria) =>
      request<CriteriaCheckOut>(`/benchmarks/${slug}/criteria-check`, {
        method: 'POST',
        ...(criteria ? { body: JSON.stringify(criteria) } : {}),
      }),
    compare: () => request<BenchmarkCompareRow[]>('/benchmarks/compare'),
    resume: (runId: string) =>
      request<BenchmarkRunOut>(`/benchmarks/runs/${runId}/resume`, { method: 'POST' }),
    cancel: (runId: string) =>
      request<BenchmarkRunOut>(`/benchmarks/runs/${runId}/cancel`, { method: 'POST' }),
  },
  projects: {
    list: () => request<ProjectOut[]>('/projects'),
    get: (id: string) => request<ProjectOut>(`/projects/${id}`),
    create: (body: ProjectCreate) =>
      request<ProjectOut>('/projects', { method: 'POST', body: JSON.stringify(body) }),
    createSample: (body: SampleProjectCreate) =>
      request<ProjectOut>('/projects/sample', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: ProjectUpdate) =>
      request<ProjectOut>(`/projects/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    delete: (id: string) =>
      request<void>(`/projects/${id}`, { method: 'DELETE' }),
  },
  searchRuns: {
    list: (projectId: string) =>
      request<SearchRunOut[]>(`/projects/${projectId}/search-runs`),
    get: (projectId: string, runId: string) =>
      request<SearchRunOut>(`/projects/${projectId}/search-runs/${runId}`),
    create: (projectId: string, body: SearchRunCreate) =>
      request<SearchRunOut>(`/projects/${projectId}/search-runs`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    update: (projectId: string, runId: string, body: SearchRunUpdate) =>
      request<SearchRunOut>(`/projects/${projectId}/search-runs/${runId}`, {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    execute: (projectId: string, runId: string) =>
      request<SearchRunOut>(`/projects/${projectId}/search-runs/${runId}/execute`, {
        method: 'POST',
      }),
    preview: (projectId: string, body: SearchPreviewRequest) =>
      request<SearchPreviewResponse>(`/projects/${projectId}/search-runs/preview`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    articles: (projectId: string, runId: string, page = 1, pageSize = 50) =>
      request<ArticleListOut>(
        `/projects/${projectId}/search-runs/${runId}/articles?page=${page}&page_size=${pageSize}`,
      ),
  },
  upload: {
    upload: (projectId: string, formData: FormData) =>
      request<UploadResponseOut>(`/projects/${projectId}/upload`, {
        method: 'POST',
        body: formData,
        headers: {},
      }),
    list: (projectId: string) =>
      request<UploadRecordOut[]>(`/projects/${projectId}/uploads`),
    update: (projectId: string, uploadId: string, body: UploadPatch) =>
      request<UploadRecordOut>(`/projects/${projectId}/uploads/${uploadId}`, {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    /** Parse the file without saving anything, so the user can check it first. */
    dryRun: async (projectId: string, file: File): Promise<UploadDryRunOut> => {
      const form = new FormData()
      form.append('file', file)
      const res = await authFetch(`/projects/${projectId}/upload?dry_run=true`, {
        method: 'POST',
        body: form,
      })
      if (!res.ok) {
        const error = await res.json().catch(() => ({ detail: res.statusText }))
        throw new Error(errorMessage(error))
      }
      return res.json() as Promise<UploadDryRunOut>
    },
  },
  enrichment: {
    status: (projectId: string, uploadRecordId?: string) => {
      const qs = uploadRecordId ? `?upload_record_id=${uploadRecordId}` : ''
      return request<EnrichmentStatusOut>(
        `/projects/${projectId}/enrichment/status${qs}`,
      )
    },
  },
  articles: {
    list: (
      projectId: string,
      params?: {
        source_query_id?: string
        upload_record_id?: string
        enrichment_status?: string
        missing?: string
        view?: string
        q?: string
        source?: string
        year?: number
        page?: number
        page_size?: number
      },
    ) => {
      const qs = new URLSearchParams()
      if (params?.source_query_id) qs.set('source_query_id', params.source_query_id)
      if (params?.upload_record_id) qs.set('upload_record_id', params.upload_record_id)
      if (params?.enrichment_status) qs.set('enrichment_status', params.enrichment_status)
      if (params?.missing) qs.set('missing', params.missing)
      if (params?.view) qs.set('view', params.view)
      if (params?.q) qs.set('q', params.q)
      if (params?.source) qs.set('source', params.source)
      if (params?.year) qs.set('year', String(params.year))
      if (params?.page) qs.set('page', String(params.page))
      if (params?.page_size) qs.set('page_size', String(params.page_size))
      return request<ArticleListOut>(
        `/projects/${projectId}/articles${qs.toString() ? '?' + qs : ''}`,
      )
    },
    counts: (projectId: string) =>
      request<ArticleCountsOut>(`/projects/${projectId}/articles/counts`),
    duplicates: (projectId: string, page = 1, pageSize = 50) =>
      request<DuplicateListOut>(
        `/projects/${projectId}/duplicates?page=${page}&page_size=${pageSize}`,
      ),
  },
  prisma: {
    counts: (projectId: string) =>
      request<PRISMAFlowCounts>(`/projects/${projectId}/prisma-counts`),
    methodsText: (projectId: string) =>
      request<MethodsText>(`/projects/${projectId}/methods-text`),
    readiness: (projectId: string) =>
      request<ReadinessItem[]>(`/projects/${projectId}/report-readiness`),
  },
  criteria: {
    get: (projectId: string) =>
      request<CriteriaOut>(`/projects/${projectId}/criteria`),
    history: (projectId: string) =>
      request<CriteriaOut[]>(`/projects/${projectId}/criteria/history`),
    getCheck: (projectId: string) =>
      request<CriteriaCheckOut>(`/projects/${projectId}/criteria/check`),
    runCheck: (projectId: string) =>
      request<CriteriaCheckOut>(`/projects/${projectId}/criteria/check`, { method: 'POST' }),
    staleCount: (projectId: string) =>
      request<StaleCountOut>(`/projects/${projectId}/screening/stale-count`),
    create: (projectId: string, body: CriteriaCreate) =>
      request<CriteriaOut>(`/projects/${projectId}/criteria`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  },
  screening: {
    labelCheck: async (projectId: string, file: File): Promise<LabelCheckOut> => {
      const form = new FormData()
      form.append('file', file)
      const res = await authFetch(`/projects/${projectId}/screening/label-check`, {
        method: 'POST',
        body: form,
      })
      if (!res.ok) {
        const error = await res.json().catch(() => ({ detail: res.statusText }))
        throw new Error((error as { detail?: string }).detail ?? 'Request failed')
      }
      return res.json() as Promise<LabelCheckOut>
    },
    labelCheckSample: (projectId: string) =>
      request<LabelCheckOut>(`/projects/${projectId}/screening/label-check/sample`, {
        method: 'POST',
      }),
    start: (projectId: string, body: ScreeningRunCreate) =>
      request<ScreeningRunOut>(`/projects/${projectId}/screening/run`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    runs: (projectId: string) =>
      request<ScreeningRunOut[]>(`/projects/${projectId}/screening/runs`),
    get: (projectId: string, runId: string) =>
      request<ScreeningRunOut>(`/projects/${projectId}/screening/runs/${runId}`),
    resume: (projectId: string, runId: string) =>
      request<ScreeningRunOut>(`/projects/${projectId}/screening/runs/${runId}/resume`, {
        method: 'POST',
      }),
    cancel: (projectId: string, runId: string) =>
      request<ScreeningRunOut>(`/projects/${projectId}/screening/runs/${runId}/cancel`, { method: 'POST' }),
    retryFailed: (projectId: string, runId: string) =>
      request<RetryFailedOut>(`/projects/${projectId}/screening/runs/${runId}/retry-failed`, { method: 'POST' }),
    deleteRun: (projectId: string, runId: string) =>
      request<void>(`/projects/${projectId}/screening/runs/${runId}`, { method: 'DELETE' }),
    preview: (
      projectId: string,
      body: { criteria: { inclusion: string[]; exclusion: string[] }; articles: { id: string; title: string; abstract: string | null }[] },
    ) =>
      request<ScreeningPreviewResult[]>(`/projects/${projectId}/screening/preview`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    startFulltext: (projectId: string, body: ScreeningRunCreate) =>
      request<ScreeningRunOut>(`/projects/${projectId}/screening/fulltext-run`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    fulltextEligibility: (projectId: string) =>
      request<FulltextScreeningEligibilityOut>(
        `/projects/${projectId}/screening/fulltext-eligibility`,
      ),
  },
  screeningResults: {
    list: (
      projectId: string,
      params?: {
        run_id?: string
        /** The review's results under one criteria version and stage, whichever run wrote them. */
        criteria_id?: string
        stage?: 'abstract' | 'fulltext'
        decision?: ScreeningDecision
        spotcheck?: 'pending' | 'done'
        /** Only articles that go to full text (abstract include or uncertain). */
        fulltext_candidate?: boolean
        page?: number
        page_size?: number
      },
    ) => {
      const qs = new URLSearchParams()
      if (params?.spotcheck) qs.set('spotcheck', params.spotcheck)
      if (params?.run_id) qs.set('run_id', params.run_id)
      if (params?.criteria_id) qs.set('criteria_id', params.criteria_id)
      if (params?.stage) qs.set('stage', params.stage)
      if (params?.decision) qs.set('decision', params.decision)
      if (params?.fulltext_candidate) qs.set('fulltext_candidate', 'true')
      if (params?.page) qs.set('page', String(params.page))
      if (params?.page_size) qs.set('page_size', String(params.page_size))
      return request<ArticleWithResultListOut>(
        `/projects/${projectId}/screening/results${qs.toString() ? '?' + qs : ''}`,
      )
    },
    spotcheckSummary: (projectId: string) =>
      request<SpotcheckSummaryOut>(`/projects/${projectId}/screening/spotcheck-summary`),
    spotcheck: (projectId: string, articleId: string, body: SpotcheckVerdictRequest) =>
      request<ScreeningResultOut>(`/projects/${projectId}/screening/${articleId}/spotcheck`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    override: (
      projectId: string,
      articleId: string,
      body: {
        decision: ScreeningDecision
        note?: string
        exclusion_reason?: ExclusionReason
        /** The result row to change (its stage decides whether a reason is required). */
        result_id?: string
        stage?: 'abstract' | 'fulltext'
      },
    ) =>
      request<ScreeningResultOut>(
        `/projects/${projectId}/screening/${articleId}/override`,
        { method: 'POST', body: JSON.stringify(body) },
      ),
  },
  export_: {
    download: (projectId: string, format: string) =>
      authFetch(`/projects/${projectId}/export/${format}`).then(r => r.blob()),
  },
  calibration: {
    list: (projectId: string) =>
      request<CalibrationRoundOut[]>(`/projects/${projectId}/calibration`),
    get: (projectId: string, roundId: string) =>
      request<CalibrationRoundDetail>(`/projects/${projectId}/calibration/${roundId}`),
    start: (projectId: string, sampleSize = 10) =>
      request<CalibrationRoundDetail>(`/projects/${projectId}/calibration`, {
        method: 'POST',
        body: JSON.stringify({ sample_size: sampleSize }),
      }),
    decide: (projectId: string, roundId: string, itemId: string, decision: CalibrationCall) =>
      request<CalibrationItemOut>(`/projects/${projectId}/calibration/${roundId}/items/${itemId}`, {
        method: 'POST',
        body: JSON.stringify({ decision }),
      }),
  },
  activity: {
    list: (
      projectId: string,
      opts: { kind?: ActivityFilter; before?: string | null; limit?: number } = {},
    ) => {
      const params = new URLSearchParams()
      if (opts.kind && opts.kind !== 'all') params.set('kind', opts.kind)
      if (opts.before) params.set('before', opts.before)
      if (opts.limit) params.set('limit', String(opts.limit))
      const qs = params.toString()
      return request<ActivityEventListOut>(`/projects/${projectId}/activity${qs ? `?${qs}` : ''}`)
    },
  },
  fulltext: {
    trigger: (projectId: string) =>
      request<{ queued: number; message: string }>(
        `/projects/${projectId}/fulltext/retrieve`,
        { method: 'POST' },
      ),
    status: (projectId: string) =>
      request<FulltextStatusOut>(`/projects/${projectId}/fulltext/status`),
    /** Mark an article's full text not retrievable, or undo that. */
    setStatus: (projectId: string, articleId: string, status: 'not_retrievable' | 'pending') =>
      request<{ article_id: string; fulltext_status: string | null }>(
        `/projects/${projectId}/fulltext/${articleId}`,
        { method: 'PATCH', body: JSON.stringify({ status }) },
      ),
  },
}
