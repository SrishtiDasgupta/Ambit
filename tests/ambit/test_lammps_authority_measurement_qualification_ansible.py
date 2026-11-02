from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_authority_measurement_qualification_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_authority_measurement_qualification_v01.sh"


def test_playbook_replays_exact_measurement_and_binds_epoch() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "hosts: white-lion-node3" in source
    assert "src.ambit.lammps_authority_measurement_qualification_cli" in source
    assert "ambit_lammps_authority_measurement_package" in source
    assert "ambit_lammps_authority_compatibility_manifest_sha256" in source
    assert "ambit_lammps_authority_expected_compatibility_epoch" in source
    assert "authority-measurement-qualified" in source
    assert "task:lammps-lj-recovery:v2" in source
    assert "verify" in source


def test_launcher_uses_canonical_wrapper_and_absolute_vars() -> None:
    source = LAUNCHER.read_text(encoding="utf-8")
    assert '[[ "$vars_file" != /* ]]' in source
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-node3" in source
    assert "run_white_lion_ansible.sh" in source
    assert "ansible-playbook" not in source

