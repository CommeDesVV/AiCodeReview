import base64
import logging
import time
from datetime import datetime, timezone

from app.models import Severity, SourceType
from app.services.chunking import chunk_by_file, needs_chunking
from app.services.llm_client import LLMClient
from app.services.prepare import (
    prepare_from_git,
    prepare_from_paste,
    prepare_from_upload,
)
from app.services.prompt_builder import build_review_messages

logger = logging.getLogger(__name__)

_SEVERITY_ORDER = {
    Severity.critical: 0,
    Severity.high: 1,
    Severity.medium: 2,
}


def _calc_cost(input_tokens: int, output_tokens: int, model: str = "claude-sonnet-4-20250514") -> float:
    pricing = {
        "claude-sonnet-4-20250514": (3.0, 15.0),
        "claude-opus-4-20250514": (15.0, 75.0),
    }
    per_million_input, per_million_output = pricing.get(model, (3.0, 15.0))
    return (input_tokens * per_million_input + output_tokens * per_million_output) / 1_000_000


def _extract_code_snippet(diff, file_path: str, line_start: int, line_end: int, padding: int = 3) -> str | None:
    """Extract surrounding source lines for a finding."""
    for f in diff.files:
        if f.path == file_path and f.source_lines:
            lines = f.source_lines.splitlines()
            start = max(0, line_start - 1 - padding)
            end = min(len(lines), line_end + padding)
            result = []
            for i in range(start, end):
                ln = i + 1
                prefix = " >" if line_start <= ln <= line_end else "  "
                result.append(f"{prefix} {ln}: {lines[i]}")
            return chr(10).join(result)
    return None


def _load_previous_findings(session) -> list[dict] | None:
    """Load findings from parent review session for LLM context."""
    if not session.parent_session_id:
        return None
    from app.db_models import ReviewSession as DBReviewSession
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        parent = db.query(DBReviewSession).filter(DBReviewSession.id == session.parent_session_id).first()
        if not parent or not parent.findings:
            return None
        return [
            {"severity": f.severity, "title": f.title,
             "file_path": f.file_path, "line_start": f.line_start}
            for f in parent.findings
        ]
    finally:
        db.close()


def run_review(session_id: str, source_type: str, payload: dict):
    """Execute the review pipeline synchronously.

    Called from BackgroundTasks so it runs after the HTTP response is sent.
    """
    from app.database import SessionLocal
    from app.db_models import Finding as DBFinding
    from app.db_models import ReviewSession as DBReviewSession

    db = SessionLocal()
    start_time = time.monotonic()
    try:
        session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
        if not session:
            logger.error("Session %s not found", session_id)
            return

        session.status = "processing"
        db.commit()

        st = SourceType(source_type)
        if st == SourceType.paste:
            diff = prepare_from_paste(
                payload.get("content", ""),
                payload.get("language"),
                payload.get("filename"),
            )
        elif st == SourceType.upload:
            file_bytes = base64.b64decode(payload.get("file_bytes", ""))
            diff = prepare_from_upload(file_bytes, payload.get("filename", "upload.zip"))
        elif st == SourceType.git:
            diff = prepare_from_git(payload.get("git_url", ""), payload.get("git_branch"))
        else:
            raise ValueError(f"Unknown source type: {st}")

        if st == SourceType.upload or needs_chunking(diff):
            chunks = chunk_by_file(diff)
        else:
            chunks = [diff]

        llm = LLMClient()
        all_findings = []
        total_input_tokens = 0
        total_output_tokens = 0
        summaries: list[str] = []
        combined_score = 10

        # Look up previous findings for context (improves consistency)
        previous_findings = _load_previous_findings(session)

        # Build project file list for cross-file context
        project_files = [f.path for f in diff.files]
        incremental = payload.get("incremental", False)

        for chunk in chunks:
            system_prompt, messages = build_review_messages(chunk, previous_findings, project_files, incremental=incremental)
            try:
                result = llm.review(system_prompt, messages)
            except Exception as e:
                logger.warning("Chunk review failed: %s", e)
                continue

            total_input_tokens += result.input_tokens
            total_output_tokens += result.output_tokens
            summaries.append(result.review_set.summary)
            combined_score = min(combined_score, result.review_set.overall_score)

            for finding in result.review_set.findings:
                all_findings.append(finding)

        cost = _calc_cost(total_input_tokens, total_output_tokens, llm.model)

        session.summary = " | ".join(summaries) if summaries else "No findings."
        session.overall_score = combined_score
        session.total_files = len(diff.files)
        session.total_findings = len(all_findings)
        session.input_tokens = total_input_tokens
        session.output_tokens = total_output_tokens
        session.duration_ms = int((time.monotonic() - start_time) * 1000)
        session.cost = cost
        session.completed_at = datetime.now(timezone.utc)

        if total_input_tokens == 0 and len(diff.files) > 0:
            session.status = "failed"
            logger.error("All chunks failed for session %s (%d files, 0 tokens)", session_id, len(diff.files))
        else:
            session.status = "completed"

        for f in all_findings:
            snippet = _extract_code_snippet(diff, f.file_path, f.line_start, f.line_end)
            db.add(DBFinding(
                session_id=session.id,
                file_path=f.file_path,
                line_start=f.line_start,
                line_end=f.line_end,
                severity=f.severity.value,
                severity_order=_SEVERITY_ORDER.get(f.severity, 99),
                category=f.category.value,
                title=f.title,
                description=f.description,
                suggested_fix=f.suggested_fix,
                code_snippet=snippet,
                status="pending",
            ))

        db.commit()
        logger.info("Review completed for session %s: %d findings", session_id, len(all_findings))

    except Exception as e:
        logger.exception("Review task failed for session %s", session_id)
        try:
            s = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
            if s:
                s.status = "failed"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()
