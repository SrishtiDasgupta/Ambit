from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_native_slurm_admission_diagnostics_v01.yml"
)


def test_diagnostic_is_login_only_read_only_and_reports_service_failure() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "login"
    assert play["gather_facts"] is False
    assert play["become"] is True
    assert "inventory_hostname == 'white-lion-login'" in source
    assert "ambit-native-slurm-admission.service" in source
    assert "/var/lib/ambit/native-admission" in source
    assert "journalctl" in source
    assert "find" in source
    assert source.count("changed_when: false") >= 2
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source

