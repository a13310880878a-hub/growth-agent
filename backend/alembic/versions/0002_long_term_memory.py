"""Create the tenant-scoped pgvector memory indexes."""

from alembic import op

from app.db.base import Base
from app.memory.long_term import BadcaseMemory, CreatorMemory, CreativeMemory

revision = "0002_long_term_memory"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Enable pgvector and create the three long-term memory tables."""

    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(
        bind=op.get_bind(),
        tables=[CreativeMemory.__table__, CreatorMemory.__table__, BadcaseMemory.__table__],
    )


def downgrade() -> None:
    """Remove memory tables while retaining the shared vector extension."""

    Base.metadata.drop_all(
        bind=op.get_bind(),
        tables=[BadcaseMemory.__table__, CreatorMemory.__table__, CreativeMemory.__table__],
    )
