from __future__ import annotations

import stat
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "deploy" / "ansible" / "run_network_channel_phase_v01.sh"


def test_network_channel_phase_launcher_has_a_closed_phase_set() -> None:
    payload = LAUNCHER.read_text(encoding="utf-8")

    for phase, playbook in (
        ("clean)", "network_channel_qualification_v01.yml"),
        ("preserve-clean|preserve-lifecycle)", "network_channel_preservation_v01.yml"),
        ("lifecycle)", "network_channel_lifecycle_qualification_v01.yml"),
        ("bind)", "network_channel_qualification_binding_v01.yml"),
        ("compatibility)", "production_compatibility_package_v01.yml"),
    ):
        assert phase in payload
        assert playbook in payload
    assert '[[ "$#" -lt 2 ]]' in payload
    assert 'ansible_limit="${AMBIT_ANSIBLE_LIMIT:-white-lion-node3}"' in payload
    assert "network-channel phases require AMBIT_ANSIBLE_LIMIT=white-lion-node3" in payload
    assert "regular non-symlink file" in payload
    assert '"$script_dir/run_white_lion_ansible.sh" "$playbook" "${extra_vars[@]}"' in payload
    assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755


def test_network_channel_phase_launcher_rejects_unknown_phase_before_ansible() -> None:
    completed = subprocess.run(
        [str(LAUNCHER), "unknown", "/does/not/matter.yml"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 2
    assert "unknown network-channel phase" in completed.stderr


def test_network_channel_phase_launcher_rejects_a_non_single_host_limit() -> None:
    completed = subprocess.run(
        [str(LAUNCHER), "clean", "/does/not/matter.yml"],
        check=False,
        capture_output=True,
        text=True,
        env={"AMBIT_ANSIBLE_LIMIT": "compute:!white-lion-node-small"},
    )

    assert completed.returncode == 2
    assert "require AMBIT_ANSIBLE_LIMIT=white-lion-node3" in completed.stderr
