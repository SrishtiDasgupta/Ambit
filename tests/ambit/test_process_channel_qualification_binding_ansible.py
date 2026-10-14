from pathlib import Path

import yaml


PLAYBOOK = Path("deploy/ansible/process_channel_qualification_binding_v01.yml")
DISCOVERY = Path("deploy/ansible/process_channel_evidence_discovery_v01.yml")


def test_process_binding_playbook_is_strict_and_replays_adapter() -> None:
    value = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    tasks = value[0]["tasks"]
    names = [task["name"] for task in tasks]
    assert names.index("Require unused process binding destination") < names.index(
        "Materialize source-bound process channel package"
    )
    assert names.index("Verify package checksums") < names.index(
        "Independently replay process bundle adapter"
    )
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "ansible_play_hosts_all | length == 1" in text
    assert "process_channel_qualification_binding_cli" in text
    assert "process_channel_bundle_adapter_cli" in text
    assert "ambit_process_boundary_preservation_root" in text
    assert "--preservation" in text
    assert "--capture-materializer" in text
    assert "--runtime-coordinator" in text
    assert "--runtime-linux" in text
    assert "--outcome-codec" in text
    assert "process_channel_capture_run.py" in text
    assert "process_channel_runtime.py" in text
    assert "process_channel_runtime_linux.py" in text
    assert "json_sensor_bundle.py" in text
    assert "ambit_process_binding_owner" in text
    assert "ambit_process_binding_gid" in text
    assert "ambit_process_binding_python_sha256" in text
    assert "Transfer sealed process package ownership" in text
    assert "Keep the process package directory private" in text
    assert "sha256sum" in text


def test_process_evidence_discovery_is_read_only_and_privileged() -> None:
    value = yaml.safe_load(DISCOVERY.read_text(encoding="utf-8"))
    play = value[0]
    assert play["become"] is True
    tasks = play["tasks"]
    assert all(
        "ansible.builtin.find" in task or "ansible.builtin.debug" in task
        for task in tasks
    )
    assert all(task.get("changed_when", False) is False for task in tasks)
    text = DISCOVERY.read_text(encoding="utf-8")
    assert text.count("checksum_algorithm: sha256") == 2
    assert text.count("get_checksum: true") == 2
    assert "Report process collector identities" in text
    assert "Report process BPF object identities" in text
    assert 'sha256: "{{ item.checksum }}"' in text
