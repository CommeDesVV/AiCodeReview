import json
import logging
import os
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
import app.tasks.executor as _exec_mod
from app.services.prepare import should_ignore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/review/ocr", tags=["ocr-review"])


class OcrReviewRequest(BaseModel):
    repo_path: str
    commit_hash: str = ""
    from_ref: str = ""
    to_ref: str = ""
    description: str = ""
    exclude: str = ""
    mode: str = "review"
    scan_path: str = ""
    max_tokens_budget: int = 0
    selected_paths: list[str] = []


def _shorten_error(msg: str) -> str:
    return msg[:200]


def run_ocr_review_task(session_id: str, req: OcrReviewRequest):
    """Background task for OCR review."""
    from app.database import SessionLocal

    db = SessionLocal()
    start_time = time.monotonic()
    try:
        session = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
        if not session:
            logger.error("Session %s not found", session_id)
            return

        session.status = ReviewStatus.processing.value
        db.commit()

        repo_path = str(Path(req.repo_path).resolve())

        ocr_result = run_ocr_review(
            repo_path,
            commit_hash=req.commit_hash or None,
            from_ref=req.from_ref or None,
            to_ref=req.to_ref or None,
            description=req.description,
            exclude=req.exclude,
            mode=req.mode,
            scan_path=req.scan_path,
            max_tokens_budget=req.max_tokens_budget,
        )

        # Convert and filter findings
        findings = convert_ocr_result(ocr_result, session.id)
        findings = [f for f in findings if not should_ignore(f.file_path)]
        # Post-filter: only keep findings in user-selected paths
        if req.selected_paths:
            selected = set(req.selected_paths)
            findings = [f for f in findings if f.file_path in selected]

        # Fill missing code_snippets from disk
        for f in findings:
            if not f.code_snippet:
                # Path traversal prevention: resolve and check within repo
                full_path = os.path.normpath(os.path.join(repo_path, f.file_path))
                if not full_path.startswith(os.path.normpath(repo_path)):
                    continue
                if not os.path.isfile(full_path):
                    continue
                try:
                    with open(full_path, "r", encoding="utf-8", errors="replace") as fh:
                        lines = fh.read().splitlines()
                    start = max(0, f.line_start - 1)
                    end = min(len(lines), f.line_end)
                    snippet_lines = [f" > {i + 1}: {lines[i]}" for i in range(start, end)]
                    f.code_snippet = "\n".join(snippet_lines)
                except Exception:
                    pass

        ocr_summary = ocr_result.get("summary", {})
        total_findings = len(findings)

        # ── LLM reformat findings (Chinese title + description) ────────
        if findings:
            try:
                from app.services.llm_client import LLMClient
                llm = LLMClient()

                def _reformat_chunk(chunk: list, start_idx: int):
                    items = []
                    for i, f in enumerate(chunk, start_idx + 1):
                        items.append(f'{i}. [{f.severity}] {f.file_path}:{f.line_start}-{f.line_end}\n   原文: {f.description[:200]}')
                    prompt = f"""你是一位代码审查编辑。请将以下 {len(chunk)} 条审查结果重写为中文。

每条生成一个 JSON 对象：
  "title": 简洁的标题（中文，≤30字）
  "description": 问题说明（中文，≤200字）
  "suggested_fix": 修复建议（中文，不需要则填null）

审查结果：
{chr(10).join(items)}

请严格按 JSON 数组格式回复，不要加说明文字，不要 markdown 包裹：
[{{"title":"...","description":"...","suggested_fix":"..."}}, ...]"""
                    result = llm.client.messages.create(
                        model=llm.model, max_tokens=min(2000, 500 + len(chunk) * 150), temperature=0,
                        messages=[{"role": "user", "content": prompt}],
                    )
                    text = ""
                    for block in result.content:
                        if block.type == "text":
                            text += block.text
                    text = text.strip()
                    if text.startswith("```"):
                        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                    rewritten = json.loads(text)
                    if isinstance(rewritten, list):
                        for i, item in enumerate(rewritten):
                            idx = start_idx + i
                            if idx >= len(findings) or not isinstance(item, dict):
                                break
                            if item.get("title"):
                                findings[idx].title = item["title"][:100]
                            if item.get("description"):
                                findings[idx].description = item["description"][:1000]
                            if item.get("suggested_fix"):
                                findings[idx].suggested_fix = item["suggested_fix"]

                # Chunk to avoid prompt overflow
                CHUNK_SIZE = 40
                for start in range(0, len(findings), CHUNK_SIZE):
                    _reformat_chunk(findings[start:start + CHUNK_SIZE], start)
            except Exception as e:
                logger.warning("OCR findings reformat failed, using original: %s", e)

        # ── Calculate score ───────────────────────────────────────────
        sev_counts = {"严重": 0, "一般": 0, "建议": 0}
        cats: set[str] = set()
        for f in findings:
            sev_counts[f.severity] = sev_counts.get(f.severity, 0) + 1
            cats.add(f.category)
        score = max(3, min(10, 10 - sev_counts["严重"] * 2 - sev_counts["一般"] * 1 - sev_counts["建议"] * 0.5))

        # ── file_list ─────────────────────────────────────────────────
        file_list = sorted({f.file_path for f in findings})

        # ── LLM summary ───────────────────────────────────────────────
        try:
            from app.services.llm_client import LLMClient as _LLM
            llm2 = _LLM()
            cat_list = ", ".join(sorted(cats))
            summary_prompt = f"""你是一位资深的代码审查专家。请根据以下统计数据，写一段2-3句话的代码审查总结。

审查概况：
- 评分：{score}/10
- 审查文件数：{ocr_summary.get("files_reviewed", 0)}
- 发现问题数：{total_findings}
- 严重问题：{sev_counts["严重"]}个
- 一般问题：{sev_counts["一般"]}个
- 问题类别：{cat_list or "无"}

请写一段总结，包含：(1)整体代码质量评价 (2)最严重的问题类别 (3)建议优先修复的方向。直接输出总结文本，不要额外格式。"""
            r2 = llm2.client.messages.create(
                model=llm2.model, max_tokens=300, temperature=0,
                messages=[{"role": "user", "content": summary_prompt}],
            )
            summary = ""
            for block in r2.content:
                if block.type == "text":
                    summary += block.text
            session.summary = summary.strip()[:500]
        except Exception as e:
            logger.warning("OCR summary generation failed: %s", e)
            session.summary = ocr_result.get("message", "")

        session.status = ReviewStatus.completed.value
        session.total_files = ocr_summary.get("files_reviewed", 0)
        session.total_findings = total_findings
        session.file_list = json.dumps(file_list)
        session.input_tokens = ocr_summary.get("input_tokens", 0)
        session.output_tokens = ocr_summary.get("output_tokens", 0)
        session.duration_ms = int((time.monotonic() - start_time) * 1000)
        session.completed_at = datetime.now(timezone.utc)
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

    except Exception as e:
        logger.exception("OCR review task failed for session %s", session_id)
        try:
            s = db.query(DBReviewSession).filter(DBReviewSession.id == session_id).first()
            if s:
                s.status = ReviewStatus.failed.value
                s.summary = _shorten_error(str(e))
                s.duration_ms = int((time.monotonic() - start_time) * 1000)
                s.completed_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


@router.post("", response_model=ReviewResponse)
def create_ocr_review(
    req: OcrReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Submit a local workspace for review via OCR CLI (runs in background)."""
    limiter = request.app.state.rate_limiter
    uid = getattr(current_user, "id", "") if current_user else ""
    if not limiter.allow(uid):
        raise HTTPException(429, "请求过于频繁，请稍后再试")

    # Validate path is a git repo
    import subprocess as _sp
    repo_path = Path(req.repo_path).resolve()
    if not repo_path.is_dir():
        raise HTTPException(400, f"路径不存在: {repo_path}")
    git_check = _sp.run(
        ["git", "-C", str(repo_path), "rev-parse", "--git-dir"],
        capture_output=True, text=True, timeout=10,
    )
    if git_check.returncode != 0:
        raise HTTPException(400, f"不是有效的 git 仓库: {repo_path}")
    for field, name in [(req.commit_hash, "commit_hash"), (req.from_ref, "from_ref"), (req.to_ref, "to_ref")]:
        if field and not re.match(r'^[\w.\-/]+$', field):
            raise HTTPException(400, f"参数 {name} 包含非法字符")

    # Create session
    session = DBReviewSession(
        source_type=SourceType.workspace.value,
        status=ReviewStatus.pending.value,
        filename=str(repo_path),
        user_id=current_user.id if current_user else None,
    )
    session.request_payload = req.model_dump_json()
    db.add(session)
    db.commit()
    db.refresh(session)

    # Submit to background executor
    if _exec_mod.review_executor:
        _exec_mod.review_executor.submit(session.id, run_ocr_review_task, session.id, req)
    else:
        session.status = ReviewStatus.failed.value
        session.summary = "审查服务尚未就绪"
        db.commit()

    return ReviewResponse(
        id=session.id,
        status=ReviewStatus.pending,
        created_at=session.created_at,
    )
