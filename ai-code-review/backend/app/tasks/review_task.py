import base64
import json
import logging
import time
from datetime import datetime, timezone

import anthropic

from app.models import Severity, SourceType
from app.services.chunking import chunk_by_file, needs_chunking
from app.services.llm_client import LLMClient
from app.services.prepare import (
    prepare_from_git,
    prepare_from_paste,
    prepare_from_upload,
    prepare_from_workspace,
)
from app.services.prompt_builder import build_review_messages

logger = logging.getLogger(__name__)

from app.config import settings


class ReviewTimeoutError(Exception):
    pass


def _shorten_error(msg: str) -> str:
    """Truncate error message for frontend display, keeping key info."""
    # Anthropic/DeepSeek specific errors
    for kw in ("401", "402", "403", "429", "Connection error", "timeout", "Rate limit"):
        if kw.lower() in msg.lower():
            # Return first 200 chars, that's enough context
            return msg[:200]
    return msg[:200]


def _check_timeout(start: float, timeout_sec: int) -> None:
    """Raise ReviewTimeoutError if the deadline has been exceeded."""
    elapsed = time.monotonic() - start
    if elapsed > timeout_sec:
        raise ReviewTimeoutError(
            f"Review timed out after {elapsed:.0f}s (limit: {timeout_sec}s)"
        )


from app.models import SEVERITY_ORDER as _SEVERITY_MAP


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


def _load_previous_findings(session, db) -> list[dict] | None:
    """Load findings from parent review session for LLM context."""
    if not session.parent_session_id:
        return None
    from app.db_models import ReviewSession as DBReviewSession
    parent = db.query(DBReviewSession).filter(DBReviewSession.id == session.parent_session_id).first()
    if not parent or not parent.findings:
        return None
    return [
        {"severity": f.severity, "title": f.title,
         "file_path": f.file_path, "line_start": f.line_start,
         "status": f.status}
        for f in parent.findings
    ]


def _build_fallback_summary(findings: list, score: int, total_files: int) -> str:
    """Generate a concise programmatic summary from aggregated findings (fallback if LLM fails)."""
    from app.models import Severity
    sev_counts = {Severity.critical: 0, Severity.high: 0, Severity.medium: 0}
    categories: set[str] = set()
    for f in findings:
        sev = getattr(f, "severity", None)
        if hasattr(sev, "value"):
            sev_counts[sev] = sev_counts.get(sev, 0) + 1
        cat = getattr(f, "category", None)
        if hasattr(cat, "value"):
            categories.add(cat.value)

    total = len(findings)
    if total == 0:
        return f"代码质量良好（{score}/10），共审查 {total_files} 个文件，未发现显著问题。"

    parts = []
    if score >= 8:
        parts.append(f"代码质量良好（{score}/10）")
    elif score >= 5:
        parts.append(f"代码质量一般（{score}/10）")
    else:
        parts.append(f"代码质量较差（{score}/10）")

    parts.append(f"共发现 {total} 个问题")
    critical = sev_counts.get(Severity.critical, 0)
    high = sev_counts.get(Severity.high, 0)
    if critical:
        parts.append(f"严重 {critical} 个")
    if high:
        parts.append(f"一般 {high} 个")
    if categories:
        parts.append(f"涉及{'/'.join(sorted(categories)[:4])}")
        if len(categories) > 4:
            parts[-1] += "等"
    parts.append("建议优先修复安全与逻辑问题")
    return "，".join(parts) + "。"


def _generate_summary(llm: "LLMClient", findings: list, score: int, diff: "CodeDiff") -> str:
    """Make an LLM call to generate a global review summary covering all findings."""
    if not findings:
        return ""

    from app.models import Severity
    sev_counts = {Severity.critical: 0, Severity.high: 0, Severity.medium: 0}
    categories: set[str] = set()
    for f in findings:
        sev = getattr(f, "severity", None)
        if hasattr(sev, "value"):
            sev_counts[sev] = sev_counts.get(sev, 0) + 1
        cat = getattr(f, "category", None)
        if hasattr(cat, "value"):
            categories.add(cat.value)

    total = len(findings)
    file_count = len(diff.files)
    critical = sev_counts.get(Severity.critical, 0)
    high = sev_counts.get(Severity.high, 0)

    summary_prompt = f"""你是一位资深的代码审查专家。请根据以下审查统计数据，写一段2-3句话的代码审查总结。

审查概况：
- 评分：{score}/10
- 审查文件数：{file_count}
- 发现问题数：{total}
- 严重问题：{critical}个
- 一般问题：{high}个
- 问题类别：{', '.join(sorted(categories)) if categories else '无'}

请写一段总结，包含：(1)整体代码质量评价 (2)最严重的问题类别 (3)建议优先修复的方向。
不要罗列具体的 finding，不要描述单个文件的内容。直接输出总结文本，不要加额外的格式。"""

    try:
        result = llm.client.messages.create(
            model=llm.model,
            max_tokens=300,
            temperature=0,
            messages=[{"role": "user", "content": summary_prompt}],
        )
        text = ""
        for block in result.content:
            if block.type == "text":
                text += block.text
        return text.strip()[:500]
    except Exception as e:
        logger.warning("Summary generation failed: %s", e)
        return ""


def run_review(session_id: str, source_type: str, payload: dict):
    """Execute the review pipeline synchronously.

    Called from BackgroundTasks so it runs after the HTTP response is sent.
    """
    from app.database import SessionLocal
    from app.db_models import Finding as DBFinding
    from app.db_models import ReviewSession as DBReviewSession

    db = SessionLocal()
    start_time = time.monotonic()
    timeout_sec = settings.review_timeout_sec
    try:
        _check_timeout(start_time, timeout_sec)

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
            _check_timeout(start_time, timeout_sec)
            diff = prepare_from_git(
                payload.get("git_url", ""), payload.get("git_branch"),
                incremental=payload.get("incremental", True),
                selected_paths=payload.get("selected_paths") or None,
                commit_hash=payload.get("commit_hash") or None,
                from_ref=payload.get("from_ref") or None,
                to_ref=payload.get("to_ref") or None,
            )
        elif st == SourceType.workspace:
            _check_timeout(start_time, timeout_sec)
            diff = prepare_from_workspace(
                payload.get("repo_path", ""),
                selected_paths=payload.get("selected_paths") or None,
            )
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
        combined_score = 10

        # Apply model override if specified
        model_preset_id = payload.get("model_preset", "")
        if model_preset_id:
            for p in settings.model_presets:
                if p["id"] == model_preset_id:
                    llm = LLMClient(model=p["model"], api_base_url=p.get("base_url", ""), api_key=p.get("api_key", ""))
                    break

        description = payload.get("description", "")
        context_file_ids = payload.get("context_file_ids", [])
        from pathlib import Path

        # Load context files content
        context_file_contents = {}
        if context_file_ids:
            context_dir = Path(settings.upload_dir) / "context"
            for file_id in context_file_ids:
                for fpath in context_dir.iterdir():
                    if fpath.name.startswith(file_id):
                        try:
                            content = fpath.read_text("utf-8", errors="replace")
                            # Extract original filename from "{file_id}_original_name"
                            orig_name = fpath.name[len(file_id) + 1:]
                            context_file_contents[orig_name] = content[:10000]  # cap at 10k chars per file
                        except Exception as e:
                            logger.warning("Failed to read context file %s: %s", fpath, e)
                        break

        # Look up previous findings for context (improves consistency)
        previous_findings = _load_previous_findings(session, db)

        # Build project file list for cross-file context
        project_files = [f.path for f in diff.files]
        incremental = payload.get("incremental", False)

        last_error = ""
        for chunk in chunks:
            _check_timeout(start_time, timeout_sec)
            system_prompt, messages = build_review_messages(chunk, previous_findings, project_files, incremental=incremental, db=db, description=description, context_file_contents=context_file_contents)
            try:
                _check_timeout(start_time, timeout_sec)
                result = llm.review(system_prompt, messages)
            except Exception as e:
                msg = str(e)
                logger.warning("Chunk review failed: %s", msg)
                last_error = msg
                continue

            total_input_tokens += result.input_tokens
            total_output_tokens += result.output_tokens
            combined_score = min(combined_score, result.review_set.overall_score)

            for finding in result.review_set.findings:
                all_findings.append(finding)

        # Generate global summary via LLM (covers all chunks, not just one)
        session.summary = _generate_summary(llm, all_findings, combined_score, diff)
        if not session.summary:
            session.summary = _build_fallback_summary(all_findings, combined_score, len(diff.files))

        cost = _calc_cost(total_input_tokens, total_output_tokens, llm.model)

        session.summary = _generate_summary(llm, all_findings, combined_score, diff)
        if not session.summary:
            session.summary = _build_fallback_summary(all_findings, combined_score, len(diff.files))
        session.overall_score = combined_score
        session.total_files = len(diff.files)
        session.file_list = json.dumps([f.path for f in diff.files])
        session.total_findings = len(all_findings)
        session.input_tokens = total_input_tokens
        session.output_tokens = total_output_tokens
        session.duration_ms = int((time.monotonic() - start_time) * 1000)
        session.cost = cost
        session.completed_at = datetime.now(timezone.utc)

        if total_input_tokens == 0 and len(diff.files) > 0:
            session.status = "failed"
            logger.error("All chunks failed for session %s (%d files, 0 tokens)", session_id, len(diff.files))
            if last_error:
                session.summary = _shorten_error(last_error)
        else:
            session.status = "completed"

        # Filter out findings matching ignored rules (whitelist)
        if all_findings:
            import re
            from app.db_models import IgnoredRule as DBIgnoredRule
            try:
                ignored = db.query(DBIgnoredRule).filter(DBIgnoredRule.enabled == True).all()
                if ignored:
                    patterns = [(r.rule_type, re.compile(r.pattern, re.I)) for r in ignored]
                    before = len(all_findings)
                    all_findings = [
                        f for f in all_findings
                        if not any(p[1].search(f.title) for p in patterns)
                    ]
                    if len(all_findings) < before:
                        logger.info("Ignored %d finding(s) by whitelist", before - len(all_findings))
            except Exception as e:
                logger.warning("Failed to apply ignored rules: %s", e)

        for f in all_findings:
            snippet = _extract_code_snippet(diff, f.file_path, f.line_start, f.line_end)
            db.add(DBFinding(
                session_id=session.id,
                file_path=f.file_path,
                line_start=f.line_start,
                line_end=f.line_end,
                severity=f.severity.value,
                severity_order=_SEVERITY_MAP.get(f.severity.value, 99),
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
                msg = str(e)
                if isinstance(e, ReviewTimeoutError):
                    s.summary = "审查超时，请尝试分次提交或选择较小的仓库"
                elif "Git clone failed" in msg:
                    s.summary = "仓库路径错误，无法克隆仓库，请检查 Git URL 是否存在或有权限访问"
                elif "TimeoutExpired" in msg and "git" in msg.lower():
                    s.summary = "Git 操作超时，仓库可能过大或网络异常"
                elif isinstance(e, ValueError) and "Failed to parse" in msg:
                    s.summary = "LLM 返回结果格式异常，请稍后重试"
                elif isinstance(e, anthropic.AuthenticationError):
                    s.summary = "API 密钥无效，请检查 ANTHROPIC_API_KEY 配置"
                elif isinstance(e, anthropic.PermissionDeniedError):
                    s.summary = "API 密钥无权限，请检查密钥权限配置"
                elif isinstance(e, anthropic.RateLimitError):
                    s.summary = "API 调用频率过高，请等待后重试"
                elif isinstance(e, anthropic.APITimeoutError):
                    s.summary = "LLM 请求超时，请稍后重试"
                elif isinstance(e, anthropic.BadRequestError):
                    s.summary = f"LLM 请求参数异常: {msg[:100]}"
                elif isinstance(e, anthropic.InternalServerError):
                    s.summary = "LLM 服务端异常，请稍后重试"
                elif "zipfile" in type(e).__module__:
                    s.summary = "压缩文件格式错误或已损坏，请检查上传的 ZIP 文件"
                elif "UnicodeDecodeError" in type(e).__name__:
                    s.summary = "文件编码无法识别，请使用 UTF-8 编码的文本文件"
                elif "binascii" in type(e).__name__.lower():
                    s.summary = "上传文件数据异常，请重新上传"
                else:
                    s.summary = f"审查失败: {msg[:200]}"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()
