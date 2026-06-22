from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)

import anthropic

from app.config import settings
from app.models import ReviewSet

SYSTEM_PROMPT_SUFFIX = """\n\nYou MUST respond with a valid JSON object (no markdown wrapping, no code fences). Use this exact schema:
{
  "summary": "(仅最终总结时使用，本文件可留空)",
  "overall_score": "总体评分 1-10 (10=最好)",
  "findings": [
    {
      "file_path": "文件路径",
      "line_start": "起始行号",
      "line_end": "结束行号",
      "severity": "严重|一般|建议",
      "category": "语法错误_逻辑错误_潜在Bug|安全风险|性能问题|代码规范_命名_可读性|可维护性_可扩展性|最佳实践",
      "title": "问题标题 (不超过100字)",
      "description": "问题描述 (不超过1000字)",
      "suggested_fix": "对于严重/一般级别的问题，给出完整的函数/方法替换代码，用户可直接复制使用；对于建议级别的问题，给出简短代码片段即可"
    }
  ],
  "positive_observations": ["值得肯定的地方"]
}"""


@dataclass
class LLMResult:
    review_set: ReviewSet
    input_tokens: int
    output_tokens: int
    duration_ms: int


class LLMClient:
    def __init__(self, model: str = "", api_base_url: str = "", api_key: str = ""):
        use_model = model or settings.model
        use_base_url = api_base_url or settings.api_base_url

        # Resolve API key: explicit value > preset sentinel > default
        if api_key:
            if api_key == "deepseek":
                use_key = settings.deepseek_api_key or settings.anthropic_api_key
            else:
                use_key = api_key
        else:
            use_key = settings.anthropic_api_key

        kwargs = {"api_key": use_key}
        if use_base_url:
            kwargs["base_url"] = use_base_url
        kwargs["timeout"] = 600
        self.client = anthropic.Anthropic(**kwargs)
        self.max_tokens = settings.max_tokens

        # When using a proxy (DeepSeek, etc.), use a model name that doesn't
        # trigger extended thinking — it wastes tokens on reasoning we don't use.
        self.model = use_model
        if use_base_url and self.model == "claude-sonnet-4-20250514":
            # Underlying model: maps to deepseek-chat via DeepSeek's Anthropic proxy
            self.model = "deepseek-chat"

    def review(self, system_prompt: str, messages: list[dict]) -> LLMResult:
        start = time.monotonic()

        system_block = {
            "type": "text",
            "text": system_prompt + SYSTEM_PROMPT_SUFFIX,
        }
        if not settings.api_base_url:
            system_block["cache_control"] = {"type": "ephemeral"}

        # Use streaming to avoid timeouts with DeepSeek proxy.
        # DeepSeek's proxy sends text via bare "text" events (not text_delta),
        # so we capture both formats.
        text = ""
        input_tokens = 0
        output_tokens = 0
        try:
            with self.client.messages.stream(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=0,
                system=[system_block],
                messages=messages,
            ) as stream:
                for event in stream:
                    # content_block_delta with text (DeepSeek format uses delta.type="text",
                    # Claude uses delta.type="text_delta")
                    if event.type == "content_block_delta":
                        dtype = getattr(event.delta, "type", None)
                        if dtype in ("text", "text_delta"):
                            text += event.delta.text
                final = stream.get_final_message()
                # If streaming didn't capture text, fall back to final message content
                if not text.strip() and final:
                    for block in final.content:
                        if block.type == "text":
                            text = block.text
                if final and final.usage:
                    input_tokens = final.usage.input_tokens
                    output_tokens = final.usage.output_tokens
        except Exception as e:
            logger.warning("Streaming failed, trying sync: %s", e)
            response = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=0,
                system=[system_block],
                messages=messages,
            )
            for block in response.content:
                if block.type == "text":
                    text = block.text
                elif block.type == "tool_use":
                    text = json.dumps(block.input)
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens

        duration_ms = int((time.monotonic() - start) * 1000)
        review_set = self._parse_json_response(text)

        return LLMResult(
            review_set=review_set,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            duration_ms=duration_ms,
        )

    def _parse_json_response(self, text: str) -> ReviewSet:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
            cleaned = cleaned.strip()

        # Strategy 1: direct parse
        try:
            return ReviewSet(**json.loads(cleaned))
        except Exception:
            pass

        # Strategy 2: regex extract complete JSON object
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if m:
            try:
                return ReviewSet(**json.loads(m.group()))
            except Exception:
                pass

        # Strategy 3: truncated JSON — try appending closing brackets in likely orders
        lines = cleaned.split("\n")
        for trim in range(min(5, len(lines))):
            snippet = "\n".join(lines[:len(lines) - trim])
            need_braces = snippet.count("{") - snippet.count("}")
            need_squares = snippet.count("[") - snippet.count("]")
            if need_braces > 0 or need_squares > 0:
                closers = ["}"] * need_braces + ["]"] * need_squares
                # Try } first then ], and ] first then } — no factorial permutations
                for order in (closers, ["]"] * need_squares + ["}"] * need_braces):
                    try:
                        data = json.loads(snippet + "".join(order))
                        return ReviewSet(**data)
                    except Exception:
                        pass

        raise ValueError(f"Failed to parse LLM response (len={len(text)}): {text[:300]}")
