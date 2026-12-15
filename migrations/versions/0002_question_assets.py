"""Add questions.assets_json for images attached to a question."""
from alembic import op
import sqlalchemy as sa

revision = "0002_question_assets"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("questions", sa.Column("assets_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("questions", "assets_json")
