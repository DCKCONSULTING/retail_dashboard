from __future__ import annotations

import json
import logging
from typing import Any, Callable

from django.conf import settings

from .base import AIProvider

logger = logging.getLogger(__name__)


class GeminiProvider(AIProvider):
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL

    def generate_json(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        system_instruction: str | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        full_prompt = prompt
        if system_instruction:
            full_prompt = f"{system_instruction.strip()}\n\n{prompt}"

        response = client.models.generate_content(
            model=self.model,
            contents=full_prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.2,
            ),
        )
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Gemini returned an empty response.")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            logger.exception("Failed to parse Gemini JSON")
            raise RuntimeError("Gemini returned invalid JSON.") from exc

    def generate_with_tools(
        self,
        *,
        prompt: str,
        tools: list[dict[str, Any]],
        system_instruction: str | None = None,
        execute_tool: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        max_steps: int = 8,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        if execute_tool is None:
            raise RuntimeError("execute_tool callback is required.")

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        declarations = []
        for tool in tools:
            declarations.append(
                types.FunctionDeclaration(
                    name=tool["name"],
                    description=tool.get("description") or "",
                    parameters=tool.get("parameters") or {"type": "object", "properties": {}},
                )
            )

        contents: list[Any] = [prompt]
        tool_calls: list[dict[str, Any]] = []
        explanation = ""

        for _ in range(max_steps):
            response = client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    tools=[types.Tool(function_declarations=declarations)],
                    temperature=0.2,
                ),
            )
            candidate = response.candidates[0] if response.candidates else None
            if not candidate or not candidate.content or not candidate.content.parts:
                break

            function_calls = [
                part.function_call
                for part in candidate.content.parts
                if getattr(part, "function_call", None)
            ]
            text_parts = [
                part.text
                for part in candidate.content.parts
                if getattr(part, "text", None)
            ]
            if text_parts:
                explanation = "\n".join(t for t in text_parts if t).strip()

            if not function_calls:
                break

            contents.append(candidate.content)
            response_parts = []
            for fc in function_calls:
                name = fc.name
                args = dict(fc.args or {})
                result = execute_tool(name, args)
                tool_calls.append({"name": name, "arguments": args, "result": result})
                response_parts.append(
                    types.Part.from_function_response(
                        name=name,
                        response=result if isinstance(result, dict) else {"result": result},
                    )
                )
            contents.append(types.Content(role="tool", parts=response_parts))

        return {"explanation": explanation, "tool_calls": tool_calls}


class MockAIProvider(AIProvider):
    """Deterministic provider for tests and offline development."""

    def __init__(self, canned: dict[str, Any] | None = None):
        self.canned = canned or {}

    def generate_json(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        system_instruction: str | None = None,
    ) -> dict[str, Any]:
        del schema, system_instruction
        lowered = prompt.lower()
        if "data discovery" in lowered or "workbook inspection" in lowered:
            return self.canned.get(
                "discovery",
                {
                    "datasets": [],
                    "relationships": [],
                },
            )
        if "business profile" in lowered or "company profile" in lowered:
            return self.canned.get(
                "business_profile",
                {
                    "industry": "General",
                    "business_model": ["Unknown"],
                    "main_activities": [],
                    "likely_data_domains": [],
                    "relevant_terminology": [],
                    "summary": "Insufficient profile detail for a confident assessment.",
                },
            )
        return self.canned.get("discovery", {"datasets": [], "relationships": []})

    def generate_with_tools(
        self,
        *,
        prompt: str,
        tools: list[dict[str, Any]],
        system_instruction: str | None = None,
        execute_tool: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        max_steps: int = 8,
    ) -> dict[str, Any]:
        # Force orchestrator heuristic by returning empty tool_calls.
        del prompt, tools, system_instruction, execute_tool, max_steps
        return {"explanation": "", "tool_calls": []}


def get_ai_provider() -> AIProvider:
    if getattr(settings, "AI_PROVIDER", "gemini") == "mock":
        return MockAIProvider()
    if not settings.GEMINI_API_KEY:
        return MockAIProvider()
    return GeminiProvider()
