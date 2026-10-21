from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_timeout_preservation_v01.yml"
)


def _play() -> dict[str, object]:
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_n06_preservation_replays_source_and_every_archived_byte() -> None:
    play = _play()
    payload = PLAYBOOK.read_text(encoding="utf-8")
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_n06_preservation_source_manifest_sha256" in payload
    assert "ambit_n06_preservation_evidence_sha256" in payload
    assert "ambit_n06_preservation_runtime_zipapp_sha256" in payload
    assert "ambit_n06_preservation_verifier_sha256" in payload
    assert "force: true" not in payload
    assert "state: absent" not in payload
    assert "ansible.builtin.shell:" not in payload

    replay = tasks["Semantically replay N06 before preservation"]
    assert "src.ambit.production_negative_timeout_package_cli" in replay[
        "ansible.builtin.command"
    ]["argv"]
    archived = tasks["Independently verify every archived N06 byte"]
    assert "src.ambit.production_evidence_preservation_cli" in archived[
        "ansible.builtin.command"
    ]["argv"]
    assert archived["environment"] == replay["environment"]
    assert tasks["Replay published N06 preservation as evidence owner"][
        "become_user"
    ] == "{{ ambit_n06_preservation_owner }}"


def test_n06_preservation_is_exact_atomic_and_fail_closed() -> None:
    play = _play()
    tasks = {task["name"]: task for task in play["tasks"]}
    assertions = tasks["Require exact N06 semantic replay"][
        "ansible.builtin.assert"
    ]["that"]

    assert any("n06-workload-timeout" in item for item in assertions)
    assert any("native-platform" in item for item in assertions)
    assert any("timeout-with-recoverable-finalization" in item for item in assertions)
    assert any("evidence_sha256" in item for item in assertions)
    assert "Require unused N06 preservation paths" in tasks
    assert "Atomically publish N06 preservation" in tasks
