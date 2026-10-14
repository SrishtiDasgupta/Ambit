from pathlib import Path

import yaml


PLAYBOOK = Path("deploy/ansible/credential_context_preservation_v01.yml")


def test_credential_preservation_replays_and_archives_exact_campaign() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "credential_context_qualification_campaign_cli" in payload
    assert "production_evidence_preservation_cli" in payload
    assert "source_manifest_sha256" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "force: true" not in payload
    assert ".partial" in payload
