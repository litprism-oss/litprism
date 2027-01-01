export type ReviewType =
  | 'systematic'
  | 'scoping'
  | 'rapid'
  | 'literature'
  | 'state_of_art'

/** `GET /me`. No credits field yet: Session 16.3 adds it, and the credits chip with it. */
export type NotificationKind =
  | 'screening_done'
  | 'screening_failed'
  | 'fulltext_done'
  | 'benchmark_done'
  | 'batch_done'
  | 'paused_daily_limit'

export interface NotificationOut {
  id: string
  project_id: string | null
  kind: NotificationKind
  title: string
  body: string
  link: string
  created_at: string
  read_at: string | null
}

export interface NotificationListOut {
  items: NotificationOut[]
  unread_count: number
}

export type ActiveTaskKind = 'screening' | 'batch_screening' | 'benchmark' | 'fulltext' | 'search'

/** One task running right now: `GET /tasks/active`. */
export interface ActiveTaskOut {
  kind: ActiveTaskKind
  project_id: string | null
  project_name: string | null
  title: string
  done: number | null
  total: number | null
  errors: number
  started_at: string | null
  detail: string | null
  link: string
  run_id: string | null
  status: 'running' | 'paused'
  resume_at: string | null
  /** The model's requests-per-minute limit; the paced rate drives the time left. Null = unpaced. */
  rpm_limit: number | null
}

export interface ActiveTasksOut {
  tasks: ActiveTaskOut[]
}

export type EmailNotifications = 'long' | 'all' | 'off'

export interface NotificationSettingsIn {
  notify_email: string | null
  email_notifications: EmailNotifications
}

export interface NotificationSettingsOut extends NotificationSettingsIn {
  account_email: string | null
  email_configured: boolean
}

export interface MeOut {
  id: string
  email: string | null
  display_name: string | null
  avatar_url: string | null
  is_anonymous: boolean
  is_admin: boolean
  /** The configured screening model can run as a batch (Gemini only). */
  batch_supported: boolean
}

export interface ProjectOut {
  id: string
  name: string
  description: string | null
  research_question: string | null
  review_type: ReviewType
  sample_slug: string | null
  created_at: string
  article_count: number
  screened_count: number
  included_count: number
  uncertain_count: number
  has_criteria: boolean
}

export interface SampleProjectCreate {
  slug?: string
  fresh?: boolean
}

export interface ProjectCreate {
  name: string
  description?: string
  research_question?: string
  review_type: ReviewType
}

export interface ProjectUpdate {
  name?: string
  description?: string
  research_question?: string
}

export interface SourceQueryOut {
  id: string
  source: string
  interface: string
  query_string: string
  filters_applied: Record<string, unknown>
  filters_human_readable: string
  searched_at: string
  result_count: number
}

export interface SearchRunOut {
  id: string
  project_id: string
  review_type: ReviewType
  query_natural: string | null
  query_generated: string | null
  query_final: string | null
  filters: Record<string, unknown> | null
  sources: string[]
  status: 'draft' | 'locked' | 'completed' | 'failed'
  locked_at: string | null
  completed_at: string | null
  created_at: string
  source_queries: SourceQueryOut[]
}

export interface SearchRunCreate {
  review_type: string
  query_natural?: string
  filters?: Record<string, unknown>
  sources?: string[]
}

export interface SearchRunUpdate {
  query_natural?: string
  query_final?: string
  // query_generated — add when PICO-to-query generation is implemented (Session 10)
  filters?: Record<string, unknown>
  sources?: string[]
}

export interface SearchPreviewRequest {
  query_final: string
  filters?: Record<string, unknown>
  sources?: string[]
}

export interface SearchPreviewSource {
  source: string
  estimated_count: number
  sample_titles: string[]
  error: string | null
}

export interface SearchPreviewResponse {
  total_estimated: number
  sources: SearchPreviewSource[]
  query_translations: Record<string, string>
}

export interface ArticleOut {
  id: string
  pmid: string | null
  doi: string | null
  source: string
  upload_format: string | null
  title: string
  abstract: string | null
  authors: Array<{ last_name: string; fore_name?: string | null }>
  journal: string | null
  pub_date: string | null
  publication_year: number | null
  created_at: string
  decision: ScreeningDecision | null
  fulltext_status: string | null
}

export interface ArticleCountsOut {
  kept: number
  duplicates: number
  no_abstract: number
  not_screened: number
}

export interface DuplicateOut {
  id: string
  duplicate_title: string | null
  kept_article_id: string
  kept_title: string | null
  match_type: string
  similarity_score: number | null
}

export interface DuplicateListOut {
  items: DuplicateOut[]
  total: number
  page: number
  page_size: number
}

export interface UploadDryRunOut {
  dry_run: boolean
  total_parsed: number
  has_title: number
  has_abstract: number
  has_authors: number
  has_doi: number
  sample_titles: string[]
  suggested_source: string | null
}

export interface ArticleListOut {
  items: ArticleOut[]
  total: number
  page: number
  page_size: number
}

export interface ArticleQualitySummary {
  total: number
  has_title: number
  has_abstract: number
  has_authors: number
  has_doi: number
}

export interface UploadRecordOut {
  id: string
  filename: string
  format: string
  uploaded_at: string
  record_count: number
  source_label: string | null
  search_strategy_used: string | null
  limits_applied: string | null
  platform: string | null
  date_searched: string | null
}

export interface UploadPatch {
  source_label?: string | null
  platform?: string | null
  date_searched?: string | null
  search_strategy_used?: string | null
}

export interface UploadResponseOut {
  upload_id: string
  filename: string
  format: string
  total_parsed: number
  new_articles: number
  duplicates_found: number
  project_id: string
  enrichment_queued: number
}

export interface EnrichmentStatusOut {
  total: number
  pending: number
  enriched: number
  not_found: number
  skipped: number
  has_abstract: number
  has_title: number
  has_doi: number
  has_authors: number
}

export interface CriteriaOut {
  id: string
  project_id: string
  version: number
  inclusion: string[]
  exclusion: string[]
  uncertain_threshold: number
  created_at: string
  superseded_at: string | null
}

export interface CriteriaOption {
  label: string
  rewrite: string
}

export type CriteriaIssueKind =
  | 'ambiguous'
  | 'overlapping'
  | 'contradictory'
  | 'not_checkable_from_abstract'
  | 'missing_definition'

export interface CriteriaIssue {
  criterion: string
  kind: CriteriaIssueKind
  question: string
  options: CriteriaOption[]
  severity: 'high' | 'low'
}

export interface CriteriaCheckOut {
  id: string | null
  criteria_id: string | null
  issues: CriteriaIssue[]
  model_used: string
  created_at: string | null
}

export interface CriteriaCreate {
  inclusion: string[]
  exclusion: string[]
  uncertain_threshold?: number
}

export interface StaleCountOut {
  project_id: string
  active_criteria_version: number
  stale_results: number
  unscreened: number
  total_articles: number
}

/** One Google batch job of a batch run. */
export interface BatchJobOut {
  name: string
  state: 'pending' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'expired'
  request_count: number
}

export type RunMode = 'live' | 'batch'

export interface ScreeningRunOut {
  id: string
  project_id: string
  stage: 'abstract' | 'fulltext'
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'
  criteria_id: string
  total_articles: number
  screened_count: number
  error_count: number
  chunk_size: number
  reviewer_name: string | null
  review_notes: string | null
  included_count: number | null
  spotcheck_rate: number | null
  spotcheck_min: number | null
  auto_retry_pending: boolean
  mode: RunMode
  batch_jobs: BatchJobOut[] | null
  batch_submitted_at: string | null
  batch_checked_at: string | null
  /** A batch run still waiting on Google (not the per-record progress bar). */
  batch_waiting: boolean
  batch_error: string | null
  /** 'daily_limit' when the AI's daily limit paused the run; null for a pause by a person. */
  paused_reason: string | null
  /** When a daily-limit pause continues by itself. */
  resume_at: string | null
  /** Set when a run is started: AI calls counted today, and left (when LLM_DAILY_LIMIT is set). */
  daily_calls_used: number | null
  daily_calls_left: number | null
  /** Set when a run is started: AI calls to make, minutes at the model's limit (null = unpaced). */
  estimated_calls: number | null
  expected_minutes: number | null
  rpm_limit: number | null
  started_at: string | null
  completed_at: string | null
  resumed_at: string | null
  created_at: string
}

export interface PreviewCriteriaHit {
  criterion: string
  criterion_type: 'inclusion' | 'exclusion'
  assessment: 'confirmed' | 'refuted' | 'unassessable'
  supporting_quote: string | null
  unassessable_reason: string | null
}

export interface ScreeningPreviewResult {
  article_id: string
  decision: 'include' | 'exclude' | 'uncertain'
  confidence: number
  reasoning: string
  criteria_hits: PreviewCriteriaHit[]
  model_used: string
}

export interface ScreeningRunCreate {
  stage?: 'abstract' | 'fulltext'
  chunk_size?: number
  concurrency?: number
  /** Share of the model's excludes a human will check. Omit for the review type's default; 0 = off. */
  spotcheck_rate?: number
  spotcheck_min?: number
  /** 'batch' = Google's Batch API: cheaper, results within 24 hours (Gemini only). */
  mode?: RunMode
}

export type SpotcheckVerdict = 'confirmed' | 'overturned'

export interface SpotcheckVerdictRequest {
  verdict: SpotcheckVerdict
  decision?: 'include' | 'uncertain'
  note?: string
}

export interface SpotcheckSummaryOut {
  enabled: boolean
  run_id: string | null
  rate: number | null
  minimum: number | null
  excluded_total: number
  sample_size: number
  checked: number
  confirmed: number
  overturned: number
  estimated_miss_rate: number | null
  ci_low: number | null
  ci_high: number | null
  advice: 'expand_sample' | null
}

export type ScreeningProgressEvent =
  | { event: 'screening_progress'; article_id: string; decision: string; confidence: number; processed: number; total: number }
  | { event: 'screening_complete'; total_processed: number; included: number; excluded: number; uncertain: number }
  | { event: 'screening_error'; article_id: string; message: string }

export interface PRISMAFlowCounts {
  db_records: number
  other_records: number
  duplicates_removed: number
  records_screened: number
  excluded_screening: number
  uncertain: number
  fulltext_assessed: number | null
  fulltext_excluded: number | null
  studies_included: number
  abstract_passed_no_fulltext: number
  reports_sought: number
  reports_not_retrieved: number
  fulltext_excluded_by_reason: Record<string, number>
  excluded_by_automation: number
  excluded_by_human: number
  automation_excluded_spotchecked: number
}

export interface MethodsText {
  text: string
  placeholders: string[]
}

export interface ReadinessItem {
  key: string
  ok: boolean
  detail: string
  fix_url: string | null
}

export type ExclusionReason =
  | 'wrong_population'
  | 'wrong_intervention'
  | 'wrong_comparator'
  | 'wrong_outcome'
  | 'wrong_study_design'
  | 'wrong_publication_type'
  | 'duplicate_report'
  | 'not_in_language'
  | 'other'

export type ScreeningDecision = 'include' | 'exclude' | 'uncertain' | 'error'
export type CriteriaAssessment = 'confirmed' | 'refuted' | 'unassessable'

export interface CriteriaHitOut {
  criterion: string
  criterion_type: 'inclusion' | 'exclusion'
  assessment: CriteriaAssessment
  supporting_quote: string | null
  quote_location: 'title' | 'abstract' | null
  unassessable_reason: string | null
}

export interface ScreeningResultOut {
  id: string
  article_id: string
  decision: ScreeningDecision
  confidence: number
  reasoning: string
  criteria_hits: CriteriaHitOut[]
  stage: 'abstract' | 'fulltext'
  model_used: string
  screened_at: string
  human_override: boolean
  human_decision: string | null
  human_note: string | null
  prompt_version: string | null
  temperature: number | null
  seed: number | null
  criteria_version: number | null
  exclusion_reason: ExclusionReason | null
  suggested_reason: ExclusionReason | null
  spotcheck: boolean
  spotcheck_verdict: SpotcheckVerdict | null
}

export interface ArticleWithResult extends ArticleOut {
  screening_result: ScreeningResultOut | null
}

export interface ArticleWithResultListOut {
  items: ArticleWithResult[]
  total: number
  page: number
  page_size: number
}

export interface RetryFailedOut {
  deleted: number
  requeued: number
  run_id: string
}

export interface FulltextStatusOut {
  total: number
  pending: number
  retrieved: number
  unavailable: number
  error: number
  not_attempted: number
  not_retrievable: number
}

export interface FulltextScreeningEligibilityOut {
  eligible: number
  candidates_total: number
  retrieved: number
  unavailable: number
  assessed: number
}

export interface LabelCheckOut {
  uploaded: number
  matched: number
  unmatched: number
  relevant: number
  recall: number | null
  precision: number | null
  specificity: number | null
  work_saved: number
  missed: number
  missed_titles: string[]
}

export interface BenchmarkMetrics {
  n: number
  relevant: number
  errors: number
  recall: number | null
  precision: number | null
  specificity: number | null
  work_saved: number
  missed: number
  kept?: number
  uncertain?: number
  missed_records?: { title: string; reasoning: string }[]
  /** Repeated runs: `recall` etc. are the mean; these are the spread over the passes. */
  recall_min?: number | null
  recall_max?: number | null
  precision_min?: number | null
  precision_max?: number | null
  work_saved_min?: number | null
  work_saved_max?: number | null
  passes?: number
  /** Relevant records missed in some passes but not all. */
  unstable_records?: { title: string; missed_in: number; passes: number }[]
}

/** `GET /me/ai-quota`: AI calls counted today, and left when the daily limit is known. */
export interface AiQuotaOut {
  daily_calls_used: number | null
  daily_calls_left: number | null
  /** Requests per minute allowed for the model asked about (or the default); null = unpaced. */
  rpm_limit: number | null
}

export interface BenchmarkRunOut {
  id: string
  dataset_id: string
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed'
  total: number
  processed: number
  model_used: string | null
  metrics: BenchmarkMetrics | null
  error: string | null
  created_at: string
  completed_at: string | null
  strategy: BenchmarkStrategy
  model: string | null
  calls: number
  input_tokens: number | null
  output_tokens: number | null
  duration_seconds: number | null
  excluded_from_scoring: number
  estimated_calls: number | null
  escalation_model: string | null
  escalated: number | null
  escalation_note: string | null
  mode: RunMode
  batch_jobs: BatchJobOut[] | null
  batch_submitted_at: string | null
  batch_checked_at: string | null
  paused_reason: string | null
  resume_at: string | null
  daily_calls_used: number | null
  daily_calls_left: number | null
  /** Set when a run is started. */
  expected_minutes: number | null
  rpm_limit: number | null
  repeats: number
  /** Metrics of each pass when repeats > 1. */
  repeat_metrics: BenchmarkMetrics[] | null
  /** The reworded criteria this run screened with; null = the published wording. */
  criteria: BenchmarkCriteria | null
  criteria_label: string | null
}

export interface BenchmarkCriteria {
  inclusion: string[]
  exclusion: string[]
}

export type BenchmarkStrategy =
  | 'baseline'
  | 'two-pass'
  | 'per-criterion'
  | 'few-shot'
  | 'escalate'
  | 'two-pass-escalate'

export interface BenchmarkRunIn {
  strategy: BenchmarkStrategy
  model: string | null
  escalation_model: string | null
  mode?: RunMode
  /** Screen the dataset this many times (1-5). */
  repeats?: number
  /** Reworded criteria to screen with instead of the published ones. */
  criteria?: BenchmarkCriteria
  criteria_label?: string
}

export interface BenchmarkCompareRow {
  dataset_slug: string
  dataset_name: string
  strategy: BenchmarkStrategy
  model: string | null
  run_id: string
  completed_at: string | null
  metrics: BenchmarkMetrics
  calls: number
  input_tokens: number | null
  output_tokens: number | null
  duration_seconds: number | null
  excluded_from_scoring: number
  escalation_model: string | null
  escalated: number | null
  escalated_share: number | null
  repeats: number
  /** null = the published wording. */
  criteria_label: string | null
  criteria: BenchmarkCriteria | null
}

export interface BenchmarkDatasetOut {
  slug: string
  name: string
  description: string
  source: string | null
  criteria: { inclusion: string[]; exclusion: string[] }
  record_count: number
  relevant_count: number
  records_with_abstract: number
  default_escalation_model: string | null
  latest_run: BenchmarkRunOut | null
}

export interface ActivityEventOut {
  id: string
  kind: string
  summary: string
  detail: Record<string, unknown> | null
  created_at: string
  user_id: string | null
  user_name: string | null
  user_initials: string | null
}

export interface ActivityEventListOut {
  items: ActivityEventOut[]
  next_before: string | null
}

export type ActivityFilter = 'all' | 'overrides' | 'criteria' | 'runs'

// Calibration (Session 18.4)
export type CalibrationCall = 'include' | 'exclude' | 'unsure'

export interface CalibrationItemOut {
  id: string
  article_id: string
  title: string
  abstract: string | null
  journal: string | null
  user_decision: CalibrationCall | null
  decided_at: string | null
  // Null until the user has decided this item.
  model_decision: string | null
  model_confidence: number | null
  model_reasoning: string | null
  criteria_hits: PreviewCriteriaHit[] | null
  agrees: boolean | null
}

export interface DisagreementCriterion {
  criterion_id: string
  text: string
  count: number
}

export interface CalibrationSummary {
  total: number
  agreement: number
  disagreements: number
  /** Items the model could not assess; left out of agreement and kappa. */
  errors: number
  kappa: number | null
  kappa_band: string | null
  disagreement_criteria: DisagreementCriterion[]
}

export interface CalibrationRoundOut {
  id: string
  project_id: string
  criteria_id: string
  criteria_version: number
  created_at: string
  sample_size: number
  status: 'open' | 'complete'
  decided: number
  kappa: number | null
}

export interface CalibrationRoundDetail extends CalibrationRoundOut {
  items: CalibrationItemOut[]
  summary: CalibrationSummary | null
}
