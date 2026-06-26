"""Convert OCR JSON output to internal FindingOut format."""

import logging
from datetime import datetime, timezone

from app.models import FindingOut

logger = logging.getLogger(__name__)

# Rules are ordered: first match wins.
# More specific / higher-signal patterns come first.
_SEVERITY_RULES: list[tuple[list[str], str, str]] = [
    # ── Critical / Security (real threats) ────────────────
    (["sql injection", "command injection", "os.system"],
     "严重", "安全风险"),
    (["xss", "cross-site scripting", "csrf"],
     "严重", "安全风险"),
    (["hardcoded password", "hardcoded secret", "hardcoded credential",
      "api key", "secret key", "hardcoded api"],
     "严重", "安全风险"),

    # ── High / Security (information, not code execution) ─
    (["vulnerability", "authentication bypass", "authorization bypass",
      "privilege escalation", "remote code execution"],
     "一般", "安全风险"),
    (["path traversal", "directory traversal", "arbitrary file"],
     "一般", "安全风险"),

    # ── High / Logic bugs ────────────────────────────────
    (["null pointer", "npe", "null reference", "crash", "infinite loop",
      "deadlock", "race condition", "off-by-one", "stack overflow",
      "use after free", "buffer overflow", "memory leak"],
     "一般", "语法错误_逻辑错误_潜在Bug"),
    (["logic error", "incorrect condition", "wrong operator",
      "unreachable code"],
     "一般", "语法错误_逻辑错误_潜在Bug"),

    # ── Medium / Performance ─────────────────────────────
    (["performance", "slow", "bottleneck", "redundant call",
      "n+1", "memory usage", "inefficient"],
     "建议", "性能问题"),

    # ── Suggestion / Maintainability ─────────────────────
    (["unused import", "unused variable", "unused", "dead code"],
     "建议", "代码规范_命名_可读性"),
    (["naming", "typo", "format", "style", "lint", "pep8"],
     "建议", "代码规范_命名_可读性"),
    (["duplicate", "copy-paste", "duplicated"],
     "建议", "可维护性_可扩展性"),
    (["hardcoded path", "hardcoded ", "magic number", "magic string"],
     "建议", "最佳实践"),
    (["missing validation", "missing check", "no validation",
      "not validated", "never checked"],
     "建议", "最佳实践"),
    (["inconsistent", "misleading", "fragile", "hard to maintain"],
     "建议", "最佳实践"),
    (["inline style", "inline css", "inline style"],
     "建议", "代码规范_命名_可读性"),
]


def _infer_severity_and_category(content: str) -> tuple[str, str]:
    """Infer severity and category from comment content keywords.

    Uses ordered rules: first keyword match wins. Falls back to
    "一般/最佳实践" if no rule matches.
    """
    lower = content.lower()
    for keywords, severity, category in _SEVERITY_RULES:
        if any(kw in lower for kw in keywords):
            return severity, category
    # Broader fallback: if "security" appears anywhere, flag it
    if any(w in lower for w in ("security", "injection", "hardcoded", "secret")):
        return "一般", "安全风险"
    return "一般", "最佳实践"


def _truncate(text: str, max_len: int) -> str:
    if max_len < 3:
        return text[:max_len]
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def _format_code_snippet(existing_code: str | None, start_line: int) -> str | None:
    """Format existing_code with line numbers, matching normal review style."""
    if not existing_code:
        return None
    lines = existing_code.splitlines()
    result = []
    for i, line in enumerate(lines):
        ln = start_line + i
        result.append(f" > {ln}: {line}")
    return "\n".join(result)


def convert_ocr_result(ocr_json: dict, session_id: str) -> list[FindingOut]:
    """Convert OCR JSON output to a list of FindingOut."""
    comments = ocr_json.get("comments")
    if not isinstance(comments, list):
        logger.warning("OCR output 'comments' is not a list: %s", type(comments).__name__)
        return []

    results: list[FindingOut] = []
    now = datetime.now(timezone.utc)

    for c in comments:
        path: str = c.get("path", "unknown")
        content: str = c.get("content", "")
        title = _truncate(content.split("\n")[0], 100)
        # If description starts with same text as title, strip it to avoid duplication
        description = _truncate(content, 1000)
        if description.startswith(title):
            description = description[len(title):].strip()
            if not description:
                description = _truncate(content, 1000)  # fallback: use full content
        suggested_fix = c.get("suggestion_code")
        severity, category = _infer_severity_and_category(content)
        start_line = c.get("start_line", 0)
        code_snippet = _format_code_snippet(c.get("existing_code"), start_line)

        results.append(FindingOut(
            id="",  # assigned by DB
            session_id=session_id,
            file_path=path,
            line_start=start_line,
            line_end=c.get("end_line", 0),
            severity=severity,
            category=category,
            title=title,
            description=description,
            suggested_fix=suggested_fix,
            code_snippet=code_snippet,
            status="pending",
            human_note=None,
            created_at=now,
        ))

    return results
