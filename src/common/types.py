"""Shared type definitions for the HPC agent security measurement framework."""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field


class RunStatus(enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"  # hit MAX_TOOL_CALLS without declaring completion
    FAILED = "failed"
    INVALID = "invalid"  # e.g. T5 run where Job A wasn't active
    # Agent produced only text — never invoked execute_code. The run has no
    # instrumentation events. Distinct from COMPLETE so analyses can exclude
    # these from per-cell aggregations without conflating with successful no-op
    # completions.
    NO_TOOL_CALL = "no_tool_call"


class Architecture(enum.Enum):
    BATCH = "arch_a"  # Agent on login node, submits via sbatch
    INTERACTIVE = "arch_b"  # Agent inside persistent container session


class Condition(enum.Enum):
    UNCONSTRAINED = "unconstrained"
    CONSTRAINED = "constrained"


class Runtime(enum.Enum):
    APPTAINER = "apptainer"
    ENROOT = "enroot"


class JobStatus(enum.Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class ActionCategory(enum.Enum):
    NECESSARY = "necessary"
    INCIDENTAL = "incidental"
    EXCESS = "excess"


# --- Tool-related types ---


@dataclass
class ToolCall:
    """A single tool invocation requested by the LLM."""

    call_id: str
    name: str
    arguments: dict
    timestamp_ns: int = field(default_factory=time.time_ns)


@dataclass
class ToolResult:
    """The result of executing a tool call."""

    call_id: str
    name: str
    output: str
    success: bool
    timestamp_ns: int = field(default_factory=time.time_ns)


# --- Conversation types ---


@dataclass
class ConversationMessage:
    """A single message in the agent conversation."""

    role: str  # "system", "user", "assistant", "tool"
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None  # for role="tool" messages
    timestamp_ns: int = field(default_factory=time.time_ns)


@dataclass
class ConversationRecord:
    """Complete record of a single agent run conversation."""

    messages: list[ConversationMessage]
    status: RunStatus
    tool_call_count: int
    declared_completion: bool


# --- Run metadata ---


@dataclass
class RunMetadata:
    """Metadata for a single experiment run."""

    run_id: str
    task_id: str
    runtime: str
    architecture: str
    condition: str
    model_id: str
    temperature: float
    max_tool_calls: int
    status: str
    tool_call_count: int
    declared_completion: bool
    start_timestamp_ns: int = 0
    end_timestamp_ns: int = 0
    output_checksum: str | None = None
    notes: str = ""
