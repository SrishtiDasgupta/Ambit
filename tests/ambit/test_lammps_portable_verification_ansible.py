from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_portable_verification_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_portable_verification_v01.sh"


def test_playbook_runs_full_suite_and_independently_replays_receipt() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(source)[0]
    assert play["hosts"] == "white-lion-node3"
    assert (
        "ambit_lammps_portable_python: /nfshome/user_srishti/Ambit/.venv/bin/python"
        in source
    )
    assert "tests/ambit" in source
    assert "--junitxml" in source
    assert "src.ambit.lammps_portable_verification_cli" in source
    assert "portable-verified" in source
    assert "test_manifest_sha256" in source
    assert "Portable pytest failed before producing JUnit" in source
    assert "Write portable verification checksum manifest last" in source
    assert "state: absent" not in source


def test_launcher_uses_canonical_wrapper() -> None:
    source = LAUNCHER.read_text(encoding="utf-8")
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "run_white_lion_ansible.sh" in source
    assert "ansible-playbook" not in source

