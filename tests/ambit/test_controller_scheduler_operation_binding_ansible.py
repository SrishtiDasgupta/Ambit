from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "controller_scheduler_operation_binding_v01.yml"
)


def _tasks() -> dict[str, dict[str, object]]:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    return {item["name"]: item for item in play["tasks"]}


def test_launcher_pins_sources_replays_gateway_and_uses_immutable_runtime() -> None:
    tasks = _tasks()
    inputs = tasks[
        "Inspect exact controller scheduler binding sources and runtime"
    ]["loop"]
    assert len(inputs) == 10
    gateway = tasks[
        "Independently replay the controller gateway source package"
    ]["ansible.builtin.command"]["argv"]
    create = tasks[
        "Materialize controller scheduler-operation cross-source binding"
    ]
    assert "verify" in gateway
    assert "src.ambit.controller_scheduler_operation_cli" in gateway
    assert create["args"]["chdir"] == "/"
    assert create["environment"]["PYTHONPATH"] == (
        "{{ ambit_controller_scheduler_binding_runtime_zipapp }}"
    )


def test_launcher_binds_reconciliation_report_and_replays_result() -> None:
    tasks = _tasks()
    upstream = tasks[
        "Require source-bound gateway and scheduler-origin identities"
    ]["ansible.builtin.assert"]["that"]
    replay = tasks[
        "Independently replay controller scheduler-operation binding"
    ]["ansible.builtin.command"]["argv"]
    create = tasks[
        "Materialize controller scheduler-operation cross-source binding"
    ]["ansible.builtin.command"]["argv"]
    final = tasks["Require exact cross-source binding replay"][
        "ansible.builtin.assert"
    ]["that"]
    assert any("reconciliation_result_sha256" in item for item in upstream)
    assert any("result_disposition" in item for item in upstream)
    assert "{{ ambit_controller_scheduler_binding_gateway_manifest }}" in create
    assert (
        "{{ ambit_controller_scheduler_binding_reconciliation_report }}" in create
    )
    assert "--gateway-manifest-sha256" in create
    assert "--slurm-reconciliation-report-sha256" in create
    assert "verify" in replay
    assert any("expected_status" in item for item in final)


def test_launcher_refuses_destination_reuse_and_transfers_only_after_replay() -> None:
    tasks = _tasks()
    names = list(tasks)
    destinations = tasks[
        "Require unused controller scheduler binding destinations"
    ]["ansible.builtin.assert"]["that"]
    assert any("stat.exists" in item for item in destinations)
    assert names.index("Require exact cross-source binding replay") < names.index(
        "Transfer controller scheduler-operation binding ownership"
    )
