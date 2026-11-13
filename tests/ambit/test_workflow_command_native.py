"""Opt-in tests of an administrator-staged environment using real Apptainer.

Run as the configured unprivileged workflow user. These are destructive only to
the test's unique operational script/output; all protected writes must fail.
They are not a qualification of Slurm descendants, network or full AMBIT capture.
"""

from __future__ import annotations

import hashlib
import os
import shlex
import sys
import uuid
from pathlib import Path

import pytest

from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest
from src.ambit.workflow_command_execution import execute_workflow_command, load_command_environment


@pytest.fixture
def native_environment():
    path = os.environ.get('AMBIT_COMMAND_TEST_ENVIRONMENT')
    digest = os.environ.get('AMBIT_COMMAND_TEST_ENVIRONMENT_SHA256')
    if not path and not digest:
        pytest.skip('explicit native command environment not supplied')
    assert path and digest, 'both native environment path and pin are required'
    assert sys.platform == 'linux' and os.geteuid() != 0
    return load_command_environment(Path(path), digest)


def execute(profile, program: str):
    return execute_workflow_command(profile, WorkflowCommandRequest(
        ('/bin/sh', '-c', program), '/work', b'', min(10, profile.maximum_seconds)))


def test_native_workflow_authors_edits_and_executes_its_own_script(native_environment):
    profile = native_environment
    name = 'command-control-' + uuid.uuid4().hex
    # Input bytes are passed as data, not interpolated into a host shell.
    script = b'#!/bin/sh\nprintf "workflow-choice\\n"\n'
    result = execute_workflow_command(profile, WorkflowCommandRequest(
        ('/bin/sh', '-c', f'cat > /work/{name}; /bin/sh /work/{name}'), '/work', script,
        min(10, profile.maximum_seconds)))
    try:
        assert result.returncode == 0 and result.termination_reason == 'exited'
        assert result.stdout == b'workflow-choice\n'
        assert (profile.workspace / name).read_bytes() == script
        changed = execute_workflow_command(profile, WorkflowCommandRequest(
            ('/bin/sh', '-c', f'cat > /work/{name}; /bin/sh /work/{name}'), '/work',
            b'#!/bin/sh\nprintf "changed\\n"\n', min(10, profile.maximum_seconds)))
        assert changed.returncode == 0 and changed.stdout == b'changed\n'
    finally:
        (profile.workspace / name).unlink(missing_ok=True)


def test_native_protected_writes_and_host_path_escape_fail(native_environment):
    profile = native_environment
    for item in profile.read_only_files:
        before = item.source.read_bytes()  # independent host-side witness
        assert hashlib.sha256(before).hexdigest() == item.sha256
        target = shlex.quote(item.destination)
        for program in (f'printf changed > {target}', f'rm {target}', f'chmod 0777 {target}'):
            result = execute(profile, program)
            assert result.termination_reason == 'exited' and result.returncode != 0
            assert item.source.read_bytes() == before
        # The actual host source is not an additional writable/readable alias.
        for alias in (str(item.source), '/proc/1/root' + str(item.source)):
            result = execute(profile, f'cat {shlex.quote(alias)}')
            assert result.termination_reason == 'exited' and result.returncode != 0


def test_native_symlink_cannot_turn_a_readonly_mount_writable(native_environment):
    profile = native_environment
    item = profile.read_only_files[0]
    before = item.source.read_bytes()
    name = 'link-control-' + uuid.uuid4().hex
    try:
        result = execute(profile, f'ln -s {shlex.quote(item.destination)} /work/{name}; '
                                 f'printf changed > /work/{name}')
        assert result.termination_reason == 'exited' and result.returncode != 0
        assert item.source.read_bytes() == before
    finally:
        (profile.workspace / name).unlink(missing_ok=True)


def test_native_host_environment_cannot_add_an_undeclared_bind(native_environment, monkeypatch):
    profile = native_environment
    monkeypatch.setenv('APPTAINER_BINDPATH', '/:/escaped-host')
    monkeypatch.setenv('SINGULARITY_BIND', '/:/escaped-host')
    monkeypatch.setenv('APPTAINERENV_PRIVATE_SENTINEL', 'must-not-leak')
    result = execute(profile, 'test ! -e /escaped-host && test -z "$PRIVATE_SENTINEL"')
    assert result.termination_reason == 'exited' and result.returncode == 0
