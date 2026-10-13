from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "network_channel_qualification_v01.yml"


def test_production_network_playbook_is_single_host_digest_bound_and_fail_closed() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "src.ambit.network_channel_qualification_linux_cli" in payload
    assert "src.ambit.network_channel_qualification_verifier_cli" in payload
    assert "runtime-source-manifest" in payload
    assert "qualification-result.json" in payload
    assert "network-channel-outcome.json" in payload
    assert "ambit_network_channel_result.observed_events == 5" in payload
    assert "ambit_network_channel_outcome.outcome.lost_records == 0" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "force: true" not in payload
