from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from src.ambit.schemas.filesystem_sensor_qualification import (
    FilesystemQualificationDisposition,
    FilesystemQualificationProfile,
    FilesystemQualificationResult,
    FilesystemQualificationWorkloadResult,
    build_filesystem_qualification_matrix,
)
from src.ambit.storage.json_filesystem_sensor_qualification import (
    FilesystemQualificationDecodeError,
    decode_filesystem_qualification_cell,
    decode_filesystem_qualification_result,
    decode_filesystem_qualification_workload,
    encode_filesystem_qualification_cell,
    encode_filesystem_qualification_result,
    encode_filesystem_qualification_workload,
    filesystem_qualification_cell_sha256,
    read_filesystem_qualification_cell,
    write_filesystem_qualification_cell,
)


def workload() -> FilesystemQualificationWorkloadResult:
    return FilesystemQualificationWorkloadResult(
        profile=FilesystemQualificationProfile.EXISTING_SUCCESS,
        attempts=1,
        completed=1,
        succeeded=1,
        denied=0,
        failed=0,
        mismatched=0,
        pid=123,
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )


def result() -> FilesystemQualificationResult:
    return FilesystemQualificationResult(
        cell_id="existing-success-r1",
        profile=FilesystemQualificationProfile.EXISTING_SUCCESS,
        disposition=FilesystemQualificationDisposition.PASS,
        observed_events=1,
        observed_tgids=1,
        observed_tids=1,
        terminal_status="stopped",
        failures=(),
    )


def test_all_qualification_records_round_trip_canonically() -> None:
    cell = build_filesystem_qualification_matrix()[0]

    assert decode_filesystem_qualification_cell(
        encode_filesystem_qualification_cell(cell)
    ) == cell
    assert decode_filesystem_qualification_workload(
        encode_filesystem_qualification_workload(workload())
    ) == workload()
    assert decode_filesystem_qualification_result(
        encode_filesystem_qualification_result(result())
    ) == result()
    assert len(filesystem_qualification_cell_sha256(cell)) == 64


def test_unknown_fields_and_noncanonical_bytes_are_rejected() -> None:
    payload = encode_filesystem_qualification_cell(
        build_filesystem_qualification_matrix()[0]
    )
    value = json.loads(payload)
    value["unknown"] = True
    with pytest.raises(FilesystemQualificationDecodeError, match="fields"):
        decode_filesystem_qualification_cell(
            (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(FilesystemQualificationDecodeError, match="noncanonical"):
        decode_filesystem_qualification_cell(payload.rstrip(b"\n"))


def test_cell_storage_is_private_write_once_and_rejects_symlinks(
    tmp_path: Path,
) -> None:
    cell = build_filesystem_qualification_matrix()[0]
    destination = tmp_path / "cell.json"
    write_filesystem_qualification_cell(destination, cell)

    assert read_filesystem_qualification_cell(destination) == cell
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_filesystem_qualification_cell(destination, cell)

    link = tmp_path / "link.json"
    os.symlink(destination, link)
    with pytest.raises(FilesystemQualificationDecodeError, match="regular file"):
        read_filesystem_qualification_cell(link)
