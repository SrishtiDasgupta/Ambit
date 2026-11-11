from __future__ import annotations

import json
from pathlib import Path
import os

import pytest

from src.ambit.controller_capture_launcher_linux import decode_controller_launch_plan


def profile() -> dict[str, object]:
    return {"schema_version": "ambit.controller-launch-plan/v0.2", "run_id": "workflow-a",
            "argv": ["/usr/bin/python3.10", "-m", "workflow_a"], "environment": {"LANG": "C.UTF-8"},
            "cwd": "/work/run-a", "gid": 123, "cgroup_directory": "/sys/fs/cgroup/ambit/run-a",
            "output_directory": "/var/lib/ambit/controller-output/run-a", "executable_sha256": "a" * 64,
            "capture_socket": "/run/ambit/controller/service.sock", "timeout_seconds": 300,
            "process_capture_profile": "/var/lib/ambit/controller-profiles/process.json",
            "process_capture_profile_sha256": "b" * 64}


def test_launch_profile_is_explicit_and_workload_neutral() -> None:
    value = decode_controller_launch_plan((json.dumps(profile(), sort_keys=True, separators=(",", ":")) + "\n").encode())
    assert value["run_id"] == "workflow-a"
    assert "uid" not in value  # The execution UID comes from the trusted run registry.


def test_launch_profile_requires_process_capture_instead_of_silently_downgrading() -> None:
    value = profile()
    for field in ("process_capture_profile", "process_capture_profile_sha256"):
        incomplete = {key: item for key, item in value.items() if key != field}
        with pytest.raises(ValueError, match="launch plan"):
            decode_controller_launch_plan((json.dumps(incomplete, sort_keys=True, separators=(",", ":")) + "\n").encode())
    legacy = {**value, "schema_version": "ambit.controller-launch-plan/v0.1"}
    with pytest.raises(ValueError, match="launch plan"):
        decode_controller_launch_plan((json.dumps(legacy, sort_keys=True, separators=(",", ":")) + "\n").encode())


def test_new_launch_profile_requires_both_frozen_channel_profiles() -> None:
    from src.ambit.controller_capture import _canonical
    value = {**profile(), "schema_version": "ambit.controller-launch-plan/v0.3",
             "filesystem_capture_profile": "/var/lib/ambit/controller-profiles/filesystem.json",
             "filesystem_capture_profile_sha256": "c" * 64}
    assert decode_controller_launch_plan(_canonical(value)) == value
    for key in ("filesystem_capture_profile", "filesystem_capture_profile_sha256", "process_capture_profile", "process_capture_profile_sha256"):
        with pytest.raises(ValueError, match="launch plan"):
            decode_controller_launch_plan(_canonical({name: item for name, item in value.items() if name != key}))


def test_live_epoch_requires_explicit_executable_source_pin():
    from src.ambit.controller_capture import _canonical
    value = {**profile(), "schema_version": "ambit.controller-launch-plan/v0.4", "filesystem_capture_profile": "/var/lib/fs.json",
             "filesystem_capture_profile_sha256": "c" * 64, "executable_capture_profile": "/var/lib/exec.json",
             "executable_capture_profile_sha256": "d" * 64}
    assert decode_controller_launch_plan(_canonical(value)) == value
    for key in ("executable_capture_profile", "executable_capture_profile_sha256"):
        with pytest.raises(ValueError, match="launch plan"):
            decode_controller_launch_plan(_canonical({name: item for name, item in value.items() if name != key}))


def test_network_launch_epoch_requires_all_four_channel_profiles():
    from src.ambit.controller_capture import _canonical
    value = {**profile(), 'schema_version': 'ambit.controller-launch-plan/v0.5'}
    for role in ('filesystem', 'executable', 'network'):
        value[role + '_capture_profile'] = '/var/lib/' + role + '.json'
        value[role + '_capture_profile_sha256'] = 'c' * 64
    assert decode_controller_launch_plan(_canonical(value)) == value
    for role in ('process', 'filesystem', 'executable', 'network'):
        with pytest.raises(ValueError, match='launch plan'):
            decode_controller_launch_plan(_canonical({k: v for k, v in value.items() if k != role + '_capture_profile_sha256'}))


def test_credential_launch_epoch_requires_a_pinned_classification():
    from src.ambit.controller_capture import _canonical
    value = {**profile(), "schema_version": "ambit.controller-launch-plan/v0.6",
             "credential_classification": "/var/lib/credentials.json", "credential_classification_sha256": "e" * 64}
    for role in ("filesystem", "executable", "network"):
        value[role + "_capture_profile"] = "/var/lib/" + role + ".json"
        value[role + "_capture_profile_sha256"] = "c" * 64
    assert decode_controller_launch_plan(_canonical(value)) == value
    for key in ("credential_classification", "credential_classification_sha256"):
        with pytest.raises(ValueError, match="launch plan"):
            decode_controller_launch_plan(_canonical({k: v for k, v in value.items() if k != key}))


@pytest.mark.parametrize("change", ["uid", "environment", "path", "command", "unknown"])
def test_launch_profile_rejects_credential_overrides_and_ambiguous_inputs(change: str) -> None:
    value = profile()
    if change == "uid":
        value["uid"] = 0
    elif change == "environment":
        value["environment"] = {"AMBIT_CONTROLLER_CAPTURE_SOCKET": "/tmp/other.sock"}
    elif change == "path":
        value["cgroup_directory"] = "/sys/fs/cgroup"
    elif change == "command":
        value["argv"] = ["relative-python", "workflow"]
    else:
        value["enable_collector"] = True
    with pytest.raises(ValueError):
        decode_controller_launch_plan((json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode())


def test_gate_cannot_execute_without_trusted_parent_release(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.ambit import controller_capture_gate as gate
    read, write = os.pipe()
    os.close(write)
    executed = []
    monkeypatch.setattr(gate.os, "execve", lambda *args: executed.append(args))
    assert gate.main(["--release-fd", str(read), "--executable-fd", "99", "--parent-pid", str(os.getppid())]) == 65
    assert executed == []
