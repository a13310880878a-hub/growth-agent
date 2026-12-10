"""Tenant-filtered pgvector persistence and search for long-term memories."""

from __future__ import annotations

import hashlib
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Integer, JSON, String, Text, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.session import AsyncSessionLocal
from app.memory.embedding import embed_text

EMBEDDING_DIMENSIONS = 1536


class CreativeMemory(TimestampMixin, Base):
    """Semantic index of generated and approved creative assets."""

    __tablename__ = "creative_memory"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    memory_key: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, nullable=False, default=dict)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)

    __table_args__ = (UniqueConstraint("tenant_id", "memory_key", name="uq_creative_memory_tenant_key"),)


class CreatorMemory(TimestampMixin, Base):
    """Semantic index of creator profiles and collaboration history."""

    __tablename__ = "creator_memory"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    memory_key: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, nullable=False, default=dict)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)

    __table_args__ = (UniqueConstraint("tenant_id", "memory_key", name="uq_creator_memory_tenant_key"),)


class BadcaseMemory(TimestampMixin, Base):
    """Semantic index of Skill failures and their expected corrections."""

    __tablename__ = "badcase_memory"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    memory_key: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, nullable=False, default=dict)
    skill_name: Mapped[str] = mapped_column(String(120), nullable=False)
    error_type: Mapped[str] = mapped_column(String(120), nullable=False)
    expected_output: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)

    __table_args__ = (UniqueConstraint("tenant_id", "memory_key", name="uq_badcase_memory_tenant_key"),)


_MODELS = {
    "creative": CreativeMemory,
    "creator": CreatorMemory,
    "badcase": BadcaseMemory,
}


def _memory_key(content: str, metadata: dict[str, Any]) -> str:
    return str(metadata.get("memory_key") or hashlib.sha256(content.encode("utf-8")).hexdigest())


async def upsert_memory(kind: str, content: str, metadata: dict[str, Any]) -> dict[str, Any]:
    """Insert or update one tenant-scoped vector memory record."""

    model = _MODELS.get(kind)
    if model is None:
        raise ValueError(f"Unsupported memory kind: {kind}")
    tenant_id = metadata.get("tenant_id")
    if not isinstance(tenant_id, int) or tenant_id <= 0:
        raise ValueError("metadata.tenant_id is required for tenant-scoped memory")
    vector = await embed_text(content)
    key = _memory_key(content, metadata)
    fields: dict[str, Any] = {
        "content": content,
        "attributes": dict(metadata),
        "embedding": vector,
    }
    if kind == "badcase":
        for required in ("skill_name", "error_type"):
            if not metadata.get(required):
                raise ValueError(f"metadata.{required} is required for badcase memory")
        fields.update(
            skill_name=metadata["skill_name"],
            error_type=metadata["error_type"],
            expected_output=metadata.get("expected_output", {}),
        )
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(model).where(model.tenant_id == tenant_id, model.memory_key == key)
        )
        if record is None:
            record = model(tenant_id=tenant_id, memory_key=key, **fields)
            session.add(record)
        else:
            for name, value in fields.items():
                setattr(record, name, value)
        await session.commit()
        await session.refresh(record)
        return {"id": record.id, "kind": kind, "tenant_id": tenant_id, "memory_key": key}


async def search_memory(
    kind: str,
    query: str,
    top_k: int = 5,
    filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Search semantic memories, requiring a tenant filter on every query."""

    model = _MODELS.get(kind)
    if model is None:
        raise ValueError(f"Unsupported memory kind: {kind}")
    tenant_id = (filters or {}).get("tenant_id")
    if not isinstance(tenant_id, int) or tenant_id <= 0:
        raise ValueError("filters.tenant_id is required for tenant-scoped memory search")
    vector = await embed_text(query)
    distance = model.embedding.cosine_distance(vector)
    statement = select(model, distance.label("distance")).where(model.tenant_id == tenant_id)
    if kind == "badcase":
        if filters and filters.get("skill_name"):
            statement = statement.where(model.skill_name == filters["skill_name"])
        if filters and filters.get("error_type"):
            statement = statement.where(model.error_type == filters["error_type"])
    statement = statement.order_by(distance).limit(max(1, min(int(top_k), 100)))
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(statement)).all()
    return [
        {
            "id": row[0].id,
            "tenant_id": row[0].tenant_id,
            "content": row[0].content,
            "metadata": row[0].attributes,
            "distance": float(row[1]),
        }
        for row in rows
    ]
