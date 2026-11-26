import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, SecurityScopes
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.dependencies import get_db
from app.core.oauth import API_SCOPES, OAuth2ClientCredentials
from app.models.identity import ApiClient, ApiClientSession, AuthSession, User

password_hash = PasswordHash.recommended()
bearer_scheme = HTTPBearer(auto_error=False)
client_credentials_scheme = OAuth2ClientCredentials(token_url="/api/v1/auth/token")
ALGORITHM = "HS256"


@dataclass
class ApiClientPrincipal:
    client: ApiClient
    session: ApiClientSession
    scopes: list[str]


def auth_secret() -> str:
    secret = get_settings().auth_secret
    if len(secret.encode("utf-8")) < 32 or secret in {"replace-with-a-long-random-string", "change-me"}:
        raise HTTPException(status_code=503, detail="Authentication secret is not configured; set AUTH_SECRET to a random value of at least 32 characters")
    return secret


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return password_hash.verify(password, hashed_password)
    except Exception:
        return False


def bootstrap_token_matches(candidate: str) -> bool:
    configured = get_settings().dev_bootstrap_token
    if len(configured.encode("utf-8")) < 32:
        return False
    return hmac.compare_digest(candidate, configured)


def issue_session(db: Session, user: User) -> tuple[str, int, AuthSession]:
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.auth_token_ttl_minutes)
    token_id = str(uuid4())
    db_session = AuthSession(user_id=user.id, token_id=token_id, expires_at=expires_at)
    db.add(db_session)
    db.flush()
    token = jwt.encode(
        {"sub": str(user.id), "jti": token_id, "iat": now, "exp": expires_at},
        auth_secret(),
        algorithm=ALGORITHM,
    )
    return token, settings.auth_token_ttl_minutes * 60, db_session


def get_current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> tuple[User, AuthSession]:
    unauthorized = HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, auth_secret(), algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        token_id = str(payload["jti"])
    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise unauthorized

    auth_session = db.scalar(select(AuthSession).where(AuthSession.token_id == token_id))
    expiration = auth_session.expires_at if auth_session is not None else None
    if expiration is not None and expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=UTC)
    if auth_session is None or auth_session.revoked_at is not None or expiration <= datetime.now(UTC):
        raise unauthorized
    if auth_session.user_id != user_id:
        raise unauthorized
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user, auth_session


def get_current_user(session: tuple[User, AuthSession] = Depends(get_current_session)) -> User:
    return session[0]


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Administrator role required")
    return user


def get_current_api_client(
    security_scopes: SecurityScopes,
    token: str | None = Depends(client_credentials_scheme),
    db: Session = Depends(get_db),
) -> ApiClientPrincipal:
    unauthorized = HTTPException(status_code=401, detail="API client authentication required", headers={"WWW-Authenticate": "Bearer"})
    if not token:
        raise unauthorized
    try:
        payload = jwt.decode(token, auth_secret(), algorithms=[ALGORITHM])
        client_id = str(payload["sub"])
        token_id = str(payload["jti"])
        if payload.get("principal_type") != "api_client":
            raise unauthorized
        token_scopes = str(payload.get("scope", "")).split()
    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise unauthorized

    session = db.scalar(select(ApiClientSession).where(ApiClientSession.token_id == token_id))
    if session is None or session.revoked_at is not None:
        raise unauthorized
    now = datetime.now(UTC)
    session_expiry = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=UTC)
    if session_expiry <= now or set(token_scopes) != set(session.scopes):
        raise unauthorized

    client = db.scalar(select(ApiClient).where(ApiClient.client_id == client_id))
    if client is None or not client.is_active:
        raise unauthorized
    client_expiry = client.expires_at
    if client_expiry is not None:
        if client_expiry.tzinfo is None:
            client_expiry = client_expiry.replace(tzinfo=UTC)
        if client_expiry <= now:
            raise unauthorized
    if not set(token_scopes).issubset(set(client.scopes)):
        raise unauthorized

    missing_scopes = set(security_scopes.scopes) - set(token_scopes)
    if missing_scopes:
        raise HTTPException(status_code=403, detail=f"Token missing required scope: {', '.join(sorted(missing_scopes))}")
    return ApiClientPrincipal(client=client, session=session, scopes=token_scopes)
