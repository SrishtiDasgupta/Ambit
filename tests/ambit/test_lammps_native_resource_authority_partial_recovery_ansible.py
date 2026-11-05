from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / (
    "lammps_native_resource_authority_partial_recovery_v01.yml"
)
LAUNCHER = ROOT / "deploy" / "ansible" / (
    "run_lammps_native_resource_authority_partial_recovery_v01.sh"
)


def test_partial_recovery_is_exact_reversible_and_login_only() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: login" in source
    assert "ansible_play_hosts_all == ['white-lion-login']" in source
    assert "follow: false" in source
    assert "pw_name == 'root'" in source
    assert "mode == '0700'" in source
    assert "/usr/bin/mv" in source
    assert "/usr/bin/rm" not in source
    assert "verification=pass" in source


def test_partial_recovery_launcher_uses_canonical_wrapper() -> None:
    source = LAUNCHER.read_text(encoding="utf-8")

    assert source.startswith("#!/usr/bin/env bash\nset -euo pipefail\n")
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-login" in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert "ansible-playbook" not in source
    assert "RESOURCE_AUTHORITY_ID QUARANTINE_ID" in source
