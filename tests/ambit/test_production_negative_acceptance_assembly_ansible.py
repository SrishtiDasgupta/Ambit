from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_negative_acceptance_assembly_v01.yml"
)


def test_exact_ten_launcher_is_single_node_source_bound_and_replayed() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    source = PLAYBOOK.read_text(encoding="utf-8")
    names = [task["name"] for task in play["tasks"]]

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert play["vars"]["ambit_negative_acceptance_cells"] == [
        "n01-delayed-terminal-accounting",
        "n02-exhausted-terminal-accounting",
        "n03-verified-empty-final-job",
        "n04-terminal-source-substitution",
        "n05-pre-release-cancellation",
        "n06-workload-timeout",
        "n07-collector-terminal-failure",
        "n08-interrupted-publication",
        "n09-missing-evidence",
        "n10-manifest-consistent-substitution",
    ]
    assert "Require exact ordered source package declarations" in names
    assert "Semantically assemble exact-ten negative acceptance" in names
    assert "Replay exact-ten package as root" in names
    assert "Replay exact-ten package as evidence owner" in names
    assert "src.ambit.production_negative_acceptance_assembly_cli" in source
    assert "ambit_negative_acceptance_runtime_zipapp_sha256" in source
    assert "ambit_negative_acceptance_compatibility_manifest_sha256" in source
    assert "state: absent" not in source
    assert "force: true" not in source
    assert "rm " not in source


def test_exact_ten_launcher_freezes_declared_sources_in_plan() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert '"n01-delayed-terminal-accounting","source":"qualification-fixture"' in source
    assert '"n04-terminal-source-substitution","source":"qualification-fixture"' in source
    assert '"n05-pre-release-cancellation","source":"native-platform"' in source
    assert '"n08-interrupted-publication","source":"native-platform"' in source
    assert '"n09-missing-evidence","source":"disposable-copy"' in source
    assert '"n10-manifest-consistent-substitution","source":"disposable-copy"' in source
