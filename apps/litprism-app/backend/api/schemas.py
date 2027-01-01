from datetime import date, datetime
from typing import Literal

from constants import ALL_SOURCES
from enums import ExclusionReason, ReviewType
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None
    research_question: str | None = None
    review_type: ReviewType


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    research_question: str | None = None


class SampleProjectCreate(BaseModel):
    slug: str = "wilson-disease"
    fresh: bool = False


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str | None
    research_question: str | None
    review_type: ReviewType
    sample_slug: str | None = None
    created_at: datetime
    # Live counts (filled by the projects routes). `included_count` uses the latest
    # screening result per article, with a human override taking precedence.
    article_count: int = 0
    screened_count: int = 0
    included_count: int = 0
    uncertain_count: int = 0
    has_criteria: bool = False
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Current user
# ---------------------------------------------------------------------------


class AiQuotaOut(BaseModel):
    """AI calls counted today (provider day, Pacific time) and, when known, how many are left."""

    daily_calls_used: int | None = None
    daily_calls_left: int | None = None
    # Requests per minute allowed for the model (the one asked for, else the default); None =
    # unpaced.
    rpm_limit: int | None = None


class MeOut(BaseModel):
    id: str
    email: str | None
    display_name: str | None
    avatar_url: str | None
    is_anonymous: bool
    is_admin: bool
    # The configured screening model can run as a batch (Gemini only).
    batch_supported: bool = False


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None
    kind: str
    title: str
    body: str
    link: str
    created_at: datetime
    read_at: datetime | None


class NotificationListOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class NotificationSettingsIn(BaseModel):
    notify_email: str | None = None
    email_notifications: Literal["long", "all", "off"] = "long"


class NotificationSettingsOut(BaseModel):
    notify_email: str | None
    account_email: str | None
    email_notifications: Literal["long", "all", "off"]
    email_configured: bool


class ActiveTaskOut(BaseModel):
    """One long task that is running right now (the bell's "Running now" list)."""

    kind: Literal["screening", "batch_screening", "benchmark", "fulltext", "search"]
    project_id: str | None
    project_name: str | None
    title: str
    done: int | None
    total: int | None
    errors: int
    started_at: datetime | None
    detail: str | None
    link: str
    run_id: str | None
    # "paused" when the AI's daily limit was reached; resume_at is when it continues by itself.
    status: str = "running"
    resume_at: datetime | None = None
    # The model's requests-per-minute limit, when the task's pace is bound by it.
    rpm_limit: int | None = None


class ActiveTasksOut(BaseModel):
    tasks: list[ActiveTaskOut]


# ---------------------------------------------------------------------------
# Search runs
# ---------------------------------------------------------------------------


class SearchRunCreate(BaseModel):
    review_type: ReviewType
    query_natural: str | None = None
    query_final: str | None = None
    filters: dict | None = None
    sources: list[str] = ALL_SOURCES


class SearchRunUpdate(BaseModel):
    query_natural: str | None = None
    query_final: str | None = None
    filters: dict | None = None
    sources: list[str] | None = None


class SourceQueryOut(BaseModel):
    id: str
    source: str
    interface: str
    query_string: str
    filters_applied: dict
    filters_human_readable: str
    searched_at: datetime
    result_count: int
    model_config = ConfigDict(from_attributes=True)


class SearchRunOut(BaseModel):
    id: str
    project_id: str
    review_type: ReviewType
    query_natural: str | None
    query_generated: str | None
    query_final: str | None
    filters: dict | None
    sources: list[str]
    status: str
    locked_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    source_queries: list[SourceQueryOut] = []
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------------


class ArticleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    pmid: str | None
    doi: str | None
    source: str
    upload_format: str | None
    title: str
    abstract: str | None
    authors: list[dict]
    journal: str | None
    pub_date: date | None
    enrichment_status: str | None
    fulltext_status: str | None
    fulltext_source: str | None
    created_at: datetime
    # Latest screening decision (human call wins); filled only by the article list route.
    decision: str | None = None

    @computed_field
    @property
    def publication_year(self) -> int | None:
        return self.pub_date.year if self.pub_date else None


class ArticleListOut(BaseModel):
    items: list[ArticleOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Criteria
# ---------------------------------------------------------------------------


class CriteriaCreate(BaseModel):
    inclusion: list[str]
    exclusion: list[str]
    uncertain_threshold: float = 0.90

    @field_validator("inclusion")
    @classmethod
    def inclusion_not_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("At least one inclusion criterion is required")
        if any(not c.strip() for c in v):
            raise ValueError("Criterion strings must not be blank")
        return v


class CriteriaOut(BaseModel):
    id: str
    project_id: str
    version: int
    inclusion: list[str]
    exclusion: list[str]
    uncertain_threshold: float
    created_at: datetime
    superseded_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class CriteriaOptionOut(BaseModel):
    label: str
    rewrite: str


class CriteriaIssueOut(BaseModel):
    criterion: str
    kind: str
    question: str
    options: list[CriteriaOptionOut]
    severity: str


class CriteriaCheckOut(BaseModel):
    """Result of a criteria check; id/criteria_id/created_at are None when not stored
    (benchmarks)."""

    id: str | None = None
    criteria_id: str | None = None
    issues: list[CriteriaIssueOut]
    model_used: str
    created_at: datetime | None = None
    model_config = ConfigDict(from_attributes=True)


class StaleCountOut(BaseModel):
    project_id: str
    active_criteria_version: int
    stale_results: int
    unscreened: int
    total_articles: int


# ---------------------------------------------------------------------------
# Screening preview (Session 7.2)
# ---------------------------------------------------------------------------


class PreviewArticle(BaseModel):
    id: str
    title: str
    abstract: str | None = None


class ScreeningPreviewRequest(BaseModel):
    criteria: CriteriaCreate
    articles: list[PreviewArticle]

    @field_validator("articles")
    @classmethod
    def max_ten_articles(cls, v: list[PreviewArticle]) -> list[PreviewArticle]:
        if not v:
            raise ValueError("At least one article is required")
        if len(v) > 10:
            raise ValueError(
                "Preview is limited to 10 articles. Use the full pipeline for larger batches."
            )
        return v


class PreviewCriteriaHit(BaseModel):
    criterion: str
    criterion_type: str
    assessment: str
    supporting_quote: str | None
    unassessable_reason: str | None


class ScreeningPreviewResult(BaseModel):
    article_id: str
    decision: str
    confidence: float
    reasoning: str
    criteria_hits: list[PreviewCriteriaHit]
    model_used: str


# ---------------------------------------------------------------------------
# Screening runs (Session 7.3)
# ---------------------------------------------------------------------------


class ScreeningRunCreate(BaseModel):
    stage: Literal["abstract", "fulltext"] = "abstract"
    chunk_size: int = 50
    # Human spot-check of model excludes. None = default for the review type; 0 = off.
    spotcheck_rate: float | None = Field(default=None, ge=0, le=1)
    spotcheck_min: int | None = Field(default=None, ge=0, le=100_000)
    # "batch" = Google's Batch API: cheaper, answers within 24 hours. Gemini only.
    mode: Literal["live", "batch"] = "live"


class BatchJobOut(BaseModel):
    name: str
    state: str  # pending | running | succeeded | failed | cancelled | expired
    request_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class ScreeningRunUpdate(BaseModel):
    reviewer_name: str | None = None
    review_notes: str | None = None


class ScreeningRunOut(BaseModel):
    id: str
    project_id: str
    criteria_id: str
    stage: str
    status: str
    total_articles: int
    screened_count: int
    error_count: int
    chunk_size: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    resumed_at: datetime | None
    reviewer_name: str | None
    review_notes: str | None
    included_count: int | None = None
    spotcheck_rate: float | None = None
    spotcheck_min: int | None = None
    # The automatic second pass over transient failures is waiting or running.
    auto_retry_pending: bool = False
    mode: str = "live"
    batch_jobs: list[BatchJobOut] | None = None
    batch_submitted_at: datetime | None = None
    batch_checked_at: datetime | None = None
    batch_waiting: bool = False  # a batch run still waiting on Google
    batch_error: str | None = None
    paused_reason: str | None = None
    resume_at: datetime | None = None
    # Set when a run is started: AI calls counted today, and left when LLM_DAILY_LIMIT is set.
    daily_calls_used: int | None = None
    daily_calls_left: int | None = None
    # Set when a run is started: AI calls still to make, and minutes at the model's per-minute
    # limit (None when the model is unpaced).
    estimated_calls: int | None = None
    expected_minutes: float | None = None
    rpm_limit: int | None = None
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Upload (Session 8)
# ---------------------------------------------------------------------------


class UploadResponseOut(BaseModel):
    upload_id: str
    filename: str
    format: str
    total_parsed: int
    new_articles: int
    duplicates_found: int
    project_id: str
    enrichment_queued: int = 0


class ArticleCountsOut(BaseModel):
    kept: int
    duplicates: int
    no_abstract: int
    not_screened: int


class DuplicateOut(BaseModel):
    id: str
    duplicate_title: str | None
    kept_article_id: str
    kept_title: str | None
    match_type: str
    similarity_score: float | None


class DuplicateListOut(BaseModel):
    items: list[DuplicateOut]
    total: int
    page: int
    page_size: int


class EnrichmentStatusOut(BaseModel):
    total: int
    pending: int
    enriched: int
    not_found: int
    skipped: int
    has_abstract: int
    has_title: int
    has_doi: int
    has_authors: int


class UploadDryRunOut(BaseModel):
    dry_run: bool = True
    total_parsed: int
    has_title: int
    has_abstract: int
    has_authors: int
    has_doi: int
    sample_titles: list[str]
    suggested_source: str | None = None


class UploadMetadata(BaseModel):
    source_label: str | None = None
    search_strategy_used: str | None = None
    limits_applied: str | None = None
    platform: str | None = None
    date_searched: date | None = None


class UploadPatch(BaseModel):
    source_label: str | None = None
    platform: str | None = None
    date_searched: date | None = None
    search_strategy_used: str | None = None


class UploadRecordOut(BaseModel):
    id: str
    filename: str
    format: str
    uploaded_at: datetime
    record_count: int
    source_label: str | None
    search_strategy_used: str | None
    limits_applied: str | None
    platform: str | None = None
    date_searched: date | None = None
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Screening results + override (Session 10.4)
# ---------------------------------------------------------------------------


class CriteriaHitOut(BaseModel):
    criterion: str
    criterion_type: Literal["inclusion", "exclusion"]
    assessment: Literal["confirmed", "refuted", "unassessable"]
    supporting_quote: str | None
    quote_location: Literal["title", "abstract", "section"] | None
    unassessable_reason: str | None


class ScreeningResultOut(BaseModel):
    id: str  # the screening_results row; send it as `result_id` when overriding
    article_id: str
    decision: str
    confidence: float
    reasoning: str
    criteria_hits: list[CriteriaHitOut]
    stage: str
    model_used: str
    screened_at: datetime
    human_override: bool
    human_decision: str | None
    human_note: str | None
    prompt_version: str | None = None
    temperature: float | None = None
    seed: int | None = None
    criteria_version: int | None = None
    exclusion_reason: str | None = None
    suggested_reason: str | None = None  # model-side hint; never stored as the human's choice
    spotcheck: bool = False
    spotcheck_verdict: str | None = None
    model_config = ConfigDict(from_attributes=True)


class ArticleWithResult(ArticleOut):
    screening_result: ScreeningResultOut | None = None


class ArticleWithResultListOut(BaseModel):
    items: list[ArticleWithResult]
    total: int
    page: int
    page_size: int


class HumanOverrideRequest(BaseModel):
    decision: Literal["include", "exclude", "uncertain"]
    note: str | None = None
    exclusion_reason: ExclusionReason | None = None
    # Which result to change. Optional so old clients keep working: with neither set, the
    # abstract result is used when one exists. A reason is only required for a fulltext row.
    result_id: str | None = None
    stage: Literal["abstract", "fulltext"] | None = None


class SpotcheckVerdictRequest(BaseModel):
    verdict: Literal["confirmed", "overturned"]
    # Only for "overturned": what the article should be. Defaults to include.
    decision: Literal["include", "uncertain"] = "include"
    note: str | None = None


class SpotcheckSummaryOut(BaseModel):
    enabled: bool
    run_id: str | None = None
    rate: float | None = None
    minimum: int | None = None
    excluded_total: int = 0
    sample_size: int = 0
    checked: int = 0
    confirmed: int = 0
    overturned: int = 0
    estimated_miss_rate: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    advice: Literal["expand_sample"] | None = None


class RetryFailedOut(BaseModel):
    deleted: int
    requeued: int
    run_id: str


# ---------------------------------------------------------------------------
# Search preview (Session 8.1)
# ---------------------------------------------------------------------------


class SearchPreviewRequest(BaseModel):
    query_final: str
    filters: dict | None = None
    sources: list[str] = ALL_SOURCES


class SearchPreviewSource(BaseModel):
    source: str
    estimated_count: int
    sample_titles: list[str]
    error: str | None = None


class SearchPreviewResponse(BaseModel):
    total_estimated: int
    sources: list[SearchPreviewSource]
    query_translations: dict[str, str]


# ---------------------------------------------------------------------------
# Full-text retrieval (Session 14)
# ---------------------------------------------------------------------------


class FulltextStatusOut(BaseModel):
    total: int
    pending: int
    retrieved: int
    unavailable: int
    error: int
    not_attempted: int
    not_retrievable: int = 0


class FulltextScreeningEligibilityOut(BaseModel):
    eligible: int  # full-text candidates with fulltext_status=retrieved
    candidates_total: int  # abstract include or uncertain (effective, active criteria)
    retrieved: int  # fulltext_status=retrieved among candidates
    unavailable: int  # fulltext_status=unavailable among candidates
    assessed: int = 0  # candidates that already have a full-text result


# ---------------------------------------------------------------------------
# PRISMA flow counts
# ---------------------------------------------------------------------------


class PRISMAFlowCountsOut(BaseModel):
    db_records: int
    other_records: int
    duplicates_removed: int
    records_screened: int  # distinct articles with a non-error abstract result
    excluded_screening: int
    uncertain: int  # routed to full-text review
    fulltext_assessed: int | None  # None until any full-text result exists
    fulltext_excluded: int | None
    studies_included: int  # articles whose full-text decision is include (active criteria)
    # every abstract pass (include or uncertain); sought = assessed + not retrieved + awaiting
    reports_sought: int = 0
    reports_not_retrieved: int = 0  # of those, marked not retrievable
    abstract_passed_no_fulltext: int = 0  # passed abstract, no full-text decision yet
    fulltext_excluded_by_reason: dict[str, int] = {}
    # Session 18.6: abstract-stage excludes by who made the final call.
    excluded_by_automation: int = 0
    excluded_by_human: int = 0
    automation_excluded_spotchecked: int = 0


class MethodsTextOut(BaseModel):
    text: str
    placeholders: list[str]


class ReadinessItemOut(BaseModel):
    key: str
    ok: bool
    detail: str
    fix_url: str | None = None


class FulltextStatusPatch(BaseModel):
    status: Literal["not_retrievable", "pending"]


class LabelCheckOut(BaseModel):
    uploaded: int
    matched: int
    unmatched: int
    relevant: int = 0
    recall: float | None = None
    precision: float | None = None
    specificity: float | None = None
    work_saved: float = 0.0
    missed: int = 0
    missed_titles: list[str] = []


class BenchmarkRunOut(BaseModel):
    id: str
    dataset_id: str
    status: str
    total: int
    processed: int
    model_used: str | None = None
    metrics: dict | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
    strategy: str = "baseline"
    model: str | None = None
    calls: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_seconds: float | None = None
    excluded_from_scoring: int = 0
    estimated_calls: int | None = None  # set when a run is started
    escalation_model: str | None = None
    escalated: int | None = None
    escalation_note: str | None = None  # set when a run is started
    mode: str = "live"
    batch_jobs: list[BatchJobOut] | None = None
    batch_submitted_at: datetime | None = None
    batch_checked_at: datetime | None = None
    paused_reason: str | None = None
    resume_at: datetime | None = None
    daily_calls_used: int | None = None
    daily_calls_left: int | None = None
    expected_minutes: float | None = None  # set when a run is started
    rpm_limit: int | None = None  # the model's requests per minute; None = unpaced
    repeats: int = 1
    repeat_metrics: list[dict] | None = None
    criteria: dict | None = None  # the reworded criteria used; None = published
    criteria_label: str | None = None

    model_config = {"from_attributes": True}


class BenchmarkCriteriaIn(BaseModel):
    """Criteria wording for a benchmark run or check; the dataset's labels never change."""

    inclusion: list[str] = Field(max_length=30)
    exclusion: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("inclusion", "exclusion")
    @classmethod
    def _clean(cls, items: list[str]) -> list[str]:
        items = [i.strip() for i in items]
        if any(not i or len(i) > 1000 for i in items):
            raise ValueError("Each criterion needs 1–1000 characters.")
        return items

    @model_validator(mode="after")
    def _needs_inclusion(self) -> "BenchmarkCriteriaIn":
        if not self.inclusion:
            raise ValueError("At least one inclusion criterion is needed.")
        return self


class BenchmarkRunIn(BaseModel):
    strategy: Literal[
        "baseline", "two-pass", "per-criterion", "few-shot", "escalate", "two-pass-escalate"
    ] = "baseline"
    model: str | None = Field(default=None, max_length=200)
    # The stronger model for the escalation strategies; ignored by the others.
    escalation_model: str | None = Field(default=None, max_length=200)
    mode: Literal["live", "batch"] = "live"
    # Screen the dataset this many times and report the mean (min-max).
    repeats: int = Field(default=1, ge=1, le=5)
    # Reworded criteria to screen with instead of the published ones, and its short name.
    criteria: BenchmarkCriteriaIn | None = None
    criteria_label: str | None = Field(default=None, max_length=80)


class BenchmarkCompareRow(BaseModel):
    dataset_slug: str
    dataset_name: str
    strategy: str
    model: str | None = None
    run_id: str
    completed_at: datetime | None = None
    metrics: dict
    calls: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_seconds: float | None = None
    excluded_from_scoring: int = 0
    escalation_model: str | None = None
    escalated: int | None = None  # records sent to the stronger model
    escalated_share: float | None = None  # of the records with an abstract
    repeats: int = 1
    criteria_label: str | None = None  # None = published wording
    criteria: dict | None = None


class BenchmarkDatasetOut(BaseModel):
    slug: str
    name: str
    description: str
    source: str | None = None
    criteria: dict
    record_count: int
    relevant_count: int
    records_with_abstract: int = 0  # records that cost an AI call (no abstract = no call)
    default_escalation_model: str | None = None  # server default (LLM_ESCALATION_MODEL)
    latest_run: BenchmarkRunOut | None = None


class ActivityEventOut(BaseModel):
    id: str
    kind: str
    summary: str
    detail: dict | None = None
    created_at: datetime
    user_id: str | None = None
    user_name: str | None = None
    user_initials: str | None = None


class ActivityEventListOut(BaseModel):
    items: list[ActivityEventOut]
    # Pass as `before` to fetch the next (older) page; null when there is no more.
    next_before: str | None = None


# ---------------------------------------------------------------------------
# Calibration (Session 18.4)
# ---------------------------------------------------------------------------


class CalibrationStart(BaseModel):
    sample_size: int = Field(default=10, ge=1, le=20)


class CalibrationDecision(BaseModel):
    decision: Literal["include", "exclude", "unsure"]


class CalibrationItemOut(BaseModel):
    """Model fields stay null until the user has decided this item."""

    id: str
    article_id: str
    title: str
    abstract: str | None = None
    journal: str | None = None
    user_decision: str | None = None
    decided_at: datetime | None = None
    model_decision: str | None = None
    model_confidence: float | None = None
    model_reasoning: str | None = None
    criteria_hits: list[PreviewCriteriaHit] | None = None
    agrees: bool | None = None


class DisagreementCriterion(BaseModel):
    criterion_id: str  # "I3" / "E1"
    text: str
    count: int


class CalibrationSummary(BaseModel):
    total: int
    agreement: int
    disagreements: int
    errors: int = 0  # items the model could not assess; left out of agreement and kappa
    kappa: float | None
    kappa_band: str | None
    disagreement_criteria: list[DisagreementCriterion]


class CalibrationRoundOut(BaseModel):
    id: str
    project_id: str
    criteria_id: str
    criteria_version: int
    created_at: datetime
    sample_size: int
    status: str
    decided: int
    kappa: float | None = None


class CalibrationRoundDetail(CalibrationRoundOut):
    items: list[CalibrationItemOut]
    summary: CalibrationSummary | None = None
