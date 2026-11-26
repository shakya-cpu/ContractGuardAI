from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require_admin
from app.db.dependencies import get_db
from app.models.identity import AuditEvent, User
from app.services.audit import record_event

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditEventResponse(BaseModel):
    id: int
    actor_id: int | None
    event_type: str
    entity_type: str
    entity_id: str | None
    event_metadata: dict = Field(alias="metadata")
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


@router.get("/events", response_model=list[AuditEventResponse])
def list_audit_events(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> list[AuditEventResponse]:
    events = db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(200)).all()
    record_event(db, event_type="audit.viewed", entity_type="audit", actor_id=admin.id)
    db.commit()
    return [
        AuditEventResponse(
            id=event.id,
            actor_id=event.actor_id,
            event_type=event.event_type,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            event_metadata=event.event_metadata,
            created_at=event.created_at,
        )
        for event in events
    ]
