from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/controller_capture_qualification_v01.yml"


def play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_qualification_targets_login_and_isolates_the_new_receiver_epoch():
    value = play()
    assert value["hosts"] == "login"
    assert value["become_user"] == "root"
    configuration = value["vars"]["ambit_controller_qualifier_configuration"]
    assert configuration["schema_version"] == "ambit.controller-capture-qualification-configuration/v0.2"
    assert configuration["producer_runtime_sha256"] == "{{ ambit_controller_qualifier_runtime_sha256 }}"
    assert configuration["producer_runtime"] == configuration["runtime"]
    assert configuration["process_profile_sha256"] == "{{ ambit_controller_qualifier_receiver.process_profile_sha256 }}"
    assert configuration["runtime_sha256"] == "{{ ambit_controller_qualifier_runtime_sha256 }}"
    assert "systemd" not in PLAYBOOK.read_text(encoding="utf-8")


def test_root_qualifier_is_immutable_and_replay_is_a_separate_process():
    tasks = {item["name"]: item for item in play()["tasks"]}
    copy = tasks["Install immutable qualification runtime"]["ansible.builtin.copy"]
    assert copy["force"] is False
    assert copy["owner"] == "root"
    assert copy["mode"] == "0555"
    run = tasks["Run bounded controller capture qualification"]
    replay = tasks["Independently replay controller capture qualification"]
    for task, action in ((run, "run"), (replay, "verify")):
        argv = task["ansible.builtin.command"]["argv"]
        assert argv[:3] == ["/usr/bin/python3.10", "-I", "-S"]
        assert "src.ambit.controller_capture_qualification" in argv
        assert action in argv
        assert "--configuration-sha256" in argv
        assert task["args"]["chdir"] == "/"
    assert run["async"] == 750
    assert run["poll"] == 5
    assert "--manifest-sha256" in replay["ansible.builtin.command"]["argv"]


def test_output_requires_scoped_results_and_preserves_unknown_full_workflow():
    tasks = {item["name"]: item for item in play()["tasks"]}
    checks = tasks["Require exact scoped qualification replay"]["ansible.builtin.assert"]["that"]
    assert any("full_workflow_qualified == false" in item for item in checks)
    assert any("scientific_measurement == false" in item for item in checks)
    assert any("slurm_submissions == 0" in item for item in checks)
    assert any("paired-controller-process-filesystem-and-peer-cells-passed" in item for item in checks)
    assert any("filesystem_lost_record_count" in item for item in checks)
    assert any("ambit_controller_qualifier_created == ambit_controller_qualifier_verified" in item for item in checks)


def test_filesystem_operating_point_is_pinned_before_running_and_release_covers_both_sensors():
    value = play()
    tasks = {item["name"]: item for item in value["tasks"]}
    profile = value["vars"]["ambit_controller_qualifier_filesystem_profile"]
    assert profile["ring_capacity_bytes"] == 262144
    assert profile["drain_interval_microseconds"] == 1000
    assert "ambit_controller_qualifier_process_profile.cgroup_probe" in profile["cgroup_probe"]
    release = value["vars"]["ambit_controller_qualifier_release_inputs"]
    assert set(release) == {"runtime_sha256", "filesystem_collector_sha256", "filesystem_bpf_sha256", "process_profile_sha256"}
    freeze = tasks["Freeze filesystem operating point before any controller starts"]["ansible.builtin.copy"]
    assert freeze["force"] is False and freeze["mode"] == "0400" and freeze["owner"] == "root"
    installed = tasks["Require exact trusted filesystem collector before execution"]["ansible.builtin.assert"]["that"]
    assert any("checksum" in item and "item.item.sha256" in item for item in installed)
    names = [item["name"] for item in value["tasks"]]
    assert names.index("Freeze filesystem operating point before any controller starts") < names.index("Run bounded controller capture qualification")
