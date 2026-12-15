"""Exam number and per-user exam access."""
import sqlalchemy as sa
from alembic import op

revision = "0004_exam_access"
down_revision = "0003_production"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Plain ADD COLUMN (not batch): SQLite's table rebuild fails when other tables reference exams.
    op.add_column("exams", sa.Column("exam_number", sa.String(50), nullable=True))
    op.add_column("exams", sa.Column("access_mode", sa.String(20), nullable=False,
                                     server_default="ASSIGNED"))
    op.create_index("uq_exams_exam_number", "exams", ["exam_number"], unique=True)
    # Exams that existed before access control stay open to everyone, so nobody loses access.
    op.execute("UPDATE exams SET access_mode = 'ALL'")
    op.create_table(
        "exam_access",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("exam_id", sa.String(36), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("user_profile_id", sa.String(36), sa.ForeignKey("user_profiles.id"),
                  nullable=False),
        sa.Column("granted_by", sa.String(36), sa.ForeignKey("user_profiles.id")),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("exam_id", "user_profile_id"),
    )
    op.create_index("ix_exam_access_user", "exam_access", ["user_profile_id"])


def downgrade() -> None:
    op.drop_index("ix_exam_access_user", "exam_access")
    op.drop_table("exam_access")
    op.drop_index("uq_exams_exam_number", "exams")
    op.drop_column("exams", "access_mode")
    op.drop_column("exams", "exam_number")
