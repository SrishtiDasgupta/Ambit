from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "production_seven_channel_qualification_v01.yml"
)


def test_playbook_runs_one_pinned_root_coordinator_inside_the_allocation() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    execute = tasks["Execute the trusted coordinator in one overlapping Slurm step"]
    argv = execute["ansible.builtin.command"]["argv"]

    assert play["become"] is True
    assert "'--jobid=' + (ambit_p7_job_id | string)" in argv
    assert "--overlap" in argv
    assert not any("--uid" in item for item in argv)
    assert "--export=NIL" in argv
    assert "ambit_p7_coordinator" in argv
    assert "+ ambit_p7_cli_argv" in argv
    assert execute["failed_when"] is False
    assert "ansible.builtin.shell" not in execute


def test_playbook_freezes_all_channels_and_releases_the_holder_after_execution() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    channels = play["vars"]["ambit_p7_channels"]
    names = [item["channel"] for item in channels]
    assert names == [
        "process-lifecycle",
        "filesystem",
        "network-service",
        "credential-context",
        "slurm",
        "apptainer",
        "device-accelerator",
    ]
    tasks = {task["name"]: task for task in play["tasks"]}
    assert "Release the ordinary-user allocation holder" in tasks
    require = tasks["Require successful joint qualification after releasing the holder"]
    assert "ambit_p7_execution.rc == 0" in require["ansible.builtin.assert"]["that"]
