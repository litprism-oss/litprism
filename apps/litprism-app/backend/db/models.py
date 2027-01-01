import uuid
from datetime import date, datetime

from constants import ALL_SOURCES
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    """App user, keyed by the Supabase `sub` claim. Anonymous (guest) users included."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String, nullable=True)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Where task-finished emails go (None = `email`), and when to send them:
    # "long" (tasks over 5 minutes and every batch task), "all" or "off".
    notify_email: Mapped[str | None] = mapped_column(String, nullable=True)
    email_notifications: Mapped[str] = mapped_column(
        String, nullable=False, default="long", server_default="long"
    )


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    research_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_type: Mapped[str] = mapped_column(String, nullable=False)
    # Slug of the bundled dataset a one-click sample review was made from (else NULL).
    sample_slug: Mapped[str | None] = mapped_column(String, nullable=True)
    # Nullable: projects created before auth existed have no owner until the
    # bootstrap owner logs in (see dependencies.get_current_user).
    owner_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    search_runs: Mapped[list["SearchRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    upload_records: Mapped[list["UploadRecord"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    articles: Mapped[list["Article"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    deduplication_logs: Mapped[list["DeduplicationLog"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    criteria: Mapped[list["Criteria"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    screening_results: Mapped[list["ScreeningResult"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    screening_runs: Mapped[list["ScreeningRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    chat_messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class SearchRun(Base):
    __tablename__ = "search_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    review_type: Mapped[str] = mapped_column(String, nullable=False)
    query_natural: Mapped[str | None] = mapped_column(Text, nullable=True)
    query_generated: Mapped[str | None] = mapped_column(Text, nullable=True)
    query_final: Mapped[str | None] = mapped_column(Text, nullable=True)
    filters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    sources: Mapped[list] = mapped_column(JSON, nullable=False, default=lambda: list(ALL_SOURCES))
    status: Mapped[str] = mapped_column(String, nullable=False)
    locked_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="search_runs")
    source_queries: Mapped[list["SourceQuery"]] = relationship(
        back_populates="search_run", cascade="all, delete-orphan"
    )
    upload_records: Mapped[list["UploadRecord"]] = relationship(
        back_populates="search_run", cascade="all, delete-orphan"
    )
    articles: Mapped[list["Article"]] = relationship(back_populates="search_run")


class SourceQuery(Base):
    __tablename__ = "source_queries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    search_run_id: Mapped[str] = mapped_column(
        String, ForeignKey("search_runs.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String, nullable=False)
    interface: Mapped[str] = mapped_column(String, nullable=False)
    query_string: Mapped[str] = mapped_column(Text, nullable=False)
    filters_applied: Mapped[dict] = mapped_column(JSON, nullable=False)
    filters_human_readable: Mapped[str] = mapped_column(Text, nullable=False)
    searched_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, nullable=False)

    search_run: Mapped["SearchRun"] = relationship(back_populates="source_queries")


class UploadRecord(Base):
    __tablename__ = "upload_records"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    search_run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("search_runs.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String, nullable=False)
    format: Mapped[str] = mapped_column(String, nullable=False)
    uploaded_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    search_strategy_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    limits_applied: Mapped[str | None] = mapped_column(Text, nullable=True)
    platform: Mapped[str | None] = mapped_column(String, nullable=True)
    date_searched: Mapped[date | None] = mapped_column(Date, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="upload_records")
    search_run: Mapped["SearchRun | None"] = relationship(back_populates="upload_records")


class UploadArticle(Base):
    """Join table linking every article in an upload (new or deduped) to its UploadRecord."""

    __tablename__ = "upload_article"

    upload_record_id: Mapped[str] = mapped_column(
        String, ForeignKey("upload_records.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[str] = mapped_column(
        String, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    search_run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("search_runs.id"), nullable=True
    )
    upload_record_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("upload_records.id"), nullable=True
    )
    pmid: Mapped[str | None] = mapped_column(String, nullable=True)
    doi: Mapped[str | None] = mapped_column(String, nullable=True)
    europepmc_id: Mapped[str | None] = mapped_column(String, nullable=True)
    semantic_scholar_id: Mapped[str | None] = mapped_column(String, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    authors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    journal: Mapped[str | None] = mapped_column(String, nullable=True)
    pub_date: Mapped[str | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    upload_format: Mapped[str | None] = mapped_column(String, nullable=True)
    file_path: Mapped[str | None] = mapped_column(String, nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(String, nullable=True)
    enrichment_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    fulltext_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    fulltext_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    fulltext_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="articles")
    search_run: Mapped["SearchRun | None"] = relationship(back_populates="articles")
    screening_results: Mapped[list["ScreeningResult"]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )


class DeduplicationLog(Base):
    __tablename__ = "deduplication_log"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    kept_article_id: Mapped[str] = mapped_column(String, ForeignKey("articles.id"), nullable=False)
    duplicate_article_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("articles.id"), nullable=True
    )
    duplicate_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    match_type: Mapped[str] = mapped_column(String, nullable=False)
    similarity_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="deduplication_logs")
    kept_article: Mapped["Article"] = relationship(foreign_keys=[kept_article_id])
    duplicate_article: Mapped["Article | None"] = relationship(foreign_keys=[duplicate_article_id])


class Criteria(Base):
    __tablename__ = "criteria"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_criteria_project_version"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    inclusion: Mapped[list] = mapped_column(JSON, nullable=False)
    exclusion: Mapped[list] = mapped_column(JSON, nullable=False)
    uncertain_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.90)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    superseded_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship(back_populates="criteria")
    screening_results: Mapped[list["ScreeningResult"]] = relationship(back_populates="criteria")
    screening_runs: Mapped[list["ScreeningRun"]] = relationship(back_populates="criteria")


class CriteriaCheck(Base):
    """The stored result of one AI criteria check, for one criteria version."""

    __tablename__ = "criteria_checks"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    criteria_id: Mapped[str] = mapped_column(
        String, ForeignKey("criteria.id", ondelete="CASCADE"), nullable=False, index=True
    )
    issues: Mapped[list] = mapped_column(JSON, nullable=False)
    model_used: Mapped[str] = mapped_column(String, nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScreeningResult(Base):
    __tablename__ = "screening_results"
    # One result per article, criteria version and stage, however many runs or retries.
    __table_args__ = (
        Index(
            "uq_screening_results_article_criteria_stage",
            "article_id",
            "criteria_id",
            "stage",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    article_id: Mapped[str] = mapped_column(
        String, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    criteria_id: Mapped[str] = mapped_column(String, ForeignKey("criteria.id"), nullable=False)
    screening_run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("screening_runs.id", ondelete="SET NULL"), nullable=True
    )
    stage: Mapped[str] = mapped_column(String, nullable=False)
    decision: Mapped[str] = mapped_column(String, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    criteria_hits: Mapped[list] = mapped_column(JSON, nullable=False)
    model_used: Mapped[str] = mapped_column(String, nullable=False)
    llm_provider: Mapped[str] = mapped_column(String, nullable=False)
    human_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    human_decision: Mapped[str | None] = mapped_column(String, nullable=True)
    human_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    screened_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    overridden_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String, nullable=True)
    # Sampling settings the answer was produced with (None = provider default / not recorded).
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    overridden_by: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    exclusion_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    # Session 18.5: a model exclude picked for the human spot-check, and the human's verdict.
    spotcheck: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    spotcheck_verdict: Mapped[str | None] = mapped_column(String, nullable=True)

    article: Mapped["Article"] = relationship(back_populates="screening_results")
    project: Mapped["Project"] = relationship(back_populates="screening_results")
    criteria: Mapped["Criteria"] = relationship(back_populates="screening_results")


class ScreeningRun(Base):
    __tablename__ = "screening_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    criteria_id: Mapped[str] = mapped_column(String, ForeignKey("criteria.id"), nullable=False)
    stage: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    total_articles: Mapped[int] = mapped_column(Integer, nullable=False)
    screened_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_size: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resumed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewer_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    spotcheck_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    spotcheck_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The one automatic second pass over transient failures has been scheduled (or done).
    auto_retry_done: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    # "live" screens now; "batch" sends the records to Google's Batch API and stores the
    # answers when they come back. batch_jobs: [{name, state, request_count, keys, stored}].
    mode: Mapped[str] = mapped_column(String, nullable=False, default="live", server_default="live")
    batch_jobs: Mapped[list | None] = mapped_column(JSON, nullable=True)
    batch_submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    batch_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    batch_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # status "paused": paused_reason is None for a pause by a person, "daily_limit" when the
    # AI's daily limit was reached (the run then continues by itself at resume_at).
    paused_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    resume_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship(back_populates="screening_runs")
    criteria: Mapped["Criteria"] = relationship(back_populates="screening_runs")

    @property
    def batch_waiting(self) -> bool:
        """A batch run still waiting on Google: not yet submitted, or a job not final."""
        if self.mode != "batch" or self.status not in ("pending", "running"):
            return False
        jobs = self.batch_jobs or []
        if not jobs:
            return self.batch_submitted_at is None  # nothing sent yet (or nothing to send)
        return any(j.get("state") in ("pending", "running") for j in jobs)

    @property
    def auto_retry_pending(self) -> bool:
        """The automatic second pass is waiting to start or running."""
        return bool(self.auto_retry_done) and self.status == "running"


class ActivityEvent(Base):
    """Append-only project history (audit trail). No update or delete route exists."""

    __tablename__ = "activity_events"
    __table_args__ = (Index("ix_activity_events_project_created", "project_id", "created_at"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CalibrationRound(Base):
    """A saved pilot: the user's calls on a small sample, compared with the model's."""

    __tablename__ = "calibration_rounds"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    criteria_id: Mapped[str] = mapped_column(String, ForeignKey("criteria.id"), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="open")

    items: Mapped[list["CalibrationItem"]] = relationship(
        back_populates="round", cascade="all, delete-orphan", order_by="CalibrationItem.position"
    )


class CalibrationItem(Base):
    __tablename__ = "calibration_items"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    round_id: Mapped[str] = mapped_column(
        String, ForeignKey("calibration_rounds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_id: Mapped[str] = mapped_column(
        String, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    user_decision: Mapped[str | None] = mapped_column(String, nullable=True)
    model_decision: Mapped[str] = mapped_column(String, nullable=False)
    model_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    model_reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    criteria_hits: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    round: Mapped["CalibrationRound"] = relationship(back_populates="items")
    article: Mapped["Article"] = relationship()


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    context_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="chat_messages")


class BenchmarkDataset(Base):
    """A built-in labelled dataset (invented records) that anyone can screen to measure
    how well the configured LLM and the criteria perform."""

    __tablename__ = "benchmark_datasets"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria: Mapped[dict] = mapped_column(JSON, nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    relevant_count: Mapped[int] = mapped_column(Integer, nullable=False)


class BenchmarkRecord(Base):
    __tablename__ = "benchmark_records"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    dataset_id: Mapped[str] = mapped_column(
        String, ForeignKey("benchmark_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    label: Mapped[bool] = mapped_column(Boolean, nullable=False)


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    dataset_id: Mapped[str] = mapped_column(
        String, ForeignKey("benchmark_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    model_used: Mapped[str | None] = mapped_column(String, nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Strategy comparison. `model` is the one asked for (None = the default); `model_used`
    # above is what actually answered.
    strategy: Mapped[str] = mapped_column(String, nullable=False, default="baseline")
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    excluded_from_scoring: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Escalation strategies: the stronger model, and how many records were sent to it.
    escalation_model: Mapped[str | None] = mapped_column(String, nullable=True)
    escalated: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "live" or "batch" (Google's Batch API); batch_jobs as on screening_runs.
    mode: Mapped[str] = mapped_column(String, nullable=False, default="live", server_default="live")
    batch_jobs: Mapped[list | None] = mapped_column(JSON, nullable=True)
    batch_submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    batch_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Paused at the AI's daily limit: when it continues, and the work done so far.
    paused_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    resume_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    partial: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Last time `processed` moved; a live run is stale only after 30 min without progress.
    progress_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Repeated runs: how many passes over the dataset, and each pass's metrics (`metrics` holds
    # their mean plus min/max).
    repeats: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    repeat_metrics: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Reworded criteria ("variant") this run screened with; None = the dataset's published ones.
    criteria: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    criteria_label: Mapped[str | None] = mapped_column(String(80), nullable=True)


class Notification(Base):
    """In-app notice that a long task finished. `dedupe_key` makes each event once per user."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_user_dedupe"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    link: Mapped[str] = mapped_column(String, nullable=False, default="/")
    dedupe_key: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
