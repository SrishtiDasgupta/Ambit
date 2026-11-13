"""Workflow-authored commands; the caller cannot select its execution environment."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class WorkflowCommandRequest:
    argv: tuple[str, ...]
    cwd: str
    stdin: bytes
    timeout_seconds: int

    def __post_init__(self) -> None:
        if (not isinstance(self.argv, tuple) or not 1 <= len(self.argv) <= 256
                or any(not isinstance(arg, str) or '\0' in arg for arg in self.argv)
                or not self.argv[0].startswith('/')
                or sum(len(arg.encode('utf-8')) + 1 for arg in self.argv) > 65536):
            raise ValueError('command argv is invalid')
        if (not isinstance(self.cwd, str) or '\0' in self.cwd
                or PurePosixPath(self.cwd).as_posix() != self.cwd
                or '..' in PurePosixPath(self.cwd).parts
                or not any(self.cwd == root or self.cwd.startswith(root + '/')
                           for root in ('/work', '/scratch'))):
            raise ValueError('command working directory is invalid')
        if not isinstance(self.stdin, bytes) or len(self.stdin) > 65536:
            raise ValueError('command stdin is invalid')
        if type(self.timeout_seconds) is not int or not 1 <= self.timeout_seconds <= 86400:
            raise ValueError('command timeout is invalid')

    def as_document(self) -> dict[str, object]:
        return {'argv': list(self.argv), 'cwd': self.cwd,
                'stdin_base64': base64.b64encode(self.stdin).decode('ascii'),
                'timeout_seconds': self.timeout_seconds}

    @classmethod
    def from_document(cls, value: object) -> WorkflowCommandRequest:
        if (not isinstance(value, dict)
                or set(value) != {'argv', 'cwd', 'stdin_base64', 'timeout_seconds'}
                or not isinstance(value['argv'], list)
                or not isinstance(value['stdin_base64'], str)):
            raise ValueError('command request field set is invalid')
        try:
            stdin = base64.b64decode(value['stdin_base64'], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError('command stdin is invalid') from exc
        if base64.b64encode(stdin).decode('ascii') != value['stdin_base64']:
            raise ValueError('command stdin is noncanonical')
        return cls(tuple(value['argv']), value['cwd'], stdin, value['timeout_seconds'])


def command_document(value: WorkflowCommandRequest | None) -> dict[str, object] | None:
    return None if value is None else value.as_document()


def decode_command(value: object) -> WorkflowCommandRequest | None:
    return None if value is None else WorkflowCommandRequest.from_document(value)
