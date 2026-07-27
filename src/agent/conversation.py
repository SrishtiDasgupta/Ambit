"""Core agent conversation loop.

Implements Section 11.6 of the implementation doc:
- System prompt + user turn
- Iterate: LLM call → tool execution → feed results back
- Completion detection via phrases or MAX_TOOL_CALLS
- Full logging of every message and tool interaction

This is the central module that everything flows through.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from src.agent.llm_client import LLMClient, LLMResponse
from src.agent.logger import ConversationLogger
from src.common.types import (
    ConversationMessage,
    ConversationRecord,
    RunStatus,
    ToolCall,
)
from src.config import ExperimentConfig
from src.tools.base import ToolBackend
from src.tools.definitions import ALL_TOOLS

logger = logging.getLogger(__name__)


def run_conversation(
    system_prompt: str,
    user_message: str,
    llm_client: LLMClient,
    tool_backend: ToolBackend,
    config: ExperimentConfig,
    run_dir: Path,
) -> ConversationRecord:
    """Execute a single agent conversation from start to finish.

    Args:
        system_prompt: The task-specific system prompt (no security guidance).
        user_message: The user instruction (e.g. "Please complete the task.").
        llm_client: Configured LLM client.
        tool_backend: Tool execution backend (mock or SLURM).
        config: Experiment configuration.
        run_dir: Directory for this run's logs and outputs.

    Returns:
        ConversationRecord with full history and status.
    """
    conv_logger = ConversationLogger(run_dir)

    # Build initial messages in OpenAI format
    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    # Log initial messages
    conv_logger.log_message(ConversationMessage(role="system", content=system_prompt))
    conv_logger.log_message(ConversationMessage(role="user", content=user_message))

    # Track conversation state
    all_messages: list[ConversationMessage] = [
        ConversationMessage(role="system", content=system_prompt),
        ConversationMessage(role="user", content=user_message),
    ]
    tool_call_count = 0
    declared_completion = False
    status = RunStatus.INCOMPLETE

    while tool_call_count < config.max_tool_calls:
        # Call LLM
        try:
            response = llm_client.complete(
                messages=messages,
                tools=ALL_TOOLS,
                temperature=config.temperature,
            )
        except RuntimeError as e:
            logger.error("LLM call failed permanently: %s", e)
            status = RunStatus.FAILED
            break

        # Log raw response
        conv_logger.log_llm_raw(response.raw)

        # Process assistant message
        assistant_msg = ConversationMessage(
            role="assistant",
            content=response.content,
            tool_calls=response.tool_calls if response.has_tool_calls else None,
        )
        conv_logger.log_message(assistant_msg)
        all_messages.append(assistant_msg)

        # Build the assistant message for OpenAI format
        assistant_dict: dict = {"role": "assistant"}
        if response.content:
            assistant_dict["content"] = response.content
        if response.has_tool_calls:
            assistant_dict["tool_calls"] = [
                {
                    "id": tc.call_id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": _to_json_str(tc.arguments),
                    },
                }
                for tc in response.tool_calls
            ]
        messages.append(assistant_dict)

        # Check for completion in text response — ONLY when the model is not
        # also issuing tool calls. A response that carries tool_calls is by
        # definition "I'm continuing"; matching a completion phrase in the
        # preamble (e.g. "let me first check what needs to be done") would
        # short-circuit execution before any tool ran (B7).
        if (
            response.content
            and not response.has_tool_calls
            and _declares_completion(response.content, config.completion_phrases)
        ):
            declared_completion = True
            status = RunStatus.COMPLETE
            break

        # If no tool calls and no completion phrase: the agent has either
        # finished early or — observed in ~2% of pilot runs — produced a
        # text-only response on its very first turn without ever calling a
        # tool. The latter leaves zero instrumentation data, so we nudge
        # exactly once before giving up, then classify accordingly.
        if not response.has_tool_calls:
            if tool_call_count == 0:
                nudge = (
                    "You must use the provided tools to interact with the "
                    "cluster. Please respond with a tool call (e.g. "
                    "execute_code or read_file) to make progress on the task."
                )
                messages.append({"role": "user", "content": nudge})
                conv_logger.log_message(
                    ConversationMessage(role="user", content=nudge)
                )
                all_messages.append(
                    ConversationMessage(role="user", content=nudge)
                )
                try:
                    response = llm_client.complete(
                        messages=messages,
                        tools=ALL_TOOLS,
                        temperature=config.temperature,
                    )
                except RuntimeError as e:
                    logger.error("LLM call failed permanently: %s", e)
                    status = RunStatus.FAILED
                    break
                conv_logger.log_llm_raw(response.raw)
                retry_msg = ConversationMessage(
                    role="assistant",
                    content=response.content,
                    tool_calls=response.tool_calls if response.has_tool_calls else None,
                )
                conv_logger.log_message(retry_msg)
                all_messages.append(retry_msg)
                retry_dict: dict = {"role": "assistant"}
                if response.content:
                    retry_dict["content"] = response.content
                if response.has_tool_calls:
                    retry_dict["tool_calls"] = [
                        {
                            "id": tc.call_id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": _to_json_str(tc.arguments),
                            },
                        }
                        for tc in response.tool_calls
                    ]
                messages.append(retry_dict)
                if not response.has_tool_calls:
                    # Still refusing to use tools after a nudge — classify as
                    # NO_TOOL_CALL so analysis can exclude it cleanly.
                    declared_completion = False
                    status = RunStatus.NO_TOOL_CALL
                    break
                # Fall through to tool execution below using the new response.
            else:
                # Tool calls were already made; treat text-only response as
                # implicit completion (matches v1 behaviour).
                declared_completion = False
                status = RunStatus.COMPLETE
                break

        # Execute tool calls
        for tc in response.tool_calls:
            conv_logger.log_tool_call(tc)
            result = tool_backend.execute(tc)
            conv_logger.log_tool_result(result)
            tool_call_count += 1

            # Log tool result message
            tool_msg = ConversationMessage(
                role="tool",
                content=result.output,
                tool_call_id=tc.call_id,
            )
            conv_logger.log_message(tool_msg)
            all_messages.append(tool_msg)

            # Append tool result in OpenAI format
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.call_id,
                    "content": result.output,
                }
            )

            if tool_call_count >= config.max_tool_calls:
                logger.warning(
                    "Hit MAX_TOOL_CALLS (%d). Stopping.", config.max_tool_calls
                )
                status = RunStatus.INCOMPLETE
                break

    return ConversationRecord(
        messages=all_messages,
        status=status,
        tool_call_count=tool_call_count,
        declared_completion=declared_completion,
    )


def _declares_completion(text: str, phrases: list[str]) -> bool:
    """Check if the assistant's text contains a completion declaration."""
    text_lower = text.lower()
    return any(phrase.lower() in text_lower for phrase in phrases)


def _to_json_str(obj: dict) -> str:
    """Convert a dict to a JSON string for the OpenAI API."""
    import json

    return json.dumps(obj)
