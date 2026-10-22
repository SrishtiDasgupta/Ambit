from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_acceptance_readiness_preservation_v01.yml"
)


def test_g10_preservation_replays_source_and_every_archived_byte() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "force: true" not in payload
    assert "state: absent" not in payload
    assert "rm " not in payload

    replay = tasks["Replay source-bound G10 package before preservation"]
    assert "production_negative_acceptance_readiness_package_cli" in str(
        replay["ansible.builtin.command"]["argv"]
    )
    assert "verify" in str(replay)

    archived = tasks["Independently verify every archived G10 byte"]
    assert archived["ansible.builtin.command"]["argv"] == [
        "{{ ambit_g10_preservation_python }}",
        "-m",
        "src.ambit.production_evidence_preservation_cli",
        "{{ ambit_g10_preservation_partial }}",
        "{{ ambit_g10_preservation_kind }}",
        "{{ ambit_g10_preservation_id }}",
    ]
    owner = tasks["Replay published G10 preservation as evidence owner"]
    assert owner["become_user"] == "{{ ambit_g10_preservation_owner }}"


def test_g10_preservation_is_manifest_bound_and_atomic() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert "Require unused G10 preservation paths" in tasks
    assert "Require exact G10 source manifests" in tasks
    assert "Require exact G10 preservation controls" in tasks
    assert "Atomically publish G10 preservation" in tasks
    assert "ambit_g10_preservation_source_manifest_sha256" in payload
    assert "ambit_g10_preservation_runtime_zipapp_sha256" in payload
    assert "ambit.production-evidence-preservation/v0.1" in payload
