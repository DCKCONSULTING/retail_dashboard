from abc import ABC, abstractmethod
from typing import Any, Callable


class AIProvider(ABC):
    @abstractmethod
    def generate_json(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        system_instruction: str | None = None,
    ) -> dict[str, Any]:
        """Generate structured JSON validated against a JSON schema shape."""

    def generate_with_tools(
        self,
        *,
        prompt: str,
        tools: list[dict[str, Any]],
        system_instruction: str | None = None,
        execute_tool: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        max_steps: int = 8,
    ) -> dict[str, Any]:
        """
        Optional tool-calling loop. Default implementation raises so callers
        can fall back to heuristic planning.
        """
        raise NotImplementedError("Tool calling is not implemented for this provider.")
