"""Add persisted tenant weekly reports."""

from alembic import op

from app.db.models import WeeklyReport

revision = "0003_weekly_reports"
down_revision = "0002_long_term_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the weekly report store."""

    WeeklyReport.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    """Drop stored weekly reports."""

    WeeklyReport.__table__.drop(bind=op.get_bind(), checkfirst=True)
