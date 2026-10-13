from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "network_channel_lifecycle_qualification_v01.yml"


def test_lifecycle_campaign_is_single_host_digest_bound_and_independently_verified() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "readiness-exit" in payload
    assert "readiness-timeout" in payload
    assert "shutdown-timeout" in payload
    assert "invalid-exit" in payload
    assert "ambit_network_lifecycle_readiness_timeout_seconds: 10" in payload
    assert "ambit_network_lifecycle_stop_timeout_seconds: 2" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "src.ambit.network_channel_lifecycle_qualification_linux_cli" in payload
    assert "src.ambit.network_channel_lifecycle_qualification_verifier_cli" in payload
    assert "src.ambit.network_channel_lifecycle_campaign_cli" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "force: true" not in payload
