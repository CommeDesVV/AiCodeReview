import base64
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.db_models import Finding as DBFinding
from app.db_models import ReviewSession as DBReviewSession
from app.models import (
    FindingOut,
    FindingStatus,
    FindingUpdate,
    ReviewDetail,
    ReviewListItem,
    ReviewRequest,
    ReviewResponse,
    ReviewStatus,
    SourceType,
    WebhookPayload,
)
from app.tasks.review_task import run_review

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/review", tags=["review"])


@router.post("", response_model=ReviewResponse)
def create_review(req: ReviewRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Submit code for review. Supports paste, upload (as base64), and git URL."""
    session = DBReviewSession(
        source_type=req.source_type.value,
        status=ReviewStatus.pending.value,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    payload = {
        "content": req.content,
        "language": req.language,
        "filename": req.filename,
        "git_url": req.git_url,
        "git_branch": req.git_branch,
    }

    background_tasks.add_task(run_review, session.id, req.source_type.value, payload)

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.pending,
        created_at=session.created_at,
    )


@router.post("/upload", response_model=ReviewResponse)
def create_review_upload(file: UploadFile, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Submit code for review via file upload."""
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    file_bytes = file.file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise HTTPException(413, f"File too large. Max: {settings.max_upload_size_mb}MB")
    encoded = base64.b64encode(file_bytes).decode()

    session = DBReviewSession(
        source_type=SourceType.upload.value,
        status=ReviewStatus.pending.value,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    payload = {"file_bytes": encoded, "filename": file.filename}
    background_tasks.add_task(run_review, session.id, SourceType.upload.value, payload)

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.pending,
        created_at=session.created_at,
    )


@router.get("/{session_id}", response_model=ReviewDetail)
def get_review(session_id: str, db: Session = Depends(get_db)):
    """Get review results by session ID."""
    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Review session not found")

    findings = []
    for f in session.findings or []:
        findings.append(FindingOut(
            id=f.id,
            session_id=f.session_id,
            file_path=f.file_path,
            line_start=f.line_start,
            line_end=f.line_end,
            severity=f.severity,
            category=f.category,
            title=f.title,
            description=f.description or "",
            suggested_fix=f.suggested_fix,
            status=FindingStatus(f.status),
            human_note=f.human_note,
            created_at=f.created_at,
        ))

    return ReviewDetail(
        id=session.id,
        source_type=SourceType(session.source_type),
        status=ReviewStatus(session.status),
        summary=session.summary,
        overall_score=session.overall_score,
        total_files=session.total_files,
        total_findings=session.total_findings,
        accepted=session.accepted,
        rejected=session.rejected,
        edited=session.edited,
        input_tokens=session.input_tokens,
        output_tokens=session.output_tokens,
        cost=session.cost,
        duration_ms=session.duration_ms,
        findings=findings,
        created_at=session.created_at,
        completed_at=session.completed_at,
    )


@router.put("/{session_id}/findings/{finding_id}", response_model=FindingOut)
def update_finding(session_id: str, finding_id: str, update: FindingUpdate, db: Session = Depends(get_db)):
    """Accept, reject, or edit a finding."""
    finding = db.query(DBFinding).filter(
        DBFinding.id == finding_id,
        DBFinding.session_id == session_id,
    ).first()
    if not finding:
        raise HTTPException(404, "Finding not found")

    old_status = finding.status
    finding.status = update.status.value
    if update.human_note is not None:
        finding.human_note = update.human_note
    if update.edited_fix is not None:
        finding.suggested_fix = update.edited_fix

    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if session:
        if old_status != update.status.value:
            if old_status == "accepted":
                session.accepted = max(0, session.accepted - 1)
            elif old_status == "rejected":
                session.rejected = max(0, session.rejected - 1)
            elif old_status == "edited":
                session.edited = max(0, session.edited - 1)

            if update.status == FindingStatus.accepted:
                session.accepted = (session.accepted or 0) + 1
            elif update.status == FindingStatus.rejected:
                session.rejected = (session.rejected or 0) + 1
            elif update.status == FindingStatus.edited:
                session.edited = (session.edited or 0) + 1

    db.commit()
    db.refresh(finding)

    return FindingOut(
        id=finding.id,
        session_id=finding.session_id,
        file_path=finding.file_path,
        line_start=finding.line_start,
        line_end=finding.line_end,
        severity=finding.severity,
        category=finding.category,
        title=finding.title,
        description=finding.description or "",
        suggested_fix=finding.suggested_fix,
        status=FindingStatus(finding.status),
        human_note=finding.human_note,
        created_at=finding.created_at,
    )


@router.get("", response_model=list[ReviewListItem])
def list_reviews(skip: int = 0, limit: int = 20, db: Session = Depends(get_db)):
    """List all review sessions."""
    sessions = (
        db.query(DBReviewSession)
        .order_by(DBReviewSession.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        ReviewListItem(
            id=s.id,
            source_type=SourceType(s.source_type),
            status=ReviewStatus(s.status),
            total_findings=s.total_findings,
            accepted=s.accepted,
            cost=s.cost,
            created_at=s.created_at,
        )
        for s in sessions
    ]
