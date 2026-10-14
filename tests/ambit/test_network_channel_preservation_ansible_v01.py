from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "network_channel_preservation_v01.yml"


def test_network_preservation_is_verified_no_replace_and_atomically_published() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "network_channel_qualification_verifier_cli" in payload
    assert "network_channel_lifecycle_campaign_cli" in payload
    assert "network_channel_preservation_cli" in payload
    assert "source_sha256sums_sha256" in payload
    assert "archive_sha256" in payload
    assert "('./' ~ ambit_network_preservation_run_id ~ '.tar.gz')" in payload
    assert "./provenance.txt" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "tar -tzf" in payload
    assert "/usr/bin/mv" in payload
    assert "force: true" not in payload
