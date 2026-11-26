from datetime import datetime
from enum import Enum

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    REVIEWER = "REVIEWER"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('ADMIN', 'REVIEWER')", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(16), default=UserRole.REVIEWER.value)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    sessions: Mapped[list["AuthSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_id: Mapped[str] = mapped_column(String(36), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")


class ApiClient(Base):
    __tablename__ = "api_clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    client_secret_hash: Mapped[str] = mapped_column(String(512))
    scopes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    sessions: Mapped[list["ApiClientSession"]] = relationship(back_populates="client", cascade="all, delete-orphan")


class ApiClientSession(Base):
    __tablename__ = "api_client_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    api_client_id: Mapped[int] = mapped_column(ForeignKey("api_clients.id", ondelete="CASCADE"), index=True)
    token_id: Mapped[str] = mapped_column(String(36), unique=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    client: Mapped[ApiClient] = relationship(back_populates="sessions")


class Playbook(Base):
    __tablename__ = "playbooks"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    versions: Mapped[list["PlaybookVersion"]] = relationship(
        back_populates="playbook", cascade="all, delete-orphan", order_by="PlaybookVersion.version_number"
    )


class PlaybookVersion(Base):
    __tablename__ = "playbook_versions"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'inactive', 'failed')", name="ck_playbook_versions_status"),
        UniqueConstraint("playbook_id", "version_number", name="uq_playbook_version_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    playbook_id: Mapped[int] = mapped_column(ForeignKey("playbooks.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(16))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    byte_size: Mapped[int] = mapped_column(nullable=False)
    checksum: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(24), default="not_started", nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    extracted_page_count: Mapped[int] = mapped_column(default=0, nullable=False)
    embedding_provider: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    playbook: Mapped[Playbook] = relationship(back_populates="versions")

    rules: Mapped[list["PolicyRule"]] = relationship(back_populates="playbook_version", cascade="all, delete-orphan", order_by="PolicyRule.position")
    chunks: Mapped[list["PolicyChunk"]] = relationship(back_populates="playbook_version", cascade="all, delete-orphan", order_by="PolicyChunk.chunk_index")


class PolicyRule(Base):
    __tablename__ = "policy_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    playbook_version_id: Mapped[int] = mapped_column(ForeignKey("playbook_versions.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(500), default="Document", nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(nullable=False)
    source_page: Mapped[int | None] = mapped_column(nullable=True)

    playbook_version: Mapped[PlaybookVersion] = relationship(back_populates="rules")
    chunks: Mapped[list["PolicyChunk"]] = relationship(back_populates="rule", cascade="all, delete-orphan")


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"
    __table_args__ = (
        Index("ix_policy_chunks_embedding_hnsw", "embedding", postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"}),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    playbook_version_id: Mapped[int] = mapped_column(ForeignKey("playbook_versions.id", ondelete="CASCADE"), index=True)
    policy_rule_id: Mapped[int] = mapped_column(ForeignKey("policy_rules.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_section: Mapped[str] = mapped_column(String(500), default="Document", nullable=False)
    chunk_index: Mapped[int] = mapped_column(nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(384).with_variant(JSON(), "sqlite"), nullable=False)

    playbook_version: Mapped[PlaybookVersion] = relationship(back_populates="chunks")
    rule: Mapped[PolicyRule] = relationship(back_populates="chunks")


class Contract(Base):
    __tablename__ = "contracts"
    __table_args__ = (
        CheckConstraint("status IN ('uploaded', 'processing', 'ready', 'failed', 'completed')", name="ck_contracts_status"),
        CheckConstraint("decision_status IS NULL OR decision_status IN ('approved', 'approved_with_changes', 'rejected', 'escalated')", name="ck_contracts_decision_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    byte_size: Mapped[int] = mapped_column(nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="uploaded", nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    uploaded_by_user: Mapped[User | None] = relationship(foreign_keys=[uploaded_by])
    decision_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    clauses: Mapped[list["ContractClause"]] = relationship(back_populates="contract", cascade="all, delete-orphan", order_by="ContractClause.sequence")
    reviews: Mapped[list["Review"]] = relationship(back_populates="contract", cascade="all, delete-orphan", order_by="Review.created_at.desc()")


class ContractClause(Base):
    __tablename__ = "contract_clauses"
    __table_args__ = (UniqueConstraint("contract_id", "sequence", name="uq_contract_clause_sequence"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id", ondelete="CASCADE"), index=True)
    clause_type: Mapped[str] = mapped_column(String(40), default="OTHER", nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(nullable=False)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    classification_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    contract: Mapped[Contract] = relationship(back_populates="clauses")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("status IN ('queued', 'evaluating', 'ready', 'failed')", name="ck_reviews_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id", ondelete="CASCADE"), index=True)
    playbook_version_id: Mapped[int] = mapped_column(ForeignKey("playbook_versions.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    started_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    contract: Mapped[Contract] = relationship(back_populates="reviews")
    playbook_version: Mapped[PlaybookVersion] = relationship()
    findings: Mapped[list["Finding"]] = relationship(back_populates="review", cascade="all, delete-orphan", order_by="Finding.id")


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        CheckConstraint("risk_level IN ('UNASSESSED', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL')", name="ck_findings_risk_level"),
        CheckConstraint("status IN ('open', 'accepted', 'edited', 'rejected', 'legal_review')", name="ck_findings_status"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_findings_confidence"),
        UniqueConstraint("review_id", "contract_clause_id", name="uq_finding_review_clause"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    contract_clause_id: Mapped[int] = mapped_column(ForeignKey("contract_clauses.id", ondelete="RESTRICT"), index=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    issue: Mapped[str] = mapped_column(Text, nullable=False)
    exposure: Mapped[str] = mapped_column(Text, nullable=False)
    policy_position: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    evaluation_provider: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(80), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(80), nullable=False)

    review: Mapped[Review] = relationship(back_populates="findings")
    clause: Mapped[ContractClause] = relationship()
    evidence: Mapped[list["RetrievedEvidence"]] = relationship(back_populates="finding", cascade="all, delete-orphan", order_by="RetrievedEvidence.rank")


class RetrievedEvidence(Base):
    __tablename__ = "retrieved_evidence"
    __table_args__ = (
        CheckConstraint("rank > 0", name="ck_retrieved_evidence_rank"),
        CheckConstraint("similarity >= -1 AND similarity <= 1", name="ck_retrieved_evidence_similarity"),
        UniqueConstraint("finding_id", "rank", name="uq_retrieved_evidence_rank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), index=True)
    policy_chunk_id: Mapped[int] = mapped_column(ForeignKey("policy_chunks.id", ondelete="RESTRICT"), index=True)
    rank: Mapped[int] = mapped_column(nullable=False)
    similarity: Mapped[float] = mapped_column(Float, nullable=False)
    quoted_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_section: Mapped[str] = mapped_column(String(500), nullable=False)

    finding: Mapped[Finding] = relationship(back_populates="evidence")
    policy_chunk: Mapped[PolicyChunk] = relationship()


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
