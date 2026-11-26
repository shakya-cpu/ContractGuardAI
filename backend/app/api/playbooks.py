from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import get_current_user, require_admin
from app.db.dependencies import get_db
from app.models.identity import Playbook, PlaybookVersion, PolicyChunk, PolicyRule, Review, User
from app.schemas.identity import (
    PlaybookCreateRequest,
    PlaybookExtractionStatus,
    PlaybookResponse,
    PlaybookVersionResponse,
    PolicyChunkResponse,
    PolicyRuleResponse,
)
from app.services.audit import record_event
from app.services.policy_processing import DevelopmentHashEmbeddingProvider, OpenAIEmbeddingProvider, chunk_text, extract_sections
from app.services.playbook_storage import (
    UploadValidationError,
    resolve_playbook_path,
    save_playbook_upload,
)

router = APIRouter(prefix="/playbooks", tags=["playbooks"])


def visible_versions(playbook: Playbook, user: User) -> list[PlaybookVersion]:
    if user.role == "ADMIN":
        return list(playbook.versions)
    return [version for version in playbook.versions if version.status == "active"]


def serialize_playbook(playbook: Playbook, user: User) -> PlaybookResponse:
    versions = visible_versions(playbook, user)
    return PlaybookResponse(
        id=playbook.id,
        name=playbook.name,
        description=playbook.description,
        created_at=playbook.created_at,
        versions=[PlaybookVersionResponse.model_validate(version) for version in versions],
    )


def get_playbook_or_404(db: Session, playbook_id: int) -> Playbook:
    playbook = db.scalar(
        select(Playbook)
        .options(selectinload(Playbook.versions))
        .where(Playbook.id == playbook_id)
    )
    if playbook is None:
        raise HTTPException(status_code=404, detail="Playbook not found")
    return playbook


def get_version_or_404(db: Session, playbook_id: int, version_id: int) -> PlaybookVersion:
    version = db.get(PlaybookVersion, version_id)
    if version is None or version.playbook_id != playbook_id:
        raise HTTPException(status_code=404, detail="Playbook version not found")
    return version


def require_visible_version(version: PlaybookVersion, user: User) -> None:
    if user.role != "ADMIN" and version.status != "active":
        raise HTTPException(status_code=404, detail="Playbook version not found")


@router.get("", response_model=list[PlaybookResponse])
def list_playbooks(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[PlaybookResponse]:
    playbooks = db.scalars(select(Playbook).options(selectinload(Playbook.versions)).order_by(Playbook.name, Playbook.id)).all()
    visible = [playbook for playbook in playbooks if user.role == "ADMIN" or any(v.status == "active" for v in playbook.versions)]
    return [serialize_playbook(playbook, user) for playbook in visible]


@router.post("", response_model=PlaybookResponse, status_code=201)
def create_playbook(
    payload: PlaybookCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> PlaybookResponse:
    playbook = Playbook(name=payload.name, description=payload.description, created_by=admin.id)
    db.add(playbook)
    db.flush()
    record_event(db, event_type="playbook.created", entity_type="playbook", actor_id=admin.id, entity_id=str(playbook.id))
    db.commit()
    db.refresh(playbook)
    return serialize_playbook(playbook, admin)


@router.get("/{playbook_id}", response_model=PlaybookResponse)
def get_playbook(
    playbook_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlaybookResponse:
    playbook = get_playbook_or_404(db, playbook_id)
    result = serialize_playbook(playbook, user)
    if user.role != "ADMIN" and not result.versions:
        raise HTTPException(status_code=404, detail="Playbook not found")
    return result


@router.post("/{playbook_id}/versions", response_model=PlaybookVersionResponse, status_code=201)
async def upload_playbook_version(
    playbook_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> PlaybookVersion:
    playbook = db.scalar(select(Playbook).where(Playbook.id == playbook_id).with_for_update())
    if playbook is None:
        raise HTTPException(status_code=404, detail="Playbook not found")
    content = await file.read(get_settings().max_upload_bytes + 1)
    try:
        stored = save_playbook_upload(get_settings().storage_root, file.filename, content, get_settings().max_upload_bytes)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    version_number = (db.scalar(select(func.max(PlaybookVersion.version_number)).where(PlaybookVersion.playbook_id == playbook_id)) or 0) + 1
    version = PlaybookVersion(
        playbook_id=playbook.id,
        version_number=version_number,
        original_filename=stored.original_filename,
        file_type=stored.file_type,
        storage_key=stored.storage_key,
        byte_size=stored.byte_size,
        checksum=stored.checksum,
        status="draft",
        extraction_status="not_started",
        created_by=admin.id,
    )
    try:
        db.add(version)
        db.flush()
        record_event(
            db,
            event_type="playbook.version_uploaded",
            entity_type="playbook_version",
            actor_id=admin.id,
            entity_id=str(version.id),
            metadata={"playbook_id": playbook.id, "version_number": version.version_number, "file_type": version.file_type, "checksum": version.checksum},
        )
        db.commit()
        db.refresh(version)
    except Exception:
        db.rollback()
        resolve_playbook_path(get_settings().storage_root, stored.storage_key).unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return version


@router.get("/{playbook_id}/versions/{version_id}", response_model=PlaybookVersionResponse)
def get_playbook_version(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlaybookVersion:
    version = get_version_or_404(db, playbook_id, version_id)
    require_visible_version(version, user)
    return version


@router.get("/{playbook_id}/versions/{version_id}/file")
def download_playbook_version(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    version = get_version_or_404(db, playbook_id, version_id)
    require_visible_version(version, user)
    try:
        path = resolve_playbook_path(get_settings().storage_root, version.storage_key)
    except UploadValidationError:
        raise HTTPException(status_code=500, detail="Stored playbook path is invalid")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored playbook file is unavailable")
    return FileResponse(
        path,
        media_type={"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "md": "text/markdown; charset=utf-8", "txt": "text/plain; charset=utf-8"}[version.file_type],
        filename=version.original_filename,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{playbook_id}/versions/{version_id}/extract", response_model=PlaybookExtractionStatus)
def extract_playbook_version(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> PlaybookExtractionStatus:
    version = get_version_or_404(db, playbook_id, version_id)
    if db.scalar(select(Review.id).where(Review.playbook_version_id == version.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="A playbook version pinned to review history cannot be re-extracted")
    version.extraction_status = "processing"
    version.error_message = None
    db.commit()

    try:
        path = resolve_playbook_path(get_settings().storage_root, version.storage_key)
        if not path.is_file():
            raise ValueError("The stored source file is unavailable")
        sections = extract_sections(path, version.file_type)
        settings = get_settings()
        if settings.embedding_provider == "development":
            embedding_provider = DevelopmentHashEmbeddingProvider()
        elif settings.embedding_provider == "openai":
            embedding_provider = OpenAIEmbeddingProvider(
                settings.openai_api_key,
                settings.openai_embedding_model,
                settings.openai_embedding_dimensions,
            )
        else:
            raise ValueError(f"Unsupported embedding provider '{settings.embedding_provider}'")

        db.execute(delete(PolicyChunk).where(PolicyChunk.playbook_version_id == version.id))
        db.execute(delete(PolicyRule).where(PolicyRule.playbook_version_id == version.id))
        chunk_count = 0
        for rule_position, section in enumerate(sections, start=1):
            rule = PolicyRule(
                playbook_version_id=version.id,
                section=section.title,
                title=section.title,
                rule_text=section.text,
                position=rule_position,
                source_page=section.source_page,
            )
            db.add(rule)
            db.flush()
            for text_chunk in chunk_text(section.text):
                db.add(
                    PolicyChunk(
                        playbook_version_id=version.id,
                        policy_rule_id=rule.id,
                        text=text_chunk,
                        source_page=section.source_page,
                        source_section=section.title,
                        chunk_index=chunk_count,
                        embedding=embedding_provider.embed(text_chunk),
                    )
                )
                chunk_count += 1

        version.extraction_status = "completed"
        version.error_message = None
        version.extracted_page_count = len({section.source_page for section in sections if section.source_page is not None})
        version.embedding_provider = embedding_provider.name
        record_event(
            db,
            event_type="playbook.version_extracted",
            entity_type="playbook_version",
            actor_id=admin.id,
            entity_id=str(version.id),
            metadata={"playbook_id": playbook_id, "rule_count": len(sections), "chunk_count": chunk_count, "embedding_provider": embedding_provider.name},
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        version = get_version_or_404(db, playbook_id, version_id)
        version.extraction_status = "failed"
        version.error_message = str(exc)[:2000] or "Document extraction failed"
        record_event(
            db,
            event_type="playbook.version_extraction_failed",
            entity_type="playbook_version",
            actor_id=admin.id,
            entity_id=str(version.id),
            metadata={"playbook_id": playbook_id, "error": version.error_message},
        )
        db.commit()

    return _extraction_status(db, version)


def _extraction_status(db: Session, version: PlaybookVersion) -> PlaybookExtractionStatus:
    return PlaybookExtractionStatus(
        playbook_version_id=version.id,
        extraction_status=version.extraction_status,
        page_count=version.extracted_page_count,
        rule_count=db.scalar(select(func.count(PolicyRule.id)).where(PolicyRule.playbook_version_id == version.id)) or 0,
        chunk_count=db.scalar(select(func.count(PolicyChunk.id)).where(PolicyChunk.playbook_version_id == version.id)) or 0,
        error_message=version.error_message,
    )


@router.get("/{playbook_id}/versions/{version_id}/status", response_model=PlaybookExtractionStatus)
def get_playbook_extraction_status(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlaybookExtractionStatus:
    version = get_version_or_404(db, playbook_id, version_id)
    require_visible_version(version, user)
    return _extraction_status(db, version)


@router.get("/{playbook_id}/versions/{version_id}/rules", response_model=list[PolicyRuleResponse])
def list_playbook_rules(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[PolicyRule]:
    version = get_version_or_404(db, playbook_id, version_id)
    require_visible_version(version, user)
    return db.scalars(
        select(PolicyRule).where(PolicyRule.playbook_version_id == version.id).order_by(PolicyRule.position)
    ).all()


@router.get("/{playbook_id}/versions/{version_id}/chunks", response_model=list[PolicyChunkResponse])
def list_playbook_chunks(
    playbook_id: int,
    version_id: int,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[PolicyChunk]:
    version = get_version_or_404(db, playbook_id, version_id)
    require_visible_version(version, user)
    if limit < 1 or limit > 500 or offset < 0:
        raise HTTPException(status_code=422, detail="Limit must be 1–500 and offset must be non-negative")
    return db.scalars(
        select(PolicyChunk)
        .where(PolicyChunk.playbook_version_id == version.id)
        .order_by(PolicyChunk.chunk_index)
        .limit(limit)
        .offset(offset)
    ).all()


@router.post("/{playbook_id}/versions/{version_id}/activate", response_model=PlaybookVersionResponse)
def activate_playbook_version(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> PlaybookVersion:
    playbook = db.scalar(select(Playbook).where(Playbook.id == playbook_id).with_for_update())
    if playbook is None:
        raise HTTPException(status_code=404, detail="Playbook not found")
    version = get_version_or_404(db, playbook_id, version_id)
    if version.status == "failed":
        raise HTTPException(status_code=409, detail="A failed playbook version cannot be activated")
    if version.extraction_status != "completed":
        raise HTTPException(status_code=409, detail="Extract the playbook version successfully before activating it")
    for active_version in db.scalars(
        select(PlaybookVersion).where(PlaybookVersion.playbook_id == playbook_id, PlaybookVersion.status == "active")
    ).all():
        if active_version.id != version.id:
            active_version.status = "inactive"
    version.status = "active"
    record_event(
        db,
        event_type="playbook.version_activated",
        entity_type="playbook_version",
        actor_id=admin.id,
        entity_id=str(version.id),
        metadata={"playbook_id": playbook_id, "version_number": version.version_number},
    )
    db.commit()
    db.refresh(version)
    return version


@router.post("/{playbook_id}/versions/{version_id}/deactivate", response_model=PlaybookVersionResponse)
def deactivate_playbook_version(
    playbook_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> PlaybookVersion:
    version = get_version_or_404(db, playbook_id, version_id)
    if version.status != "active":
        raise HTTPException(status_code=409, detail="Only an active version can be deactivated")
    version.status = "inactive"
    record_event(db, event_type="playbook.version_deactivated", entity_type="playbook_version", actor_id=admin.id, entity_id=str(version.id))
    db.commit()
    db.refresh(version)
    return version


@router.delete("/{playbook_id}", status_code=204)
def delete_playbook(
    playbook_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    playbook = get_playbook_or_404(db, playbook_id)
    if any(version.status == "active" for version in playbook.versions):
        raise HTTPException(status_code=409, detail="Deactivate the active playbook version before deleting this playbook")
    file_paths = [resolve_playbook_path(get_settings().storage_root, version.storage_key) for version in playbook.versions]
    record_event(db, event_type="playbook.deleted", entity_type="playbook", actor_id=admin.id, entity_id=str(playbook.id))
    db.delete(playbook)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This playbook is referenced by review history and must be retained")
    for path in file_paths:
        path.unlink(missing_ok=True)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
