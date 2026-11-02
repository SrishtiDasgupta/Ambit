from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_experiment_epoch_admission_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_experiment_epoch_admission_v01.sh"


def test_playbook_is_single_host_source_bound_and_replayed() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    playbook = yaml.safe_load(source)[0]

    assert playbook["hosts"] == "white-lion-node3"
    assert "inventory_hostname == 'white-lion-node3'" in source
    assert "src.ambit.lammps_experiment_epoch_admission_cli" in source
    assert "ambit_lammps_epoch_runtime_zipapp_sha256" in source
    assert "ambit_lammps_epoch_adapter_sha256" in source
    assert "ambit_lammps_epoch_package_sha256" in source
    assert "ambit_lammps_epoch_readiness_package_sha256" in source
    assert "ambit_lammps_epoch_cli_sha256" in source
    assert "ambit_lammps_epoch_evaluator_sha256" in source
    assert "--evidence-source" in source
    assert "ambit_lammps_epoch_expected_disposition" in source
    assert "['blocked', 'experiment-ready']" in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source


def test_launcher_uses_only_canonical_white_lion_wrapper() -> None:
    source = LAUNCHER.read_text(encoding="utf-8")

    assert 'AMBIT_ANSIBLE_LIMIT=white-lion-node3' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"@$vars_file"' in source
    assert "ansible-playbook" not in source
