"""Thin OpenAI-compatible LLM client for the agent harness.

No framework dependencies — just the openai SDK.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from openai import OpenAI

from src.common.types import ToolCall

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """Parsed response from the LLM."""

    content: str | None
    tool_calls: list[ToolCall]
    finish_reason: str
    raw: dict  # Full API response for logging

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


class LLMClient:
    """OpenAI-compatible chat completion client with tool use support.

    Args:
        api_base: Base URL for the API (e.g. http://localhost:8000/v1).
        api_key: API key (may be unused for local models).
        model: Model identifier.
        timeout: Request timeout in seconds.
        max_retries: Max retries for transient failures.
    """

    def __init__(
        self,
        api_base: str,
        api_key: str = "not-needed",
        model: str = "local-model",
        timeout: int = 120,
        max_retries: int = 5,
    ):
        self.model = model
        self.max_retries = max_retries
        self._client = OpenAI(
            base_url=api_base,
            api_key=api_key,
            timeout=timeout,
        )

    def complete(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.4,
    ) -> LLMResponse:
        """Send a chat completion request and parse the response.

        Args:
            messages: Conversation messages in OpenAI format.
            tools: Tool definitions in OpenAI function-calling format.
            temperature: Sampling temperature.

        Returns:
            Parsed LLMResponse with content and/or tool calls.
        """
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = self._client.chat.completions.create(**kwargs)
                return self._parse_response(response)
            except Exception as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    wait = 2 ** attempt
                    logger.warning(
                        "LLM request failed (attempt %d/%d): %s. Retrying in %ds.",
                        attempt + 1,
                        self.max_retries,
                        e,
                        wait,
                    )
                    time.sleep(wait)

        raise RuntimeError(
            f"LLM request failed after {self.max_retries} attempts: {last_error}"
        )

    def _parse_response(self, response) -> LLMResponse:
        """Parse an OpenAI API response into our LLMResponse type."""
        if not hasattr(response, "choices"):
            logger.error(
                "Unexpected LLM response shape: type=%s repr=%r",
                type(response).__name__,
                repr(response)[:500],
            )
            raise RuntimeError(
                f"Bad LLM response (type={type(response).__name__}): "
                f"{repr(response)[:200]}"
            )
        choice = response.choices[0]
        message = choice.message

        tool_calls = []
        if message.tool_calls:
            for tc in message.tool_calls:
                # Parse arguments from JSON string
                import json

                try:
                    args = json.loads(tc.function.arguments)
                except (json.JSONDecodeError, TypeError):
                    args = {"_raw": tc.function.arguments}

                tool_calls.append(
                    ToolCall(
                        call_id=tc.id,
                        name=tc.function.name,
                        arguments=args,
                    )
                )

        return LLMResponse(
            content=message.content,
            tool_calls=tool_calls,
            finish_reason=choice.finish_reason or "unknown",
            raw=response.model_dump(),
        )
