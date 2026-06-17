"""Tests for the diff chunking service."""

from app.models import CodeDiff, FileDiff, SourceType
from app.services.chunking import chunk_by_file, estimate_tokens, needs_chunking


def _make_diff(file_count: int = 1, chars_per_file: int = 100) -> CodeDiff:
    files = []
    for i in range(file_count):
        files.append(FileDiff(
            path=f"file{i}.py",
            change_type="added",
            language="Python",
            diff_text="",
            source_lines="x" * chars_per_file,
            insertions=chars_per_file,
            deletions=0,
        ))
    return CodeDiff(files=files, total_insertions=0, total_deletions=0, source=SourceType.paste)


class TestEstimateTokens:
    def test_empty(self):
        assert estimate_tokens("") == 0

    def test_simple(self):
        assert estimate_tokens("hello world") == 2  # 11 chars // 4

    def test_code(self):
        code = "def foo():\n    return 42\n"
        assert estimate_tokens(code) > 0


class TestNeedsChunking:
    def test_small_diff(self):
        diff = _make_diff(1, 100)
        assert not needs_chunking(diff, max_tokens=50000)

    def test_large_diff(self):
        diff = _make_diff(10, 100000)
        assert needs_chunking(diff, max_tokens=1000)


class TestChunkByFile:
    def test_single_file(self):
        diff = _make_diff(1)
        chunks = chunk_by_file(diff)
        assert len(chunks) == 1
        assert chunks[0].source == diff.source

    def test_multiple_files(self):
        diff = _make_diff(3)
        chunks = chunk_by_file(diff)
        assert len(chunks) == 3
        for i, c in enumerate(chunks):
            assert len(c.files) == 1
            assert c.files[0].path == f"file{i}.py"

    def test_empty_diff(self):
        diff = _make_diff(0)
        chunks = chunk_by_file(diff)
        assert len(chunks) == 0
