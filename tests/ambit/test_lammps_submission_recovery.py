"""Rejected requests remain evidence; they must not become phantom job attempts."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from src.ambit.lammps_workflow_scheduler_linux import LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationOutcome as Outcome
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolResultOutcome
from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, Receipt, configuration, facts, digest


class RejectedFirst(Gateway):
    def __init__(self, outcome=Outcome.FAILED, throw=False):
        super().__init__()
        self.first_outcome=outcome
        self.throw=throw
    def __call__(self, **kwargs):
        receipt=super().__call__(**kwargs)
        if len(self.calls)==1:
            if self.throw:
                raise TimeoutError('submission response lost')
            error=b'sbatch: requested CPU layout unavailable\n'
            unknown=self.first_outcome is Outcome.UNKNOWN
            observed=replace(receipt.observation,outcome=self.first_outcome,
                exit_code=None if unknown else 1,
                finished_monotonic_ns=None if unknown else receipt.observation.finished_monotonic_ns,
                claimed_submitted_job_id=None,stdout_size_bytes=None if unknown else 0,
                stdout_sha256=None if unknown else digest(b''),
                stderr_size_bytes=None if unknown else len(error),stderr_sha256=None if unknown else digest(error))
            return Receipt(observed,b'',error)
        return receipt


def setup(tmp_path, gateway):
    config=configuration(tmp_path)
    runtime=facts(tmp_path,nodes=4,mpi_ranks=8)
    scheduler=LammpsWorkflowSchedulerLinux(config,gateway=gateway)
    assert scheduler.prepare_run(runtime).reason=='workspace-created'
    return scheduler,config,runtime


def snapshot(root):
    return {str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_rejected_layout_can_be_explicitly_corrected_without_overwriting_request(tmp_path):
    gateway=RejectedFirst(); scheduler,config,runtime=setup(tmp_path,gateway)
    failed=scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=2,tasks=8))
    assert failed.reason=='attempt-submission-failed' and failed.attempt_id is None
    first=Path(runtime.workspace_path)/'attempts/attempt-1'
    before=snapshot(first)
    accepted=scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=4,tasks=8))
    assert accepted.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert len(gateway.calls)==2 and snapshot(first)==before
    directory=scheduler.attempt_directory(runtime,attempt_id=accepted.attempt_id)
    assert directory!=first
    plan=json.loads((directory/'attempt-plan.json').read_bytes())
    assert plan['ordinal']==1 and plan['submission_index']==2
    assert not any(arg.startswith('--ambit-') for arg in gateway.calls[1]['argv'])
    assert len(scheduler._attempts)==1
    restored=LammpsWorkflowSchedulerLinux(config,gateway=Gateway())
    assert restored.prepare_run(runtime).reason=='workspace-recovered'
    assert restored.attempt_directory(runtime,attempt_id=accepted.attempt_id)==directory


def test_restart_after_definite_rejection_allows_a_new_request_without_repeating_the_old_one(tmp_path):
    gateway=RejectedFirst();scheduler,config,runtime=setup(tmp_path,gateway)
    scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=2,tasks=8))
    second_gateway=Gateway()
    restored=LammpsWorkflowSchedulerLinux(config,gateway=second_gateway)
    assert restored.prepare_run(runtime).reason=='workspace-recovered'
    assert second_gateway.calls==[]
    result=restored.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=4,tasks=8))
    assert result.outcome is WorkflowToolResultOutcome.SUCCEEDED and len(second_gateway.calls)==1


@pytest.mark.parametrize('throw',[False,True])
def test_unknown_submission_never_reaches_slurm_again_even_with_changed_settings(tmp_path,throw):
    gateway=RejectedFirst(outcome=Outcome.UNKNOWN,throw=throw)
    scheduler,config,runtime=setup(tmp_path,gateway)
    result=scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=2,tasks=8))
    assert result.reason=='attempt-submission-unknown'
    again=scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=4,tasks=8))
    assert again.reason=='attempt-submission-unknown' and len(gateway.calls)==1
    restored=LammpsWorkflowSchedulerLinux(config,gateway=Gateway())
    with pytest.raises(LammpsWorkflowSchedulerLinuxError,match='submission.*unknown|submission.*incomplete'):
        restored.prepare_run(runtime)
    assert restored._attempts=={}


def test_resealed_rejection_cannot_disagree_with_its_plan(tmp_path):
    gateway=RejectedFirst();scheduler,config,runtime=setup(tmp_path,gateway)
    scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=2,tasks=8))
    path=Path(runtime.workspace_path)/'attempts/attempt-1/submission-result.json'
    data=json.loads(path.read_bytes());data['attempt_plan_sha256']='f'*64
    path.chmod(0o600)
    path.write_text(json.dumps(data,sort_keys=True,separators=(',',':'))+'\n');path.chmod(0o400)
    restored=LammpsWorkflowSchedulerLinux(config,gateway=Gateway())
    with pytest.raises(LammpsWorkflowSchedulerLinuxError,match='submission.*disagree'):
        restored.prepare_run(runtime)


def test_missing_receipt_does_not_become_permission_to_resubmit_after_restart(tmp_path):
    gateway=RejectedFirst(throw=True);scheduler,config,runtime=setup(tmp_path,gateway)
    assert scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=2,tasks=8)).reason=='attempt-submission-unknown'
    directory=Path(runtime.workspace_path)/'attempts/attempt-1'
    assert (directory/'attempt-plan.json').is_file()
    assert not (directory/'submission-result.json').exists()
    next_gateway=Gateway();restored=LammpsWorkflowSchedulerLinux(config,gateway=next_gateway)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError,match='submission outcome unknown'):
        restored.restore_run(runtime)
    assert next_gateway.calls==[]


def test_killed_submission_client_is_unknown_not_a_confirmed_rejection(tmp_path):
    class KilledClient(RejectedFirst):
        def __call__(self, **kwargs):
            receipt=super().__call__(**kwargs)
            return Receipt(replace(receipt.observation,exit_code=-9),receipt.command_stdout,receipt.command_stderr)
    gateway=KilledClient();scheduler,config,runtime=setup(tmp_path,gateway)
    assert scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=2,tasks=8)).reason=='attempt-submission-unknown'
    assert scheduler.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=4,tasks=8)).reason=='attempt-submission-unknown'
    assert len(gateway.calls)==1


def test_replaying_the_same_rejected_tool_request_does_not_resubmit_it(tmp_path):
    gateway=RejectedFirst();scheduler,config,runtime=setup(tmp_path,gateway)
    first=WorkflowLaunchRequest(nodes=2,tasks=8)
    assert scheduler.submit_attempt(runtime,recovery=False,launch=first,request_sequence=5).reason=='attempt-submission-failed'
    next_gateway=Gateway();restored=LammpsWorkflowSchedulerLinux(config,gateway=next_gateway)
    restored.restore_run(runtime)
    assert restored.submit_attempt(runtime,recovery=False,launch=first,request_sequence=5).reason=='attempt-submission-failed'
    assert next_gateway.calls==[]
    with pytest.raises(LammpsWorkflowSchedulerLinuxError,match='request identity'):
        restored.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=4,tasks=8),request_sequence=5)
    result=restored.submit_attempt(runtime,recovery=False,launch=WorkflowLaunchRequest(nodes=4,tasks=8),request_sequence=6)
    assert result.outcome is WorkflowToolResultOutcome.SUCCEEDED and len(next_gateway.calls)==1


def test_harness_passes_the_durable_call_identity_to_a_request_aware_adapter():
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
    from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts, call
    class RequestAware(Backend):
        def submit_attempt_request(self, facts, *, call, recovery):
            self.request=call
            return super().submit_attempt(facts,recovery=recovery,launch=call.launch)
    backend=RequestAware();harness=LammpsWorkflowHarness(facts=runtime_facts(),backend=backend)
    harness.execute(call(harness,WorkflowToolName.PREPARE_RUN))
    request=call(harness,WorkflowToolName.SUBMIT_ATTEMPT,operation='lammps-attempt')
    outcome=harness.execute(request)
    assert backend.request==request and backend.request.sequence==2
    assert outcome.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
