from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "production_sensor_bundle_package_v01.yml"


def test_playbook_seals_and_replays_exact_seven_channel_sources() -> None:
    play = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    channels = play["vars"]["ambit_bundle_channels"]

    assert [item["channel"] for item in channels] == [
        "process-lifecycle",
        "filesystem",
        "network-service",
        "credential-context",
        "slurm",
        "apptainer",
        "device-accelerator",
    ]
    assert [item["directory"] for item in channels] == [
        "{{ ambit_bundle_trusted_root }}/terminal/process-lifecycle",
        "{{ ambit_bundle_trusted_root }}/terminal/filesystem",
        "{{ ambit_bundle_trusted_root }}/terminal/network-service",
        "{{ ambit_bundle_trusted_root }}/live/credential-context",
        "{{ ambit_bundle_slurm_package }}",
        "{{ ambit_bundle_trusted_root }}/terminal/apptainer",
        "{{ ambit_bundle_trusted_root }}/live/device-accelerator",
    ]

    construct = tasks["Construct the immutable production bundle arguments"]
    create_argv = construct["ansible.builtin.set_fact"]["ambit_bundle_create_argv"]
    assert create_argv[:4] == [
        "{{ ambit_bundle_python }}",
        "-m",
        "src.ambit.production_sensor_bundle_package_cli",
        "create",
    ]
    create = tasks["Create the immutable production sensor bundle package"]
    assert create["ansible.builtin.command"]["argv"] == (
        "{{ ambit_bundle_create_argv }}"
    )
    assert create["ansible.builtin.command"]["chdir"] == "/"
    assert create["environment"] == "{{ ambit_bundle_runtime_environment }}"
    runtime_environment = play["vars"]["ambit_bundle_runtime_environment"]
    assert runtime_environment["PYTHONPATH"] == "{{ ambit_bundle_runtime_zipapp }}"
    assert runtime_environment["PYTHONDONTWRITEBYTECODE"] == "1"

    append = tasks["Append the frozen channel package order"]
    expression = append["ansible.builtin.set_fact"]["ambit_bundle_create_argv"]
    assert "['--channel', item.channel, item.directory]" in expression

    verify = tasks["Independently replay the production sensor bundle package"]
    assert verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_bundle_python }}",
        "-m",
        "src.ambit.production_sensor_bundle_package_cli",
        "verify",
        "{{ ambit_bundle_destination }}",
    ]
    assert verify["environment"] == create["environment"]
    assert verify["changed_when"] is False
    assert "force: true" not in PLAYBOOK.read_text(encoding="utf-8")


def test_ansible_accepts_sensor_bundle_package_playbook_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
