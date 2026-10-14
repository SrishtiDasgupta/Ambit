from pathlib import Path


PLAYBOOK = Path("deploy/ansible/process_network_channel_preservation_v01.yml")


def test_joint_preservation_verifies_before_and_after_archiving() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "process_network_channel_qualification_verifier_cli" in text
    assert "production_evidence_preservation_cli" in text
    assert "ambit.production-evidence-preservation/v0.1" in text
    assert "source_manifest_sha256" in text
    assert "verifier_sha256" in text
    assert "sha256sum -c SHA256SUMS" in text


def test_joint_preservation_keeps_canonical_json_trailing_newline() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "content: |\n" in text
    assert "content: >-" not in text


def test_joint_preservation_is_write_once_and_rejects_symlinks() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "not ambit_process_network_preservation_paths.results[1].stat.exists" in text
    assert "not ambit_process_network_preservation_paths.results[2].stat.exists" in text
    assert "not item.stat.islnk" in text
    assert "force: false" in text
    assert "state: absent" not in text
