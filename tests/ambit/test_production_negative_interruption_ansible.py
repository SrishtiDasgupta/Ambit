from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "production_negative_interruption_v01.yml"


def _play() -> dict[str, object]:
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_n08_launcher_is_single_node_source_bound_and_fail_stop() -> None:
    play = _play()
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert play["vars"]["ambit_n08_milestones"] == [
        "controls-copied",
        "channels-copied",
        "terminal-published",
        "manifest-published",
    ]
    assert "ambit_n08_baseline_manifest_sha256" in source
    assert "ambit_n08_runtime_zipapp_sha256" in source
    assert "ambit_n08_interruption_sha256" in source
    assert "ambit_n08_package_verifier_sha256" in source
    assert "src.ambit.production_negative_sensor_bundle_interruption_cli" in source
    assert "src.ambit.production_negative_interruption_package_cli" in source
    assert "ambit_n08_interruptions.rc != 75" in source


def test_n08_launcher_retains_four_partials_and_never_resumes_them() -> None:
    play = _play()
    names = [task["name"] for task in play["tasks"]]
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "Interrupt publication at each durable milestone" in names
    assert "Require one retained partial for each milestone" in names
    assert "Create the immutable four-milestone N08 package" in names
    assert "Replay N08 as the evidence owner" in names
    assert names.index(
        "Require one retained partial for each milestone"
    ) < names.index("Create the immutable four-milestone N08 package")
    assert "partial-classified-no-resume" in source
    assert "preserve-and-redispatch" not in source
    assert "state: absent" not in source
    assert "force: true" not in source
    assert "rm " not in source


def test_n08_launcher_uses_fresh_intended_redispatch_and_package_paths() -> None:
    play = _play()
    names = [task["name"] for task in play["tasks"]]
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "Require unused N08 boundaries" in names
    assert "-redispatch" in source
    assert "-intended" in source
    assert ".partial" in source
    assert "Require matching root and evidence-owner N08 replay" in names

