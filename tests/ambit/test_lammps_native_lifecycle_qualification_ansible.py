from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_native_lifecycle_qualification_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_native_lifecycle_qualification_v01.sh"


def _read(path: Path) -> str:
    assert path.is_file(), f"required native lifecycle source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_native_lifecycle_replays_exact_allocation_and_release_sources() -> None:
    source = _read(PLAYBOOK)
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "login"
    assert play["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert "verify-allocation" in source
    assert "ambit.production-native-launch-qualification/v0.1" in source
    assert "ambit.lammps-native-lifecycle-qualification/v0.1" in source
    assert "task:lammps-lj-recovery:v2" in source
    assert "native-lifecycle-qualified" in source
    assert "compatibility_epoch" in source
    assert "release_provenance_sha256" in source
    assert "modes: ['0600']" in source
    assert "modes: ['0644', '0664']" in source
    assert "Require copied lifecycle-wide source identities" in source
    assert "allocation_report_sha256s" in source
    assert "qualification_manifest_sha256" in source
    assert "launch_authorized" in source
    assert "capture_qualified" in source
    assert "node_count" in source
    assert "rank_count" in source
    assert "Write native lifecycle checksum manifest last" in source
    assert "Replay native lifecycle checksum manifest" in source
    assert "Publish native lifecycle qualification atomically" in source
    assert "state: absent" not in source
    assert "ansible.builtin.shell" not in source
    assert "ansible.builtin.raw" not in source


def test_native_lifecycle_launcher_uses_canonical_wrapper_and_absolute_vars() -> None:
    source = _read(LAUNCHER)

    assert 'if [[ "$#" -ne 3 ]]' in source
    assert "^lammps-native-lifecycle-qualification-" in source
    assert '[[ "$vars_file" != /*' in source
    assert '! -f "$vars_file"' in source
    assert '-L "$vars_file"' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-login"' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"@$vars_file"' in source
    assert "ambit_lammps_native_lifecycle_playbook_sha256" in source
    assert "ansible-playbook" not in source
    assert "ssh " not in source

