from pathlib import Path


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "process_channel_preservation_v01.yml"


def test_process_preservation_playbook_is_fail_closed() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in payload
    assert "process_channel_preservation_cli" in payload
    assert "manifest" in payload
    assert "verify" in payload
    assert "process_sensor_boundary_analysis_cli" in payload
    assert "cmp" in payload
    assert "SHA256SUMS.partial" in payload
    assert "force: false" in payload
    assert "not ambit_process_preservation_paths.results[2].stat.exists" in payload
    assert "not ambit_process_preservation_paths.results[3].stat.exists" in payload
    assert ".partial" in payload
    assert "/usr/bin/mv" in payload
    assert "owner: \"{{ ambit_process_preservation_evidence_owner }}\"" in payload
