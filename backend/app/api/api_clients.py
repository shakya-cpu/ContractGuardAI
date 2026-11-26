from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from urllib.parse import parse_qs
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Security
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.oauth import API_SCOPES
from app.core.security import (
    ALGORITHM,
    ApiClientPrincipal,
    auth_secret,
    get_current_api_client,
    hash_password,
    require_admin,
    verify_password,
)
from app.db.dependencies import get_db
from app.models.identity import ApiClient, ApiClientSession, User
from app.schemas.identity import (
    ApiClientCreateRequest,
    ApiClientCreatedResponse,
    ApiClientPrincipalResponse,
    ApiClientResponse,
    ApiClientSecretResponse,
    TokenResponse,
)
from app.services.audit import record_event

router = APIRouter(prefix="/api-clients", tags=["API clients"])
auth_router = APIRouter(prefix="/auth", tags=["authentication"])


def create_credentials() -> tuple[str, str]:
    return f"cg_{token_urlsafe(18)}", f"cgs_{token_urlsafe(48)}"


def utc_expiry(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@router.post("", response_model=ApiClientCreatedResponse, status_code=201)
def create_api_client(
    payload: ApiClientCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> ApiClientCreatedResponse:
    unknown_scopes = set(payload.scopes) - set(API_SCOPES)
    if unknown_scopes:
        raise HTTPException(status_code=422, detail=f"Unknown scopes: {', '.join(sorted(unknown_scopes))}")
    expires_at = utc_expiry(payload.expires_at)
    if expires_at is not None and expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=422, detail="Expiration must be in the future")

    client_id, client_secret = create_credentials()
    client = ApiClient(
        client_id=client_id,
        name=payload.name.strip(),
        client_secret_hash=hash_password(client_secret),
        scopes=payload.scopes,
        expires_at=expires_at,
        created_by=admin.id,
    )
    db.add(client)
    db.flush()
    record_event(
        db,
        event_type="api_client.created",
        entity_type="api_client",
        actor_id=admin.id,
        entity_id=str(client.id),
        metadata={"name": client.name, "scopes": client.scopes, "expires_at": expires_at.isoformat() if expires_at else None},
    )
    db.commit()
    db.refresh(client)
    client_data = ApiClientResponse.model_validate(client).model_dump()
    return ApiClientCreatedResponse(**client_data, client_secret=client_secret)


@router.get("", response_model=list[ApiClientResponse])
def list_api_clients(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> list[ApiClient]:
    return list(db.scalars(select(ApiClient).order_by(ApiClient.created_at.desc(), ApiClient.id.desc())).all())


@router.post("/{client_pk}/rotate-secret", response_model=ApiClientSecretResponse)
def rotate_api_client_secret(
    client_pk: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> ApiClientSecretResponse:
    client = db.get(ApiClient, client_pk)
    if client is None:
        raise HTTPException(status_code=404, detail="API client not found")
    if not client.is_active:
        raise HTTPException(status_code=409, detail="A revoked API client cannot rotate its secret")
    _, new_secret = create_credentials()
    client.client_secret_hash = hash_password(new_secret)
    db.execute(
        update(ApiClientSession)
        .where(ApiClientSession.api_client_id == client.id, ApiClientSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    record_event(db, event_type="api_client.secret_rotated", entity_type="api_client", actor_id=admin.id, entity_id=str(client.id))
    db.commit()
    return ApiClientSecretResponse(client_id=client.client_id, client_secret=new_secret)


@router.post("/{client_pk}/revoke", response_model=ApiClientResponse)
def revoke_api_client(
    client_pk: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> ApiClient:
    client = db.get(ApiClient, client_pk)
    if client is None:
        raise HTTPException(status_code=404, detail="API client not found")
    client.is_active = False
    now = datetime.now(UTC)
    db.execute(
        update(ApiClientSession)
        .where(ApiClientSession.api_client_id == client.id, ApiClientSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_event(db, event_type="api_client.revoked", entity_type="api_client", actor_id=admin.id, entity_id=str(client.id))
    db.commit()
    db.refresh(client)
    return client


@auth_router.post("/token", response_model=TokenResponse)
async def issue_client_token(request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/x-www-form-urlencoded":
        raise HTTPException(status_code=415, detail="Token requests must use application/x-www-form-urlencoded")
    body = await request.body()
    if len(body) > 8192:
        raise HTTPException(status_code=413, detail="Token request is too large")
    try:
        form = parse_qs(body.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=8)
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid form-encoded token request")

    def one(name: str) -> str:
        values = form.get(name, [])
        if len(values) != 1:
            return ""
        return values[0]

    if one("grant_type") != "client_credentials":
        raise HTTPException(status_code=400, detail="grant_type must be client_credentials")
    client_id = one("client_id")
    client_secret = one("client_secret")
    if not client_id or not client_secret:
        raise HTTPException(status_code=401, detail="Invalid client credentials", headers={"WWW-Authenticate": "Basic"})

    client = db.scalar(select(ApiClient).where(ApiClient.client_id == client_id))
    now = datetime.now(UTC)
    expires_at = utc_expiry(client.expires_at) if client else None
    if (
        client is None
        or not client.is_active
        or (expires_at is not None and expires_at <= now)
        or not verify_password(client_secret, client.client_secret_hash)
    ):
        raise HTTPException(status_code=401, detail="Invalid client credentials", headers={"WWW-Authenticate": "Basic"})

    granted_scopes = set(client.scopes)
    requested_scope_string = one("scope").strip()
    requested_scopes = set(requested_scope_string.split()) if requested_scope_string else granted_scopes
    unknown_scopes = requested_scopes - set(API_SCOPES)
    forbidden_scopes = requested_scopes - granted_scopes
    if unknown_scopes or forbidden_scopes:
        raise HTTPException(status_code=400, detail="Requested scope is not allowed for this client")

    settings = get_settings()
    expires_in = settings.api_client_token_ttl_minutes * 60
    token_expires_at = now + timedelta(seconds=expires_in)
    if expires_at is not None:
        token_expires_at = min(token_expires_at, expires_at)
        expires_in = max(1, int((token_expires_at - now).total_seconds()))
    token_id = str(uuid4())
    scope_list = sorted(requested_scopes)
    client_session = ApiClientSession(
        api_client_id=client.id,
        token_id=token_id,
        scopes=scope_list,
        expires_at=token_expires_at,
    )
    db.add(client_session)
    token = jwt.encode(
        {
            "sub": client.client_id,
            "jti": token_id,
            "iat": now,
            "exp": token_expires_at,
            "principal_type": "api_client",
            "scope": " ".join(scope_list),
        },
        auth_secret(),
        algorithm=ALGORITHM,
    )
    record_event(
        db,
        event_type="api_client.token_issued",
        entity_type="api_client",
        entity_id=str(client.id),
        metadata={"scopes": scope_list},
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return TokenResponse(access_token=token, expires_in=expires_in, scope=" ".join(scope_list))


@auth_router.get("/client/me", response_model=ApiClientPrincipalResponse)
def current_api_client(
    principal: ApiClientPrincipal = Security(get_current_api_client, scopes=[]),
) -> ApiClientPrincipalResponse:
    return ApiClientPrincipalResponse(
        client_id=principal.client.client_id,
        name=principal.client.name,
        scopes=principal.scopes,
    )
