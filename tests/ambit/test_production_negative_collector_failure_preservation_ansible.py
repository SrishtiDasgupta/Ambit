from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "production_negative_collector_failure_preservation_v01.yml"


def test_n07_preservation_replays_semantics_and_every_archived_byte() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    payload = PLAYBOOK.read_text(encoding="utf-8")
    tasks = {task["name"]: task for task in play["tasks"]}
    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_n07_preservation_source_manifest_sha256" in payload
    assert "ambit_n07_preservation_evidence_sha256" in payload
    assert "force: true" not in payload
    assert "state: absent" not in payload
    assert "ansible.builtin.shell:" not in payload
    replay = tasks["Semantically replay N07 before preservation"]
    assert "src.ambit.production_negative_collector_failure_package_cli" in replay["ansible.builtin.command"]["argv"]
    archived = tasks["Independently verify every archived N07 byte"]
    assert "src.ambit.production_evidence_preservation_cli" in archived["ansible.builtin.command"]["argv"]
    assert archived["environment"] == replay["environment"]
    assert tasks["Replay published N07 preservation as evidence owner"]["become_user"] == "{{ ambit_n07_preservation_owner }}"


def test_n07_preservation_is_exact_atomic_and_fail_closed() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    assertions = tasks["Require exact N07 semantic replay"]["ansible.builtin.assert"]["that"]
    assert any("n07-collector-terminal-failure" in item for item in assertions)
    assert any("native-platform" in item for item in assertions)
    assert any("trace-unqualified-independent-finalization" in item for item in assertions)
    assert "Require unused N07 preservation paths" in tasks
    assert "Atomically publish N07 preservation" in tasks
