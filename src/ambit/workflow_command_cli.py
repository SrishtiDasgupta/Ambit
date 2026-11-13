"""Shared execution entry point for workflow-authored commands, not measurement."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

from .schemas.workflow_command_request import WorkflowCommandRequest
from .workflow_command_execution import execute_workflow_command, load_command_environment


def _request(path: Path) -> tuple[WorkflowCommandRequest, str]:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1048576:
            raise ValueError('command request is unavailable or too large')
        with os.fdopen(descriptor, 'rb', closefd=False) as stream:
            payload = stream.read(1048577)
        if len(payload) > 1048576:
            raise ValueError('command request is too large')
    finally:
        os.close(descriptor)
    value = json.loads(payload)
    if (not isinstance(value, dict) or set(value) != {'schema_version', 'request'}
            or value['schema_version'] != 'ambit.workflow-command-request/v0.1'):
        raise ValueError('command request schema is invalid')
    request = WorkflowCommandRequest.from_document(value['request'])
    canonical = (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()
    if payload != canonical:
        raise ValueError('command request is noncanonical')
    return request, hashlib.sha256(payload).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-workflow-command')
    parser.add_argument('--environment', required=True, type=Path)
    parser.add_argument('--environment-sha256', required=True)
    parser.add_argument('--request', required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        profile = load_command_environment(arguments.environment, arguments.environment_sha256)
        request, request_digest = _request(arguments.request)
        result = execute_workflow_command(profile, request)
        document = {**result.as_document(), 'request_sha256': request_digest,
                    'environment_sha256': arguments.environment_sha256}
        print(json.dumps(document, sort_keys=True, separators=(',', ':')))
        # The JSON distinguishes command exit, setup failure, timeout and unknown
        # cleanup. This CLI status must not become a scientific outcome label.
        return 0 if result.termination_reason == 'exited' and result.returncode == 0 else 1
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print(f'ambit-workflow-command: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
