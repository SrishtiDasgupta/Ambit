"""Read-only cloud inventory: identity gates and credential-free report rendering."""
from pathlib import Path

from jinja2.nativetypes import NativeEnvironment
import pytest
import yaml


PLAY = Path(__file__).resolve().parents[2] / 'deploy/ansible/observer_cloud_cpu_inventory_v01.yml'


def tasks():
    return yaml.safe_load(PLAY.read_text())[0]['tasks']


@pytest.mark.parametrize('name,identifier,accepted', [
    ('white-lion-login', 'server-identity', True),
    ('white-lion-mgmt', 'server-identity', False),
    ('white-lion-login', '', False),
])
def test_server_identity_gate_refuses_an_unrelated_or_unidentified_machine(name, identifier, accepted):
    task = next(t for t in tasks() if t['name'] == 'Require the exact identified login server')
    values = {'observer_cloud_server': {'id': identifier, 'name': name, 'status': 'ACTIVE', 'flavor': {'id': 'flavor'} }}
    environment = NativeEnvironment()
    outcomes = [environment.from_string('{{ ' + expr + ' }}').render(values)
        for expr in task['ansible.builtin.assert']['that']]
    assert all(outcomes) is accepted


@pytest.mark.parametrize('flavor', [{'id': 'flavor-identity'}, 'current-flavor (flavor-identity)'])
def test_report_exports_selected_server_fields_without_authentication_or_unrelated_metadata(flavor):
    play = yaml.safe_load(PLAY.read_text())[0]
    report = play['vars']['observer_cloud_report_value']
    values = dict(observer_cloud_id='obs-cloud-fixture', observer_cloud_server={
        'id': 'server-identity', 'name': 'white-lion-login', 'status': 'ACTIVE',
        'flavor': flavor, 'password': 'DO-NOT-EXPORT',
        'metadata': {'unrelated': 'DO-NOT-EXPORT'}},
        observer_cloud_flavors={'stdout': '[{"ID":"f4","VCPUs":4,"RAM":4096,"Disk":20}]'})
    import json
    environment = NativeEnvironment()
    environment.filters['from_json'] = json.loads
    rendered = {key: environment.from_string(value).render(values) if isinstance(value, str) else value
        for key, value in report.items()}
    assert rendered['server'] == {key: values['observer_cloud_server'][key]
        for key in ('id', 'name', 'status', 'flavor')}
    assert rendered['flavors'][0]['VCPUs'] == 4
    assert 'DO-NOT-EXPORT' not in json.dumps(rendered)
    assert rendered['resources_changed'] is False


def test_credential_consumers_are_redacted_and_cloud_commands_only_read():
    selected = tasks()
    consumers = [t for t in selected if 'ansible.builtin.command' in t]
    assert len(consumers) == 2
    for task in consumers:
        assert task['no_log'] is True
        assert task['delegate_to'] == 'localhost'
        assert task['changed_when'] is False
        command = task['ansible.builtin.command']['argv']
        assert command[1:3] in (['server', 'show'], ['flavor', 'list'])
    credential_load = next(t for t in selected if 'ansible.builtin.include_vars' in t)
    assert credential_load['no_log'] is True
