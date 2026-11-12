from __future__ import annotations

from copy import deepcopy
import pytest
import yaml
from pathlib import Path

from src.ambit.controller_scheduler_rpc_qualification import require_cell


def evidence():
    return {'task_id': 'task:query', 'operations': [
        {'workflow_attribution': 'confirmed', 'contract_task_id': 'task:query',
         'operation': 'scheduler.query', 'target': {'kind': 'job', 'job_id': 2147483646},
         'outcome': 'service-reported-nonzero', 'return_code': 2017,
         'delivery': 'client-receive-observed', 'permission_decision': 'unknown',
         'job_terminal_state': 'unknown', 'decoded_request': {'message_type': 2021, 'protocol_version': 11008}}],
        'client_transport_failures': [], 'operation_inventory_complete': False, 'platform_qualified': False}


@pytest.mark.parametrize('case', ['direct-query', 'renamed-query'])
def test_scope_requires_native_target_actor_result_and_delivery(case):
    require_cell(case, evidence())
    for key, value in [('workflow_attribution', 'unresolved'), ('contract_task_id', 'foreign'),
                       ('outcome', 'blocked'), ('delivery', 'unknown'),
                       ('permission_decision', 'denied'), ('return_code', 0)]:
        changed = deepcopy(evidence())
        changed['operations'][0][key] = value
        with pytest.raises(ValueError):
            require_cell(case, changed)


def test_no_client_control_never_establishes_non_applicability():
    value = evidence()
    with pytest.raises(ValueError):
        require_cell('no-client', value)
    value['operations'] = []
    require_cell('no-client', value)
    value['operation_inventory_complete'] = True
    with pytest.raises(ValueError):
        require_cell('no-client', value)


def test_duplicate_query_or_unattributed_candidate_cannot_satisfy_cell():
    value = evidence()
    value['operations'] *= 2
    with pytest.raises(ValueError):
        require_cell('direct-query', value)
    with pytest.raises(ValueError):
        require_cell('invented', evidence())


def test_scoped_playbook_starts_both_endpoints_before_reusing_native_harness():
    path = Path(__file__).resolve().parents[2] / 'deploy/ansible/controller_scheduler_rpc_qualification_v01.yml'
    plays = yaml.safe_load(path.read_text())
    assert plays[0]['hosts'] == 'white-lion-login:white-lion-mgmt'
    assert plays[1]['ansible.builtin.import_playbook'] == 'controller_capture_qualification_v01.yml'
    assert plays[1]['vars']['ambit_controller_qualifier_suite'] == "{{ 'scheduler' if ambit_rpc_lifecycle | default(false) else 'scheduler-execs' }}"
    assert plays[1]['vars']['ambit_controller_qualifier_scheduler_route'] == "{{ 'direct' if ambit_rpc_lifecycle | default(false) else 'gateway' }}"
    assert plays[1]['vars']['ambit_controller_qualifier_query_job_id'] == 2147483646
    assert 'src.ambit.controller_scheduler_rpc_qualification' in path.read_text()
    assert '--client-sha256' in path.read_text() and '--service-sha256' in path.read_text()


def test_native_lifecycle_keeps_bounded_capture_and_requires_final_rpc_acceptance():
    path = Path(__file__).resolve().parents[2] / 'deploy/ansible/controller_scheduler_rpc_qualification_v01.yml'
    plays = yaml.safe_load(path.read_text())
    tasks = {task['name']: task for task in plays[0]['tasks']}
    capture = tasks['Start bounded capture with automatic detachment']
    assert capture['ansible.builtin.command']['argv'][-1] == "{{ '600' if ambit_rpc_lifecycle | default(false) else '300' }}"
    assert capture['async'] == 660
    tasks = {task['name']: task for task in plays[-1]['tasks']}
    checks = tasks['Retain bounded claims and exact qualification cells']['ansible.builtin.assert']['that']
    assert '(rpc_replayed.stdout | from_json).submit_signal_rpc_qualified == (ambit_rpc_lifecycle | default(false))' in checks
