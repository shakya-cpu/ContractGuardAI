from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    scope: str = ""


class UserResponse(BaseModel):
    id: int
    email: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BootstrapResponse(BaseModel):
    status: str
    email: str


class UserListResponse(BaseModel):
    users: list[UserResponse]


class UserCreateRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=12, max_length=256)
    role: Literal["ADMIN", "REVIEWER"] = "REVIEWER"


class UserUpdateRequest(BaseModel):
    role: Literal["ADMIN", "REVIEWER"] | None = None
    is_active: bool | None = None


ApiScope = Literal[
    "contracts:read",
    "contracts:write",
    "reviews:read",
    "reviews:create",
    "playbooks:read",
]


class ApiClientCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[ApiScope] = Field(min_length=1)
    expires_at: datetime | None = None

    @field_validator("scopes")
    @classmethod
    def unique_scopes(cls, value: list[ApiScope]) -> list[ApiScope]:
        if len(value) != len(set(value)):
            raise ValueError("Scopes must not contain duplicates")
        return value


class ApiClientResponse(BaseModel):
    id: int
    client_id: str
    name: str
    scopes: list[str]
    is_active: bool
    expires_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApiClientCreatedResponse(ApiClientResponse):
    client_secret: str


class ApiClientSecretResponse(BaseModel):
    client_id: str
    client_secret: str


class ApiClientPrincipalResponse(BaseModel):
    client_id: str
    name: str
    scopes: list[str]


class PlaybookCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Playbook name must contain at least two non-space characters")
        return normalized

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        return value.strip()


class PlaybookVersionResponse(BaseModel):
    id: int
    version_number: int
    original_filename: str
    file_type: str
    byte_size: int
    checksum: str
    status: str
    extraction_status: str
    error_message: str | None
    extracted_page_count: int = 0
    embedding_provider: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PlaybookResponse(BaseModel):
    id: int
    name: str
    description: str
    created_at: datetime
    versions: list[PlaybookVersionResponse]

    model_config = ConfigDict(from_attributes=True)


class PlaybookExtractionStatus(BaseModel):
    playbook_version_id: int
    extraction_status: str
    page_count: int
    rule_count: int
    chunk_count: int
    error_message: str | None


class PolicyRuleResponse(BaseModel):
    id: int
    section: str
    title: str
    rule_text: str
    position: int
    source_page: int | None

    model_config = ConfigDict(from_attributes=True)


class PolicyChunkResponse(BaseModel):
    id: int
    policy_rule_id: int
    text: str
    source_page: int | None
    source_section: str
    chunk_index: int

    model_config = ConfigDict(from_attributes=True)


class ContractResponse(BaseModel):
    id: int
    name: str
    original_filename: str
    file_type: str
    byte_size: int
    checksum: str
    status: str
    error_message: str | None
    assigned_to: str | None
    contract_duration: str | None
    clause_count: int
    review_count: int
    decision_status: str | None
    decision_note: str | None
    decided_by: int | None
    decided_at: datetime | None
    created_at: datetime


class ContractDecisionRequest(BaseModel):
    decision: Literal["approved", "approved_with_changes", "rejected", "escalated"]
    note: str | None = Field(default=None, max_length=4000)

    @field_validator("note")
    @classmethod
    def blank_note_to_none(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        return cleaned or None


class ContractClauseResponse(BaseModel):
    id: int
    clause_type: str
    title: str
    text: str
    sequence: int
    source_page: int | None
    classification_confidence: float

    model_config = ConfigDict(from_attributes=True)


class ReviewCreateRequest(BaseModel):
    playbook_version_id: int = Field(gt=0)


class FindingDecisionRequest(BaseModel):
    decision: Literal["accepted", "rejected", "edited", "legal_review"]
    note: str | None = Field(default=None, max_length=4000)
    edited_recommendation: str | None = Field(default=None, max_length=4000)

    @field_validator("note", "edited_recommendation")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        return cleaned or None

    @model_validator(mode="after")
    def require_edited_recommendation(self) -> "FindingDecisionRequest":
        if self.decision == "edited" and not self.edited_recommendation:
            raise ValueError("Provide the revised recommendation when choosing Edited")
        if self.decision != "edited" and self.edited_recommendation:
            raise ValueError("A revised recommendation is only accepted for the Edited decision")
        return self


class ReviewResponse(BaseModel):
    id: int
    contract_id: int
    playbook_version_id: int
    status: str
    error_message: str | None
    started_by: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RetrievedEvidenceResponse(BaseModel):
    id: int
    policy_chunk_id: int
    rank: int
    similarity: float
    quoted_text: str
    source_page: int | None
    source_section: str

    model_config = ConfigDict(from_attributes=True)


class FindingResponse(BaseModel):
    id: int
    review_id: int
    contract_clause_id: int
    risk_level: str
    issue: str
    exposure: str
    policy_position: str
    recommended_action: str
    confidence: float
    status: str
    reviewer_note: str | None
    edited_recommendation: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None
    evaluation_provider: str
    prompt_version: str
    schema_version: str
    evidence: list[RetrievedEvidenceResponse]

    model_config = ConfigDict(from_attributes=True)
