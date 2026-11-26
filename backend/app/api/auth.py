from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    auth_secret,
    bootstrap_token_matches,
    get_current_session,
    get_current_user,
    hash_password,
    issue_session,
    require_admin,
    verify_password,
)
from app.db.dependencies import get_db
from app.models.identity import AuthSession, User, UserRole
from app.schemas.identity import BootstrapResponse, LoginRequest, TokenResponse, UserResponse
from app.services.audit import record_event

router = APIRouter(prefix="/auth", tags=["authentication"])


def normalize_email(email: str) -> str:
    return email.strip().lower()


@router.post("/dev-bootstrap", response_model=BootstrapResponse, status_code=201)
def dev_bootstrap(
    response: Response,
    x_dev_bootstrap_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> BootstrapResponse:
    settings = get_settings()
    if not settings.enable_dev_bootstrap:
        raise HTTPException(status_code=404, detail="Not found")
    if not x_dev_bootstrap_token or not bootstrap_token_matches(x_dev_bootstrap_token):
        raise HTTPException(status_code=403, detail="Bootstrap token is invalid")
    if len(settings.dev_admin_password) < 12 or not settings.dev_admin_email:
        raise HTTPException(status_code=503, detail="Configure DEV_ADMIN_EMAIL and a DEV_ADMIN_PASSWORD of at least 12 characters")
    auth_secret()

    admin_email = normalize_email(settings.dev_admin_email)
    if db.scalar(select(User).where(User.email == admin_email)):
        raise HTTPException(status_code=409, detail="Administrator is already initialized")

    admin = User(email=admin_email, password_hash=hash_password(settings.dev_admin_password), role=UserRole.ADMIN.value)
    db.add(admin)
    db.flush()
    record_event(db, event_type="user.dev_bootstrapped", entity_type="user", entity_id=str(admin.id), metadata={"role": "ADMIN"})
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return BootstrapResponse(status="created", email=admin_email)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == normalize_email(payload.email)))
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    token, expires_in, _ = issue_session(db, user)
    record_event(db, event_type="user.login", entity_type="user", actor_id=user.id, entity_id=str(user.id))
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=UserResponse)
def current_user(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/logout", status_code=204)
def logout(session: tuple[User, AuthSession] = Depends(get_current_session), db: Session = Depends(get_db)) -> Response:
    user, auth_session = session
    auth_session.revoked_at = datetime.now(UTC)
    record_event(db, event_type="user.logout", entity_type="user", actor_id=user.id, entity_id=str(user.id))
    db.commit()
    return Response(status_code=204)
