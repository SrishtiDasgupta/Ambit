"""Opt-in real Slurm/Apptainer nominal and explicit-repair qualification.

Requires two fresh, administrator-staged run environments and pinned runtime
facts. Submits up to three ordinary jobs. No sensors, model API or fake scheduler
are used. Results are execution-adapter qualification, not scientific results.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

from src.ambit.lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinuxConfiguration,
)
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.storage.json_workflow_runtime_facts import decode_workflow_runtime_facts
from src.ambit.workflow_command_execution import load_command_environment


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
    if 'excluded_nodes' in values:
        values['excluded_nodes'] = tuple(values['excluded_nodes'])
    for key, value in tuple(values.items()):
        if key.endswith('_path'):
            values[key] = Path(value)
    values['decision_source_type'] = DecisionSourceType(values['decision_source_type'])
    assert values['decision_source_type'] is DecisionSourceType.DETERMINISTIC_RULE
    LammpsWorkflowSchedulerLinuxConfiguration(**values)
    return request.param, case, facts


def test_real_authored_submission_and_explicit_repair(native_case):
    from src.ambit.workflow_script_submission_qualification import run_case, canonical, write_once
    name, case, facts = native_case
    report = run_case(name, case, progress=lambda value: print(json.dumps(value), flush=True))
    assert report['verification'] == 'pass'
    assert len(report['attempts']) == (2 if name == 'repair' else 1)
    write_once(Path(facts.workspace_path) / 'script-submission-qualification.json', canonical(report))
