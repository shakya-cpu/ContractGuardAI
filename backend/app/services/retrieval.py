"""Version-scoped policy retrieval with PostgreSQL vector and SQLite test adapters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import PlaybookVersion, PolicyChunk
from app.services.policy_processing import DevelopmentHashEmbeddingProvider, OpenAIEmbeddingProvider


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: PolicyChunk
    similarity: float


class EmbeddingProvider(Protocol):
    name: str

    def embed(self, text: str) -> list[float]: ...


class VectorRetriever(Protocol):
    def retrieve(self, db: Session, version_id: int, query_embedding: list[float], limit: int) -> list[RetrievedChunk]: ...


class PostgresVectorRetriever:
    def retrieve(self, db: Session, version_id: int, query_embedding: list[float], limit: int) -> list[RetrievedChunk]:
        distance = PolicyChunk.embedding.cosine_distance(query_embedding).label("distance")
        rows = db.execute(
            select(PolicyChunk, distance)
            .where(PolicyChunk.playbook_version_id == version_id)
            .order_by(distance, PolicyChunk.id)
            .limit(limit)
        ).all()
        return [RetrievedChunk(chunk, max(-1.0, min(1.0, 1.0 - float(distance_value)))) for chunk, distance_value in rows]


class SqliteDevelopmentRetriever:
    """Small-corpus adapter used in tests; production retrieval uses pgvector in PostgreSQL."""

    def retrieve(self, db: Session, version_id: int, query_embedding: list[float], limit: int) -> list[RetrievedChunk]:
        chunks = db.scalars(
            select(PolicyChunk).where(PolicyChunk.playbook_version_id == version_id).order_by(PolicyChunk.id)
        ).all()
        ranked = [RetrievedChunk(chunk, _cosine_similarity(query_embedding, chunk.embedding)) for chunk in chunks]
        return sorted(ranked, key=lambda item: (-item.similarity, item.chunk.id))[:limit]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return max(-1.0, min(1.0, sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)))


def embedding_provider_for_version(version: PlaybookVersion) -> EmbeddingProvider:
    if version.embedding_provider == DevelopmentHashEmbeddingProvider.name:
        return DevelopmentHashEmbeddingProvider()
    if version.embedding_provider and version.embedding_provider.startswith("openai:"):
        from app.core.config import get_settings

        settings = get_settings()
        expected = f"openai:{settings.openai_embedding_model}:{settings.openai_embedding_dimensions}"
        if version.embedding_provider != expected:
            raise ValueError("This playbook was indexed with a different embedding model; re-index it with the configured model")
        return OpenAIEmbeddingProvider(
            settings.openai_api_key,
            settings.openai_embedding_model,
            settings.openai_embedding_dimensions,
        )
    raise ValueError("No compatible embedding provider is configured for this playbook version")


def retrieve_policy_chunks(
    db: Session,
    version: PlaybookVersion,
    query_text: str,
    *,
    limit: int = 5,
) -> list[RetrievedChunk]:
    if not 1 <= limit <= 20:
        raise ValueError("Retrieval limit must be between 1 and 20")
    provider = embedding_provider_for_version(version)
    query_embedding = provider.embed(query_text)
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        retriever: VectorRetriever = PostgresVectorRetriever()
    elif dialect == "sqlite":
        retriever = SqliteDevelopmentRetriever()
    else:
        raise ValueError(f"No vector retriever is implemented for database dialect '{dialect}'")
    return retriever.retrieve(db, version.id, query_embedding, limit)
