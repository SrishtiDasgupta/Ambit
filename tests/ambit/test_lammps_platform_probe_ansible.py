from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "lammps_platform_probe_v01.yml"
LAUNCHER = ROOT / "deploy" / "ansible" / "run_lammps_platform_probe_v01.sh"


def test_lammps_platform_probe_is_single_node_read_only_and_complete() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert play["hosts"] == "white-lion-node3"
    assert play["gather_facts"] is False
    assert play["become"] is True
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit_lammps_platform_report" in source
    assert "/usr/bin/lscpu" in source
    assert "/usr/bin/scontrol" in source
    assert "/usr/bin/srun" in source
    assert "--mpi=list" in source
    assert "/usr/bin/apptainer" in source
    assert "/usr/bin/findmnt" in source
    assert "checksum_algorithm: sha256" in source
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "ansible.builtin.copy:" not in source
    assert "ansible.builtin.file:" not in source


def test_lammps_platform_probe_launcher_uses_white_lion_wrapper() -> None:
    source = LAUNCHER.read_text(encoding="utf-8")

    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert 'export AMBIT_ANSIBLE_LIMIT' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"$script_dir/lammps_platform_probe_v01.yml"' in source
    assert "ansible-playbook" not in source
