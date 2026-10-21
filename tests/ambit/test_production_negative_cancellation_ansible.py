from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy" / "ansible" / "production_negative_cancellation_v01.yml"
)


def _play() -> dict[str, object]:
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_n05_launcher_is_single_node_exact_job_and_pre_release() -> None:
    play = _play()
    source = PLAYBOOK.read_text(encoding="utf-8")
    names = [task["name"] for task in play["tasks"]]
    input_task = next(
        task
        for task in play["tasks"]
        if task["name"] == "Require one explicit N05 allocation request"
    )

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_n05_scancel_sha256" in source
    assert "ambit_n05_sacct_sha256" in source
    assert "ambit_n05_runtime_zipapp_sha256" in source
    assert "ambit_n05_verifier_sha256" in source
    assert (
        "src.ambit.production_negative_cancellation_qualification_linux_cli"
        in source
    )
    assert "Execute native N05 cancellation and package replay" in names
    assert "Verify allocation release remained absent" in names
    assert "Release the ordinary-user allocation holder" not in names
    assert input_task["ansible.builtin.assert"]["fail_msg"] == (
        "Production N05 qualification inputs are incomplete"
    )
    assert "fail_msg" not in input_task


def test_n05_launcher_replays_as_root_and_evidence_owner_without_cleanup() -> None:
    play = _play()
    source = PLAYBOOK.read_text(encoding="utf-8")
    names = [task["name"] for task in play["tasks"]]

    assert "Replay N05 package as root" in names
    assert "Replay N05 package as evidence owner" in names
    assert "Require matching root and evidence-owner N05 replay" in names
    assert "n05-pre-release-cancellation" in source
    assert "cancelled-before-release" in source
    assert "state: absent" not in source
    assert "force: true" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "\n          - rm\n" not in source
