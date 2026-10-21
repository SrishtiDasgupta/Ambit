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
    assert "ambit_p7_coordinator_argv" in argv
    assert "+ ambit_p7_cli_argv" in argv
    assert "+ ambit_p7_additional_cli_argv" in argv
    assert "ambit_p7_srun" not in argv
    assert execute["environment"] == "{{ ambit_p7_environment }}"
    assert "ambit_p7_execution_prefix | default" in play["vars"][
        "ambit_p7_coordinator_argv"
    ]
    assert "ambit_p7_extension_cli_argv | default" in play["vars"][
        "ambit_p7_additional_cli_argv"
    ]
    assert "ambit_p7_execution_environment | default" in play["vars"][
        "ambit_p7_environment"
    ]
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


def test_playbook_stages_the_verified_gate_inside_the_run_submission() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert play["vars"]["ambit_p7_staged_gate"] == (
        "{{ ambit_p7_allocation_release | dirname }}"
        "/ambit-production-gate-v01"
    )
    stage = tasks["Stage the verified production gate for this run"]
    assert stage["ansible.builtin.copy"]["src"] == "{{ ambit_p7_gate }}"
    assert stage["ansible.builtin.copy"]["dest"] == "{{ ambit_p7_staged_gate }}"
    assert stage["ansible.builtin.copy"]["remote_src"] is True
    assert stage["ansible.builtin.copy"]["force"] is False
    assert stage["ansible.builtin.copy"]["owner"] == "root"
    assert stage["ansible.builtin.copy"]["group"] == "root"

    inspect = tasks["Inspect the staged production gate"]
    assert inspect["ansible.builtin.stat"]["checksum_algorithm"] == "sha256"
    require = tasks["Require the exact staged production gate"]
    assertions = require["ansible.builtin.assert"]["that"]
    assert "ambit_p7_staged_gate_identity.stat.isreg" in assertions
    assert "ambit_p7_staged_gate_identity.stat.uid == 0" in assertions
    assert "ambit_p7_staged_gate_identity.stat.gid == 0" in assertions
    assert (
        "ambit_p7_staged_gate_identity.stat.checksum == ambit_p7_gate_sha256"
        in assertions
    )

    construct = tasks["Construct the immutable seven-channel coordinator arguments"]
    argv = construct["ansible.builtin.set_fact"]["ambit_p7_cli_argv"]
    coordinator_digest_index = argv.index("--coordinator-sha256")
    assert argv[coordinator_digest_index + 1] == "{{ ambit_p7_coordinator_sha256 }}"
    gate_index = argv.index("--gate")
    assert argv[gate_index + 1] == "{{ ambit_p7_staged_gate }}"


def test_playbook_rejects_mispaired_holder_before_staging_or_execution() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    values = play["tasks"]
    names = [item["name"] for item in values]
    decode = next(
        item
        for item in values
        if item["name"] == "Decode the ordinary-user Slurm step holder"
    )["ansible.builtin.set_fact"]
    require = next(
        item
        for item in values
        if item["name"] == "Require the requested Slurm step holder identity"
    )["ansible.builtin.assert"]
    assert "from_json" in str(decode)
    assert any("run_id" in value for value in require["that"])
    assert any("job_id" in value for value in require["that"])
    assert "expected run=" in require["fail_msg"]
    assert "observed run=" in require["fail_msg"]
    assert names.index(
        "Require the requested Slurm step holder identity"
    ) < names.index("Stage the verified production gate for this run")
    assert names.index(
        "Require the requested Slurm step holder identity"
    ) < names.index("Execute the trusted coordinator through the verified step bridge")
