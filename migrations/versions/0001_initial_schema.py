import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "source_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "parser_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=False),
        sa.Column("parser_version", sa.String(40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("warnings_json", sa.Text()),
        sa.Column("statistics_json", sa.Text()),
    )
    op.create_table(
        "exams",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "exam_revisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("exam_id", sa.String(36), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id")),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column("content_hash", sa.String(64)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("exam_id", "revision_number", name="uq_exam_revision_number"),
    )
    op.create_table(
        "questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("exam_revision_id", sa.String(36), sa.ForeignKey("exam_revisions.id"), nullable=False),
        sa.Column("question_number", sa.Integer(), nullable=False),
        sa.Column("question_type", sa.String(30), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text()),
        sa.Column("source_pages_json", sa.Text()),
        sa.Column("parser_confidence", sa.Float()),
        sa.Column("required_selections", sa.Integer()),
        sa.Column("scoring_policy", sa.String(40), nullable=False, server_default="DEFAULT"),
        sa.Column("is_included", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("exam_revision_id", "question_number", name="uq_question_revision_number"),
    )
    op.create_table(
        "question_options",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("question_id", sa.String(36), sa.ForeignKey("questions.id"), nullable=False),
        sa.Column("option_key", sa.String(20), nullable=False),
        sa.Column("option_text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.UniqueConstraint("question_id", "option_key", name="uq_option_question_key"),
    )
    op.create_table(
        "matrix_rows",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("question_id", sa.String(36), sa.ForeignKey("questions.id"), nullable=False),
        sa.Column("row_key", sa.String(20), nullable=False),
        sa.Column("row_label", sa.Text(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.UniqueConstraint("question_id", "row_key", name="uq_matrix_row_key"),
    )
    op.create_table(
        "matrix_cells",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("matrix_row_id", sa.String(36), sa.ForeignKey("matrix_rows.id"), nullable=False),
        sa.Column("choice_key", sa.String(20), nullable=False),
        sa.Column("choice_label", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("matrix_row_id", "choice_key", name="uq_matrix_cell_choice"),
    )
    op.create_table(
        "attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("exam_id", sa.String(36), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("exam_revision_id", sa.String(36), sa.ForeignKey("exam_revisions.id"), nullable=False),
        sa.Column("user_profile_id", sa.String(36), sa.ForeignKey("user_profiles.id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("exam_revision_id", "user_profile_id", "attempt_number", name="uq_attempt_number"),
    )
    op.create_index("ix_attempts_revision_user_status", "attempts", ["exam_revision_id", "user_profile_id", "status"])
    op.create_table(
        "responses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("attempt_id", sa.String(36), sa.ForeignKey("attempts.id"), nullable=False),
        sa.Column("question_id", sa.String(36), sa.ForeignKey("questions.id"), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=False),
        sa.Column("is_answered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("attempt_id", "question_id", name="uq_response_attempt_question"),
    )
    op.create_index("ix_responses_attempt", "responses", ["attempt_id"])
    op.create_table(
        "results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("attempt_id", sa.String(36), sa.ForeignKey("attempts.id"), nullable=False, unique=True),
        sa.Column("total_questions", sa.Integer(), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("incorrect_count", sa.Integer(), nullable=False),
        sa.Column("unanswered_count", sa.Integer(), nullable=False),
        sa.Column("score_percent", sa.Float(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "graph_outbox",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("aggregate_type", sa.String(50), nullable=False),
        sa.Column("aggregate_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.Text()),
    )
    op.create_index("ix_graph_outbox_status_created", "graph_outbox", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_graph_outbox_status_created", table_name="graph_outbox")
    op.drop_table("graph_outbox")
    op.drop_table("results")
    op.drop_index("ix_responses_attempt", table_name="responses")
    op.drop_table("responses")
    op.drop_index("ix_attempts_revision_user_status", table_name="attempts")
    op.drop_table("attempts")
    op.drop_table("matrix_cells")
    op.drop_table("matrix_rows")
    op.drop_table("question_options")
    op.drop_table("questions")
    op.drop_table("exam_revisions")
    op.drop_table("exams")
    op.drop_table("parser_runs")
    op.drop_table("source_documents")
    op.drop_table("user_profiles")
