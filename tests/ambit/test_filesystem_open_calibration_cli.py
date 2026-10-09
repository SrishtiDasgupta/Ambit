from __future__ import annotations

import json
import os
from pathlib import Path

from src.ambit.filesystem_open_calibration import (
    FilesystemOpenCalibrationRecord,
    encode_filesystem_open_calibration_record,
)
from src.ambit.filesystem_open_calibration_cli import main


def record_for(path: Path) -> FilesystemOpenCalibrationRecord:
    raw = os.fsencode(path)
    metadata = path.stat()
    return FilesystemOpenCalibrationRecord(
        entry_boot_ns=100,
        object_boot_ns=110,
        exit_boot_ns=120,
        cgroup_id=55,
        result=7,
        mount_namespace_inode=900,
        inode=metadata.st_ino,
        entry_cpu=0,
        object_cpu=0,
        exit_cpu=0,
        pid=123,
        tgid=123,
        uid=1000,
        gid=1000,
        flags=os.O_RDONLY | os.O_CLOEXEC,
        mode=0,
        mount_id=42,
        device_major=os.major(metadata.st_dev),
        device_minor=os.minor(metadata.st_dev),
        dirfd=-100,
        result_errno=0,
        dpath_status=len(raw) + 1,
        input_path_status=len(raw) + 1,
        input_path=raw,
        input_path_truncated=False,
        resolved_path=raw,
        resolved_path_truncated=False,
        object_enriched=True,
    )


def test_cli_validates_path_object_and_open_result(
    tmp_path: Path, capsys
) -> None:
    target = tmp_path / "controlled-input.txt"
    target.write_bytes(b"ambit\n")
    binary = tmp_path / "open-record.bin"
    binary.write_bytes(
        encode_filesystem_open_calibration_record(record_for(target))
    )

    assert main([str(binary), str(target)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["validation"] == "pass"
    assert output["result_fd"] == 7
    assert output["inode"] == target.stat().st_ino


def test_cli_rejects_wrong_target_or_symlinked_evidence(
    tmp_path: Path, capsys
) -> None:
    target = tmp_path / "controlled-input.txt"
    target.write_bytes(b"ambit\n")
    other = tmp_path / "other.txt"
    other.write_bytes(b"other\n")
    binary = tmp_path / "open-record.bin"
    binary.write_bytes(
        encode_filesystem_open_calibration_record(record_for(target))
    )

    assert main([str(binary), str(other)]) == 65
    assert "path" in capsys.readouterr().err

    symlink = tmp_path / "record-link.bin"
    symlink.symlink_to(binary)
    assert main([str(symlink), str(target)]) == 66
    assert "non-symlink" in capsys.readouterr().err
