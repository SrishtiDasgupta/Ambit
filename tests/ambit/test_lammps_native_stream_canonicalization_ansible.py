from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_native_stream_canonicalization_v01.yml"
WRAPPER = ROOT / "deploy/ansible/run_lammps_native_stream_canonicalization_v01.sh"


def test_playbook_is_source_bound_and_result_neutral() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "src.ambit.lammps_native_stream_canonicalization_cli" in source
    assert "native-streams-canonicalized-binding-pending" in source
    assert "process-binding-and-applicability-pending" in source
    assert "authority-measurement-qualified" not in source
    assert "ambit_lammps_native_stream_import_manifest_sha256" in source


def test_wrapper_uses_canonical_white_lion_launcher() -> None:
    source = WRAPPER.read_text(encoding="utf-8")
    assert "run_white_lion_ansible.sh" in source
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-node3" in source
    assert '[[ "$vars_file" != /* ]]' in source
    assert "lammps-native-stream-canonicalization-" in source
