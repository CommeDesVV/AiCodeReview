import json
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def _resolve_ocr_js() -> str:
    """Resolve the path to OCR's ocr.js entry point."""
    backend_dir = Path(__file__).resolve().parent.parent.parent  # backend/
    project_root = backend_dir.parent  # ai-code-review/
    ocr_js = project_root / "frontend" / "node_modules" / "@alibaba-group" / "open-code-review" / "bin" / "ocr.js"
    if not ocr_js.exists():
        raise RuntimeError(f"OCR entry point not found at {ocr_js}. Run 'cd frontend && npm install' first.")
    return str(ocr_js)


def run_ocr_review(
    repo_path: str,
    commit_hash: str | None = None,
    from_ref: str | None = None,
    to_ref: str | None = None,
) -> dict:
    """Run ocr review --format json and return the parsed result.

    Args:
        repo_path: Absolute path to the git repository to review.
        commit_hash: Review a specific commit.
        from_ref: Source ref for branch diff (requires to_ref).
        to_ref: Target ref for branch diff.

    Returns:
        The parsed OCR JSON output dict.

    Raises:
        RuntimeError: If OCR CLI fails, times out, or returns non-zero.
    """
    ocr_js = _resolve_ocr_js()
    cmd = [
        "node", ocr_js, "review",
        "--repo", repo_path,
        "--format", "json",
        "--audience", "agent",
    ]
    if commit_hash:
        cmd += ["--commit", commit_hash]
    elif from_ref and to_ref:
        cmd += ["--from", from_ref, "--to", to_ref]

    logger.info("Running OCR: node %s review --repo %s ...", ocr_js, repo_path)
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=False, timeout=600,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("OCR review timed out after 600s")

    stdout = result.stdout.decode("utf-8", errors="replace")
    stderr = result.stderr.decode("utf-8", errors="replace")

    if result.returncode != 0:
        err_text = stderr.strip()[:500]
        raise RuntimeError(f"OCR review failed (exit {result.returncode}): {err_text}")

    if not stdout.strip():
        raise RuntimeError("OCR returned empty output")

    try:
        parsed = json.loads(stdout)
        if not isinstance(parsed, dict):
            raise RuntimeError(f"OCR output is not a dict, got {type(parsed).__name__}")
        return parsed
    except json.JSONDecodeError as e:
        raise RuntimeError(f"OCR output is not valid JSON: {e}")
