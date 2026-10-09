from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/filesystem_open_calibration_v01.yml"


def test_playbook_runs_one_formula_in_a_unique_transient_cgroup() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: compute" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "become: true" in source
    assert "/usr/bin/systemd-run" in source
    assert "--scope" in source
    assert "--collect" in source
    assert "--wait" not in source
    assert "--pipe" not in source
    assert "filesystem_open_calibration_cli" in source
    assert "open-record.bin" in source
    assert "controlled-input.txt" in source
    assert "O_CREAT" not in source
    assert "Refuse to replace existing evidence" in source
    assert "sha256sum -c SHA256SUMS" in source
    assert "state: absent" not in source

