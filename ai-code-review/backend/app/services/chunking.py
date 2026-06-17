"""Handles chunking of large diffs to fit within LLM context windows.

Active strategy:
  - file: one chunk per file, processed in parallel (default for small diffs)
"""

from app.models import CodeDiff


def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token."""
    return len(text) // 4


def needs_chunking(diff: CodeDiff, max_tokens: int = 50000) -> bool:
    """Check if the diff exceeds the per-chunk token budget."""
    total = sum(
        estimate_tokens(f.diff_text or f.source_lines)
        for f in diff.files
    )
    return total > max_tokens


def chunk_by_file(diff: CodeDiff) -> list[CodeDiff]:
    """Split a diff into one CodeDiff per file."""
    return [
        CodeDiff(
            files=[f],
            total_insertions=f.insertions,
            total_deletions=f.deletions,
            source=diff.source,
        )
        for f in diff.files
    ]
