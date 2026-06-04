import json
import logging
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.db_models import ReviewSession as DBReviewSession
from app.models import ReviewDetail, WebhookPayload

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/webhook", tags=["webhook"])


@router.post("/ci")
def receive_webhook(payload: WebhookPayload):
    """Receive webhook notification from CI/CD pipeline.

    CI systems can POST to this endpoint to notify the platform of a commit/PR.
    The platform fetches the diff and starts a review.
    """
    logger.info("Received webhook: session=%s status=%s", payload.session_id, payload.status)
    return {"ok": True, "session_id": payload.session_id}


@router.post("/{session_id}/notify")
def notify_webhook(session_id: str, db: Session = Depends(get_db)):
    """Trigger webhook notification after manual review is complete."""
    session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Review session not found")

    if not session.webhook_url:
        raise HTTPException(400, "No webhook URL configured for this session")

    accepted = [f for f in (session.findings or []) if f.status == "accepted"]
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
