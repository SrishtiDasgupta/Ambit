from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_acceptance_preservation_v01.yml"
)


def test_exact_ten_preservation_replays_source_and_every_archived_byte() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_negative_acceptance_source_manifest_sha256" in payload
    assert "ambit_negative_acceptance_runtime_zipapp_sha256" in payload
    assert "ambit_negative_acceptance_source_packages" in payload
    assert "force: true" not in payload
    assert "state: absent" not in payload
    assert "rm " not in payload

    replay = tasks["Semantically replay exact-ten source before preservation"]
    argv = replay["ansible.builtin.command"]["argv"]
    assert "src.ambit.production_negative_acceptance_assembly_cli" in str(argv)
    assert "verify" in str(argv)
    assert "ambit_negative_acceptance_source_argv" in str(argv)

    archived = tasks["Independently verify every archived exact-ten byte"]
    assert archived["ansible.builtin.command"]["argv"] == [
        "{{ ambit_negative_acceptance_python }}",
        "-m",
        "src.ambit.production_evidence_preservation_cli",
        "{{ ambit_negative_acceptance_preservation_partial }}",
        "{{ ambit_negative_acceptance_preservation_kind }}",
        "{{ ambit_negative_acceptance_campaign_id }}",
    ]
    owner_replay = tasks["Replay published exact-ten preservation as evidence owner"]
    assert owner_replay["become_user"] == "{{ ambit_negative_acceptance_owner }}"
    assert "Require matching evidence-owner preservation replay" in tasks


def test_exact_ten_preservation_is_manifest_bound_and_atomic() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert "Require unused exact-ten preservation paths" in tasks
    assert "Require exact source package manifests" in tasks
    assert "Require exact regular preservation controls" in tasks
    assert "Atomically publish exact-ten preservation" in tasks
    assert "ambit_negative_acceptance_source_manifest.stat.checksum" in payload
    assert "ambit.production-evidence-preservation/v0.1" in payload
