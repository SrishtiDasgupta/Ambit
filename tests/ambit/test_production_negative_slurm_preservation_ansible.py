from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_slurm_preservation_v01.yml"
)


def test_preservation_replays_and_archives_one_exact_cell() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    for name in (
        "ambit_negative_slurm_preservation_source_manifest_sha256",
        "ambit_negative_slurm_preservation_runtime_zipapp_sha256",
        "ambit_negative_slurm_preservation_verifier_sha256",
        "ambit_negative_slurm_preservation_packager_sha256",
        "ambit_negative_slurm_preservation_cli_sha256",
    ):
        assert name in payload
    assert "Semantically replay negative Slurm package before preservation" in tasks
    assert "Independently verify every archived negative Slurm byte" in tasks
    assert "Replay published negative Slurm preservation as evidence owner" in tasks
    assert tasks[
        "Replay published negative Slurm preservation as evidence owner"
    ]["become_user"] == "{{ ambit_negative_slurm_preservation_owner }}"


def test_preservation_is_fresh_cell_specific_and_non_destructive() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    outcomes = play["vars"]["ambit_negative_slurm_preservation_outcomes"]

    assert tuple(outcomes) == (
        "n01-delayed-terminal-accounting",
        "n02-exhausted-terminal-accounting",
        "n03-verified-empty-final-job",
        "n04-terminal-source-substitution",
    )
    assert "Require a real source and unused preservation paths" in tasks
    assert "Atomically publish negative Slurm preservation" in tasks
    assert "Require matching evidence-owner negative Slurm replay" in tasks
    assert "state: absent" not in payload
    assert "force: true" not in payload
