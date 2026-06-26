import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine, SessionLocal
from app.db_models import ReviewSession
from app.routers import admin, auth_router, ignored_rules, ocr_review, review, rules, stats, webhook
from app.services.rate_limiter import RateLimiter
from app.tasks.executor import ReviewExecutor, review_executor as _exec_global
from app.routers.ws import router as ws_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Code Review Platform...")
    Base.metadata.create_all(bind=engine)

    # Migration: add file_list column if not exists (SQLite-friendly)
    try:
        from sqlalchemy import inspect, text
        inspector = inspect(engine)
        columns = [c["name"] for c in inspector.get_columns("review_sessions")]
        if "file_list" not in columns:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE review_sessions ADD COLUMN file_list TEXT"))
                conn.commit()
            logger.info("Added file_list column to review_sessions")
    except Exception as e:
        logger.warning("Migration for file_list column failed: %s", e)

    # Initialize safeguards
    executor = ReviewExecutor(max_workers=settings.max_concurrent_reviews)
    app.state.review_executor = executor
    app.state.rate_limiter = RateLimiter(max_requests=settings.rate_limit_per_minute)
    import app.tasks.executor as exec_mod
    exec_mod.review_executor = executor
    logger.info("Review executor started (max_workers=%d)", settings.max_concurrent_reviews)

    # Clean up stale reviews from previous runs
    db = SessionLocal()
    try:
        from datetime import datetime, timezone, timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
        stuck = db.query(ReviewSession).filter(
            ReviewSession.status.in_(["processing", "pending"]),
            ReviewSession.created_at < cutoff,
        ).all()
        for s in stuck:
            old_status = s.status
            s.status = "failed"
            s.summary = "审查未完成（服务重启或超时导致），请重新提交"
            logger.info("Marked stale %s review %s as failed", old_status, s.id)
        db.commit()
        if stuck:
            logger.info("Cleaned up %d stale review(s)", len(stuck))
    except Exception as e:
        logger.error("Failed to cleanup stale reviews: %s", e)
    # Seed built-in rules into DB
    try:
        from app.db_models import Rule as DBRule
        from app.services.sonar_rules import RULES, map_severity
        for lang, rules_list in RULES.items():
            for rid, rtype, sev, msg, detail in rules_list:
                exists = db.query(DBRule).filter(
                    DBRule.language == lang, DBRule.title == msg,
                ).first()
                if not exists:
                    db.add(DBRule(
                        language=lang, rule_type=rtype,
                        severity=map_severity(sev),
                        title=msg, description=detail,
                        source="builtin", enabled=True,
                    ))
        db.commit()
        logger.info("Built-in rules seeded.")
    except Exception as e:
        logger.error("Failed to seed built-in rules: %s", e)

    finally:
        db.close()

    logger.info("Database tables created/verified.")
    yield
    logger.info("Shutting down.")
    executor.shutdown()


app = FastAPI(
    title="Code Review Platform",
    description="LLM-powered code review API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin.router)
app.include_router(auth_router.router)
app.include_router(ignored_rules.router)
app.include_router(ocr_review.router)
app.include_router(review.router)
app.include_router(rules.router)
app.include_router(stats.router)
app.include_router(webhook.router)
app.include_router(ws_router)


@app.get("/api/health")
def health(request: Request):
    executor = getattr(request.app.state, "review_executor", None)
    return {
        "status": "ok",
        "active_reviews": executor.active_count if executor else 0,
        "max_concurrent": settings.max_concurrent_reviews,
    }
