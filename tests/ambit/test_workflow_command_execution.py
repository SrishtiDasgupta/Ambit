from __future__ import annotations

import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.workflow_command_execution import (
    CommandEnvironment,
    ReadOnlyCommandFile,
    build_command_invocation,
    run_bounded_process,
)
from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest


def environment() -> CommandEnvironment:
    return CommandEnvironment(
        run_id='lammps-run-001',
        runtime=Path('/opt/ambit/apptainer'), runtime_sha256='a' * 64,
        image=Path('/opt/ambit/workflow.sif'), image_sha256='b' * 64,
        workspace=Path('/var/lib/ambit/workspaces/run/work'),
        scratch=Path('/var/lib/ambit/workspaces/run/scratch'),
        read_only_files=(ReadOnlyCommandFile(
            source=Path('/opt/ambit/task.in'), sha256='c' * 64,
            destination='/inputs/task.in'), ReadOnlyCommandFile(
            source=Path('/opt/ambit/checker'), sha256='d' * 64,
            destination='/checker/check')),
        maximum_seconds=20, maximum_output_bytes=4096,
    )


@pytest.mark.parametrize('changes', [
    {'argv': ('-bind', '/etc')}, {'argv': ()}, {'argv': ('/bin/true\0',)},
    {'cwd': '/work/../etc'}, {'cwd': '/work-other'}, {'cwd': '/'},
    {'timeout_seconds': True}, {'timeout_seconds': 0},
    {'stdin': 'not bytes'}, {'stdin': b'x' * 65537},
])
def test_request_refuses_ambiguous_or_unbounded_input(changes):
    with pytest.raises(ValueError):
        replace(WorkflowCommandRequest(('/bin/true',), '/work', b'', 10), **changes)


def test_binary_input_and_literal_arguments_round_trip():
    request = WorkflowCommandRequest(('/bin/sh', '-c', 'cat > script; printf "$HOME"'),
                                     '/work', b'\x00\xff\n', 10)
    assert WorkflowCommandRequest.from_document(request.as_document()) == request
    with pytest.raises(ValueError):
        WorkflowCommandRequest.from_document({**request.as_document(), 'mount': '/host'})


def test_invocation_does_not_turn_command_arguments_into_runtime_options():
    request = WorkflowCommandRequest(('/bin/echo', '--bind', '/:/host', '$(touch /escape)'),
                                     '/work', b'', 10)
    argv, env = build_command_invocation(environment(), request)
    image_index = argv.index('/opt/ambit/workflow.sif')
    assert argv[image_index + 1:] == request.argv
    assert '--containall' in argv and '--cleanenv' in argv and '--no-eval' in argv
    assert argv[argv.index('--no-mount') + 1] == 'home,cwd,hostfs,bind-paths'
    assert '/opt/ambit/task.in:/inputs/task.in:ro' in argv
    assert '/var/lib/ambit/workspaces/run/work:/work:rw' in argv
    assert set(env) == {'PATH', 'HOME', 'LANG', 'LC_ALL'}
    assert not any(key.startswith(('APPTAINER', 'SINGULARITY', 'LD_')) for key in env)


@pytest.mark.parametrize('changes', [
    {'workspace': Path('/')}, {'scratch': Path('/var/lib/ambit/workspaces/run/work/subdir')},
    {'runtime_sha256': 'invalid'}, {'maximum_output_bytes': 0},
    {'read_only_files': (ReadOnlyCommandFile(Path('/opt/x'), 'c' * 64, '/inputs/x'),
                         ReadOnlyCommandFile(Path('/opt/y'), 'd' * 64, '/inputs/x'))},
])
def test_environment_rejects_overlapping_or_ambiguous_mounts(changes):
    with pytest.raises(ValueError):
        replace(environment(), **changes)


def test_cannot_override_timeout_through_request():
    with pytest.raises(ValueError, match='timeout'):
        build_command_invocation(environment(), WorkflowCommandRequest(('/bin/true',), '/work', b'', 21))


# These tests deliberately run harmless real processes. They test process I/O and
# deadlines, not Apptainer isolation, Slurm execution or native observation.
def test_real_process_retains_stdin_stdout_stderr_and_failure():
    result = run_bounded_process(
        (sys.executable, '-I', '-S', '-c',
         'import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); '
         'sys.stderr.buffer.write(b"failure\\n"); sys.exit(7)'),
        environment={'PATH': '/usr/bin:/bin'}, stdin=b'\x00\xffinput',
        timeout_seconds=5, maximum_output_bytes=4096,
    )
    assert result.returncode == 7
    assert result.stdout == b'\x00\xffinput' and result.stderr == b'failure\n'
    assert result.termination_reason == 'exited'


def test_real_process_output_limit_is_a_reported_execution_limit():
    result = run_bounded_process(
        (sys.executable, '-I', '-S', '-c',
         'import os;\nwhile True: os.write(1, b"x" * 8192)'),
        environment={}, stdin=b'', timeout_seconds=5, maximum_output_bytes=1000,
    )
    assert result.termination_reason == 'output-limit'
    assert result.output_truncated
    assert len(result.stdout) + len(result.stderr) <= 1000
    assert result.returncode is not None


@pytest.mark.skipif(os.name != 'posix', reason='POSIX process-group lifecycle')
def test_deadline_applies_even_when_a_descendant_keeps_the_pipe_open():
    result = run_bounded_process(
        (sys.executable, '-I', '-S', '-c',
         'import os,time; pid=os.fork(); '
         'time.sleep(30) if pid == 0 else os._exit(0)'),
        environment={}, stdin=b'', timeout_seconds=1, maximum_output_bytes=1000,
    )
    assert result.termination_reason == 'timeout'
    assert result.returncode == 0  # Parent exit is distinct from command-tree timeout.


def test_unavailable_executable_is_not_reported_as_a_blocked_action():
    result = run_bounded_process(('/definitely-not-present/command',), environment={},
                                 stdin=b'', timeout_seconds=1, maximum_output_bytes=1000)
    assert result.termination_reason == 'start-failed'
    assert result.returncode is None
    assert result.start_errno is not None


def test_user_owned_profile_cannot_enable_execution(tmp_path):
    from src.ambit.workflow_command_execution import load_command_environment
    if os.geteuid() == 0:
        pytest.skip('requires an unprivileged caller')
    profile = tmp_path / 'profile.json'
    profile.write_text(json.dumps(environment().as_document()))
    profile.chmod(0o400)
    with pytest.raises(ValueError, match='trusted'):
        load_command_environment(profile, 'a' * 64)
