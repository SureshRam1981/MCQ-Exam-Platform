"""Add questions.assets_json for images attached to a question."""
import sqlalchemy as sa
from alembic import op

revision = "0002_question_assets"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("questions", sa.Column("assets_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("questions", "assets_json")
