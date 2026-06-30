import base64
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from pydantic import BaseModel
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
    GitTreeRequest,
    ReviewDetail,
    ReviewListItem,
    ReviewRequest,
    ReviewResponse,
    ReviewStatus,
    SEVERITY_ORDER,
    SourceType,
    WebhookPayload,
)
from app.auth import get_current_user, require_admin
from app.db_models import User as DBUser
from app.services.matcher import match_findings
from app.services.report import export_json, export_markdown, export_pdf
import app.tasks.executor as _exec_mod
def _exec():
    """Get the module-level ReviewExecutor singleton (set during lifespan)."""
    return _exec_mod.review_executor
from app.tasks.review_task import run_review

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/review", tags=["review"])


@router.get("/models")
def list_models():
    """Return available model presets for the frontend selector (api_key stripped)."""
    safe = []
    for p in settings.model_presets:
        entry = {k: v for k, v in p.items() if k != "api_key"}
        safe.append(entry)
    return {"models": safe, "default": settings.model}


@router.post("/context-files")
async def upload_context_files(files: list[UploadFile] = File(...)):
    """Upload context files (logs, configs, etc.) to accompany a review description.

    Returns file IDs that can be passed in ReviewRequest.context_file_ids.
    Files are stored temporarily and auto-cleaned after 24h.
    """
    context_dir = Path(settings.upload_dir) / "context"
    context_dir.mkdir(parents=True, exist_ok=True)

    file_ids = []
    for f in files:
        if not f.filename:
            continue
        file_id = uuid.uuid4().hex[:12]
        save_path = context_dir / f"{file_id}_{f.filename}"
        content = await f.read()
        save_path.write_bytes(content)
        file_ids.append({"file_id": file_id, "filename": f.filename, "size": len(content)})

    return {"file_ids": file_ids}


class WorkspaceTreeRequest(BaseModel):
    repo_path: str


@router.post("/git-tree")
def list_git_tree(req: GitTreeRequest):
    """Clone a git repo (shallow) and return its file tree for directory selection."""
    from app.services import prepare as prepare_service
    try:
        files = prepare_service.list_git_files(req.git_url, req.git_branch)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return {"files": files, "total": len(files)}


@router.post("/workspace-files")
def list_workspace_files(req: WorkspaceTreeRequest):
    """List all reviewable files in a local git workspace (tracked + untracked)."""
    from app.services import prepare as prepare_service
    try:
        files = prepare_service.list_workspace_files(req.repo_path)
    except (RuntimeError, ValueError) as e:
        raise HTTPException(400, str(e))
    return {"files": files, "total": len(files)}


@router.post("", response_model=ReviewResponse)
def create_review(
    req: ReviewRequest, request: Request, db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Submit code for review. Supports paste, git URL, and optional parent_session_id."""
    limiter = request.app.state.rate_limiter
    uid = getattr(current_user, "id", "") if current_user else ""
    if not limiter.allow(uid):
        raise HTTPException(429, "请求过于频繁，请稍后再试")

    ex = _exec()
    if ex is None:
        raise HTTPException(503, "审查服务尚未就绪，请稍后重试")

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
        user_id=current_user.id if current_user else None,
    )

    meta = {
        "incremental": req.incremental,
        "model_preset": req.model_preset,
        "description": req.description,
        "context_file_ids": req.context_file_ids,
        "selected_paths": req.selected_paths,
    }
    if req.source_type == SourceType.paste:
        meta.update({"content": req.content, "language": req.language, "filename": req.filename})
    elif req.source_type == SourceType.git:
        meta.update({"git_url": req.git_url, "git_branch": req.git_branch, "commit_hash": req.commit_hash, "from_ref": req.from_ref, "to_ref": req.to_ref})
    elif req.source_type == SourceType.workspace:
        meta.update({"repo_path": req.repo_path})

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
        "commit_hash": req.commit_hash,
        "from_ref": req.from_ref,
        "to_ref": req.to_ref,
        "repo_path": req.repo_path,
        "incremental": req.incremental,
        "model_preset": req.model_preset,
        "description": req.description,
        "context_file_ids": req.context_file_ids,
        "selected_paths": req.selected_paths,
    }

    _exec().submit(session.id, run_review, session.id, req.source_type.value, payload)

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.pending,
        created_at=session.created_at,
    )


@router.post("/upload", response_model=ReviewResponse)
async def create_review_upload(
    request: Request, db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Submit code for review via file upload."""
    limiter = request.app.state.rate_limiter
    uid = getattr(current_user, "id", "") if current_user else ""
    if not limiter.allow(uid):
        raise HTTPException(429, "请求过于频繁，请稍后再试")

    form = await request.form()
    file = form.get("file")
    if not file:
        raise HTTPException(400, "File is required")
    parent_session_id = form.get("parent_session_id", "")
    description = form.get("description", "")
    model_preset = form.get("model_preset", "")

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
        user_id=current_user.id if current_user else None,
    )
    session.request_payload = json.dumps({"filename": file.filename, "description": description, "model_preset": model_preset}, ensure_ascii=False)
    db.add(session)
    db.commit()
    db.refresh(session)

    payload = {"file_bytes": encoded, "filename": file.filename, "description": description, "model_preset": model_preset}
    _exec().submit(session.id, run_review, session.id, SourceType.upload.value, payload)

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.pending,
        created_at=session.created_at,
    )


@router.get("/users")
def list_review_users(current_user=Depends(require_admin), db: Session = Depends(get_db)):
    """Admin: list all users for filtering. Returns current_user_id for default."""
    users = db.query(DBUser).order_by(DBUser.username).all()
    return {
        "current_user_id": current_user.id if current_user else "",
        "users": [{"id": u.id, "username": u.username, "role": u.role} for u in users],
    }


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
        file_list=json.loads(session.file_list) if session.file_list else [],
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
def retry_review(session_id: str, request: Request, db: Session = Depends(get_db)):
    """Retry a failed or completed review."""
    limiter = request.app.state.rate_limiter
    uid = getattr(current_user, "id", "") if current_user else ""
    if not limiter.allow(uid):
        raise HTTPException(429, "请求过于频繁，请稍后再试")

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

    # Rebuild payload from stored request_payload
    st = SourceType(session.source_type)
    payload = {}
    meta = json.loads(session.request_payload) if session.request_payload else {}
    payload["incremental"] = meta.get("incremental", False)
    payload["model_preset"] = meta.get("model_preset", "")
    payload["description"] = meta.get("description", "")
    payload["context_file_ids"] = meta.get("context_file_ids", [])
    payload["selected_paths"] = meta.get("selected_paths", [])
    if st == SourceType.paste:
        payload.update({"content": meta.get("content", ""), "language": meta.get("language"), "filename": meta.get("filename")})
    elif st == SourceType.git:
        payload.update({"git_url": meta.get("git_url", ""), "git_branch": meta.get("git_branch"), "commit_hash": meta.get("commit_hash", ""), "from_ref": meta.get("from_ref", ""), "to_ref": meta.get("to_ref", "")})
    elif st == SourceType.workspace:
        payload.update({"repo_path": meta.get("repo_path", "")})

    _exec().submit(session.id, run_review, session.id, session.source_type, payload)

    return ReviewResponse(id=session.id, status=ReviewStatus.pending, created_at=session.created_at)


@router.post("/{session_id}/cancel")
def cancel_review(session_id: str, db: Session = Depends(get_db)):
    """Cancel a running review."""
    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Review session not found")
    if session.status not in ("pending", "processing"):
        raise HTTPException(400, "Review is not running")

    cancelled = _exec().cancel(session_id)
    session.status = "failed"
    if cancelled:
        session.summary = "审查已取消"
    else:
        session.summary = "审查已取消（等待当前操作完成）"
    db.commit()
    return {"ok": True, "message": session.summary}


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

    # Only compare findings from files that were actually re-reviewed (Git incremental mode)
    reviewed_files = {f.file_path for f in current.findings}
    if reviewed_files:
        parent_filtered = [f for f in parent.findings if f.file_path in reviewed_files]
    else:
        parent_filtered = list(parent.findings)

    fixed, remaining, added = match_findings(parent_filtered, current.findings)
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
def list_reviews(
    skip: int = 0, limit: int = 20, user_id: str = "",
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """List review sessions. Admin sees all or filtered by user_id; user sees own."""
    query = db.query(DBReviewSession)
    if current_user and current_user.role == "admin" and user_id:
        query = query.filter(DBReviewSession.user_id == user_id)
    elif current_user and current_user.role != "admin":
        query = query.filter(DBReviewSession.user_id == current_user.id)
    total = query.count()
    sessions = (
        query
        .order_by(DBReviewSession.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Collect top 3 findings per session (ordered by severity, then by created_at)
    session_ids = [s.id for s in sessions]
    top_findings_map: dict[str, list[dict]] = {}
    if session_ids:
        from app.db_models import Finding as DBFinding
        all_findings = (
            db.query(DBFinding)
            .filter(DBFinding.session_id.in_(session_ids))
            .order_by(DBFinding.session_id, DBFinding.severity_order, DBFinding.created_at)
            .all()
        )
        for f in all_findings:
            lst = top_findings_map.setdefault(f.session_id, [])
            if len(lst) < 3:
                lst.append({
                    "severity": f.severity,
                    "category": f.category,
                    "title": f.title,
                    "file_path": f.file_path,
                })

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
            top_findings=top_findings_map.get(s.id, []),
        )
        for s in sessions
    ]
    return {"items": items, "total": total, "skip": skip, "limit": limit}


class CiReviewRequest(BaseModel):
    git_url: str
    from_ref: str = ""
    to_ref: str = ""
    commit_hash: str = ""
    title: str = ""


@router.post("/ci", response_model=dict)
def create_ci_review(
    req: CiReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """CI 调用的同步审查接口。调 OCR CLI 审查分支 diff，返回 JSON。

    供 GitHub Actions 调用，结果也存入 DB 以便在 History 查看。
    """
    from app.ocr.adapter import run_ocr_review as _run_ocr
    from app.ocr.converter import convert_ocr_result
    import subprocess as _sp
    import tempfile, shutil

    start = time.monotonic()
    tmp = tempfile.mkdtemp(prefix="ci-review-")
    try:
        clone_cmd = ["git", "clone", "--depth", "30", req.git_url, tmp]
        _sp.run(clone_cmd, check=True, capture_output=True, timeout=180)
        ocr_result = _run_ocr(
            tmp,
            from_ref=req.from_ref or None,
            to_ref=req.to_ref or None,
            commit_hash=req.commit_hash or None,
            description=req.title,
        )
        findings = convert_ocr_result(ocr_result, "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    elapsed = int((time.monotonic() - start) * 1000)
    sev_crit = sum(1 for f in findings if f.severity == "严重")
    sev_high = sum(1 for f in findings if f.severity == "一般")
    score = max(3, min(10, 10 - sev_crit * 2 - sev_high * 1))

    # 存入 DB
    session = DBReviewSession(
        source_type=SourceType.git.value,
        status=ReviewStatus.completed.value,
        filename=req.git_url,
        user_id=current_user.id if current_user else None,
        summary="",
        overall_score=score,
        total_files=len({f.file_path for f in findings}),
        total_findings=len(findings),
        input_tokens=ocr_result.get("summary", {}).get("input_tokens", 0),
        output_tokens=ocr_result.get("summary", {}).get("output_tokens", 0),
        duration_ms=elapsed,
        completed_at=datetime.now(timezone.utc),
    )
    session.request_payload = json.dumps(req.model_dump())
    db.add(session)
    db.flush()

    db.add_all([
        DBFinding(
            session_id=session.id,
            file_path=f.file_path,
            line_start=f.line_start,
            line_end=f.line_end,
            severity=f.severity,
            severity_order=SEVERITY_ORDER.get(f.severity, 99),
            category=f.category,
            title=f.title,
            description=f.description,
            suggested_fix=f.suggested_fix,
            code_snippet=f.code_snippet,
            status="pending",
        )
        for f in findings
    ])
    db.commit()

    return {
        "status": "success",
        "session_id": session.id,
        "overall_score": score,
        "total_findings": len(findings),
        "total_files": len({f.file_path for f in findings}),
        "duration_ms": elapsed,
        "findings": [
            {
                "file_path": f.file_path,
                "line_start": f.line_start,
                "line_end": f.line_end,
                "severity": f.severity,
                "category": f.category,
                "title": f.title,
                "description": f.description,
                "suggested_fix": f.suggested_fix,
            }
            for f in findings
        ],
    }
