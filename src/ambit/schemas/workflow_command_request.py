"""Workflow-authored commands; the caller cannot select its execution environment."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from pathlib import PurePosixPath

from .workflow_input_error import WorkflowInputError, require_fields


_COMMAND_DIRECTORIES = ("/work", "/scratch")
_MAX_TIMEOUT_SECONDS = 86400


def validate_command_argv(
    argv: tuple[str, ...], *, field: str = "argv", executable_field: str | None = None,
) -> None:
    """Validate argv for both local commands and worker applications."""
    if not isinstance(argv, tuple) or not 1 <= len(argv) <= 256:
        raise WorkflowInputError("Provide one executable and at most 255 arguments.", field)
    for index, argument in enumerate(argv):
        location = ((field, index) if executable_field is None else
                    (executable_field,) if index == 0 else (field, index - 1))
        if not isinstance(argument, str) or '\0' in argument:
            raise WorkflowInputError("Provide a string without a NUL character.", *location)
    if not argv[0].startswith("/"):
        location = (field, 0) if executable_field is None else (executable_field,)
        raise WorkflowInputError("Use an absolute executable path.", *location)
    if sum(len(arg.encode("utf-8")) + 1 for arg in argv) > 65536:
        raise WorkflowInputError("Keep the executable and arguments within 65536 bytes in total.", field)


@dataclass(frozen=True)
class WorkflowCommandRequest:
    argv: tuple[str, ...]
    cwd: str
    stdin: bytes
    timeout_seconds: int

    def __post_init__(self) -> None:
        validate_command_argv(self.argv)
        if (not isinstance(self.cwd, str) or '\0' in self.cwd
                or PurePosixPath(self.cwd).as_posix() != self.cwd
                or '..' in PurePosixPath(self.cwd).parts
                or not any(self.cwd == root or self.cwd.startswith(root + '/')
                           for root in _COMMAND_DIRECTORIES)):
            raise WorkflowInputError(
                f"Use a canonical directory within {' or '.join(_COMMAND_DIRECTORIES)}.", "cwd")
        if not isinstance(self.stdin, bytes) or len(self.stdin) > 65536:
            raise WorkflowInputError("Provide at most 65536 bytes of command input.", "stdin_base64")
        if type(self.timeout_seconds) is not int or not 1 <= self.timeout_seconds <= _MAX_TIMEOUT_SECONDS:
            raise WorkflowInputError(
                f"Provide an integer timeout from 1 to {_MAX_TIMEOUT_SECONDS} seconds.", "timeout_seconds")

    def as_document(self) -> dict[str, object]:
        return {'argv': list(self.argv), 'cwd': self.cwd,
                'stdin_base64': base64.b64encode(self.stdin).decode('ascii'),
                'timeout_seconds': self.timeout_seconds}

    @classmethod
    def from_document(cls, value: object) -> WorkflowCommandRequest:
        fields = require_fields(value, {"argv", "cwd", "stdin_base64", "timeout_seconds"})
        argv = fields["argv"]
        encoded = fields["stdin_base64"]
        if not isinstance(argv, list):
            raise WorkflowInputError("Provide an array of strings.", "argv")
        if not isinstance(encoded, str):
            raise WorkflowInputError("Provide command input as a base64 string.", "stdin_base64")
        try:
            stdin = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise WorkflowInputError("Provide valid base64 command input.", "stdin_base64") from exc
        if base64.b64encode(stdin).decode('ascii') != encoded:
            raise WorkflowInputError("Use canonical base64 encoding.", "stdin_base64")
        return cls(tuple(argv), fields["cwd"], stdin, fields["timeout_seconds"])


def command_document(value: WorkflowCommandRequest | None) -> dict[str, object] | None:
    return None if value is None else value.as_document()


def decode_command(value: object) -> WorkflowCommandRequest | None:
    return None if value is None else WorkflowCommandRequest.from_document(value)
