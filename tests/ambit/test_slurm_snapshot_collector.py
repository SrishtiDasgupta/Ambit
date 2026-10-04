from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmCommandTimedOut,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from src.ambit.schemas.slurm_snapshot import (
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
    SlurmSnapshotRequest,
)
from src.ambit.storage.json_slurm_snapshot import read_slurm_snapshot_result
import src.ambit.storage as storage
from src.ambit.storage.json_run_artifacts import sha256_file


START = datetime(2026, 10, 4, 10, 30, tzinfo=timezone.utc)


class Clock:
    def __init__(self) -> None:
        self.value = START

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(microseconds=1)
        return current


@dataclass
class FakeRunner:
    result: SlurmCommandResult | None = None
    timeout: bool = False
    timeout_stdout: bytes = b""
    timeout_stderr: bytes = b""

    def __post_init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], int]] = []

    def __call__(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult:
        self.calls.append((argv, timeout_seconds))
        if self.timeout:
            if self.timeout_stdout or self.timeout_stderr:
                raise SlurmCommandTimedOut(
                    self.timeout_stdout, self.timeout_stderr
                )
            raise TimeoutError("injected timeout")
        assert self.result is not None
        return self.result


def configuration() -> SlurmSnapshotCollectorConfiguration:
    return SlurmSnapshotCollectorConfiguration(
        scontrol_path=Path("/usr/bin/scontrol"),
        sacct_path=Path("/usr/bin/sacct"),
        slurm_version="slurm 25.05.3",
        collector_host="white-lion-login",
        timeout_seconds=10,
    )


def request(
    kind: SlurmSnapshotKind,
    *,
    snapshot_id: str = "snapshot-001",
    step_id: str | None = None,
) -> SlurmSnapshotRequest:
    return SlurmSnapshotRequest(
        snapshot_id=snapshot_id,
        run_id="run-001",
        kind=kind,
        cluster_name="white-lion",
        job_id=14121,
        step_id=step_id,
    )


def encoded(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode() + b"\n"


@pytest.mark.parametrize(
    ("kind", "step_id", "expected"),
    (
        (
            SlurmSnapshotKind.LIVE_JOB,
            None,
            ("/usr/bin/scontrol", "--json", "show", "job", "14121"),
        ),
        (
            SlurmSnapshotKind.LIVE_STEP,
            "0",
            ("/usr/bin/scontrol", "--json", "show", "step", "14121.0"),
        ),
        (
            SlurmSnapshotKind.FINAL_JOB,
            None,
            ("/usr/bin/scontrol", "--json", "show", "job", "14121"),
        ),
        (
            SlurmSnapshotKind.FINAL_ACCOUNTING,
            None,
            ("/usr/bin/sacct", "--json", "-j", "14121"),
        ),
    ),
)
def test_collector_constructs_fixed_commands_and_seals_matching_payload(
    tmp_path: Path,
    kind: SlurmSnapshotKind,
    step_id: str | None,
    expected: tuple[str, ...],
) -> None:
    record = (
        {"cluster": "white-lion", "id": "14121.0"}
        if kind is SlurmSnapshotKind.LIVE_STEP
        else {"cluster": "white-lion", "job_id": 14121}
    )
    collection = "steps" if kind is SlurmSnapshotKind.LIVE_STEP else "jobs"
    raw = encoded(
        {
            collection: [record],
            "errors": [],
            "warnings": [],
            "unknown_future_field": {"preserved": True},
        }
    )
    runner = FakeRunner(SlurmCommandResult(0, raw, b"warning text\n"))

    final = collect_slurm_snapshot(
        root=tmp_path,
        request=request(kind, step_id=step_id),
        configuration=configuration(),
        runner=runner,
        clock=Clock(),
    )

    result = read_slurm_snapshot_result(final / "snapshot.json")
    assert runner.calls == [(expected, 10)]
    assert result.command_argv == expected
    assert result.timeout_seconds == 10
    assert result.command_status is SlurmCommandStatus.SUCCEEDED
    assert result.payload_disposition is SlurmPayloadDisposition.MATCHED
    assert result.record_count == result.match_count == 1
    assert result.warning_count == result.error_count == 0
    assert (final / "stdout.json").read_bytes() == raw
    assert (final / "stderr.txt").read_bytes() == b"warning text\n"
    assert result.stdout_sha256 == sha256_file(final / "stdout.json")
    assert result.stderr_sha256 == sha256_file(final / "stderr.txt")
    assert (final / "stdout.json").stat().st_mode & 0o777 == 0o600
    assert not tmp_path.joinpath("snapshot-001.partial").exists()


@pytest.mark.parametrize(
    ("payload", "expected", "records", "matches", "warnings", "errors"),
    (
        (
            {"steps": [], "errors": [], "warnings": []},
            SlurmPayloadDisposition.EMPTY,
            0,
            0,
            0,
            0,
        ),
        (
            {
                "steps": [{"cluster": "other", "id": "14121.0"}],
                "errors": [],
                "warnings": [],
            },
            SlurmPayloadDisposition.EMPTY,
            1,
            0,
            0,
            0,
        ),
        (
            {
                "steps": [
                    {"cluster": "white-lion", "id": "14121.0"},
                    {"cluster": "white-lion", "id": "14121.0"},
                ],
                "errors": [],
                "warnings": [],
            },
            SlurmPayloadDisposition.AMBIGUOUS,
            2,
            2,
            0,
            0,
        ),
        (
            {
                "steps": [{"cluster": "white-lion", "id": "14121.0"}],
                "errors": [],
                "warnings": [{"description": "null placeholder"}],
            },
            SlurmPayloadDisposition.MATCHED,
            1,
            1,
            1,
            0,
        ),
        (
            {
                "steps": [{"cluster": "white-lion", "id": "14121.0"}],
                "errors": [{"description": "source failure"}],
                "warnings": [],
            },
            SlurmPayloadDisposition.SOURCE_ERROR,
            1,
            1,
            0,
            1,
        ),
    ),
)
def test_payload_disposition_is_separate_from_command_success(
    tmp_path: Path,
    payload: object,
    expected: SlurmPayloadDisposition,
    records: int,
    matches: int,
    warnings: int,
    errors: int,
) -> None:
    final = collect_slurm_snapshot(
        root=tmp_path,
        request=request(SlurmSnapshotKind.LIVE_STEP, step_id="0"),
        configuration=configuration(),
        runner=FakeRunner(SlurmCommandResult(0, encoded(payload), b"")),
        clock=Clock(),
    )

    result = read_slurm_snapshot_result(final / "snapshot.json")
    assert result.command_status is SlurmCommandStatus.SUCCEEDED
    assert result.payload_disposition is expected
    assert result.record_count == records
    assert result.match_count == matches
    assert result.warning_count == warnings
    assert result.error_count == errors


def test_invalid_json_is_preserved_and_not_normalizable(tmp_path: Path) -> None:
    raw = b"not-json\n"
    final = collect_slurm_snapshot(
        root=tmp_path,
        request=request(SlurmSnapshotKind.LIVE_JOB),
        configuration=configuration(),
        runner=FakeRunner(SlurmCommandResult(0, raw, b"")),
        clock=Clock(),
    )

    result = read_slurm_snapshot_result(final / "snapshot.json")
    assert result.command_status is SlurmCommandStatus.SUCCEEDED
    assert result.payload_disposition is SlurmPayloadDisposition.INVALID_JSON
    assert result.record_count == result.match_count == 0
    assert (final / "stdout.json").read_bytes() == raw


def test_failed_and_timed_out_commands_have_no_payload_disposition(
    tmp_path: Path,
) -> None:
    failed = collect_slurm_snapshot(
        root=tmp_path,
        request=request(SlurmSnapshotKind.LIVE_JOB, snapshot_id="failed"),
        configuration=configuration(),
        runner=FakeRunner(SlurmCommandResult(1, b"", b"not found\n")),
        clock=Clock(),
    )
    timed_out = collect_slurm_snapshot(
        root=tmp_path,
        request=request(SlurmSnapshotKind.LIVE_JOB, snapshot_id="timed-out"),
        configuration=configuration(),
        runner=FakeRunner(timeout=True),
        clock=Clock(),
    )

    failed_result = read_slurm_snapshot_result(failed / "snapshot.json")
    timed_out_result = read_slurm_snapshot_result(timed_out / "snapshot.json")
    assert failed_result.command_status is SlurmCommandStatus.FAILED
    assert failed_result.exit_code == 1
    assert failed_result.payload_disposition is None
    assert (failed / "stderr.txt").read_bytes() == b"not found\n"
    assert timed_out_result.command_status is SlurmCommandStatus.TIMED_OUT
    assert timed_out_result.timeout_seconds == 10
    assert timed_out_result.exit_code is None
    assert timed_out_result.payload_disposition is None


def test_timed_out_command_preserves_partial_stdout_and_stderr(
    tmp_path: Path,
) -> None:
    final = collect_slurm_snapshot(
        root=tmp_path,
        request=request(
            SlurmSnapshotKind.LIVE_JOB, snapshot_id="partial-timeout"
        ),
        configuration=configuration(),
        runner=FakeRunner(
            timeout=True,
            timeout_stdout=b'{"jobs":[',
            timeout_stderr=b"timed out after partial response\n",
        ),
        clock=Clock(),
    )

    result = read_slurm_snapshot_result(final / "snapshot.json")
    assert result.command_status is SlurmCommandStatus.TIMED_OUT
    assert result.payload_disposition is None
    assert (final / "stdout.json").read_bytes() == b'{"jobs":['
    assert (final / "stderr.txt").read_bytes() == (
        b"timed out after partial response\n"
    )
    assert result.stdout_sha256 == sha256_file(final / "stdout.json")
    assert result.stderr_sha256 == sha256_file(final / "stderr.txt")


def test_existing_snapshot_or_partial_directory_is_never_reused(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(
        SlurmCommandResult(
            0,
            encoded(
                {
                    "jobs": [{"cluster": "white-lion", "job_id": 14121}],
                    "errors": [],
                    "warnings": [],
                }
            ),
            b"",
        )
    )
    first = request(SlurmSnapshotKind.LIVE_JOB)
    collect_slurm_snapshot(
        root=tmp_path,
        request=first,
        configuration=configuration(),
        runner=runner,
        clock=Clock(),
    )

    with pytest.raises(FileExistsError):
        collect_slurm_snapshot(
            root=tmp_path,
            request=first,
            configuration=configuration(),
            runner=runner,
            clock=Clock(),
        )

    partial_request = request(
        SlurmSnapshotKind.LIVE_JOB, snapshot_id="partial-existing"
    )
    (tmp_path / "partial-existing.partial").mkdir()
    with pytest.raises(FileExistsError):
        collect_slurm_snapshot(
            root=tmp_path,
            request=partial_request,
            configuration=configuration(),
            runner=runner,
            clock=Clock(),
        )


def test_snapshot_storage_is_part_of_the_storage_public_api() -> None:
    expected = {
        "SlurmSnapshotDecodeError",
        "read_slurm_snapshot_result",
        "write_slurm_snapshot_result",
    }
    assert expected <= set(storage.__all__)
    for name in expected:
        assert getattr(storage, name) is not None
