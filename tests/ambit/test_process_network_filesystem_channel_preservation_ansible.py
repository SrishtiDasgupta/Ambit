from pathlib import Path


PLAYBOOK = Path(
    "deploy/ansible/process_network_filesystem_channel_preservation_v01.yml"
)


def test_three_channel_preservation_is_replayed_and_source_bound() -> None:
    text = PLAYBOOK.read_text()

    for required in (
        "process_network_filesystem_channel_qualification_verifier_cli",
        "production_evidence_preservation_cli",
        "ambit_pnf_preservation_qualification_verifier_sha256",
        "process-network-filesystem-qualification",
        "sha256sum -c SHA256SUMS",
        "PYTHONDONTWRITEBYTECODE",
        "content: |",
    ):
        assert required in text

    assert "force: true" not in text
    assert "state: absent" not in text
