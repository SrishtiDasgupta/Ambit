from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_sensor_bundle_fault_v01.yml"
)


def _play() -> dict[str, object]:
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_launcher_pins_one_bundle_runtime_and_both_verifiers() -> None:
    play = _play()
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert play["vars"]["ambit_negative_bundle_cells"] == [
        {
            "cell": "n09-missing-evidence",
            "outcome": "blocked-missing-evidence",
        },
        {
            "cell": "n10-manifest-consistent-substitution",
            "outcome": "semantic-replay-rejected-substitution",
        },
    ]
    assert "ambit_negative_bundle_baseline_manifest_sha256" in source
    assert "ambit_negative_bundle_python_sha256" in source
    assert "ambit_negative_bundle_runtime_zipapp_sha256" in source
    assert "ambit_negative_bundle_target_verifier_sha256" in source
    assert "ambit_negative_bundle_fault_verifier_sha256" in source
    assert "ambit_negative_bundle_cli_sha256" in source
    assert "PYTHONPATH" in source
    assert "src.ambit.production_negative_sensor_bundle_fault_cli" in source


def test_launcher_uses_fresh_paths_and_replays_each_cell() -> None:
    play = _play()
    tasks = play["tasks"]
    names = [task["name"] for task in tasks]
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "Require unused campaign and cell destinations" in names
    assert "Create production-bound N09 and N10 receipts" in names
    assert "Independently replay production-bound N09 and N10 receipts" in names
    assert names.index(
        "Create production-bound N09 and N10 receipts"
    ) < names.index(
        "Independently replay production-bound N09 and N10 receipts"
    )
    assert (
        "{{ ambit_negative_bundle_destination }}/n09-missing-evidence.partial"
        in source
    )
    assert (
        "{{ ambit_negative_bundle_destination }}/n10-manifest-consistent-substitution.partial"
        in source
    )
    assert "force: true" not in source
    assert "state: absent" not in source


def test_launcher_requires_exact_results_and_replays_as_evidence_owner() -> None:
    play = _play()
    tasks = play["tasks"]
    names = [task["name"] for task in tasks]
    assertions = next(
        task
        for task in tasks
        if task["name"] == "Require exact production-bound negative results"
    )["ansible.builtin.assert"]["that"]
    transfer = next(
        task
        for task in tasks
        if task["name"] == "Transfer negative campaign ownership"
    )
    owner_replay = next(
        task
        for task in tasks
        if task["name"] == "Replay production-bound faults as evidence owner"
    )

    assert any("production-seven-channel-sensor-bundle" in item for item in assertions)
    assert any("disposable-copy" in item for item in assertions)
    assert any("item.outcome" in item for item in assertions)
    assert "mode" not in transfer["ansible.builtin.file"]
    assert transfer["ansible.builtin.file"]["recurse"] is True
    assert owner_replay["become_user"] == "{{ ambit_negative_bundle_owner }}"
    assert names.index("Require exact production-bound negative results") < names.index(
        "Transfer negative campaign ownership"
    )
    assert names.index("Transfer negative campaign ownership") < names.index(
        "Replay production-bound faults as evidence owner"
    )
    assert "Require matching evidence-owner replay" in names
