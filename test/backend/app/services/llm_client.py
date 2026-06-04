from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import anthropic

from app.config import settings
from app.models import ReviewSet

SYSTEM_PROMPT_SUFFIX = """\n\nYou MUST respond with a valid JSON object (no markdown wrapping, no code fences). Use this exact schema:
{
  "thinking": "your step-by-step reasoning",
  "summary": "overall review summary",
  "overall_score": <integer 1-10>,
  "findings": [
    {
      "file_path": "string",
      "line_start": <int>,
      "line_end": <int>,
      "severity": "严重|一般|建议",
      "category": "语法错误_逻辑错误_潜在Bug|安全风险|性能问题|代码规范_命名_可读性|可维护性_可扩展性|最佳实践",
      "title": "short title (max 100 chars)",
      "description": "description (max 1000 chars)",
      "suggested_fix": "concrete fix suggestion or null"
    }
  ],
  "positive_observations": ["string"]
}"""


@dataclass
class LLMResult:
    review_set: ReviewSet
    input_tokens: int
    output_tokens: int
    duration_ms: int


class LLMClient:
    def __init__(self):
        kwargs = {"api_key": settings.anthropic_api_key}
        if settings.api_base_url:
            kwargs["base_url"] = settings.api_base_url
        self.client = anthropic.Anthropic(**kwargs)
        self.model = settings.model
        self.max_tokens = settings.max_tokens

    def review(self, system_prompt: str, messages: list[dict]) -> LLMResult:
        start = time.monotonic()

        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[
                {
                    "type": "text",
                    "text": system_prompt + SYSTEM_PROMPT_SUFFIX,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=messages,
        )

        duration_ms = int((time.monotonic() - start) * 1000)
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        # Extract text content
        text = ""
        for block in response.content:
            if block.type == "text":
                text += block.text
            elif block.type == "tool_use":
                text = json.dumps(block.input)

        review_set = self._parse_json_response(text)

        return LLMResult(
            review_set=review_set,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            duration_ms=duration_ms,
        )

    def _parse_json_response(self, text: str) -> ReviewSet:
        # Try direct parse first
        # Strip markdown code fences if present
        cleaned = text.strip()
        if cleaned.startswith("```"):
            # Remove markdown code fences
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
            cleaned = cleaned.strip()

        # Try to find JSON object in the response
        try:
            data = json.loads(cleaned)
            return ReviewSet(**data)
        except (json.JSONDecodeError, Exception):
            pass

        # Fallback: try to extract JSON from the text
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                data = json.loads(match.group())
                return ReviewSet(**data)
            except (json.JSONDecodeError, Exception):
                pass

        raise ValueError(f"Failed to parse LLM response as JSON: {text[:500]}")
