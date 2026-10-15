from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "controller_scheduler_gateway_qualification_v01.yml"
)


def _tasks() -> dict[str, dict[str, object]]:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    return {item["name"]: item for item in play["tasks"]}


def test_gateway_qualification_is_ordinary_user_and_non_mutating() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = _tasks()
    execute = tasks[
        "Execute one real read-only scheduler query through the gateway"
    ]["ansible.builtin.command"]["argv"]

    assert play["become"] is False
    assert "--operation" in execute
    assert execute[execute.index("--operation") + 1] == "query"
    assert execute[-4:] == [
        "--",
        "show",
        "job",
        "{{ ambit_controller_gateway_job_id | string }}",
    ]
    assert "/usr/bin/sbatch" not in execute


def test_gateway_qualification_pins_inputs_and_refuses_reuse() -> None:
    tasks = _tasks()
    destinations = tasks["Inspect final and retained partial evidence paths"][
        "loop"
    ]
    assert destinations == [
        "{{ ambit_controller_gateway_evidence_root }}",
        "{{ ambit_controller_gateway_partial }}",
    ]
    require_unused = tasks["Require unused controller gateway evidence paths"][
        "ansible.builtin.assert"
    ]["that"]
    assert "not item.stat.exists" in require_unused

    inspect = tasks["Inspect exact controller gateway qualification inputs"]
    assert inspect["ansible.builtin.stat"]["follow"] is False
    assert inspect["ansible.builtin.stat"]["checksum_algorithm"] == "sha256"
    paths = {item["path"] for item in inspect["loop"]}
    assert paths == {
        "{{ ambit_controller_gateway_python }}",
        "{{ ambit_controller_gateway_executable }}",
        "{{ ambit_controller_gateway_normalizer }}",
        "{{ ambit_controller_gateway_source_manifest }}",
        "{{ ambit_controller_gateway_scontrol }}",
    }


def test_gateway_qualification_replays_and_preserves_unresolved_claims() -> None:
    tasks = _tasks()
    verify = tasks["Independently replay the sealed controller gateway package"][
        "ansible.builtin.command"
    ]["argv"]
    assert "verify" in verify
    assert "{{ ambit_controller_gateway_evidence_root }}" in verify

    assertions = tasks[
        "Require exact fail-closed controller gateway semantics"
    ]["ansible.builtin.assert"]["that"]
    assert any("controller_observed_identity" in item for item in assertions)
    assert any(
        "payload.initiator.canonical_identity == none" in item
        for item in assertions
    )
    assert any(
        "payload.resource.canonical_identity == none" in item
        for item in assertions
    )
    assert any("correlation_status == 'single-source'" in item for item in assertions)
