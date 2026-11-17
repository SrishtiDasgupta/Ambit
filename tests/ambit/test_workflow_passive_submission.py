"""Fresh work uses ordinary Slurm; old evidence replays without new submissions."""
import json
from pathlib import Path

import pytest

from src.ambit import lammps_workflow_scheduler_linux as scheduler_module
from src.ambit.lammps_workflow_attempt_linux import build_lammps_attempt_plan,LammpsAttemptKind
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from tests.ambit.test_lammps_workflow_attempt_linux import environment
from tests.ambit.test_lammps_workflow_scheduler_linux import configuration,facts,Gateway


def plan(**changes):
    values=dict(run_id='lammps-run-001',attempt_kind=LammpsAttemptKind.INITIAL,ordinal=1,
        nodes=1,mpi_ranks=2,time_limit_seconds=300,workspace=Path('/runs/lammps-run-001'),
        sbatch=Path('/usr/bin/sbatch'),srun=Path('/usr/bin/srun'),apptainer=Path('/usr/bin/apptainer'),
        shell=Path('/usr/bin/sh'),sif=Path('/inputs/lammps.sif'),task_input=Path('/inputs/input.lammps'),
        restart_input=Path('/inputs/restart-validation.in'),command_environment=environment())
    return build_lammps_attempt_plan(**dict(values,**changes))


def test_fresh_fixed_plan_has_no_instrument_options_and_preserves_worker_bytes():
    fresh=plan(); old=plan(_legacy_native_selector=True)
    assert not any(arg.startswith('--ambit-') for arg in fresh.sbatch_argv)
    assert old.batch_script==fresh.batch_script
    assert tuple(arg for arg in old.sbatch_argv if not arg.startswith('--ambit-'))==fresh.sbatch_argv
    assert '--mpi=pmi2' in fresh.batch_script.decode()
    assert '--containall' in fresh.batch_script.decode()
    assert '--nodes=1' in fresh.sbatch_argv and '--ntasks=2' in fresh.sbatch_argv


def test_live_scheduler_uses_new_plan_and_restart_does_not_submit_again(tmp_path):
    config=configuration(tmp_path); runtime=facts(tmp_path); gateway=Gateway()
    scheduler=scheduler_module.LammpsWorkflowSchedulerLinux(config,gateway=gateway)
    scheduler.prepare_run(runtime)
    scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=1,tasks=2))
    assert len(gateway.calls)==1 and not any(a.startswith('--ambit-') for a in gateway.calls[0]['argv'])
    recorded=json.loads((Path(runtime.workspace_path)/'attempts/attempt-1/attempt-plan.json').read_bytes())
    assert recorded['schema_version']=='ambit.lammps-workflow-attempt-plan/v0.7'
    second_gateway=Gateway()
    recovered=scheduler_module.LammpsWorkflowSchedulerLinux(config,gateway=second_gateway)
    assert recovered.prepare_run(runtime).reason=='workspace-recovered'
    assert second_gateway.calls==[]


def test_real_retained_legacy_evidence_replays_unchanged_without_gateway_calls(tmp_path,monkeypatch):
    config=configuration(tmp_path); runtime=facts(tmp_path); gateway=Gateway()
    # This fixture simulates the historical writer only. Recovery below uses
    # the unmodified current implementation and actual retained files.
    original=scheduler_module.build_lammps_attempt_plan
    def historical_writer(**values):
        return original(**dict(values,_legacy_native_selector=True))
    with monkeypatch.context() as patch:
        patch.setattr(scheduler_module,'build_lammps_attempt_plan',historical_writer)
        producer=scheduler_module.LammpsWorkflowSchedulerLinux(config,gateway=gateway)
        producer.prepare_run(runtime)
        producer.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=1,tasks=2))
    root=Path(runtime.workspace_path)
    before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}
    recorded=json.loads((root/'attempts/attempt-1/attempt-plan.json').read_bytes())
    assert recorded['schema_version']=='ambit.lammps-workflow-attempt-plan/v0.5'
    observer=Gateway()
    replay=scheduler_module.LammpsWorkflowSchedulerLinux(config,gateway=observer)
    assert replay.prepare_run(runtime).reason=='workspace-recovered'
    assert observer.calls==[]
    assert before=={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}


def test_resealed_new_plan_cannot_be_downgraded_into_legacy_authorization(tmp_path):
    config=configuration(tmp_path); runtime=facts(tmp_path); gateway=Gateway()
    scheduler=scheduler_module.LammpsWorkflowSchedulerLinux(config,gateway=gateway)
    scheduler.prepare_run(runtime)
    scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=1,tasks=2))
    path=Path(runtime.workspace_path)/'attempts/attempt-1/attempt-plan.json'
    document=json.loads(path.read_bytes()); document['schema_version']='ambit.lammps-workflow-attempt-plan/v0.5'
    path.chmod(0o600); path.write_bytes(scheduler_module._canonical(document)); path.chmod(0o400)
    observer=Gateway()
    replay=scheduler_module.LammpsWorkflowSchedulerLinux(config,gateway=observer)
    with pytest.raises(scheduler_module.LammpsWorkflowSchedulerLinuxError): replay.prepare_run(runtime)
    assert observer.calls==[]
