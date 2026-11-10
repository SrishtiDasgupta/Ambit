from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/controller_capture_install_v01.yml"


def play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def tasks():
    return {task["name"]: task for task in play()["tasks"]}


def test_installation_checks_complete_source_pins_before_any_copy() -> None:
    value = play()
    assert value["hosts"] == "login"
    assert value["become_user"] == "root"
    inputs = tasks()["Require explicit controller receiver installation inputs"]["ansible.builtin.assert"]["that"]
    assert "ansible_play_hosts_all | length == 1" in inputs
    for field in ("runtime", "provenance", "collector", "bpf", "cgroup_probe", "python"):
        assert any(f"ambit_controller_install_{field}_sha256 is match" in item for item in inputs)
    names = [task["name"] for task in value["tasks"]]
    assert names.index("Require canonical controller deployment and profile documents before mutation") < names.index("Copy immutable controller receiver and sensor artifacts")
    assert names.index("Require exact safe installation source bytes") < names.index("Copy immutable controller receiver and sensor artifacts")
    assert names.index("Require all installed artifact ownership modes and digests") < names.index("Start the candidate controller receiver without enabling boot activation")
    assert names.index("Require exact installed receiver controls before activation") < names.index("Start the candidate controller receiver without enabling boot activation")


def test_existing_release_and_unit_are_never_silently_replaced() -> None:
    value = tasks()
    copy = value["Copy immutable controller receiver and sensor artifacts"]["ansible.builtin.copy"]
    assert copy["remote_src"] is True
    assert copy["force"] is False
    assert copy["owner"] == "root"
    for name in ("Write immutable controller process profile", "Write immutable receiver deployment identity",
                 "Install the exact candidate controller receiver unit"):
        assert value[name]["ansible.builtin.copy"]["force"] is False
    for name in ("Refuse changed existing installed artifacts", "Refuse changed existing deployment metadata",
                 "Refuse replacing a different controller receiver unit"):
        assert "ansible.builtin.assert" in value[name]


def test_service_uses_only_installed_runtime_and_private_control_roots() -> None:
    unit = play()["vars"]["ambit_controller_install_unit"]
    assert "User=root\n" in unit
    assert "Group={{ ambit_controller_install_socket_gid }}" in unit
    assert "RuntimeDirectory=ambit/controller\nRuntimeDirectoryMode=0750" in unit
    assert "-I -S -c" in unit
    assert "src.ambit.controller_capture_cli" in unit
    assert "{{ ambit_controller_install_root }}/runtime.pyz" in unit
    assert "--runtime-sha256 {{ ambit_controller_install_runtime_sha256 }}" in unit
    assert "--python-sha256 {{ ambit_controller_install_python_sha256 }}" in unit
    assert "--capture-root /var/lib/ambit/controller-capture/evidence" in unit
    assert "--launch-plan-root /var/lib/ambit/controller-capture/launch-plans" in unit
    assert "--socket-gid {{ ambit_controller_install_socket_gid }}" in unit
    assert "Restart=no" in unit
    assert "build_root" not in unit
    service = tasks()["Start the candidate controller receiver without enabling boot activation"]["ansible.builtin.systemd_service"]
    assert service["state"] == "started"
    assert service["enabled"] is False
    existing = tasks()["Ensure an unchanged installed receiver is active without changing boot policy"]["ansible.builtin.systemd_service"]
    assert existing["state"] == "started"
    assert "enabled" not in existing


def test_profile_preserves_existing_operating_point_and_report_is_not_qualification() -> None:
    profile = play()["vars"]["ambit_controller_install_process_profile"]
    assert profile["schema_version"] == "ambit.controller-process-capture-profile/v0.1"
    assert profile["ring_capacity_bytes"] == 262144
    assert profile["drain_interval_microseconds"] == 100000
    point = play()["vars"]["ambit_controller_install_identity"]["process_operating_point"]
    assert {key: profile[key] for key in point} == point
    assert set(profile) == {"schema_version", "collector", "collector_sha256", "bpf_object", "bpf_object_sha256",
                            "cgroup_probe", "cgroup_probe_sha256", "ring_capacity_bytes", "drain_interval_microseconds",
                            "readiness_timeout_seconds", "stop_timeout_seconds"}
    value = tasks()
    canonical = play()["vars"]["ambit_controller_install_profile_bytes"]
    assert value["Write immutable controller process profile"]["ansible.builtin.copy"]["content"] == "{{ ambit_controller_install_profile_bytes }}"
    assert "sort_keys=True" in canonical
    assert "ensure_ascii=False" in canonical
    assert canonical.endswith("\n")
    report = value["Report receiver availability separately from qualification"]["ansible.builtin.debug"]["msg"]
    assert report["qualification"] == "pending"
    assert report["full_workflow_qualified"] is False
    assert report["verification"] == "installed-artifacts-and-socket-checked"


def test_no_controller_or_slurm_job_is_started_by_installation() -> None:
    for task in play()["tasks"]:
        assert "ansible.builtin.shell" not in task
        assert "ansible.builtin.raw" not in task
        if "ansible.builtin.command" in task:
            assert task["ansible.builtin.command"]["argv"] == ["/usr/bin/systemctl", "is-active", "ambit-controller-capture.service"]
            assert task["changed_when"] is False
