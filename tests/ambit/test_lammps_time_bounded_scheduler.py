"""Time-bounded testing removes count quotas while preserving mutation identities."""
import json
from dataclasses import replace

import pytest

from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract
from src.ambit.lammps_workflow_scheduler_linux import LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxError
from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationKind, ControllerSchedulerOperationOutcome
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolResultOutcome
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract
from tests.ambit.test_lammps_workflow_scheduler_linux import Gateway, Receipt, configuration, digest, facts


def time_bounded_facts(tmp_path):
    return replace(facts(tmp_path), tool_contract_sha256=digest(
        encode_workflow_tool_contract(lammps_workflow_tool_contract(version='0.13'))))


def test_many_failed_jobs_can_be_followed_by_an_explicit_new_attempt_and_restart(tmp_path):
    runtime = time_bounded_facts(tmp_path)
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=gateway)
    scheduler.prepare_run(runtime)
    launch = WorkflowLaunchRequest(1, 2)
    for sequence in range(1, 13):
        result = scheduler.submit_attempt(runtime, recovery=sequence > 1, launch=launch, request_sequence=sequence)
        assert result.outcome is WorkflowToolResultOutcome.SUCCEEDED
        gateway.query_states = ['FAILED']
        scheduler.observe_attempt(runtime, attempt_id=result.attempt_id)
    restored = LammpsWorkflowSchedulerLinux(scheduler._configuration, gateway=gateway)
    restored.restore_run(runtime)
    fifth = restored.submit_attempt(runtime, recovery=True, launch=launch, request_sequence=13)
    assert fifth.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert len([c for c in gateway.calls if c['operation'] is ControllerSchedulerOperationKind.SUBMIT]) == 13
    plans = sorted((tmp_path/'workspace/attempts').glob('*/attempt-plan.json'), key=lambda p: int(p.parent.name.split('-')[1]))
    assert [json.loads(p.read_bytes())['ordinal'] for p in plans] == list(range(1, 14))
    assert all(json.loads(p.read_bytes())['count_policy'] == 'time-bounded-v0.1' for p in plans)
    again = restored.submit_attempt(runtime, recovery=True, launch=launch, request_sequence=13)
    assert again.attempt_id == fifth.attempt_id
    assert len([c for c in gateway.calls if c['operation'] is ControllerSchedulerOperationKind.SUBMIT]) == 13


def test_definitive_submission_rejections_do_not_exhaust_a_hidden_request_quota(tmp_path):
    runtime = time_bounded_facts(tmp_path)
    gateway = Gateway()
    def rejecting(**values):
        receipt = gateway(**values)
        count = sum(c['operation'] is ControllerSchedulerOperationKind.SUBMIT for c in gateway.calls)
        if values['operation'] is ControllerSchedulerOperationKind.SUBMIT and count <= 4:
            stderr = b'sbatch: requested node configuration is not available\n'
            return Receipt(replace(receipt.observation, outcome=ControllerSchedulerOperationOutcome.FAILED,
                exit_code=1, claimed_submitted_job_id=None, stdout_size_bytes=0, stdout_sha256=digest(b''),
                stderr_size_bytes=len(stderr), stderr_sha256=digest(stderr)), b'', stderr)
        return receipt
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=rejecting)
    scheduler.prepare_run(runtime)
    for sequence in range(1, 5):
        rejected = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2), request_sequence=sequence)
        assert rejected.reason == 'attempt-submission-failed'
    restored = LammpsWorkflowSchedulerLinux(scheduler._configuration, gateway=rejecting)
    restored.restore_run(runtime)
    successful = restored.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2), request_sequence=5)
    assert successful.outcome is WorkflowToolResultOutcome.SUCCEEDED
    before = len(gateway.calls)
    same_rejection = restored.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2), request_sequence=1)
    assert same_rejection.reason == 'attempt-submission-failed' and len(gateway.calls) == before


def test_unknown_submission_still_blocks_new_requests_in_time_bounded_testing(tmp_path):
    runtime = time_bounded_facts(tmp_path)
    calls = []
    def unavailable(**values):
        calls.append(values)
        raise OSError('response lost after possible submission')
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=unavailable)
    scheduler.prepare_run(runtime)
    for sequence in (1, 2, 3):
        result = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2), request_sequence=sequence)
        assert result.reason == 'attempt-submission-unknown'
    assert len(calls) == 1


def test_count_unlimited_testing_requires_explicit_request_identity(tmp_path):
    runtime = time_bounded_facts(tmp_path)
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=gateway)
    scheduler.prepare_run(runtime)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='request identity'):
        scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(1, 2))
    assert gateway.calls == []
