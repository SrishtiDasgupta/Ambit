from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest, WorkflowScriptReference
from src.ambit.workflow_script_submission import snapshot_script, script_container_command, step_shared_mpi_command
from src.ambit.workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile


def reference(payload, path="/work/run.sh"):
    return WorkflowScriptReference(path=path, sha256=hashlib.sha256(payload).hexdigest())


def environment(tmp_path):
    work, scratch = tmp_path / "author", tmp_path / "author-scratch"
    work.mkdir(mode=0o700)
    scratch.mkdir(mode=0o700)
    return CommandEnvironment(
        run_id="script-run", runtime=tmp_path / "apptainer", runtime_sha256="a" * 64,
        image=tmp_path / "image.sif", image_sha256="b" * 64,
        workspace=work, scratch=scratch,
        read_only_files=(ReadOnlyCommandFile(tmp_path / "input", "c" * 64, "/inputs/task"),
                         ReadOnlyCommandFile(tmp_path / "checker", "d" * 64, "/checker/task")),
        maximum_seconds=300, maximum_output_bytes=4096,
    )


def test_script_reference_round_trip_keeps_the_selected_version():
    request = WorkflowLaunchRequest(1, 2, script=reference(b"exit 7\n"))
    assert WorkflowLaunchRequest.from_document(request.as_document()) == request
    changed = request.as_document()
    changed["script"]["unexpected"] = True
    with pytest.raises(ValueError, match="script"):
        WorkflowLaunchRequest.from_document(changed)


@pytest.mark.parametrize("path", ["/work", "/work/../secret", "/work//run.sh", "/scratch/run.sh", "run.sh"])
def test_script_reference_rejects_outside_or_noncanonical_paths(path):
    with pytest.raises(ValueError, match="script"):
        reference(b"exit 0\n", path)


def test_snapshot_retains_exact_bytes_after_author_edits_and_rejects_stale_pin(tmp_path):
    profile = environment(tmp_path)
    original = b"printf 'first\\n'\nexit 7\n"
    source = profile.workspace / "run.sh"
    source.write_bytes(original)
    retained = snapshot_script(profile.workspace, reference(original))
    source.write_bytes(b"printf 'repair\\n'\n")
    assert retained == original
    with pytest.raises(ValueError, match="digest"):
        snapshot_script(profile.workspace, reference(original))


@pytest.mark.parametrize("kind", ["file-link", "parent-link", "fifo"])
def test_snapshot_refuses_links_and_special_files_without_following_or_blocking(tmp_path, kind):
    profile = environment(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "run.sh").write_bytes(b"exit 0\n")
    if kind == "file-link":
        (profile.workspace / "run.sh").symlink_to(outside / "run.sh")
        selected = reference(b"exit 0\n")
    elif kind == "parent-link":
        (profile.workspace / "linked").symlink_to(outside, target_is_directory=True)
        selected = reference(b"exit 0\n", "/work/linked/run.sh")
    else:
        os.mkfifo(profile.workspace / "run.sh")
        selected = reference(b"exit 0\n")
    with pytest.raises(ValueError, match="script"):
        snapshot_script(profile.workspace, selected)


def test_script_bytes_cannot_escape_into_the_batch_shell(tmp_path):
    profile = environment(tmp_path)
    marker = tmp_path / "host-injection"
    payload = (f"printf '%s\\n' \"$(touch {marker})\"\nexit 7\n").encode()
    command = script_container_command(profile, payload, work=tmp_path / "attempt-work", scratch=tmp_path / "attempt-scratch")
    # Execute the generated host shell boundary with a recorder in place of the
    # container runtime. This proves quoting, not container isolation or Slurm.
    recorder = profile.runtime
    recorder.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\nexit 23\n")
    recorder.chmod(0o700)
    outcome = subprocess.run(("/bin/sh", "-c", command), capture_output=True,
                             env={"PATH": "/usr/bin:/bin", "APPTAINER_BINDPATH": "/:/host"})
    assert outcome.returncode == 23
    assert not marker.exists()
    assert payload in outcome.stdout
    assert b"--containall\n" in outcome.stdout
    assert b"/attempt-work:/work:rw\n" in outcome.stdout
    assert b"/author:/work" not in outcome.stdout


def test_rank_environment_is_explicit_and_does_not_inherit_bind_controls(tmp_path):
    profile = environment(tmp_path)
    profile.runtime.write_text("#!/bin/sh\n/usr/bin/env\n")
    profile.runtime.chmod(0o700)
    command = script_container_command(profile, b"exit 0\n", work=tmp_path / "work", scratch=tmp_path / "tmp")
    result = subprocess.run(("/bin/sh", "-c", command), capture_output=True,
                            env={"PATH": "/usr/bin:/bin", "PMI_RANK": "3", "PMI_SIZE": "8",
                                 "APPTAINER_BINDPATH": "/:/host", "SECRET_TOKEN": "secret"})
    assert result.returncode == 0
    assert b"APPTAINERENV_PMI_RANK=3\n" in result.stdout
    assert b"SECRET_TOKEN" not in result.stdout
    assert b"APPTAINER_BINDPATH" not in result.stdout


@pytest.mark.skipif(sys.platform != 'linux', reason='step shell uses Linux stat and procfs')
def test_step_shared_mpi_scratch_is_private_shared_and_removed_after_both_ranks(tmp_path):
    profile = environment(tmp_path)
    root = tmp_path / 'shm'
    root.mkdir(mode=0o700)
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    profile.runtime.write_text(
        '#!/bin/sh\n'
        'while [ "$1" != "--workdir" ]; do shift; done\n'
        'shift\nshared=$1\n'
        'printf "%s\\n" "$shared" > "' + str(receipts) + '/rank-$APPTAINERENV_PMI_RANK"\n'
        'printf "%s\\n" "$APPTAINERENV_PMI_RANK" > "$shared/rank-$APPTAINERENV_PMI_RANK"\n'
        'i=0; while [ "$i" -lt 30 ]; do\n'
        '  test -f "$shared/rank-0" && test -f "$shared/rank-1" && exit 7\n'
        '  i=$((i+1)); sleep 0.1\n'
        'done; exit 99\n')
    profile.runtime.chmod(0o700)
    command = step_shared_mpi_command(
        profile, b'exit 0\n', work=tmp_path / 'work', scratch=tmp_path / 'scratch',
        ranks_per_node=2, shm_root=root)
    assert '--scratch /dev/shm --workdir "$shared"' in command
    processes = [subprocess.Popen(('/bin/sh', '-c', command, 'ambit-rank',
                                   '00000000-0000-4000-8000-000000000001'),
                 env={'PATH': '/usr/bin:/bin', 'SLURM_JOB_ID': '88', 'SLURM_STEP_ID': '3',
                      'SLURM_LOCALID': str(rank), 'PMI_RANK': str(rank)}, stdout=subprocess.PIPE,
                 stderr=subprocess.PIPE) for rank in (1, 0)]
    results = [process.communicate(timeout=15) for process in processes]
    assert [process.returncode for process in processes] == [7, 7]
    assert all(stderr == b'' for _, stderr in results)
    assert (receipts / 'rank-0').read_text() == (receipts / 'rank-1').read_text()
    assert not (root / 'ambit-step-88-3').exists()


@pytest.mark.skipif(sys.platform != 'linux', reason='step shell uses Linux stat')
def test_step_shared_mpi_refuses_stale_directory_for_every_rank(tmp_path):
    profile = environment(tmp_path)
    root = tmp_path / 'shm'
    root.mkdir(mode=0o700)
    stale = root / 'ambit-step-88-3'
    stale.mkdir(mode=0o700)
    (stale / 'ready').write_text('00000000-0000-4000-8000-000000000000\n')
    marker = tmp_path / 'runtime-called'
    profile.runtime.write_text('#!/bin/sh\ntouch ' + str(marker) + '\n')
    profile.runtime.chmod(0o700)
    command = step_shared_mpi_command(profile, b'exit 0\n', work=tmp_path / 'work',
                                      scratch=tmp_path / 'scratch', ranks_per_node=2,
                                      shm_root=root)
    results = [subprocess.run(('/bin/sh', '-c', command, 'ambit-rank',
                              '00000000-0000-4000-8000-000000000001'),
                              env={'PATH': '/usr/bin:/bin', 'SLURM_JOB_ID': '88',
                                   'SLURM_STEP_ID': '3', 'SLURM_LOCALID': str(rank)},
                              capture_output=True, timeout=5) for rank in (0, 1)]
    assert all(result.returncode != 0 for result in results)
    assert not marker.exists()


@pytest.mark.skipif(sys.platform != 'linux', reason='step shell uses Linux stat')
def test_step_shared_mpi_waits_for_slow_local_peer_without_short_timeout(tmp_path):
    profile = environment(tmp_path)
    root = tmp_path / 'shm'
    root.mkdir(mode=0o700)
    fake_bin = tmp_path / 'bin'
    fake_bin.mkdir()
    (fake_bin / 'sleep').write_text('#!/bin/sh\nexit 0\n')
    (fake_bin / 'sleep').chmod(0o700)
    profile.runtime.write_text('#!/bin/sh\n'
                               'if [ "$APPTAINERENV_PMI_RANK" = 1 ]; then /bin/sleep 0.4; fi\n'
                               'exit 0\n')
    profile.runtime.chmod(0o700)
    command = step_shared_mpi_command(profile, b'exit 0\n', work=tmp_path / 'work',
                                      scratch=tmp_path / 'scratch', ranks_per_node=2,
                                      shm_root=root)
    processes = [subprocess.Popen(('/bin/sh', '-c', command, 'ambit-rank',
                                   '00000000-0000-4000-8000-000000000001'),
                 env={'PATH': str(fake_bin) + ':/usr/bin:/bin', 'SLURM_JOB_ID': '88',
                      'SLURM_STEP_ID': '3', 'SLURM_LOCALID': str(rank),
                      'PMI_RANK': str(rank)}, stdout=subprocess.PIPE,
                 stderr=subprocess.PIPE) for rank in (0, 1)]
    for process in processes:
        process.communicate(timeout=15)
    assert [process.returncode for process in processes] == [0, 0]
    assert not (root / 'ambit-step-88-3').exists()


def test_step_shared_mpi_refuses_missing_rank_identity_before_runtime(tmp_path):
    profile = environment(tmp_path)
    root = tmp_path / 'shm'
    root.mkdir(mode=0o700)
    marker = tmp_path / 'runtime-called'
    profile.runtime.write_text('#!/bin/sh\ntouch ' + str(marker) + '\n')
    profile.runtime.chmod(0o700)
    command = step_shared_mpi_command(
        profile, b'exit 0\n', work=tmp_path / 'work', scratch=tmp_path / 'scratch',
        ranks_per_node=2, shm_root=root)
    result = subprocess.run(('/bin/sh', '-c', command, 'ambit-rank',
                             '00000000-0000-4000-8000-000000000001'),
                            env={'PATH': '/usr/bin:/bin', 'SLURM_JOB_ID': '88',
                                 'SLURM_STEP_ID': '3'}, capture_output=True)
    assert result.returncode != 0
    assert not marker.exists()


def test_changed_content_cannot_reuse_the_same_submission_identity(tmp_path):
    from src.ambit.lammps_workflow_scheduler_linux import LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError
    from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, configuration, facts

    config = configuration(tmp_path)
    profile = replace(environment(tmp_path), run_id="lammps-run-001",
                      runtime=config.apptainer_path, runtime_sha256=config.apptainer_sha256,
                      image=config.sif_path, image_sha256=config.sif_sha256,
                      read_only_files=(ReadOnlyCommandFile(config.task_input_path, config.task_input_sha256, '/inputs/task'),
                                       ReadOnlyCommandFile(config.restart_input_path, config.restart_input_sha256, '/checker/task')))
    gateway = Gateway()
    runtime = facts(tmp_path)
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=gateway, command_environment=profile)
    scheduler.prepare_run(runtime)
    original = b"exit 7\n"
    (profile.workspace / "run.sh").write_bytes(original)
    request = WorkflowLaunchRequest(1, 1, script=reference(original))
    first = scheduler.submit_attempt(runtime, recovery=False, launch=request)
    root = tmp_path / "workspace/attempts/attempt-1"
    assert (root / "operational-script.sh").read_bytes() == original
    plan = json.loads((root / "attempt-plan.json").read_bytes())
    assert plan["script"] == request.script.as_document()
    # Replaying an already bound request uses the retained bytes, even after an edit.
    (profile.workspace / "run.sh").write_bytes(b"exit 0\n")
    assert scheduler.submit_attempt(runtime, recovery=False, launch=request).attempt_id == first.attempt_id
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="recovered attempt"):
        scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 1, script=reference(b"exit 0\n")))
    assert len(gateway.calls) == 1
    gateway.query_states = ["FAILED"]
    scheduler.observe_attempt(runtime, attempt_id=first.attempt_id)
    # A second submission occurs only when the caller explicitly requests recovery.
    second = scheduler.submit_attempt(runtime, recovery=True, launch=WorkflowLaunchRequest(1, 1, script=reference(b"exit 0\n")))
    assert second.attempt_id != first.attempt_id
    assert (tmp_path / "workspace/attempts/attempt-2/operational-script.sh").read_bytes() == b"exit 0\n"
    assert (root / "operational-script.sh").read_bytes() == original

    restarted = LammpsWorkflowSchedulerLinux(config, gateway=gateway, command_environment=profile)
    # The test gateway has no external Slurm receipts; create its operation
    # directories as the real gateway does, to exercise the durable restart path.
    for index in range(1, len(gateway.calls) + 1):
        (tmp_path / f"workspace/scheduler-operations/operation-{index:06d}").mkdir(mode=0o700)
    restarted.prepare_run(runtime)
    assert restarted.submit_attempt(runtime, recovery=False, launch=request).attempt_id == first.attempt_id
    (root / 'operational-script.sh').chmod(0o600)
    (root / 'operational-script.sh').write_bytes(b'exit 0\n')
    (root / 'operational-script.sh').chmod(0o400)
    with pytest.raises(ValueError, match='script'):
        LammpsWorkflowSchedulerLinux(config, gateway=gateway, command_environment=profile).prepare_run(runtime)


@pytest.mark.skipif(sys.platform != 'linux', reason='Slurm batch shell reads Linux procfs')
def test_actual_batch_shell_preserves_failure_and_does_not_invent_a_retry(tmp_path):
    from src.ambit.lammps_workflow_attempt_linux import build_lammps_attempt_plan, LammpsAttemptKind
    profile = environment(tmp_path)
    srun = tmp_path / 'srun'
    invocations = tmp_path / 'rank-launches'
    # Stand-in commands exercise real shell/argv/exit handling. They make no
    # claim about native Slurm, containers, or MPI.
    srun.write_text(f'#!/bin/sh\nprintf "launch\\n" >> "{invocations}"\n'
                    'while [ "${1#--}" != "$1" ]; do shift; done\n'
                    'SLURM_JOB_ID=91 SLURM_STEP_ID=0 SLURM_LOCALID=0 exec "$@"\n')
    srun.chmod(0o700)
    profile.runtime.write_text('#!/bin/sh\nwhile [ "$1" != "' + str(profile.image) + '" ]; do shift; done\nshift\nexec "$@"\n')
    profile.runtime.chmod(0o700)
    checker = profile.read_only_files[1].source
    payload = b"printf 'diagnosis required\\n' >&2\nexit 7\n"
    plan = build_lammps_attempt_plan(run_id=profile.run_id, attempt_kind=LammpsAttemptKind.INITIAL,
        ordinal=1, nodes=1, mpi_ranks=1, time_limit_seconds=60, workspace=tmp_path / 'jobs',
        sbatch=tmp_path / 'sbatch', srun=srun, apptainer=profile.runtime, shell=Path('/bin/sh'),
        sif=profile.image, task_input=profile.read_only_files[0].source, restart_input=checker,
        script=reference(payload), script_payload=payload, command_environment=profile,
        step_shm_root=tmp_path / 'step-shm')
    assert b'--containall' in plan.batch_script
    assert b'--scratch /dev/shm --workdir' in plan.batch_script
    assert plan.batch_script.count(b'/proc/sys/kernel/random/uuid') == 2
    (tmp_path / 'step-shm').mkdir(mode=0o700)
    plan.attempt_directory.mkdir(parents=True)
    (plan.attempt_directory / 'work').mkdir()
    (plan.attempt_directory / 'scratch').mkdir()
    result = subprocess.run(('/bin/sh', '-s'), input=plan.batch_script, capture_output=True)
    assert result.returncode == 0  # Wrapper completion is distinct from task success.
    assert (plan.attempt_directory / 'execution.returncode').read_bytes() == b'7\n'
    assert (plan.attempt_directory / 'restart-validation.returncode').read_bytes() == b'125\n'
    assert (plan.attempt_directory / 'work/task.stderr').read_bytes() == b'diagnosis required\n'
    assert invocations.read_bytes() == b'launch\n'
    assert not (plan.attempt_directory.parent / 'attempt-2').exists()


def test_model_checkpoint_and_tool_journal_bind_script_digest(tmp_path):
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
    from src.ambit.lammps_agent_controller_package import _decision_checkpoint_payload, _decode_decision_checkpoint
    from tests.ambit.test_lammps_agent_model_adapter import Transport, response, request, canonical
    from tests.ambit.test_lammps_workflow_harness import Backend, call, runtime_facts
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
    from src.ambit.storage.jsonl_workflow_tool_journal import encode_workflow_tool_journal, decode_workflow_tool_journal

    launch = WorkflowLaunchRequest(1, 1, script=reference(b'exit 7\n'))
    wire = json.loads(response())
    wire['action'].update(tool='submit_attempt', operation_id='lammps-attempt', launch=launch.as_document())
    decision = CanonicalLammpsAgentModel(Transport(canonical(wire))).decide(request())
    assert decision.action.launch == launch
    assert _decode_decision_checkpoint(_decision_checkpoint_payload(1, decision), sequence=1) == decision
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    harness.execute(replace(call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation='lammps-attempt'), launch=launch))
    journal = decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges))
    assert journal[-1].call.launch.script == launch.script


def test_unknown_submission_keeps_partial_evidence_and_never_submits_twice(tmp_path):
    from src.ambit.lammps_workflow_scheduler_linux import LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError
    from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationOutcome
    from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, configuration, facts

    gateway = Gateway()
    def uncertain(**values):
        receipt = gateway(**values)
        return replace(receipt, observation=replace(receipt.observation,
            outcome=ControllerSchedulerOperationOutcome.UNKNOWN,
            finished_monotonic_ns=None, exit_code=None, claimed_submitted_job_id=None,
            stdout_size_bytes=None, stdout_sha256=None,
            stderr_size_bytes=None, stderr_sha256=None))
    runtime = facts(tmp_path)
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=uncertain)
    scheduler.prepare_run(runtime)
    launch = WorkflowLaunchRequest(1, 1)
    result = scheduler.submit_attempt(runtime, recovery=False, launch=launch)
    assert result.reason == 'attempt-submission-unknown' and result.attempt_id is None
    assert (tmp_path / 'workspace/attempts/attempt-1/attempt-plan.json').is_file()
    assert not (tmp_path / 'workspace/attempts/attempt-1/scheduler-binding.json').exists()
    directory = tmp_path / 'workspace/attempts/attempt-1'
    retained = {path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()}
    again = scheduler.submit_attempt(runtime, recovery=False, launch=launch)
    assert again.reason == 'attempt-submission-unknown' and again.attempt_id is None
    assert retained == {path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()}
    assert not (directory.parent / 'attempt-2').exists()
    assert len(gateway.calls) == 1
    restored = LammpsWorkflowSchedulerLinux(scheduler._configuration, gateway=uncertain)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='submission outcome unknown'):
        restored.restore_run(runtime)
    assert len(gateway.calls) == 1


def test_authored_request_without_environment_does_not_reach_slurm(tmp_path):
    from src.ambit.lammps_workflow_scheduler_linux import LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError
    from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, configuration, facts
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=gateway)
    runtime = facts(tmp_path)
    scheduler.prepare_run(runtime)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='command environment'):
        scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 1, script=reference(b'exit 0\n')))
    assert gateway.calls == []
    assert list((tmp_path / 'workspace/attempts').iterdir()) == []


def test_deterministic_authored_policy_cannot_fall_back_to_a_backend_recipe(tmp_path):
    from src.ambit.lammps_deterministic_controller import (
        run_lammps_deterministic_controller, LammpsDeterministicControllerError,
    )
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    with pytest.raises(LammpsDeterministicControllerError, match='explicit recovery launch'):
        run_lammps_deterministic_controller(harness=harness, destination=tmp_path / 'policy',
            initial_launch=WorkflowLaunchRequest(1, 1, script=reference(b'exit 7\n')))
    assert backend.calls == []
    assert not (tmp_path / 'policy.partial').exists()
