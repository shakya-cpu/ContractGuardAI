from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, require_admin
from app.db.dependencies import get_db
from app.models.identity import User
from app.schemas.identity import UserCreateRequest, UserListResponse, UserResponse, UserUpdateRequest
from app.services.audit import record_event

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserListResponse)
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> UserListResponse:
    users = db.scalars(select(User).order_by(User.created_at, User.id)).all()
    record_event(db, event_type="user.listed", entity_type="user", actor_id=admin.id)
    db.commit()
    return UserListResponse(users=list(users))


@router.post("", response_model=UserResponse, status_code=201)
def create_user(payload: UserCreateRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> User:
    email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    user = User(email=email, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.flush()
    record_event(db, event_type="user.created", entity_type="user", actor_id=admin.id, entity_id=str(user.id), metadata={"role": user.role})
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role is None and payload.is_active is None:
        raise HTTPException(status_code=422, detail="Provide a role or active status to update")
    if user.id == admin.id and (payload.role not in (None, "ADMIN") or payload.is_active is False):
        raise HTTPException(status_code=409, detail="You cannot remove your own administrator access")

    updated_role = payload.role or user.role
    updated_active = payload.is_active if payload.is_active is not None else user.is_active
    if user.role == "ADMIN" and user.is_active and (updated_role != "ADMIN" or not updated_active):
        other_admins = db.scalar(
            select(func.count()).select_from(User).where(
                User.id != user.id,
                User.role == "ADMIN",
                User.is_active.is_(True),
            )
        )
        if not other_admins:
            raise HTTPException(status_code=409, detail="At least one active administrator must remain")

    old_role, old_active = user.role, user.is_active
    user.role = updated_role
    user.is_active = updated_active
    record_event(
        db,
        event_type="user.updated",
        entity_type="user",
        actor_id=admin.id,
        entity_id=str(user.id),
        metadata={"old_role": old_role, "role": user.role, "old_active": old_active, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return user
