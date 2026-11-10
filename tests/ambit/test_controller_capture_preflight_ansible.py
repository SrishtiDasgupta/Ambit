from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/controller_capture_preflight_v01.yml"


def play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_preflight_is_single_login_host_and_rejects_unpinned_build_inputs() -> None:
    value = play()
    assert value["hosts"] == "login"
    assert value["gather_facts"] is False
    checks = value["tasks"][0]["ansible.builtin.assert"]["that"]
    assert "ansible_play_hosts_all | length == 1" in checks
    assert "inventory_hostname == (groups['login'] | first)" in checks
    assert any("ambit_controller_preflight_runtime_sha256 is match" in item for item in checks)
    assert any("ambit_controller_preflight_provenance_sha256 is match" in item for item in checks)
    tasks = {task["name"]: task for task in value["tasks"]}
    sources = tasks["Inspect exact prepared controller runtime and provenance"]["loop"]
    assert len(sources) == 2
    verification = tasks["Require unchanged regular prepared runtime sources"]["ansible.builtin.assert"]["that"]
    assert "item.stat.checksum | default('') == item.item.sha256" in verification
    assert "not (item.stat.islnk | default(true))" in verification


def test_every_remote_operation_is_read_only_and_no_workload_is_launched() -> None:
    allowed = {"ansible.builtin.assert", "ansible.builtin.stat", "ansible.builtin.slurp",
               "ansible.builtin.find", "ansible.builtin.set_fact", "ansible.builtin.command", "ansible.builtin.debug"}
    for task in play()["tasks"]:
        actions = [key for key in task if key.startswith("ansible.builtin.")]
        assert len(actions) == 1
        assert actions[0] in allowed
        if actions[0] == "ansible.builtin.command":
            assert task[actions[0]]["argv"] == ["/usr/bin/df", "-B1", "--output=target,avail,pcent", "/var/tmp", "/nfshome"]
            assert task["changed_when"] is False


def test_discovery_is_bounded_and_never_follows_staging_symlinks() -> None:
    for task in play()["tasks"]:
        if "ansible.builtin.find" in task:
            action = task["ansible.builtin.find"]
            assert action["recurse"] is False
            assert action["follow"] is False
    tasks = {task["name"]: task for task in play()["tasks"]}
    candidates = tasks["Select bounded prepared process source candidates"]["ansible.builtin.set_fact"]
    assert "[-3:]" in candidates["ambit_controller_preflight_process_builds"]
    report = tasks["Report controller-host prerequisites without admitting a qualification"]["ansible.builtin.debug"]["msg"]
    assert report["verification"] == "diagnostic-read-only"
    assert report["qualification"] == "pending"
    assert report["full_workflow_qualified"] is False
    assert report["build_verification"] == "source-digests-match"
