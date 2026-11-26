from datetime import UTC, datetime
import re

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import get_current_user, require_admin
from app.db.dependencies import get_db
from app.models.identity import Contract, Finding, RetrievedEvidence, Review, User
from app.schemas.identity import FindingDecisionRequest, FindingResponse, ReviewResponse
from app.services.audit import record_event
from app.services.evaluation import FINDING_SCHEMA_VERSION, EvaluationContext, EvaluationEvidence, FindingEvaluation, get_evaluation_provider
from app.services.retrieval import RetrievedChunk, retrieve_policy_chunks

router = APIRouter(tags=["reviews"])


def review_or_404(db: Session, review_id: int, *, with_clauses: bool = False) -> Review:
    options = [selectinload(Review.contract), selectinload(Review.playbook_version)]
    if with_clauses:
        options[0] = selectinload(Review.contract).selectinload(Contract.clauses)
    review = db.scalar(select(Review).options(*options).where(Review.id == review_id))
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found")
    return review


@router.get("/reviews", response_model=list[ReviewResponse])
def list_reviews(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[Review]:
    del user
    return db.scalars(select(Review).order_by(Review.created_at.desc(), Review.id.desc())).all()


@router.get("/reviews/{review_id}", response_model=ReviewResponse)
def get_review(review_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Review:
    del user
    return review_or_404(db, review_id)


@router.delete("/reviews/{review_id}", status_code=204)
def delete_review_history(
    review_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    review = review_or_404(db, review_id)
    if review.status == "evaluating":
        raise HTTPException(status_code=409, detail="An evaluation in progress cannot be deleted")
    record_event(
        db,
        event_type="review.deleted",
        entity_type="review",
        actor_id=admin.id,
        entity_id=str(review.id),
        metadata={
            "contract_id": review.contract_id,
            "playbook_version_id": review.playbook_version_id,
            "status": review.status,
        },
    )
    db.delete(review)
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/reviews/{review_id}/evaluate", response_model=ReviewResponse)
def evaluate_review(
    review_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Review:
    review = review_or_404(db, review_id, with_clauses=True)
    if review.status == "evaluating":
        raise HTTPException(status_code=409, detail="Review evaluation is already in progress")
    if review.status == "ready":
        raise HTTPException(status_code=409, detail="This review has already been evaluated; create a new review to run it again")
    if review.contract.status != "ready":
        raise HTTPException(status_code=409, detail="Process the contract before evaluating its review")
    version = review.playbook_version
    if version.extraction_status != "completed":
        raise HTTPException(status_code=409, detail="The pinned playbook version has not been extracted successfully")
    if not review.contract.clauses:
        raise HTTPException(status_code=409, detail="The contract has no extracted clauses")
    if db.scalar(select(Finding.id).where(Finding.review_id == review.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="Findings already exist for this review")

    review.status = "evaluating"
    review.error_message = None
    db.commit()
    try:
        provider = get_evaluation_provider(get_settings().evaluation_provider)
        top_k = get_settings().retrieval_top_k
        if not 1 <= top_k <= 20:
            raise ValueError("RETRIEVAL_TOP_K must be between 1 and 20")

        for clause in review.contract.clauses:
            retrieved = retrieve_policy_chunks(
                db,
                version,
                f"{clause.clause_type} {clause.title}\n{clause.text}",
                limit=top_k,
            )
            context = EvaluationContext(
                clause_id=clause.id,
                clause_type=clause.clause_type,
                clause_title=clause.title,
                clause_text=clause.text,
                evidence=[
                    EvaluationEvidence(
                        chunk_id=item.chunk.id,
                        text=item.chunk.text,
                        source_section=item.chunk.source_section,
                        source_page=item.chunk.source_page,
                        similarity=item.similarity,
                    )
                    for item in retrieved
                ],
            )
            result = provider.evaluate(context)
            if not isinstance(result, FindingEvaluation):
                result = FindingEvaluation.model_validate(result)
            allowed_evidence_ids = {item.chunk.id for item in retrieved}
            if not set(result.cited_evidence_ids).issubset(allowed_evidence_ids):
                raise ValueError("Evaluator returned evidence references that were not retrieved for this clause")
            quotes_by_id = {quote.evidence_id: quote.quoted_text.strip() for quote in result.evidence_quotes}
            if len(quotes_by_id) != len(result.evidence_quotes):
                raise ValueError("Evaluator returned duplicate evidence excerpts")
            if not set(quotes_by_id).issubset(result.cited_evidence_ids):
                raise ValueError("Evaluator returned an excerpt for evidence it did not cite")
            if provider.name.startswith("openai:") and not set(result.cited_evidence_ids).issubset(quotes_by_id):
                raise ValueError("Evaluator did not provide a focused excerpt for every cited playbook passage")
            text_by_id = {item.chunk.id: item.chunk.text for item in retrieved}
            for evidence_id, quote in quotes_by_id.items():
                normalize = lambda value: re.sub(r"\s+", " ", value).strip()
                if not quote or normalize(quote) not in normalize(text_by_id[evidence_id]):
                    raise ValueError("Evaluator returned a playbook excerpt that does not exactly match its source")

            finding = Finding(
                review_id=review.id,
                contract_clause_id=clause.id,
                risk_level=result.risk_level,
                issue=result.issue,
                exposure=result.exposure,
                policy_position=result.policy_position,
                recommended_action=result.recommended_action,
                confidence=result.confidence,
                status="open",
                evaluation_provider=provider.name,
                prompt_version=get_settings().prompt_version,
                schema_version=FINDING_SCHEMA_VERSION,
            )
            db.add(finding)
            db.flush()
            cited_items = [item for item in retrieved if item.chunk.id in result.cited_evidence_ids]
            for rank, item in enumerate(cited_items, start=1):
                db.add(
                    _evidence_record(finding.id, rank, item, quoted_text=quotes_by_id.get(item.chunk.id))
                )

        review.status = "ready"
        review.error_message = None
        record_event(
            db,
            event_type="review.evaluated",
            entity_type="review",
            actor_id=user.id,
            entity_id=str(review.id),
            metadata={"playbook_version_id": version.id, "clause_count": len(review.contract.clauses), "evaluation_provider": provider.name},
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        review = review_or_404(db, review_id)
        review.status = "failed"
        review.error_message = str(exc)[:2000] or "Review evaluation failed"
        record_event(db, event_type="review.evaluation_failed", entity_type="review", actor_id=user.id, entity_id=str(review.id), metadata={"error": review.error_message})
        db.commit()
    return review_or_404(db, review_id)


def _evidence_record(finding_id: int, rank: int, item: RetrievedChunk, *, quoted_text: str | None = None) -> RetrievedEvidence:
    return RetrievedEvidence(
        finding_id=finding_id,
        policy_chunk_id=item.chunk.id,
        rank=rank,
        similarity=item.similarity,
        quoted_text=quoted_text or item.chunk.text,
        source_page=item.chunk.source_page,
        source_section=item.chunk.source_section,
    )


@router.get("/reviews/{review_id}/findings", response_model=list[FindingResponse])
def list_review_findings(
    review_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Finding]:
    del user
    review_or_404(db, review_id)
    return db.scalars(
        select(Finding).options(selectinload(Finding.evidence)).where(Finding.review_id == review_id).order_by(Finding.id)
    ).all()


@router.patch("/findings/{finding_id}/decision", response_model=FindingResponse)
def update_finding_decision(
    finding_id: int,
    payload: FindingDecisionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Finding:
    contract_id = db.scalar(
        select(Contract.id)
        .join(Review, Review.contract_id == Contract.id)
        .join(Finding, Finding.review_id == Review.id)
        .where(Finding.id == finding_id)
    )
    if contract_id is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    contract = db.scalar(select(Contract).where(Contract.id == contract_id).with_for_update())
    finding = db.scalar(
        select(Finding)
        .options(selectinload(Finding.evidence), selectinload(Finding.review).selectinload(Review.contract))
        .where(Finding.id == finding_id)
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    if finding.review.status != "ready":
        raise HTTPException(status_code=409, detail="Decisions can be recorded after evaluation is complete")
    if contract is None or contract.decision_status == "approved":
        raise HTTPException(status_code=409, detail="Finding decisions are locked after final contract approval")

    previous_status = finding.status
    finding.status = payload.decision
    finding.reviewer_note = payload.note
    finding.edited_recommendation = payload.edited_recommendation if payload.decision == "edited" else None
    finding.reviewed_by = user.id
    finding.reviewed_at = datetime.now(UTC)
    record_event(
        db,
        event_type="finding.decision_updated",
        entity_type="finding",
        actor_id=user.id,
        entity_id=str(finding.id),
        metadata={
            "review_id": finding.review_id,
            "contract_clause_id": finding.contract_clause_id,
            "previous_status": previous_status,
            "decision": payload.decision,
            "note": payload.note,
            "edited_recommendation": payload.edited_recommendation,
        },
    )
    db.commit()
    db.refresh(finding)
    return finding


@router.get("/findings/{finding_id}", response_model=FindingResponse)
def get_finding(finding_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Finding:
    del user
    finding = db.scalar(select(Finding).options(selectinload(Finding.evidence)).where(Finding.id == finding_id))
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    return finding
