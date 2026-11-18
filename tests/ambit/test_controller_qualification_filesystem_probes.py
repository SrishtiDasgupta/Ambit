from __future__ import annotations

import errno
import os
from dataclasses import replace

import pytest

from src.ambit.controller_qualification_filesystem_probes import (
    create_filesystem_probes, execute_filesystem_probes, freeze_filesystem_probes, verify_filesystem_probes,
)
from tests.ambit.test_filesystem_sensor_abi import raw_record


def fixture(root):
    control = root / "controls"
    control.mkdir(mode=0o755)
    plan = create_filesystem_probes(control, execution_gid=os.getgid(), namespace_inode=42)
    execute_filesystem_probes(plan)
    freeze_filesystem_probes(plan)
    values = []
    for index, role in enumerate(("input", "output", "missing")):
        path = plan[role]["path"]
        value = replace(raw_record(result=-errno.ENOENT if role == "missing" else 3, enriched=role != "missing"),
            entry_boot_ns=120 + 3 * index, object_boot_ns=121 + 3 * index if role != "missing" else 0,
            exit_boot_ns=122 + 3 * index, pid=1234, tgid=1234, uid=123, gid=os.getgid(), cgroup_id=42,
            mount_namespace_inode=plan["mount_namespace_inode"] if role != "missing" else 0,
            input_path=path.encode(), resolved_path=path.encode() if role != "missing" else b"",
            input_path_status=len(path.encode()) + 1, dpath_status=len(path.encode()) + 1 if role != "missing" else 0,
            flags=0 if role != "output" else 0x201)  # Linux O_WRONLY | O_TRUNC wire bits
        if role != "missing":
            value = replace(value, inode=plan[role]["inode"], device_major=plan[role]["device_major"], device_minor=plan[role]["device_minor"])
        values.append(value)
    binding = {"controller_pid": 1234, "execution_uid": 123, "target_cgroup_id": 42}
    return plan, tuple(values), binding


def test_probe_calibration_joins_actor_objects_flags_and_independent_interval(tmp_path):
    plan, records, binding = fixture(tmp_path)
    result = verify_filesystem_probes(plan, records, binding=binding, execution_gid=os.getgid(), interval=(110, 140))
    assert result == {"read": 1, "write": 1, "missing": 1}


@pytest.mark.parametrize("change", ["pid", "inode", "clock", "flags", "duplicate", "errno"])
def test_similar_names_or_uid_cannot_replace_exact_evidence(tmp_path, change):
    plan, records, binding = fixture(tmp_path)
    values = list(records)
    if change == "pid": values[0] = replace(values[0], pid=999, tgid=999)
    if change == "inode": values[0] = replace(values[0], inode=values[0].inode + 1)
    if change == "clock": values[0] = replace(values[0], entry_boot_ns=90, object_boot_ns=91, exit_boot_ns=92)
    if change == "flags": values[0] = replace(values[0], flags=1)  # Linux O_WRONLY
    if change == "duplicate": values.append(values[0])
    if change == "errno": values[2] = replace(values[2], result=-errno.EACCES, result_errno=errno.EACCES)
    with pytest.raises(ValueError):
        verify_filesystem_probes(plan, tuple(values), binding=binding, execution_gid=os.getgid(), interval=(110, 140))


def test_probe_plan_refuses_replaced_object_even_with_matching_bytes(tmp_path):
    plan, records, binding = fixture(tmp_path)
    from pathlib import Path
    path = Path(plan["input"]["path"])
    replacement = path.with_name("replacement")
    replacement.write_bytes(path.read_bytes())
    replacement.chmod(0o444)
    replacement.replace(path)
    with pytest.raises(ValueError, match="object"):
        verify_filesystem_probes(plan, records, binding=binding, execution_gid=os.getgid(), interval=(110, 140))
