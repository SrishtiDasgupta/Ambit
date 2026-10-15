from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "production_seven_channel_qualification_v01.yml"
)


def test_playbook_joins_one_user_held_step_before_running_root_coordinator() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    assert "Wait for the ordinary-user Slurm step holder" in tasks
    assert "Require a live regular ordinary-user step holder" in tasks
    execute = tasks["Execute the trusted coordinator through the verified step bridge"]
    argv = execute["ansible.builtin.command"]["argv"]

    assert play["become"] is True
    assert "ambit_p7_coordinator" in argv
    assert "+ ambit_p7_cli_argv" in argv
    assert "ambit_p7_srun" not in argv
    assert execute["failed_when"] is False
    assert "ansible.builtin.shell" not in execute


def test_playbook_bootstraps_and_verifies_the_trusted_production_parent() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    create = tasks["Create the trusted production evidence parents"]
    assert create["ansible.builtin.file"]["state"] == "directory"
    assert create["ansible.builtin.file"]["owner"] == "root"
    assert create["ansible.builtin.file"]["group"] == "root"
    assert create["ansible.builtin.file"]["mode"] == "0700"
    assert create["loop"] == [
        "/var/lib/ambit/production",
        "/var/lib/ambit/production/evidence",
    ]

    require = tasks["Require trusted production evidence parents"]
    assertions = require["ansible.builtin.assert"]["that"]
    assert "item.stat.isdir" in assertions
    assert "not item.stat.islnk" in assertions
    assert "item.stat.uid == 0" in assertions
    assert "item.stat.gid == 0" in assertions
    assert "item.stat.mode == '0700'" in assertions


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
