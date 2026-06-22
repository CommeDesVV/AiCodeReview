import logging
from urllib.request import Request, urlopen

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.db_models import ReviewSession as DBReviewSession
from app.models import ReviewResponse, ReviewStatus, SourceType, WebhookPayload
import app.tasks.executor as _exec_mod
from app.tasks.review_task import run_review

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/webhook", tags=["webhook"])


@router.post("/ci")
def receive_webhook(body: dict, db: Session = Depends(get_db)):
    """Receive webhook from CI/CD pipeline and start a review.

    Expects JSON body with:
      - git_url: str (required)
      - branch: str (optional)
      - commit: str (optional)
    """
    git_url = body.get("git_url") or body.get("repository", {}).get("clone_url")
    branch = body.get("branch") or body.get("ref", "").removeprefix("refs/heads/")

    if not git_url:
        logger.warning("CI webhook missing git_url: %s", body)
        raise HTTPException(400, "Missing git_url in webhook payload")

    session = DBReviewSession(
        source_type=SourceType.webhook.value,
        status=ReviewStatus.pending.value,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    payload = {"git_url": git_url, "git_branch": branch}
    _exec_mod.review_executor.submit(session.id, run_review, session.id, SourceType.webhook.value, payload)

    logger.info("CI webhook triggered review %s from %s", session.id, git_url)
    return ReviewResponse(id=session.id, status=ReviewStatus.pending, created_at=session.created_at)


@router.post("/{session_id}/notify")
def notify_webhook(session_id: str, db: Session = Depends(get_db)):
    """Trigger outbound webhook notification after manual review is complete."""
    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Review session not found")

    if not session.webhook_url:
        raise HTTPException(400, "No webhook URL configured for this session")

    payload = WebhookPayload(
        session_id=session.id,
        status="completed",
        summary=f"{session.total_findings} findings, {session.accepted} accepted, {session.rejected} rejected, {session.edited} edited",
        accepted_findings=[],
        metrics={
            "total_cost": session.cost,
            "duration_ms": session.duration_ms,
            "total_findings": session.total_findings,
            "accepted": session.accepted,
            "rejected": session.rejected,
        },
    )

    try:
        data = json.dumps(payload.model_dump()).encode()
        req = Request(session.webhook_url, data=data, headers={"Content-Type": "application/json"})
        urlopen(req, timeout=settings.webhook_timeout_sec)
        session.webhook_sent = True
        db.commit()
        return {"ok": True, "notified": session.webhook_url}
    except Exception as e:
        logger.error("Webhook notification failed: %s", e)
        raise HTTPException(502, f"Webhook delivery failed: {e}")
