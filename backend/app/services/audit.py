from sqlalchemy.orm import Session

from app.models.identity import AuditEvent


def record_event(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    actor_id: int | None = None,
    entity_id: str | None = None,
    metadata: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor_id=actor_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        event_metadata=metadata or {},
    )
    db.add(event)
    return event
