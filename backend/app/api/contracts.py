from pathlib import Path
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.dependencies import get_db
from app.models.identity import Contract, ContractClause, PlaybookVersion, Review, User
from app.schemas.identity import ContractClauseResponse, ContractDecisionRequest, ContractResponse, ReviewCreateRequest, ReviewResponse
from app.services.audit import record_event
from app.services.contract_processing import extract_contract_duration, segment_contract_sections
from app.services.playbook_storage import UploadValidationError, resolve_playbook_path, save_playbook_upload
from app.services.policy_processing import extract_sections

router = APIRouter(prefix="/contracts", tags=["contracts"])


def contract_or_404(db: Session, contract_id: int) -> Contract:
    contract = db.scalar(
        select(Contract)
        .options(selectinload(Contract.clauses), selectinload(Contract.reviews), selectinload(Contract.uploaded_by_user))
        .where(Contract.id == contract_id)
    )
    if contract is None:
        raise HTTPException(status_code=404, detail="Contract not found")
    return contract


def serialize_contract(contract: Contract) -> ContractResponse:
    return ContractResponse(
        id=contract.id,
        name=contract.name,
        original_filename=contract.original_filename,
        file_type=contract.file_type,
        byte_size=contract.byte_size,
        checksum=contract.checksum,
        status=contract.status,
        error_message=contract.error_message,
        assigned_to=contract.uploaded_by_user.email if contract.uploaded_by_user else None,
        contract_duration=extract_contract_duration(contract.clauses),
        clause_count=len(contract.clauses),
        review_count=len(contract.reviews),
        decision_status=contract.decision_status,
        decision_note=contract.decision_note,
        decided_by=contract.decided_by,
        decided_at=contract.decided_at,
        created_at=contract.created_at,
    )


def storage_path(storage_key: str) -> Path:
    try:
        return resolve_playbook_path(get_settings().storage_root, storage_key)
    except UploadValidationError:
        raise HTTPException(status_code=500, detail="Stored contract path is invalid")


@router.post("", response_model=ContractResponse, status_code=201)
async def upload_contract(
    file: UploadFile = File(...),
    name: str | None = Form(default=None, max_length=255),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractResponse:
    content = await file.read(get_settings().max_upload_bytes + 1)
    try:
        stored = save_playbook_upload(
            get_settings().storage_root,
            file.filename,
            content,
            get_settings().max_upload_bytes,
            storage_prefix="contracts",
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    finally:
        await file.close()

    contract = Contract(
        name=(name or Path(stored.original_filename).stem).strip()[:255],
        original_filename=stored.original_filename,
        file_type=stored.file_type,
        storage_key=stored.storage_key,
        byte_size=stored.byte_size,
        checksum=stored.checksum,
        status="uploaded",
        uploaded_by=user.id,
    )
    if not contract.name:
        storage_path(stored.storage_key).unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="Contract name cannot be blank")
    try:
        db.add(contract)
        db.flush()
        record_event(db, event_type="contract.uploaded", entity_type="contract", actor_id=user.id, entity_id=str(contract.id), metadata={"file_type": contract.file_type, "checksum": contract.checksum})
        db.commit()
        db.refresh(contract)
    except Exception:
        db.rollback()
        storage_path(stored.storage_key).unlink(missing_ok=True)
        raise
    return serialize_contract(contract)


@router.get("", response_model=list[ContractResponse])
def list_contracts(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[ContractResponse]:
    del user
    contracts = db.scalars(
        select(Contract).options(selectinload(Contract.clauses), selectinload(Contract.reviews), selectinload(Contract.uploaded_by_user)).order_by(Contract.created_at.desc(), Contract.id.desc())
    ).all()
    return [serialize_contract(contract) for contract in contracts]


@router.get("/{contract_id}", response_model=ContractResponse)
def get_contract(contract_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ContractResponse:
    del user
    return serialize_contract(contract_or_404(db, contract_id))


@router.get("/{contract_id}/file")
def download_contract(contract_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> FileResponse:
    del user
    contract = contract_or_404(db, contract_id)
    path = storage_path(contract.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored contract file is unavailable")
    media_type = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "md": "text/markdown; charset=utf-8",
        "txt": "text/plain; charset=utf-8",
    }[contract.file_type]
    return FileResponse(path, media_type=media_type, filename=contract.original_filename, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/{contract_id}/process", response_model=ContractResponse)
def process_contract(
    contract_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractResponse:
    contract = contract_or_404(db, contract_id)
    if contract.reviews:
        raise HTTPException(status_code=409, detail="A contract with review history cannot be reprocessed")
    if contract.status == "processing":
        raise HTTPException(status_code=409, detail="Contract processing is already in progress")
    contract.status = "processing"
    contract.error_message = None
    db.commit()
    try:
        path = storage_path(contract.storage_key)
        sections = extract_sections(path, contract.file_type)
        clauses = segment_contract_sections(sections)
        if not clauses:
            raise ValueError("No contract clauses could be detected in this document")

        db.execute(delete(ContractClause).where(ContractClause.contract_id == contract.id))
        for sequence, clause in enumerate(clauses, start=1):
            db.add(
                ContractClause(
                    contract_id=contract.id,
                    clause_type=clause.clause_type,
                    title=clause.title,
                    text=clause.text,
                    sequence=sequence,
                    source_page=clause.source_page,
                    classification_confidence=clause.classification_confidence,
                )
            )
        contract.status = "ready"
        contract.error_message = None
        record_event(
            db,
            event_type="contract.processed",
            entity_type="contract",
            actor_id=user.id,
            entity_id=str(contract.id),
            metadata={"clause_count": len(clauses), "file_type": contract.file_type},
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        contract = db.get(Contract, contract_id)
        if contract is None:
            raise HTTPException(status_code=404, detail="Contract not found")
        contract.status = "failed"
        contract.error_message = str(exc)[:2000] or "Contract processing failed"
        record_event(db, event_type="contract.processing_failed", entity_type="contract", actor_id=user.id, entity_id=str(contract.id), metadata={"error": contract.error_message})
        db.commit()
    return serialize_contract(contract_or_404(db, contract_id))


@router.get("/{contract_id}/clauses", response_model=list[ContractClauseResponse])
def list_contract_clauses(contract_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[ContractClause]:
    del user
    contract_or_404(db, contract_id)
    return db.scalars(select(ContractClause).where(ContractClause.contract_id == contract_id).order_by(ContractClause.sequence)).all()


@router.post("/{contract_id}/reviews", response_model=ReviewResponse, status_code=201)
def create_contract_review(
    contract_id: int,
    payload: ReviewCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Review:
    contract = db.scalar(select(Contract).where(Contract.id == contract_id).with_for_update())
    if contract is None:
        raise HTTPException(status_code=404, detail="Contract not found")
    if contract.decision_status == "approved":
        raise HTTPException(status_code=409, detail="This contract has final approval; no new reviews can be started")
    if contract.status != "ready":
        raise HTTPException(status_code=409, detail="Process the contract before starting a review")
    clauses = db.scalar(select(ContractClause.id).where(ContractClause.contract_id == contract_id).limit(1))
    if clauses is None:
        raise HTTPException(status_code=409, detail="The contract has no extracted clauses")
    playbook_version = db.get(PlaybookVersion, payload.playbook_version_id)
    if playbook_version is None or playbook_version.status != "active" or playbook_version.extraction_status != "completed":
        raise HTTPException(status_code=409, detail="Choose an active, successfully extracted playbook version")

    review = Review(contract_id=contract_id, playbook_version_id=playbook_version.id, status="queued", started_by=user.id)
    db.add(review)
    db.flush()
    previous_decision = contract.decision_status
    if previous_decision is not None:
        contract.decision_status = None
        contract.decision_note = None
        contract.decided_by = None
        contract.decided_at = None
        record_event(
            db,
            event_type="contract.decision_cleared",
            entity_type="contract",
            actor_id=user.id,
            entity_id=str(contract.id),
            metadata={"previous_decision": previous_decision, "new_review_id": review.id},
        )
    record_event(
        db,
        event_type="review.created",
        entity_type="review",
        actor_id=user.id,
        entity_id=str(review.id),
        metadata={"contract_id": contract_id, "playbook_version_id": playbook_version.id, "playbook_id": playbook_version.playbook_id},
    )
    db.commit()
    db.refresh(review)
    return review


@router.get("/{contract_id}/reviews", response_model=list[ReviewResponse])
def list_contract_reviews(contract_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[Review]:
    del user
    if db.get(Contract, contract_id) is None:
        raise HTTPException(status_code=404, detail="Contract not found")
    return db.scalars(select(Review).where(Review.contract_id == contract_id).order_by(Review.created_at.desc())).all()


@router.patch("/{contract_id}/decision", response_model=ContractResponse)
def decide_contract(
    contract_id: int,
    payload: ContractDecisionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractResponse:
    contract = db.scalar(
        select(Contract)
        .options(selectinload(Contract.clauses), selectinload(Contract.reviews))
        .where(Contract.id == contract_id)
        .with_for_update()
    )
    if contract is None:
        raise HTTPException(status_code=404, detail="Contract not found")
    if contract.decision_status == "approved":
        raise HTTPException(status_code=409, detail="Final contract approval is locked and cannot be changed")
    if contract.status != "ready":
        raise HTTPException(status_code=409, detail="Process the contract before recording its final decision")
    if any(review.status == "evaluating" for review in contract.reviews):
        raise HTTPException(status_code=409, detail="Wait for in-progress evaluations before recording the final decision")
    if not any(review.status == "ready" for review in contract.reviews):
        raise HTTPException(status_code=409, detail="Complete at least one review before recording the final decision")

    previous_decision = contract.decision_status
    contract.decision_status = payload.decision
    contract.decision_note = payload.note
    contract.decided_by = user.id
    contract.decided_at = datetime.now(UTC)
    if payload.decision == "approved":
        contract.status = "completed"
    record_event(
        db,
        event_type="contract.decision_recorded",
        entity_type="contract",
        actor_id=user.id,
        entity_id=str(contract.id),
        metadata={
            "previous_decision": previous_decision,
            "decision": payload.decision,
            "note": payload.note,
            "review_ids": [review.id for review in contract.reviews if review.status == "ready"],
        },
    )
    db.commit()
    db.refresh(contract)
    return serialize_contract(contract)


@router.delete("/{contract_id}", status_code=204)
def delete_contract(contract_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    contract = contract_or_404(db, contract_id)
    if contract.reviews:
        raise HTTPException(status_code=409, detail="Contracts with review history must be retained")
    path = storage_path(contract.storage_key)
    record_event(db, event_type="contract.deleted", entity_type="contract", actor_id=user.id, entity_id=str(contract.id))
    db.delete(contract)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This contract is referenced by review history and must be retained")
    path.unlink(missing_ok=True)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
