from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(UTC)


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (Index("uq_user_profiles_email", "email", unique=True),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Local User")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    email: Mapped[str | None] = mapped_column(String(255))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="CANDIDATE")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    session_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    failed_logins: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column()
    last_login_at: Mapped[datetime | None] = mapped_column()


class SourceDocument(Base):
    __tablename__ = "source_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="RECEIVED")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)


class ParserRun(Base):
    __tablename__ = "parser_runs"
    __table_args__ = (Index("ix_parser_runs_source", "source_document_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_document_id: Mapped[str] = mapped_column(ForeignKey("source_documents.id"), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(40), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    warnings_json: Mapped[str | None] = mapped_column(Text)
    statistics_json: Mapped[str | None] = mapped_column(Text)


class Exam(Base):
    __tablename__ = "exams"
    __table_args__ = (Index("uq_exams_exam_number", "exam_number", unique=True),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    archived_at: Mapped[datetime | None] = mapped_column()
    exam_number: Mapped[str | None] = mapped_column(String(50))  # e.g. "AZ-104"
    access_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="ASSIGNED")


class ExamAccess(Base):
    """A candidate who may take an exam whose access_mode is ASSIGNED."""
    __tablename__ = "exam_access"
    __table_args__ = (UniqueConstraint("exam_id", "user_profile_id"),
                      Index("ix_exam_access_user", "user_profile_id"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    exam_id: Mapped[str] = mapped_column(ForeignKey("exams.id"), nullable=False)
    user_profile_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    granted_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"))
    granted_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)


class ExamRevision(Base):
    __tablename__ = "exam_revisions"
    __table_args__ = (UniqueConstraint("exam_id", "revision_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    exam_id: Mapped[str] = mapped_column(ForeignKey("exams.id"), nullable=False)
    source_document_id: Mapped[str | None] = mapped_column(ForeignKey("source_documents.id"))
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    content_hash: Mapped[str | None] = mapped_column(String(64))
    published_at: Mapped[datetime | None] = mapped_column()


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("exam_revision_id", "question_number"),
                      Index("ix_questions_revision", "exam_revision_id"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    exam_revision_id: Mapped[str] = mapped_column(ForeignKey("exam_revisions.id"), nullable=False)
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    source_pages_json: Mapped[str | None] = mapped_column(Text)
    assets_json: Mapped[str | None] = mapped_column(Text)  # JSON list of image paths (rel. to upload dir)
    parser_confidence: Mapped[float | None] = mapped_column(Float)
    required_selections: Mapped[int | None] = mapped_column(Integer)
    scoring_policy: Mapped[str] = mapped_column(String(40), nullable=False, default="DEFAULT")
    is_included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Option(Base):
    __tablename__ = "question_options"
    __table_args__ = (UniqueConstraint("question_id", "option_key"),
                      Index("ix_options_question", "question_id"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), nullable=False)
    option_key: Mapped[str] = mapped_column(String(20), nullable=False)
    option_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)


class MatrixRow(Base):
    __tablename__ = "matrix_rows"
    __table_args__ = (UniqueConstraint("question_id", "row_key"),
                      Index("ix_matrix_rows_question", "question_id"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), nullable=False)
    row_key: Mapped[str] = mapped_column(String(20), nullable=False)
    row_label: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)


class MatrixCell(Base):
    __tablename__ = "matrix_cells"
    __table_args__ = (UniqueConstraint("matrix_row_id", "choice_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    matrix_row_id: Mapped[str] = mapped_column(ForeignKey("matrix_rows.id"), nullable=False)
    choice_key: Mapped[str] = mapped_column(String(255), nullable=False)
    choice_label: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        UniqueConstraint("exam_revision_id", "user_profile_id", "attempt_number"),
        Index("ix_attempts_revision_user_status", "exam_revision_id", "user_profile_id", "status"),
        # At most one running attempt per user and exam, enforced by the database so that
        # concurrent requests on different instances cannot start two.
        Index("uq_attempts_one_active", "exam_id", "user_profile_id", unique=True,
              sqlite_where=text("status = 'IN_PROGRESS'"),
              postgresql_where=text("status = 'IN_PROGRESS'")),
        Index("ix_attempts_status_deadline", "status", "deadline_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    exam_id: Mapped[str] = mapped_column(ForeignKey("exams.id"), nullable=False)
    exam_revision_id: Mapped[str] = mapped_column(ForeignKey("exam_revisions.id"), nullable=False)
    user_profile_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="IN_PROGRESS")
    started_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    deadline_at: Mapped[datetime] = mapped_column(nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column()


class Response(Base):
    __tablename__ = "responses"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id"), Index("ix_responses_attempt", "attempt_id"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("attempts.id"), nullable=False)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    is_answered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    saved_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)


class Result(Base):
    __tablename__ = "results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("attempts.id"), nullable=False, unique=True)
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False)
    incorrect_count: Mapped[int] = mapped_column(Integer, nullable=False)
    unanswered_count: Mapped[int] = mapped_column(Integer, nullable=False)
    score_percent: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)


class GraphOutbox(Base):
    __tablename__ = "graph_outbox"
    __table_args__ = (Index("ix_graph_outbox_status_created", "status", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    aggregate_type: Mapped[str] = mapped_column(String(50), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    last_error: Mapped[str | None] = mapped_column(Text)


class Job(Base):
    """Durable background job claimed by worker processes (PDF parsing, OCR)."""
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_run_after", "status", "run_after"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    tries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    run_after: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    locked_by: Mapped[str | None] = mapped_column(String(100))
    locked_until: Mapped[datetime | None] = mapped_column()
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
