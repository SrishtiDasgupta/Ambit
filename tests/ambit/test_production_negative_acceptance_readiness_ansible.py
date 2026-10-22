from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_acceptance_readiness_v01.yml"
)


def test_g10_launcher_semantically_replays_source_and_binding() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_negative_acceptance_source_packages" in payload
    assert "force: true" not in payload
    assert "state: absent" not in payload
    assert "rm " not in payload

    source_replay = tasks["Semantically replay exact-ten source before G10 binding"]
    assert "production_negative_acceptance_assembly_cli" in str(
        source_replay["ansible.builtin.command"]["argv"]
    )
    assert "verify" in str(source_replay)

    assert "Create source-bound G10 readiness binding" in tasks
    assert "Replay G10 readiness binding as root" in tasks
    owner = tasks["Replay G10 readiness binding as evidence owner"]
    assert owner["become_user"] == "{{ ambit_g10_owner }}"


def test_g10_launcher_is_digest_bound_and_atomic() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert "Require unused G10 destination boundaries" in tasks
    assert "Require exact G10 controls" in tasks
    assert "ambit_g10_source_manifest_sha256" in payload
    assert "ambit_g10_adapter_sha256" in payload
    assert "ambit_g10_package_sha256" in payload
    assert "ambit_g10_package_cli_sha256" in payload
