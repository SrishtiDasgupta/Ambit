from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/controller_capture_qualification_v01.yml"


def play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_qualification_targets_the_login_host_and_retains_receiver_epoch():
    value = play()
    assert value["hosts"] == "login"
    assert value["become_user"] == "root"
    configuration = value["vars"]["ambit_controller_qualifier_configuration"]
    assert configuration["producer_runtime_sha256"] == "{{ ambit_controller_qualifier_receiver.runtime_sha256 }}"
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
    assert any("nominal-controller-capture-and-peer-cells-passed" in item for item in checks)
    assert any("ambit_controller_qualifier_created == ambit_controller_qualifier_verified" in item for item in checks)
