from pathlib import Path


PLAYBOOK = Path(
    "deploy/ansible/process_network_filesystem_channel_qualification_v01.yml"
)


def test_three_channel_playbook_freezes_admission_execution_and_replay() -> None:
    text = PLAYBOOK.read_text()

    for required in (
        "process_network_filesystem_channel_qualification_linux_cli",
        "process_network_filesystem_channel_qualification_verifier_cli",
        "ambit_pnf_process_binding_root",
        "ambit_pnf_network_binding_root",
        "ambit_pnf_filesystem_binding_root",
        "ambit_pnf_filesystem_collector",
        "ambit_pnf_filesystem_bpf",
        "sha256sum -c SHA256SUMS",
        "PYTHONDONTWRITEBYTECODE",
    ):
        assert required in text

    assert "force: true" not in text
    assert "state: absent" not in text
