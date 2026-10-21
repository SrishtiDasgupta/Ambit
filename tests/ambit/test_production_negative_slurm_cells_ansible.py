from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy" / "ansible" / "production_negative_slurm_cells_v01.yml"
)


def _play() -> dict[str, object]:
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_launcher_freezes_four_cells_and_pins_runtime() -> None:
    play = _play()
    payload = PLAYBOOK.read_text(encoding="utf-8")

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert play["vars"]["ambit_negative_slurm_expected_cells"] == [
        {
            "cell": "n01-delayed-terminal-accounting",
            "outcome": "published-after-terminal-retry",
        },
        {
            "cell": "n02-exhausted-terminal-accounting",
            "outcome": "partial-terminal-accounting-not-observed",
        },
        {
            "cell": "n03-verified-empty-final-job",
            "outcome": "consistent-with-empty-final-job",
        },
        {
            "cell": "n04-terminal-source-substitution",
            "outcome": "creation-rejected-source-changed",
        },
    ]
    for name in (
        "ambit_negative_slurm_python_sha256",
        "ambit_negative_slurm_runtime_zipapp_sha256",
        "ambit_negative_slurm_verifier_sha256",
        "ambit_negative_slurm_packager_sha256",
        "ambit_negative_slurm_cli_sha256",
        "source_anchor_sha256",
        "source_evidence_sha256",
    ):
        assert name in payload
    assert "PYTHONPATH" in payload


def test_launcher_seals_replays_and_transfers_without_deletion() -> None:
    play = _play()
    tasks = {task["name"]: task for task in play["tasks"]}
    payload = PLAYBOOK.read_text(encoding="utf-8")

    assert "Require real sources and an unused campaign destination" in tasks
    assert "Materialize four source-bound negative Slurm packages" in tasks
    assert "Semantically replay declared negative Slurm sources" in tasks
    assert "Require exact declared negative Slurm source replay" in tasks
    assert "Independently replay four negative Slurm packages" in tasks
    assert "Require exact negative Slurm package results" in tasks
    assert "Replay negative Slurm packages as evidence owner" in tasks
    assert "Require matching evidence-owner negative Slurm replay" in tasks
    assert tasks["Replay negative Slurm packages as evidence owner"][
        "become_user"
    ] == "{{ ambit_negative_slurm_owner }}"
    assert "state: absent" not in payload
    assert "force: true" not in payload


def test_launcher_preserves_fixture_and_native_claim_boundaries() -> None:
    play = _play()
    permitted = play["vars"]["ambit_negative_slurm_permitted_sources"]

    assert permitted["n01-delayed-terminal-accounting"] == [
        "native-platform",
        "qualification-fixture",
    ]
    assert permitted["n03-verified-empty-final-job"] == [
        "native-platform",
        "qualification-fixture",
    ]
    assert "native-platform" not in permitted[
        "n04-terminal-source-substitution"
    ]
