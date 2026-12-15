"""Auth columns, background jobs, DB-enforced single active attempt, sweep index."""
import sqlalchemy as sa
from alembic import op

revision = "0003_production"
down_revision = "0002_question_assets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Plain ADD COLUMN (not batch): SQLite's table rebuild fails when rows reference the table.
    op.add_column("user_profiles", sa.Column("email", sa.String(255), nullable=True))
    op.add_column("user_profiles", sa.Column("password_hash", sa.String(255), nullable=True))
    op.add_column("user_profiles", sa.Column("role", sa.String(20), nullable=False,
                                             server_default="CANDIDATE"))
    op.add_column("user_profiles", sa.Column("is_active", sa.Boolean(), nullable=False,
                                             server_default=sa.true()))
    op.add_column("user_profiles", sa.Column("session_version", sa.Integer(), nullable=False,
                                             server_default="1"))
    op.add_column("user_profiles", sa.Column("failed_logins", sa.Integer(), nullable=False,
                                             server_default="0"))
    op.add_column("user_profiles", sa.Column("locked_until", sa.DateTime(timezone=True),
                                             nullable=True))
    op.add_column("user_profiles", sa.Column("last_login_at", sa.DateTime(timezone=True),
                                             nullable=True))
    op.create_index("uq_user_profiles_email", "user_profiles", ["email"], unique=True)

    # Matrix choices are free text from the PDF and can exceed 20 characters (found on PostgreSQL).
    with op.batch_alter_table("matrix_cells") as batch:
        batch.alter_column("choice_key", existing_type=sa.String(20), type_=sa.String(255),
                           existing_nullable=False)

    op.create_table(
        "jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("tries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("run_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(100)),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_jobs_status_run_after", "jobs", ["status", "run_after"])

    # Close duplicate running attempts left by the old code-only check, keeping one per user and exam.
    op.execute("""
        UPDATE attempts SET status = 'EXPIRED', submitted_at = deadline_at
        WHERE status = 'IN_PROGRESS' AND id NOT IN (
            SELECT MAX(id) FROM attempts WHERE status = 'IN_PROGRESS'
            GROUP BY exam_id, user_profile_id)
    """)
    where = sa.text("status = 'IN_PROGRESS'")
    op.create_index("uq_attempts_one_active", "attempts", ["exam_id", "user_profile_id"],
                    unique=True, sqlite_where=where, postgresql_where=where)
    op.create_index("ix_attempts_status_deadline", "attempts", ["status", "deadline_at"])
    op.create_index("ix_questions_revision", "questions", ["exam_revision_id"])
    op.create_index("ix_options_question", "question_options", ["question_id"])
    op.create_index("ix_matrix_rows_question", "matrix_rows", ["question_id"])
    op.create_index("ix_parser_runs_source", "parser_runs", ["source_document_id"])


def downgrade() -> None:
    op.drop_index("ix_parser_runs_source", "parser_runs")
    op.drop_index("ix_matrix_rows_question", "matrix_rows")
    op.drop_index("ix_options_question", "question_options")
    op.drop_index("ix_questions_revision", "questions")
    op.drop_index("ix_attempts_status_deadline", "attempts")
    op.drop_index("uq_attempts_one_active", "attempts")
    op.drop_index("ix_jobs_status_run_after", "jobs")
    op.drop_table("jobs")
    op.drop_index("uq_user_profiles_email", "user_profiles")
    for col in ("last_login_at", "locked_until", "failed_logins", "session_version",
                "is_active", "role", "password_hash", "email"):
        op.drop_column("user_profiles", col)
