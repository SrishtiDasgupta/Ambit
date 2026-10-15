from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "controller_scheduler_gateway_recovery_v01.yml"
)


def _play() -> dict[str, object]:
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def _tasks() -> dict[str, dict[str, object]]:
    return {item["name"]: item for item in _play()["tasks"]}


def test_recovery_runs_as_ordinary_user_and_never_removes_or_renames_source() -> None:
    play = _play()
    tasks = _tasks()
    create = tasks[
        "Materialize recovery without modifying or resuming the source"
    ]["ansible.builtin.command"]["argv"]
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert play["become"] is False
    assert "recover" in create
    assert "{{ ambit_controller_recovery_source_partial }}" in create
    assert "ansible.builtin.file" not in text
    assert "state: absent" not in text
    assert "ansible.builtin.shell" not in text


def test_recovery_requires_unused_destination_and_exact_runtime() -> None:
    tasks = _tasks()
    request = tasks[
        "Require one explicit controller scheduler recovery request"
    ]["ansible.builtin.assert"]["that"]
    paths = tasks[
        "Require one real partial source and unused recovery paths"
    ]["ansible.builtin.assert"]["that"]
    assert any("execution_uid" in item for item in request)
    assert any("execution_gid" in item for item in request)
    assert any("results[0].stat.isdir" in item for item in paths)
    assert any("results[0].stat.mode == '0700'" in item for item in paths)
    assert any("results[0].stat.uid" in item for item in paths)
    assert any("results[0].stat.gid" in item for item in paths)
    assert any("results[1].stat.exists" in item for item in paths)
    assert any("results[2].stat.exists" in item for item in paths)

    runtime = tasks["Inspect exact controller scheduler recovery runtime"]
    assert runtime["ansible.builtin.stat"]["checksum_algorithm"] == "sha256"
    assert len(runtime["loop"]) == 4


def test_recovery_is_independently_replayed_and_phase_bound() -> None:
    tasks = _tasks()
    replay = tasks[
        "Independently replay the controller scheduler recovery"
    ]["ansible.builtin.command"]["argv"]
    assertions = tasks["Require exact no-resume recovery semantics"][
        "ansible.builtin.assert"
    ]["that"]

    assert "verify-recovery" in replay
    assert any("created ==" in item for item in assertions)
    assert any("expected_phase" in item for item in assertions)
    assert any("original_publication_completed == false" in item for item in assertions)
