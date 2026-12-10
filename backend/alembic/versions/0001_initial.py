"""Create the initial tenant-scoped growth data schema."""

from alembic import op

from app.db import Base  # noqa: F401 - ensure all tables are registered

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create all tables and indexes from the initial SQLAlchemy metadata."""
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    """Drop all tables from the initial schema."""
    Base.metadata.drop_all(bind=op.get_bind())
