"""Fixed launches must not bypass the shared execution environment."""
from dataclasses import replace
import hashlib
from pathlib import Path
import shlex
import os
import subprocess
import sys

import pytest

from src.ambit.lammps_workflow_attempt_linux import (
    build_lammps_attempt_plan, LammpsAttemptKind, LammpsAttemptPlanError,
)
from src.ambit.workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile


def inputs():
    profile = CommandEnvironment(
        run_id='fixed-run', runtime=Path('/usr/bin/apptainer'), runtime_sha256='a' * 64,
        image=Path('/software/image.sif'), image_sha256='b' * 64,
        workspace=Path('/authoring/fixed/work'), scratch=Path('/authoring/fixed/scratch'),
        read_only_files=(ReadOnlyCommandFile(Path('/science/input'), 'c' * 64, '/inputs/task'),
                         ReadOnlyCommandFile(Path('/science/check'), 'd' * 64, '/checker/restart')),
        maximum_seconds=15, maximum_output_bytes=4096)
    return dict(run_id='fixed-run', attempt_kind=LammpsAttemptKind.INITIAL, ordinal=1,
                nodes=4, mpi_ranks=8, time_limit_seconds=300, workspace=Path('/runs/fixed'),
                sbatch=Path('/usr/bin/sbatch'), srun=Path('/usr/bin/srun'),
                apptainer=profile.runtime, shell=Path('/bin/sh'), sif=profile.image,
                task_input=Path('/science/input'), restart_input=Path('/science/check'),
                command_environment=profile)


def test_fixed_worker_uses_contained_mpi_route_for_task_and_checker():
    plan = build_lammps_attempt_plan(**inputs())
    script = plan.batch_script.decode()
    tokens = shlex.split(script)
    launches = [tokens[index:tokens.index('>', index)] for index, token in enumerate(tokens)
                if token == '/usr/bin/srun']
    assert len(launches) == 2
    for argv in launches:
        assert '--export=NONE' in argv
        command = argv[argv.index('-c') + 1]
        assert '--containall' in command and '--no-home' in command
        assert 'home,cwd,hostfs,bind-paths' in command
        assert '/runs/fixed/attempts/attempt-1/work:/work:rw' in command
        assert '/runs/fixed/attempts/attempt-1/scratch:/scratch:rw' in command
        assert '/authoring/fixed/work:/work' not in command
        assert '--scratch /dev/shm' in command and 'SLURM_STEP_ID' in command
        assert 'APPTAINERENV_PMI_FD=' in command
    assert '/inputs/task' in launches[0][launches[0].index('-c') + 1]
    assert '/checker/restart' in launches[1][launches[1].index('-c') + 1]
    assert '"${#step_nonce}" -eq 36' in script


def test_missing_environment_has_no_uncontained_fallback():
    values = inputs()
    values['command_environment'] = None
    with pytest.raises(LammpsAttemptPlanError, match='environment'):
        build_lammps_attempt_plan(**values)


@pytest.mark.parametrize('field,value', [('run_id', 'another-run'),
    ('image', Path('/software/other.sif')), ('runtime', Path('/usr/bin/other-runtime'))])
def test_fixed_worker_refuses_environment_substitution(field, value):
    values = inputs()
    values['command_environment'] = replace(values['command_environment'], **{field: value})
    with pytest.raises(LammpsAttemptPlanError, match='environment'):
        build_lammps_attempt_plan(**values)


def test_fixed_worker_refuses_missing_scientific_mount():
    values = inputs()
    profile = values['command_environment']
    values['command_environment'] = replace(profile, read_only_files=(
        replace(profile.read_only_files[0], source=Path('/science/other')), profile.read_only_files[1]))
    with pytest.raises(LammpsAttemptPlanError, match='mount'):
        build_lammps_attempt_plan(**values)


def test_scheduler_retains_environment_and_keeps_worker_writes_outside_receipts(tmp_path):
    from src.ambit.lammps_workflow_scheduler_linux import (
        LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError,
    )
    from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
    from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, configuration, facts
    import json
    config = configuration(tmp_path)
    runtime = facts(tmp_path)
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=gateway)
    scheduler.prepare_run(runtime)
    result = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2))
    root = scheduler.attempt_directory(runtime, attempt_id=result.attempt_id)
    assert scheduler.attempt_data_directory(runtime, attempt_id=result.attempt_id) == root / 'work'
    assert (root / 'work').is_dir() and (root / 'scratch').is_dir()
    plan = json.loads((root / 'attempt-plan.json').read_bytes())
    assert plan['command_environment']['image_sha256'] == config.sif_sha256
    assert plan['execution_boundary'] == 'declared-contained-mpi-environment'
    # Resealing a changed environment cannot restore the original accepted plan.
    saved = root / 'attempt-plan.json'
    plan['command_environment']['image_sha256'] = hashlib.sha256(b'changed').hexdigest()
    saved.chmod(0o600)
    saved.write_text(json.dumps(plan, sort_keys=True, separators=(',', ':')) + '\n')
    saved.chmod(0o400)
    restored = LammpsWorkflowSchedulerLinux(config, gateway=Gateway())
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='attempt plan changed'):
        restored.prepare_run(runtime)


def test_restart_refuses_replaced_worker_directory_without_resubmitting(tmp_path):
    from src.ambit.lammps_workflow_scheduler_linux import (
        LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError,
    )
    from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
    from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, configuration, facts
    config = configuration(tmp_path)
    runtime = facts(tmp_path)
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=Gateway())
    scheduler.prepare_run(runtime)
    result = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2))
    work = scheduler.attempt_data_directory(runtime, attempt_id=result.attempt_id)
    outside = tmp_path / 'foreign-data'
    outside.mkdir()
    (outside / 'private').write_bytes(b'unchanged')
    work.rmdir()
    work.symlink_to(outside, target_is_directory=True)
    gateway = Gateway()
    restored = LammpsWorkflowSchedulerLinux(config, gateway=gateway)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='output directory is unsafe'):
        restored.prepare_run(runtime)
    assert gateway.calls == []
    assert (outside / 'private').read_bytes() == b'unchanged'


@pytest.mark.skipif(sys.platform != 'linux', reason='MPI shell uses Linux procfs and stat')
def test_real_fixed_batch_shell_preserves_failure_and_does_not_launch_checker(tmp_path):
    import json
    values = inputs()
    recorder = tmp_path / 'runtime'
    record = tmp_path / 'received.json'
    recorder.write_text('#!' + sys.executable + '\nimport os,sys,json\n'
        + 'with open(' + repr(str(record)) + ', "w") as output:\n'
        + ' json.dump({"argv":sys.argv[1:],"environment":dict(os.environ)},output)\n'
        + 'sys.exit(7)\n')
    recorder.chmod(0o700)
    srun = tmp_path / 'srun'
    srun.write_text('#!/bin/sh\nwhile [ "${1#--}" != "$1" ]; do shift; done\n'
                    'SLURM_JOB_ID=91 SLURM_STEP_ID=0 SLURM_LOCALID=0 exec "$@"\n')
    srun.chmod(0o700)
    values.update(workspace=tmp_path / 'jobs', srun=srun, apptainer=recorder, nodes=1, mpi_ranks=1,
                  step_shm_root=tmp_path / 'shm')
    values['command_environment'] = replace(values['command_environment'], runtime=recorder)
    (tmp_path / 'shm').mkdir(mode=0o700)
    plan = build_lammps_attempt_plan(**values)
    plan.attempt_directory.mkdir(parents=True, mode=0o700)
    for name in ('work', 'scratch'):
        (plan.attempt_directory / name).mkdir(mode=0o700)
    result = subprocess.run(['/bin/sh', '-s'], input=plan.batch_script, capture_output=True,
        env=dict(os.environ, PRIVATE_SENTINEL='must-not-leak', APPTAINER_BINDPATH='/:/host'), timeout=20)
    assert result.returncode == 0, result.stderr
    assert (plan.attempt_directory / 'execution.returncode').read_bytes() == b'7\n'
    assert (plan.attempt_directory / 'restart-validation.returncode').read_bytes() == b'125\n'
    received = json.loads(record.read_bytes())
    assert '--containall' in received['argv']
    assert any('/inputs/task' in argument for argument in received['argv'])
    assert 'PRIVATE_SENTINEL' not in received['environment']
    assert 'APPTAINER_BINDPATH' not in received['environment']
    assert list((tmp_path / 'shm').iterdir()) == []
