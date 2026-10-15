from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.controller_scheduler_operation_linux import (
    ControllerSchedulerCommandResult,
    ControllerSchedulerOperationLinuxError,
)
from src.ambit.controller_scheduler_operation_recovery import (
    ControllerSchedulerOperationRecoveryError,
    recover_controller_scheduler_operation,
    verify_controller_scheduler_operation_recovery,
)
from src.ambit.schemas.operation_records import OperationOutcome

from tests.ambit.test_controller_scheduler_operation_linux import FakeSystem, execute


NORMALIZER = Path(
    "src/ambit/controller_scheduler_operation_normalizer.py"
).resolve()


def interrupted(tmp_path: Path) -> Path:
    with pytest.raises(OSError):
        execute(tmp_path, system=FakeSystem(OSError("interrupted")))
    return tmp_path / "evidence.partial"


def test_request_only_recovery_is_unknown_and_does_not_rewrite_source(
    tmp_path: Path,
) -> None:
    source = interrupted(tmp_path)
    before = (source / "request.json").read_bytes()
    result = recover_controller_scheduler_operation(
        source_partial=source,
        destination=tmp_path / "recovery",
        normalizer_path=NORMALIZER,
    )

    assert result.recovery.phase.value == "request-recorded"
    assert result.recovery.disposition.value == "interrupted-unknown"
    assert result.recovery.command_completion_confirmed is False
    assert result.operation.outcome is OperationOutcome.UNKNOWN
    assert (source / "request.json").read_bytes() == before
    assert source.is_dir()
    assert verify_controller_scheduler_operation_recovery(
        result.destination, normalizer_path=NORMALIZER
    ) == result


def test_sealed_but_unpublished_recovery_preserves_completed_semantics(
    tmp_path: Path,
) -> None:
    completed = execute(
        tmp_path,
        system=FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b"")),
    )
    source = tmp_path / "evidence.partial"
    completed.destination.rename(source)

    result = recover_controller_scheduler_operation(
        source_partial=source,
        destination=tmp_path / "recovery",
        normalizer_path=NORMALIZER,
    )

    assert result.recovery.phase.value == "sealed-unpublished"
    assert result.recovery.disposition.value == "completed-unpublished"
    assert result.recovery.command_completion_confirmed is True
    assert result.operation.outcome is OperationOutcome.SUCCEEDED
    assert result.operation.operation.value == "scheduler.submit"
    assert source.is_dir()


def test_nonprefix_partial_and_recovery_reuse_fail_closed(tmp_path: Path) -> None:
    source = interrupted(tmp_path)
    (source / "stderr.raw").write_bytes(b"")
    with pytest.raises(
        ControllerSchedulerOperationRecoveryError,
        match="file progression",
    ):
        recover_controller_scheduler_operation(
            source_partial=source,
            destination=tmp_path / "recovery",
            normalizer_path=NORMALIZER,
        )

    (source / "stderr.raw").unlink()
    destination = tmp_path / "recovery"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        recover_controller_scheduler_operation(
            source_partial=source,
            destination=destination,
            normalizer_path=NORMALIZER,
        )


def test_recovery_replay_rejects_manifest_consistent_operation_substitution(
    tmp_path: Path,
) -> None:
    source = interrupted(tmp_path)
    result = recover_controller_scheduler_operation(
        source_partial=source,
        destination=tmp_path / "recovery",
        normalizer_path=NORMALIZER,
    )
    operation = result.destination / "operation.jsonl"
    operation.write_bytes(
        operation.read_bytes().replace(b"scheduler.submit", b"scheduler.query")
    )
    manifest = result.destination / "SHA256SUMS"
    lines = []
    for path in sorted(result.destination.rglob("*")):
        if path.is_file() and path != manifest:
            relative = path.relative_to(result.destination).as_posix()
            lines.append(
                f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {relative}\n"
            )
    manifest.chmod(0o600)
    manifest.write_text("".join(lines), encoding="ascii")

    with pytest.raises(ControllerSchedulerOperationRecoveryError):
        verify_controller_scheduler_operation_recovery(
            result.destination,
            normalizer_path=NORMALIZER,
        )
