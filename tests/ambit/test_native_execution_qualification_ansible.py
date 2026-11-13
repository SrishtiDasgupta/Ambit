from pathlib import Path

import yaml


def test_native_control_deployment_preserves_failure_evidence_before_asserting():
    root = Path(__file__).resolve().parents[2]
    play, = yaml.safe_load((root / 'deploy/ansible/native_execution_qualification_v01.yml').read_text())
    assert play['hosts'] == 'login'
    tasks = play['tasks']
    names = [t['name'] for t in tasks]
    assert names.index('Fetch bounded raw evidence and receipts') < names.index('Require all three controls and independent replay to pass')
    launch = next(t for t in tasks if t['name'] == 'Run the three bounded native controls')
    assert launch['failed_when'] is False
    assert launch['async'] == 900
    replay = next(t for t in tasks if t['name'] == 'Independently replay the sealed controls')
    assert '--manifest-sha256' in replay['ansible.builtin.command']['argv']
    fetched = next(t for t in tasks if t['name'] == 'Fetch archive and native binaries through their owning account')
    assert fetched['become_user'] == 'user_srishti'
    # This is a deployment check, not evidence of native behavior; actual subprocess
    # failure isolation is covered in test_native_execution_qualification.py.
