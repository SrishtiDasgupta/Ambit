from pathlib import Path


PLAYBOOK = Path("deploy/ansible/process_network_channel_qualification_v01.yml")


def test_joint_production_playbook_is_source_bound_and_fail_closed() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    for token in (
        "process_network_channel_qualification_linux_cli",
        "process_network_channel_qualification_verifier_cli",
        "ambit_process_network_process_binding_root",
        "ambit_process_network_network_binding_root",
        "ambit_process_network_python_sha256",
        "ambit_process_network_cgroup_probe_sha256",
        "ambit_process_network_workload_sha256",
        "not item.stat.islnk",
        "PYTHONDONTWRITEBYTECODE",
        "sha256sum -c SHA256SUMS",
    ):
        assert token in text


def test_joint_production_playbook_never_overwrites_evidence() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "not item.stat.exists" in text
    assert "force: true" not in text
    assert "state: absent" not in text
