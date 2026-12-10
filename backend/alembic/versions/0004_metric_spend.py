"""Store spend from external metric adapters."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0004_metric_spend"
down_revision = "0003_weekly_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add optional daily spend to metric snapshots."""

    bind = op.get_bind()
    existing = {column["name"] for column in inspect(bind).get_columns("metric_snapshots")}
    if "spend" not in existing:
        op.add_column("metric_snapshots", sa.Column("spend", sa.Numeric(14, 2), nullable=True))


def downgrade() -> None:
    """Remove daily spend from metric snapshots."""

    bind = op.get_bind()
    existing = {column["name"] for column in inspect(bind).get_columns("metric_snapshots")}
    if "spend" in existing:
        op.drop_column("metric_snapshots", "spend")
