"""Tests for Pydantic models / schema validation."""

from app.models import (
    CodeDiff,
    FileDiff,
    FindingStatus,
    ReviewFinding,
    ReviewRequest,
    ReviewSet,
    Severity,
    SourceType,
)


class TestSeverity:
    def test_values(self):
        assert Severity.critical.value == "严重"
        assert Severity.high.value == "一般"
        assert Severity.medium.value == "建议"


class TestReviewFinding:
    def test_minimal(self):
        finding = ReviewFinding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="严重",
            category="安全风险",
            title="test",
            description="desc",
        )
        assert finding.file_path == "test.py"
        assert finding.suggested_fix is None

    def test_with_suggestion(self):
        finding = ReviewFinding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="一般",
            category="性能问题",
            title="slow query",
            description="N+1 detected",
            suggested_fix="Use eager loading",
        )
        assert finding.suggested_fix == "Use eager loading"


class TestReviewSet:
    def test_empty_findings(self):
        rs = ReviewSet(
            thinking="test",
            summary="clean",
            overall_score=10,
            findings=[],
        )
        assert rs.overall_score == 10
        assert len(rs.findings) == 0

    def test_with_findings(self):
        rs = ReviewSet(
            thinking="step by step",
            summary="found issues",
            overall_score=4,
            findings=[
                ReviewFinding(
                    file_path="a.py", line_start=1, line_end=3,
                    severity="严重", category="语法错误_逻辑错误_潜在Bug",
                    title="bug", description="off by one",
                ),
            ],
        )
        assert len(rs.findings) == 1


class TestCodeDiff:
    def test_empty(self):
        diff = CodeDiff(files=[], total_insertions=0, total_deletions=0, source=SourceType.paste)
        assert len(diff.files) == 0
        assert diff.source == SourceType.paste

    def test_with_file(self):
        f = FileDiff(
            path="main.py", change_type="added", language="Python",
            diff_text="", source_lines="print(1)", insertions=1, deletions=0,
        )
        diff = CodeDiff(files=[f], total_insertions=1, total_deletions=0, source=SourceType.git)
        assert diff.files[0].language == "Python"


class TestReviewRequest:
    def test_paste_defaults(self):
        req = ReviewRequest(source_type="paste", content="print('hi')")
        assert req.source_type.value == "paste"
        assert req.content == "print('hi')"

    def test_git_request(self):
        req = ReviewRequest(
            source_type="git",
            git_url="https://github.com/user/repo.git",
            git_branch="main",
        )
        assert req.git_url == "https://github.com/user/repo.git"
