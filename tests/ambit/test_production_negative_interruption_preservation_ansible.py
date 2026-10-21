from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_interruption_preservation_v01.yml"
)


def test_n08_preservation_replays_source_and_every_archived_byte() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_n08_preservation_source_manifest_sha256" in payload
    assert "ambit_n08_preservation_runtime_zipapp_sha256" in payload
    assert "ambit_n08_preservation_target_verifier_sha256" in payload
    assert "ambit_n08_preservation_package_verifier_sha256" in payload
    assert "force: true" not in payload
    assert "state: absent" not in payload

    replay = tasks["Semantically replay N08 before preservation"]
    assert "src.ambit.production_negative_interruption_package_cli" in replay[
        "ansible.builtin.command"
    ]["argv"]
    assert replay["environment"] == "{{ ambit_n08_preservation_environment }}"

    archived = tasks["Independently verify every archived N08 byte"]
    assert "src.ambit.production_evidence_preservation_cli" in archived[
        "ansible.builtin.command"
    ]["argv"]
    assert archived["environment"] == replay["environment"]
    assert tasks["Replay published N08 preservation as evidence owner"][
        "become_user"
    ] == "{{ ambit_n08_preservation_owner }}"


def test_n08_preservation_is_exact_and_fail_closed() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    assertions = tasks["Require exact N08 semantic replay"][
        "ansible.builtin.assert"
    ]["that"]

    assert any("n08-interrupted-publication" in item for item in assertions)
    assert any("native-platform" in item for item in assertions)
    assert any("partial-classified-no-resume" in item for item in assertions)
    assert any("ambit_n08_preservation_milestones" in item for item in assertions)
    assert "Require unused N08 preservation paths" in tasks
    assert "Atomically publish N08 preservation" in tasks

