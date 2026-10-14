from __future__ import annotations

from pathlib import Path


PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy"
    / "ansible"
    / "apptainer_channel_capture_v01.yml"
)


def test_playbook_is_a_single_host_trusted_migration_gate() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit_apptainer_invocation_directory" in source
    assert "ambit_apptainer_process_projection" in source
    assert "ambit_apptainer_capture_destination" in source
    assert "ambit_apptainer_capture_python_sha256" in source
    assert "not ambit_apptainer_capture_output.stat.exists" in source
    assert "not ambit_apptainer_capture_partial.stat.exists" in source
    assert "PYTHONDONTWRITEBYTECODE" in source


def test_playbook_materializes_then_independently_verifies() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    materialize = source.index("- materialize")
    verify = source.index("- verify")
    ownership = source.index("Transfer the sealed Apptainer package ownership")
    assert materialize < verify < ownership
    assert "src.ambit.apptainer_channel_capture_cli" in source
    assert "checksum_algorithm: sha256" in source
    assert "ambit_apptainer_capture_python_identity.stat.checksum" in source
