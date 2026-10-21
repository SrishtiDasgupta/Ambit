from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_sensor_bundle_preservation_v01.yml"
)


def test_negative_receipt_preservation_replays_and_archives_exact_source() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_negative_preservation_source_manifest_sha256" in payload
    assert "ambit_negative_preservation_runtime_zipapp_sha256" in payload
    assert "ambit_negative_preservation_target_verifier_sha256" in payload
    assert "ambit_negative_preservation_fault_verifier_sha256" in payload
    assert "force: true" not in payload
    assert "state: absent" not in payload

    replay = tasks["Semantically replay the negative receipt before preservation"]
    assert replay["ansible.builtin.command"]["argv"] == [
        "{{ ambit_negative_preservation_python }}",
        "-m",
        "src.ambit.production_negative_sensor_bundle_fault_cli",
        "verify",
        "{{ ambit_negative_preservation_source_root }}",
        "--target-verifier",
        "{{ ambit_negative_preservation_target_verifier }}",
        "--verifier",
        "{{ ambit_negative_preservation_fault_verifier }}",
    ]
    assert replay["environment"] == (
        "{{ ambit_negative_preservation_environment }}"
    )

    archived = tasks["Independently verify every archived negative receipt byte"]
    assert archived["ansible.builtin.command"]["argv"] == [
        "{{ ambit_negative_preservation_python }}",
        "-m",
        "src.ambit.production_evidence_preservation_cli",
        "{{ ambit_negative_preservation_partial }}",
        "{{ ambit_negative_preservation_kind }}",
        "{{ ambit_negative_preservation_id }}",
    ]
    assert archived["environment"] == replay["environment"]
    owner_replay = tasks["Replay published preservation as evidence owner"]
    assert owner_replay["become_user"] == (
        "{{ ambit_negative_preservation_owner }}"
    )
    assert "Require matching evidence-owner preservation replay" in tasks


def test_negative_receipt_preservation_is_cell_specific_and_fail_closed() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    assertions = tasks["Require exact negative receipt replay"][
        "ansible.builtin.assert"
    ]["that"]

    assert "ambit_negative_preservation_cell in" in payload
    assert any("ambit_negative_preservation_cell" in item for item in assertions)
    assert any("ambit_negative_preservation_outcome" in item for item in assertions)
    assert any("production-seven-channel-sensor-bundle" in item for item in assertions)
    assert "Require unused negative preservation paths" in tasks
    assert "Atomically publish negative receipt preservation" in tasks
