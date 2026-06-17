import base64
import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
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
from app.services.matcher import match_findings
from app.services.report import export_json, export_markdown, export_pdf
from app.tasks.review_task import run_review

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/review", tags=["review"])


@router.post("", response_model=ReviewResponse)
def create_review(req: ReviewRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Submit code for review. Supports paste, git URL, and optional parent_session_id."""
    if req.parent_session_id:
        parent = db.query(DBReviewSession).filter(DBReviewSession.id == req.parent_session_id).first()
        if not parent:
            raise HTTPException(404, "Parent review session not found")
        if parent.status != ReviewStatus.completed.value:
            raise HTTPException(400, "Parent review must be completed before comparing")

    session = DBReviewSession(
        source_type=req.source_type.value,
        status=ReviewStatus.pending.value,
        parent_session_id=req.parent_session_id,
        filename=req.filename or req.git_url or None,
    )

    meta = {
        "incremental": req.incremental,
    }
    if req.source_type == SourceType.paste:
        meta.update({"content": req.content, "language": req.language, "filename": req.filename})
    elif req.source_type == SourceType.git:
        meta.update({"git_url": req.git_url, "git_branch": req.git_branch})

    session.request_payload = json.dumps(meta, ensure_ascii=False)

    db.add(session)
    db.commit()
    db.refresh(session)

    payload = {
        "content": req.content,
        "language": req.language,
        "filename": req.filename,
        "git_url": req.git_url,
        "git_branch": req.git_branch,
        "incremental": req.incremental,
    }

    background_tasks.add_task(run_review, session.id, req.source_type.value, payload)

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.pending,
        created_at=session.created_at,
    )


@router.post("/upload", response_model=ReviewResponse)
async def create_review_upload(background_tasks: BackgroundTasks, request: Request,
                                db: Session = Depends(get_db)):
    """Submit code for review via file upload."""
    form = await request.form()
    file = form.get("file")
    if not file:
        raise HTTPException(400, "File is required")
    parent_session_id = form.get("parent_session_id", "")

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    file_bytes = await file.read()
    if len(file_bytes) > max_bytes:
        raise HTTPException(413, f"File too large. Max: {settings.max_upload_size_mb}MB")
    encoded = base64.b64encode(file_bytes).decode()

    pid = parent_session_id or None
    if pid:
        parent = db.query(DBReviewSession).filter(DBReviewSession.id == pid).first()
        if not parent:
            raise HTTPException(404, "Parent review session not found")
        if parent.status != ReviewStatus.completed.value:
            raise HTTPException(400, "Parent review must be completed before comparing")

    session = DBReviewSession(
        source_type=SourceType.upload.value,
        status=ReviewStatus.pending.value,
        filename=file.filename or None,
        parent_session_id=pid,
    )
    session.request_payload = json.dumps({"filename": file.filename}, ensure_ascii=False)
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
            code_snippet=f.code_snippet,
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
        parent_session_id=session.parent_session_id,
        filename=session.filename,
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
        code_snippet=finding.code_snippet,
        status=FindingStatus(finding.status),
        human_note=finding.human_note,
        created_at=finding.created_at,
    )


@router.post("/{session_id}/retry", response_model=ReviewResponse)
def retry_review(session_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Retry a failed or completed review."""
    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Review session not found")

    # Reset session
    session.status = ReviewStatus.pending.value
    session.summary = None
    session.overall_score = None
    session.total_findings = 0
    session.total_files = 0
    session.accepted = 0
    session.rejected = 0
    session.edited = 0
    session.input_tokens = 0
    session.output_tokens = 0
    session.cost = 0.0
    session.duration_ms = 0
    session.completed_at = None

    # Delete old findings
    for f in session.findings:
        db.delete(f)
    db.commit()

    # Rebuild payload from stored request_payload (not from summary, which is overwritten)
    st = SourceType(session.source_type)
    payload = {}
    meta = json.loads(session.request_payload) if session.request_payload else {}
    payload["incremental"] = meta.get("incremental", False)
    if st == SourceType.paste:
        payload.update({"content": meta.get("content", ""), "language": meta.get("language"), "filename": meta.get("filename")})
    elif st == SourceType.git:
        payload.update({"git_url": meta.get("git_url", ""), "git_branch": meta.get("git_branch")})

    background_tasks.add_task(run_review, session.id, session.source_type, payload)

    return ReviewResponse(id=session.id, status=ReviewStatus.pending, created_at=session.created_at)


@router.get("/{session_id}/diff")
def review_diff(session_id: str, db: Session = Depends(get_db)):
    """Compare findings with parent review. Returns fixed/remaining/new."""
    current = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not current:
        raise HTTPException(404, "Review session not found")
    if not current.parent_session_id:
        return {"fixed": [], "remaining": [], "new": [], "fixed_count": 0, "remaining_count": 0, "new_count": 0}

    parent = db.query(DBReviewSession).filter(DBReviewSession.id == current.parent_session_id).first()
    if not parent:
        return {"fixed": [], "remaining": [], "new": [], "fixed_count": 0, "remaining_count": 0, "new_count": 0}

    fixed, remaining, added = match_findings(parent.findings, current.findings)
    return {
        "fixed": fixed,
        "remaining": remaining,
        "new": added,
        "fixed_count": len(fixed),
        "remaining_count": len(remaining),
        "new_count": len(added),
    }


@router.get("/{session_id}/export")
def export_review(session_id: str, format: str = "md", db: Session = Depends(get_db)):
    """Export review results in the specified format.

    Supported formats:
      - json: full JSON dump
      - md / markdown: human-readable Markdown report
      - pdf: printable PDF report (requires weasyprint)
    """
    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Review session not found")
    if session.status != ReviewStatus.completed.value:
        raise HTTPException(400, "Review must be completed before exporting")

    from app.models import FindingOut, FindingStatus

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
            code_snippet=f.code_snippet,
            status=FindingStatus(f.status),
            human_note=f.human_note,
            created_at=f.created_at,
        ))

    review_detail = ReviewDetail(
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
        parent_session_id=session.parent_session_id,
        filename=session.filename,
        duration_ms=session.duration_ms,
        findings=findings,
        created_at=session.created_at,
        completed_at=session.completed_at,
    )

    fmt = format.lower()
    if fmt in ("md", "markdown"):
        content = export_markdown(review_detail)
        return Response(
            content=content,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="review-{session_id}.md"'},
        )
    elif fmt == "json":
        content = export_json(review_detail)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="review-{session_id}.json"'},
        )
    elif fmt == "pdf":
        try:
            pdf_bytes = export_pdf(review_detail)
        except ImportError as e:
            raise HTTPException(501, str(e))
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="review-{session_id}.pdf"'},
        )
    else:
        raise HTTPException(400, f"Unsupported format: {format}. Supported: md, json, pdf")


@router.get("")
def list_reviews(skip: int = 0, limit: int = 20, db: Session = Depends(get_db)):
    """List all review sessions."""
    total = db.query(DBReviewSession).count()
    sessions = (
        db.query(DBReviewSession)
        .order_by(DBReviewSession.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    items = [
        ReviewListItem(
            id=s.id,
            source_type=SourceType(s.source_type),
            status=ReviewStatus(s.status),
            filename=s.filename,
            total_findings=s.total_findings,
            accepted=s.accepted,
            input_tokens=s.input_tokens or 0,
            output_tokens=s.output_tokens or 0,
            cost=s.cost,
            created_at=s.created_at,
        )
        for s in sessions
    ]
    return {"items": items, "total": total, "skip": skip, "limit": limit}
