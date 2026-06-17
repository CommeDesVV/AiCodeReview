"""Tests for the prompt builder service."""

from app.models import CodeDiff, FileDiff, SourceType
from app.services.prompt_builder import build_review_messages


def _make_diff(files=None):
    if files is None:
        files = [FileDiff(
            path="test.py", change_type="added", language="Python",
            diff_text="", source_lines="print('hello')", insertions=1, deletions=0,
        )]
    return CodeDiff(files=files, total_insertions=1, total_deletions=0, source=SourceType.paste)


class TestBuildReviewMessages:
    def test_system_prompt_is_returned(self):
        system, messages = build_review_messages(_make_diff())
        assert len(system) > 100
        # Should contain Chinese review criteria
        assert "语法错误" in system
        assert "安全风险" in system
        assert "性能问题" in system

    def test_messages_structure(self):
        _, messages = build_review_messages(_make_diff())
        assert len(messages) == 1
        assert messages[0]["role"] == "user"
        assert "content" in messages[0]

    def test_diff_content_in_message(self):
        _, messages = build_review_messages(_make_diff())
        content = messages[0]["content"]
        assert "test.py" in content
        assert "Python" in content
        assert "print" in content

    def test_multiple_files(self):
        files = [
            FileDiff(path="a.py", change_type="added", language="Python",
                     diff_text="", source_lines="print(1)", insertions=1, deletions=0),
            FileDiff(path="b.js", change_type="added", language="JavaScript",
                     diff_text="", source_lines="console.log(2)", insertions=1, deletions=0),
        ]
        system, messages = build_review_messages(_make_diff(files))
        content = messages[0]["content"]
        assert "a.py" in content
        assert "b.js" in content
        assert "2 file(s)" in content
