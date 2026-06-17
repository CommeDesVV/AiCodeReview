"""Dashboard statistics endpoints (admin only). Support user_id filtering."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_admin
from app.database import get_db
from app.db_models import Finding as DBFinding
from app.db_models import ReviewSession as DBReviewSession

router = APIRouter(prefix="/api/stats", tags=["stats"])


def _apply_user(q, user_id: str, model):
    """Helper: filter query by user_id if provided."""
    if user_id:
        return q.filter(model.user_id == user_id)
    return q


@router.get("/overview")
def stats_overview(
    user_id: str = Query(default=""),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Summary cards data. Optionally filter by user_id."""
    uid = user_id or current_user.id
    q = db.query(func.count(DBReviewSession.id))
    total = _apply_user(q, uid, DBReviewSession).scalar() or 0

    completed = _apply_user(db.query(func.count(DBReviewSession.id)).filter(DBReviewSession.status == "completed"), uid, DBReviewSession).scalar() or 0
    failed = _apply_user(db.query(func.count(DBReviewSession.id)).filter(DBReviewSession.status == "failed"), uid, DBReviewSession).scalar() or 0
    avg_score = _apply_user(db.query(func.avg(DBReviewSession.overall_score)).filter(DBReviewSession.status == "completed"), uid, DBReviewSession).scalar() or 0
    total_cost = _apply_user(db.query(func.sum(DBReviewSession.cost)), uid, DBReviewSession).scalar() or 0.0
    total_findings = _apply_user(db.query(func.sum(DBReviewSession.total_findings)), uid, DBReviewSession).scalar() or 0

    return {
        "total_reviews": total,
        "completed": completed,
        "failed": failed,
        "avg_score": round(float(avg_score), 1),
        "total_cost": round(float(total_cost), 4),
        "total_findings": total_findings,
    }


@router.get("/trend")
def stats_trend(
    days: int = Query(30, ge=1, le=365),
    user_id: str = Query(default=""),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Daily trend data. Optionally filter by user_id."""
    uid = user_id or current_user.id
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(
        func.date(DBReviewSession.created_at).label("date"),
        func.count(DBReviewSession.id).label("reviews"),
        func.sum(DBReviewSession.total_findings).label("findings"),
        func.sum(DBReviewSession.total_files).label("files"),
        func.avg(DBReviewSession.overall_score).label("avg_score"),
        func.sum(DBReviewSession.cost).label("cost"),
    ).filter(DBReviewSession.created_at >= cutoff)
    q = _apply_user(q, uid, DBReviewSession)
    rows = q.group_by(func.date(DBReviewSession.created_at)).order_by("date").all()

    return [
        {
            "date": r.date,
            "reviews": r.reviews,
            "findings": r.findings or 0,
            "files": r.files or 0,
            "avg_score": round(float(r.avg_score), 1) if r.avg_score else 0,
            "cost": round(float(r.cost), 4) if r.cost else 0,
        }
        for r in rows
    ]


@router.get("/findings")
def stats_findings(
    user_id: str = Query(default=""),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Finding distribution by severity and category. Optionally filter by user_id."""
    uid = user_id or current_user.id

    # Filter findings through review_sessions.user_id
    base = db.query(DBFinding).join(DBReviewSession)
    if uid:
        base = base.filter(DBReviewSession.user_id == uid)

    by_severity = (
        base.with_entities(DBFinding.severity, func.count(DBFinding.id))
        .group_by(DBFinding.severity)
        .order_by(func.count(DBFinding.id).desc())
        .all()
    )
    by_category = (
        base.with_entities(DBFinding.category, func.count(DBFinding.id))
        .group_by(DBFinding.category)
        .order_by(func.count(DBFinding.id).desc())
        .all()
    )
    return {
        "by_severity": [{"name": s, "value": c} for s, c in by_severity],
        "by_category": [{"name": c, "value": n} for c, n in by_category],
    }


@router.get("/user-rankings")
def stats_user_rankings(
    days: int = Query(30, ge=1, le=365),
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Per-user aggregate stats for admin ranking table. Batch queries for scalability."""
    from app.db_models import User as DBUser
    from app.db_models import Finding as DBFinding

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    trend_cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    # 1) Session aggregates per user (reviews, avg_score, total_files)
    session_stats = db.query(
        DBReviewSession.user_id,
        func.count(DBReviewSession.id),
        func.avg(DBReviewSession.overall_score),
        func.sum(DBReviewSession.total_files),
    ).filter(
        DBReviewSession.status == "completed",
        DBReviewSession.created_at >= cutoff,
    ).group_by(DBReviewSession.user_id).all()
    stats_map = {s[0]: s for s in session_stats}

    # 2) Critical findings count per user
    critical = db.query(
        DBFinding.session_id,
        DBReviewSession.user_id,
    ).join(
        DBReviewSession, DBFinding.session_id == DBReviewSession.id
    ).filter(
        DBReviewSession.status == "completed",
        DBReviewSession.created_at >= cutoff,
        DBFinding.severity == "严重",
    ).subquery()

    critical_counts = db.query(
        critical.c.user_id,
        func.count(),
    ).group_by(critical.c.user_id).all()
    critical_map = {c[0]: c[1] for c in critical_counts}

    # 3) 7-day trends per user (date, avg_score)
    trends = db.query(
        DBReviewSession.user_id,
        func.date(DBReviewSession.created_at),
        func.avg(DBReviewSession.overall_score),
    ).filter(
        DBReviewSession.status == "completed",
        DBReviewSession.created_at >= trend_cutoff,
    ).group_by(
        DBReviewSession.user_id,
        func.date(DBReviewSession.created_at),
    ).order_by(
        DBReviewSession.user_id,
        func.date(DBReviewSession.created_at),
    ).all()

    trend_map: dict[str, list[float]] = {}
    for uid, _, avg in trends:
        trend_map.setdefault(uid, []).append(round(float(avg), 1) if avg else 0)

    # 4) Build result from user list
    users = db.query(DBUser).order_by(DBUser.username).all()
    result = []
    for u in users:
        s = stats_map.get(u.id)
        total_reviews = s[1] if s else 0
        avg_score = round(float(s[2]), 1) if s and s[2] else 0.0
        total_files = s[3] if s and s[3] else 0
        result.append({
            "user_id": u.id,
            "username": u.username,
            "avg_score": avg_score,
            "total_reviews": total_reviews,
            "critical_findings": critical_map.get(u.id, 0),
            "total_files": total_files,
            "trend_7day": trend_map.get(u.id, []),
        })

    result.sort(key=lambda r: r["avg_score"], reverse=True)
    return result


@router.get("/sources")
def stats_sources(
    user_id: str = Query(default=""),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Distribution by source type and status. Optionally filter by user_id."""
    uid = user_id or current_user.id

    by_source = _apply_user(db.query(DBReviewSession.source_type, func.count(DBReviewSession.id)).group_by(DBReviewSession.source_type), uid, DBReviewSession).order_by(func.count(DBReviewSession.id).desc()).all()
    by_status = _apply_user(db.query(DBReviewSession.status, func.count(DBReviewSession.id)).group_by(DBReviewSession.status), uid, DBReviewSession).all()

    return {
        "by_source": [{"name": s, "value": c} for s, c in by_source],
        "by_status": [{"name": s, "value": c} for s, c in by_status],
    }
