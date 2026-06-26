import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.db_models import Finding as DBFinding
from app.db_models import ReviewSession as DBReviewSession
from app.models import (
    FindingOut,
    ReviewDetail,
    ReviewResponse,
    ReviewStatus,
    SEVERITY_ORDER,
    SourceType,
)
from app.ocr.adapter import run_ocr_review
from app.ocr.converter import convert_ocr_result

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/review/ocr", tags=["ocr-review"])


class OcrReviewRequest(BaseModel):
    repo_path: str
    commit_hash: str = ""
    from_ref: str = ""
    to_ref: str = ""


def _shorten_error(msg: str) -> str:
    return msg[:200]


@router.post("", response_model=ReviewResponse)
def create_ocr_review(
    req: OcrReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Submit a local workspace for review via OCR CLI."""
    limiter = request.app.state.rate_limiter
    uid = getattr(current_user, "id", "") if current_user else ""
    if not limiter.allow(uid):
        raise HTTPException(429, "请求过于频繁，请稍后再试")

    # Prevent path traversal
    repo_path = Path(req.repo_path).resolve()
    if not repo_path.is_dir():
        raise HTTPException(400, f"路径不存在: {repo_path}")
    if not (repo_path / ".git").is_dir():
        raise HTTPException(400, f"不是 git 仓库: {repo_path}")
    # Validate refs don't contain shell metacharacters
    for field, name in [(req.commit_hash, "commit_hash"), (req.from_ref, "from_ref"), (req.to_ref, "to_ref")]:
        if field and not re.match(r'^[\w.\-/]+$', field):
            raise HTTPException(400, f"参数 {name} 包含非法字符")

    # Create review session
    session = DBReviewSession(
        source_type=SourceType.workspace.value,
        status=ReviewStatus.processing.value,
        filename=str(repo_path),
        user_id=current_user.id if current_user else None,
    )
    session.request_payload = req.model_dump_json()
    db.add(session)
    db.commit()
    db.refresh(session)

    # Run OCR review (blocking)
    start_time = time.monotonic()
    try:
        ocr_result = run_ocr_review(
            str(repo_path),
            commit_hash=req.commit_hash or None,
            from_ref=req.from_ref or None,
            to_ref=req.to_ref or None,
        )

        # Convert and store findings
        findings = convert_ocr_result(ocr_result, session.id)
        ocr_summary = ocr_result.get("summary", {})
        score = 10
        if findings:
            severity_deductions = {"严重": 3, "一般": 1.5, "建议": 0.5}
            total_deduction = 0
            for f in findings:
                total_deduction += severity_deductions.get(f.severity, 1)
            score = max(1, int(10 - total_deduction))

        session.status = ReviewStatus.completed.value
        session.total_files = ocr_summary.get("files_reviewed", 0)
        session.total_findings = len(findings)
        session.input_tokens = ocr_summary.get("input_tokens", 0)
        session.output_tokens = ocr_summary.get("output_tokens", 0)
        session.duration_ms = int((time.monotonic() - start_time) * 1000)
        session.completed_at = datetime.now(timezone.utc)
        session.summary = ocr_result.get("message", "")
        session.overall_score = score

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
        logger.info("OCR review completed for session %s: %d findings", session.id, len(findings))
    except RuntimeError as e:
        session.status = ReviewStatus.failed.value
        session.summary = _shorten_error(str(e))
        session.duration_ms = int((time.monotonic() - start_time) * 1000)
        session.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(502, f"OCR 审查失败: {e}")
    except Exception as e:
        session.status = ReviewStatus.failed.value
        session.summary = _shorten_error(f"OCR 内部错误: {e}")
        session.duration_ms = int((time.monotonic() - start_time) * 1000)
        session.completed_at = datetime.now(timezone.utc)
        db.commit()
        logger.exception("Unexpected error in OCR review for session %s", session.id)
        raise HTTPException(500, f"OCR 内部错误: {e}")

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.completed,
        created_at=session.created_at,
    )
