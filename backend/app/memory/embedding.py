"""Shared OpenAI embedding interface for long-term memories."""

from __future__ import annotations

from openai import AsyncOpenAI

from app.core.config import settings


async def embed_text(text: str, *, client: AsyncOpenAI | None = None) -> list[float]:
    """Embed text using the configured OpenAI embedding model."""

    if not settings.openai_api_key and client is None:
        raise RuntimeError("OPENAI_API_KEY is required to create memory embeddings")
    openai_client = client or AsyncOpenAI(api_key=settings.openai_api_key)
    result = await openai_client.embeddings.create(model=settings.embedding_model, input=text)
    return result.data[0].embedding
