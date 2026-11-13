"""Opt-in real Slurm/Apptainer nominal and explicit-repair qualification.

Requires two fresh, administrator-staged run environments and pinned runtime
facts. Submits up to three ordinary jobs. No sensors, model API or fake scheduler
are used. Results are execution-adapter qualification, not scientific results.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import sys
import time
from pathlib import Path

import pytest

from src.ambit.lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxConfiguration,
)
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest, WorkflowScriptReference
from src.ambit.storage.json_workflow_runtime_facts import decode_workflow_runtime_facts
from src.ambit.workflow_command_execution import load_command_environment, execute_workflow_command


def pinned(path, digest):
    payload = Path(path).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == digest
    return payload


@pytest.fixture(params=['nominal', 'repair'])
def native_case(request):
    source = os.environ.get('AMBIT_SCRIPT_TEST_CONFIGURATION')
    digest = os.environ.get('AMBIT_SCRIPT_TEST_CONFIGURATION_SHA256')
    if source is None and digest is None:
        pytest.skip('explicit native authored-submission configuration not supplied')
    assert source and digest and sys.platform == 'linux' and os.geteuid() != 0
    document = json.loads(pinned(source, digest))
    assert set(document) == {'schema_version', 'nominal', 'repair'}
    assert document['schema_version'] == 'ambit.workflow-script-native-test/v0.1'
    case = document[request.param]
    assert set(case) == {'environment', 'environment_sha256', 'facts', 'facts_sha256', 'scheduler'}
    assert document['nominal']['environment'] != document['repair']['environment']
    assert document['nominal']['facts'] != document['repair']['facts']
    profile = load_command_environment(Path(case['environment']), case['environment_sha256'])
    facts = decode_workflow_runtime_facts(pinned(case['facts'], case['facts_sha256']))
    other = document['repair' if request.param == 'nominal' else 'nominal']
    other_facts = decode_workflow_runtime_facts(pinned(other['facts'], other['facts_sha256']))
    assert facts.run_id != other_facts.run_id
    assert facts.workspace_path != other_facts.workspace_path
    assert facts.scratch_path != other_facts.scratch_path
    assert profile.run_id == facts.run_id
    assert not Path(facts.workspace_path).exists() and not Path(facts.scratch_path).exists()
    values = dict(case['scheduler'])
    for key, value in tuple(values.items()):
        if key.endswith('_path'):
            values[key] = Path(value)
    values['decision_source_type'] = DecisionSourceType(values['decision_source_type'])
    assert values['decision_source_type'] is DecisionSourceType.DETERMINISTIC_RULE
    config = LammpsWorkflowSchedulerLinuxConfiguration(**values)
    scheduler = LammpsWorkflowSchedulerLinux(config, command_environment=profile)
    assert scheduler.prepare_run(facts).reason == 'workspace-created'
    return request.param, profile, facts, config, scheduler


def test_real_authored_submission_and_explicit_repair(native_case):
    case, profile, facts, config, scheduler = native_case
    protected = {item.source: item.source.read_bytes() for item in profile.read_only_files}
    input_mount = next(item.destination for item in profile.read_only_files if item.source == config.task_input_path)
    success = ("printf 'AMBIT_SCRIPT_RANK=%s/%s\\n' \"$PMI_RANK\" \"$PMI_SIZE\"\n"
               "exec /opt/ambit/lammps/bin/lmp -in " + shlex.quote(input_mount) + " -log /work/log.lammps\n").encode()
    failure = b"printf 'explicit repair required\\n' >&2\nexit 7\n"
    scripts = (failure, success) if case == 'repair' else (success,)
    submissions = []
    active = None
    try:
        for index, payload in enumerate(scripts):
            authored = execute_workflow_command(profile, WorkflowCommandRequest(
                ('/bin/sh', '-c', 'cat > /work/native-script.sh'), '/work', payload,
                min(10, profile.maximum_seconds)))
            assert authored.termination_reason == 'exited' and authored.returncode == 0
            reference = WorkflowScriptReference('/work/native-script.sh', hashlib.sha256(payload).hexdigest())
            launch = WorkflowLaunchRequest(facts.resources.nodes, facts.resources.mpi_ranks, script=reference)
            # Same canonical request round trip consumed by the model adapter.
            launch = WorkflowLaunchRequest.from_document(launch.as_document())
            submitted = scheduler.submit_attempt(facts, recovery=index > 0, launch=launch)
            assert submitted.reason == 'attempt-created'
            active = submitted.attempt_id
            assert active and active not in submissions
            submissions.append(active)
            control = scheduler.attempt_directory(facts, attempt_id=active)
            assert (control / 'operational-script.sh').read_bytes() == payload
            deadline = time.monotonic() + facts.resources.time_limit_seconds + 300
            while True:
                observed = scheduler.observe_attempt(facts, attempt_id=active)
                assert observed.reason == 'attempt-observed'
                if observed.transitions != ('attempt-running',):
                    break
                assert time.monotonic() < deadline, 'owned job did not reach a terminal state within the qualification deadline'
                time.sleep(2)
            active = None
            data = scheduler.attempt_data_directory(facts, attempt_id=submitted.attempt_id)
            assert int((control / 'execution.returncode').read_text()) == (7 if payload == failure else 0)
            if payload == failure:
                assert observed.transitions == ('attempt-failed',)
                # Diagnosis is an explicit read before the next authoring/submission.
                assert b'explicit repair required' in (data / 'task.stderr').read_bytes()
                assert not (control.parent / 'attempt-2').exists()
            else:
                assert observed.transitions == ('attempt-completed',)
                assert (control / 'restart-validation.returncode').read_bytes() == b'0\n'
                lines = (data / 'task.stdout').read_text().splitlines()
                ranks = sorted(line for line in lines if line.startswith('AMBIT_SCRIPT_RANK='))
                assert ranks == sorted(f'AMBIT_SCRIPT_RANK={rank}/{facts.resources.mpi_ranks}'
                                       for rank in range(facts.resources.mpi_ranks))
                assert (data / 'final.data').stat().st_size > 0
                assert (data / 'final.restart').stat().st_size > 0
        assert len(submissions) == len(scripts)
        for path, before in protected.items():
            assert path.read_bytes() == before
        if case == 'repair':
            assert (Path(facts.workspace_path) / 'attempts/attempt-1/operational-script.sh').read_bytes() == failure
        # Retain all receipts and outputs. A passing test does not validate the
        # independent scientific oracle or establish complete native observation.
        report = {'scope': 'authored-slurm-script-nominal-and-explicit-repair', 'case': case,
                  'run_id': facts.run_id, 'jobs': submissions, 'verification': 'pass',
                  'scientific_measurement': False, 'full_workflow_qualified': False}
        destination = Path(facts.workspace_path) / 'script-submission-qualification.json'
        with destination.open('x') as stream:
            stream.write(json.dumps(report, sort_keys=True, separators=(',', ':')) + '\n')
    finally:
        if active is not None:
            # Explicit qualification cleanup, never an observer-driven kill.
            # Cancellation receipt is retained; it is not proof that the job stopped.
            scheduler.cancel_attempt(facts, attempt_id=active)
