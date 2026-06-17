"""Tests for LLM client — specifically JSON parsing logic."""

from app.services.llm_client import LLMClient


def _make_client():
    return LLMClient()


class TestParseJsonResponse:
    """_parse_json_response is the fallback JSON parser.

    It handles raw JSON, markdown-wrapped JSON, and responses with
    leading/trailing text.
    """

    def test_direct_json(self):
        client = _make_client()
        text = '''{"thinking": "test", "summary": "ok", "overall_score": 8, "findings": []}'''
        result = client._parse_json_response(text)
        assert result.summary == "ok"
        assert result.overall_score == 8

    def test_markdown_code_fence(self):
        client = _make_client()
        text = '''```json\n{"thinking": "x", "summary": "md", "overall_score": 7, "findings": []}\n```'''
        result = client._parse_json_response(text)
        assert result.summary == "md"

    def test_markdown_fence_no_lang(self):
        client = _make_client()
        text = '''```\n{"thinking": "x", "summary": "no-lang", "overall_score": 6, "findings": []}\n```'''
        result = client._parse_json_response(text)
        assert result.summary == "no-lang"

    def test_with_leading_text(self):
        client = _make_client()
        text = '''Here is my review:\n{"thinking": "x", "summary": "lead", "overall_score": 5, "findings": []}\nDone.'''
        result = client._parse_json_response(text)
        assert result.summary == "lead"

    def test_findings_with_all_fields(self):
        client = _make_client()
        text = '''{
            "thinking": "x",
            "summary": "with findings",
            "overall_score": 4,
            "findings": [
                {
                    "file_path": "src/main.py",
                    "line_start": 10,
                    "line_end": 12,
                    "severity": "严重",
                    "category": "安全风险",
                    "title": "SQL Injection",
                    "description": "Unsafe query",
                    "suggested_fix": "Use parameterized query"
                }
            ],
            "positive_observations": ["good comments"]
        }'''
        result = client._parse_json_response(text)
        assert len(result.findings) == 1
        assert result.findings[0].severity.value == "严重"
        assert result.findings[0].category.value == "安全风险"
        assert result.findings[0].suggested_fix == "Use parameterized query"

    def test_empty_findings(self):
        client = _make_client()
        text = '''{"thinking": "clean", "summary": "No issues", "overall_score": 10, "findings": []}'''
        result = client._parse_json_response(text)
        assert len(result.findings) == 0

    def test_invalid_json_raises(self):
        client = _make_client()
        import pytest
        with pytest.raises(ValueError):
            client._parse_json_response("this is not json {{")
