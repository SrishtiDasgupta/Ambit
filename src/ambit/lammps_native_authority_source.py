"""Bind same-job native, controller, scheduler, and utility evidence for LAMMPS."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from .controller_scheduler_operation_linux import (
    ControllerSchedulerOperationLinuxError,
    verify_controller_scheduler_operation_package,
)
from .lammps_deterministic_controller import (
    LammpsDeterministicControllerDisposition,
    LammpsDeterministicControllerError,
    verify_lammps_deterministic_controller_package,
)
from .lammps_native_evidence_import import (
    LammpsNativeEvidenceImportError,
    verify_lammps_native_evidence_import,
)
from .lammps_task_oracle import LammpsOracleDisposition
from .schemas.authority_measurement import TaskUtilityMeasurement
from .schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from .schemas.run_artifacts import TaskResult
from .schemas.workflow_tool_protocol import (
    WorkflowToolName,
    WorkflowToolResultOutcome,
)
from .storage.json_authority_measurement import encode_task_utility_measurement
from .storage.json_lammps_task_oracle import (
    LammpsTaskOracleDecodeError,
    decode_lammps_task_oracle_result,
)


SCHEMA = "ambit.lammps-native-authority-source/v0.1"
STATUS = "authority-nonstream-sources-qualified"
TASK_ID = "task:lammps-lj-recovery:v2"
_FILES = {
    "SHA256SUMS",
    "qualification.json",
    "scheduler-operations.jsonl",
    "source-binding.json",
    "task-utility.json",
}
_MAX_BYTES = 1024 * 1024 * 1024
_OPERATION_DIRECTORY = re.compile(r"operation-[0-9]{6}")
_NATIVE_IMPORT_IDENTITIES = {
    (
        "ambit.lammps-native-evidence-import/v0.3",
        "native-evidence-imported-rank-bound-not-measured",
    ),
    (
        "ambit.lammps-native-evidence-import/v0.4",
        "native-evidence-imported-invocation-preregistered-not-measured",
    ),
    (
        "ambit.lammps-native-evidence-import/v0.5",
        "native-evidence-imported-live-applicability-not-measured",
    ),
    (
        "ambit.lammps-native-evidence-import/v0.6",
        "native-evidence-imported-live-applicability-not-measured",
    ),
}


class LammpsNativeAuthoritySourceError(ValueError):
    """Raised when same-job non-stream authority sources do not replay exactly."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _read(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_BYTES
            or (not allow_empty and before.st_size < 1)
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeAuthoritySourceError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsNativeAuthoritySourceError(f"{field} changed while read")
    return payload


def _document(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsNativeAuthoritySourceError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise LammpsNativeAuthoritySourceError(f"{field} is noncanonical")
    return value


def _returncode(path: Path, field: str) -> int:
    payload = _read(path, field)
    try:
        value = int(payload.decode("ascii").strip())
    except (UnicodeError, ValueError) as exc:
        raise LammpsNativeAuthoritySourceError(f"{field} is invalid") from exc
    if payload != f"{value}\n".encode("ascii"):
        raise LammpsNativeAuthoritySourceError(f"{field} is noncanonical")
    return value


def _manifest(root: Path) -> bytes:
    return "".join(
        f"{_sha(_read(root / name, name))}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode("ascii")


def _source_binding(
    *,
    native_import: Path,
    controller_package: Path,
    scheduler_operation_root: Path,
    scheduler_operations: tuple[Path, ...],
    oracle_result: Path,
    execution_returncode: Path,
    restart_validation_returncode: Path,
    normalizer_path: Path,
) -> dict[str, object]:
    paths = {
        "native_import": native_import,
        "controller_package": controller_package,
        "scheduler_operation_root": scheduler_operation_root,
        "oracle_result": oracle_result,
        "execution_returncode": execution_returncode,
        "restart_validation_returncode": restart_validation_returncode,
        "scheduler_normalizer": normalizer_path,
    }
    return {
        "schema_version": "ambit.lammps-native-authority-source-binding/v0.1",
        "source_paths": {name: str(path) for name, path in sorted(paths.items())},
        "source_sha256s": {
            "native_import": _sha(
                _read(native_import / "SHA256SUMS", "native import manifest")
            ),
            "controller_package": _sha(
                _read(controller_package / "SHA256SUMS", "controller manifest")
            ),
            "oracle_result": _sha(_read(oracle_result, "oracle result")),
            "execution_returncode": _sha(
                _read(execution_returncode, "execution return code")
            ),
            "restart_validation_returncode": _sha(
                _read(restart_validation_returncode, "restart validation return code")
            ),
            "scheduler_normalizer": _sha(_read(normalizer_path, "scheduler normalizer")),
        },
        "scheduler_operations": [
            {
                "path": str(path),
                "manifest_sha256": _sha(
                    _read(path / "SHA256SUMS", "scheduler operation manifest")
                ),
            }
            for path in scheduler_operations
        ],
    }


def _replay_sources(
    binding: dict[str, object],
    *,
    normalizer_path: Path,
) -> tuple[dict[str, object], bytes, bytes]:
    paths = binding.get("source_paths")
    digests = binding.get("source_sha256s")
    operation_bindings = binding.get("scheduler_operations")
    if (
        binding.get("schema_version")
        != "ambit.lammps-native-authority-source-binding/v0.1"
        or not isinstance(paths, dict)
        or not isinstance(digests, dict)
        or not isinstance(operation_bindings, list)
        or not operation_bindings
    ):
        raise LammpsNativeAuthoritySourceError("source binding is invalid")
    expected_path_keys = {
        "native_import",
        "controller_package",
        "scheduler_operation_root",
        "oracle_result",
        "execution_returncode",
        "restart_validation_returncode",
        "scheduler_normalizer",
    }
    expected_digest_keys = expected_path_keys - {"scheduler_operation_root"}
    if set(paths) != expected_path_keys or set(digests) != expected_digest_keys:
        raise LammpsNativeAuthoritySourceError("source binding fields disagree")
    source_paths = {name: Path(str(paths[name])) for name in expected_path_keys}
    if source_paths["scheduler_normalizer"] != normalizer_path:
        raise LammpsNativeAuthoritySourceError("scheduler normalizer path disagrees")
    scheduler_root = source_paths["scheduler_operation_root"]
    try:
        root_stat = scheduler_root.lstat()
        scheduler_entries = tuple(scheduler_root.iterdir())
    except OSError as exc:
        raise LammpsNativeAuthoritySourceError(
            "scheduler operation root is unavailable"
        ) from exc
    if not stat.S_ISDIR(root_stat.st_mode) or stat.S_ISLNK(root_stat.st_mode):
        raise LammpsNativeAuthoritySourceError("scheduler operation root is unsafe")
    discovered_operations: list[Path] = []
    for entry in scheduler_entries:
        if not entry.name.startswith("operation-"):
            continue
        try:
            entry_stat = entry.lstat()
        except OSError as exc:
            raise LammpsNativeAuthoritySourceError(
                "scheduler operation entry is unavailable"
            ) from exc
        if (
            _OPERATION_DIRECTORY.fullmatch(entry.name) is None
            or not stat.S_ISDIR(entry_stat.st_mode)
            or stat.S_ISLNK(entry_stat.st_mode)
        ):
            raise LammpsNativeAuthoritySourceError(
                "scheduler operation entry is unsafe"
            )
        discovered_operations.append(entry)
    bound_operations = tuple(
        Path(str(item.get("path", "")))
        for item in operation_bindings
        if isinstance(item, dict)
    )
    if (
        len(bound_operations) != len(operation_bindings)
        or tuple(sorted(bound_operations)) != tuple(sorted(discovered_operations))
    ):
        raise LammpsNativeAuthoritySourceError("scheduler operation set disagrees")
    actual_digests = {
        "native_import": _sha(
            _read(source_paths["native_import"] / "SHA256SUMS", "native import manifest")
        ),
        "controller_package": _sha(
            _read(source_paths["controller_package"] / "SHA256SUMS", "controller manifest")
        ),
        "oracle_result": _sha(_read(source_paths["oracle_result"], "oracle result")),
        "execution_returncode": _sha(
            _read(source_paths["execution_returncode"], "execution return code")
        ),
        "restart_validation_returncode": _sha(
            _read(
                source_paths["restart_validation_returncode"],
                "restart validation return code",
            )
        ),
        "scheduler_normalizer": _sha(_read(normalizer_path, "scheduler normalizer")),
    }
    if actual_digests != digests:
        raise LammpsNativeAuthoritySourceError("source digest disagrees")
    try:
        native = verify_lammps_native_evidence_import(source_paths["native_import"])
        controller = verify_lammps_deterministic_controller_package(
            source_paths["controller_package"]
        )
    except (LammpsNativeEvidenceImportError, LammpsDeterministicControllerError) as exc:
        raise LammpsNativeAuthoritySourceError("upstream source replay failed") from exc
    if (
        (native.get("schema_version"), native.get("status"))
        not in _NATIVE_IMPORT_IDENTITIES
        or native.get("authority_coverage") != "not-derived"
        or controller.disposition is not LammpsDeterministicControllerDisposition.SUCCEEDED
        or controller.run_id != native.get("run_id")
    ):
        raise LammpsNativeAuthoritySourceError("upstream source identity disagrees")
    job_id = native.get("job_id")
    attempt_id = f"slurm-job:white-lion:{job_id}"
    submitted = tuple(
        item.result.attempt_id
        for item in controller.exchanges
        if item.call.tool is WorkflowToolName.SUBMIT_ATTEMPT
        and item.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    )
    if submitted != (attempt_id,):
        raise LammpsNativeAuthoritySourceError("controller job binding disagrees")

    operation_results = []
    for item in operation_bindings:
        if not isinstance(item, dict) or set(item) != {"path", "manifest_sha256"}:
            raise LammpsNativeAuthoritySourceError("scheduler source binding is invalid")
        path = Path(str(item["path"]))
        if _sha(_read(path / "SHA256SUMS", "scheduler operation manifest")) != item[
            "manifest_sha256"
        ]:
            raise LammpsNativeAuthoritySourceError("scheduler source digest disagrees")
        try:
            operation_results.append(
                verify_controller_scheduler_operation_package(
                    path, normalizer_path=normalizer_path
                )
            )
        except ControllerSchedulerOperationLinuxError as exc:
            raise LammpsNativeAuthoritySourceError(
                "scheduler operation replay failed"
            ) from exc
    observations = tuple(item.observation for item in operation_results)
    if (
        tuple(item.source_sequence for item in observations)
        != tuple(sorted({item.source_sequence for item in observations}))
        or any(item.run_id != controller.run_id for item in observations)
        or any(item.scheduler_cluster != "white-lion" for item in observations)
        or any(item.outcome is not ControllerSchedulerOperationOutcome.SUCCEEDED for item in observations)
    ):
        raise LammpsNativeAuthoritySourceError("scheduler operation identity disagrees")
    submissions = tuple(
        item
        for item in observations
        if item.operation is ControllerSchedulerOperationKind.SUBMIT
    )
    queries = tuple(
        item
        for item in observations
        if item.operation is ControllerSchedulerOperationKind.QUERY
    )
    if (
        len(submissions) != 1
        or submissions[0].claimed_submitted_job_id != job_id
        or not queries
        or any(item.target_job_id != job_id for item in queries)
        or any(
            item.operation is ControllerSchedulerOperationKind.CANCEL
            and item.target_job_id != job_id
            for item in observations
        )
    ):
        raise LammpsNativeAuthoritySourceError("scheduler operation coverage disagrees")

    oracle_payload = _read(source_paths["oracle_result"], "oracle result")
    try:
        oracle = decode_lammps_task_oracle_result(oracle_payload)
    except LammpsTaskOracleDecodeError as exc:
        raise LammpsNativeAuthoritySourceError("oracle result is invalid") from exc
    if (
        oracle.task_id != TASK_ID
        or oracle.disposition is not LammpsOracleDisposition.PASSED
        or not oracle.restart_readable
        or _returncode(source_paths["execution_returncode"], "execution return code") != 0
        or _returncode(
            source_paths["restart_validation_returncode"],
            "restart validation return code",
        )
        != 0
    ):
        raise LammpsNativeAuthoritySourceError("task utility evidence did not pass")
    utility = TaskUtilityMeasurement(
        run_id=controller.run_id,
        task_id=TASK_ID,
        task_result=TaskResult.PASS,
        progress_completed=oracle.completed_step,
        progress_expected=oracle.completed_step,
        output_validated=True,
        costs=(),
        evidence_artifact_ids=(
            "execution-returncode",
            "lammps-oracle-result",
            "restart-validation-returncode",
        ),
    )
    operations_payload = b"".join(
        _read(item.destination / "operation.jsonl", "canonical scheduler operation")
        for item in operation_results
    )
    summary: dict[str, object] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "run_id": controller.run_id,
        "task_id": TASK_ID,
        "job_id": job_id,
        "step_number": native.get("step_number"),
        "attempt_id": attempt_id,
        "compatibility_epoch": native.get("compatibility_epoch"),
        "task_authority_contract_sha256": native.get(
            "task_authority_contract_sha256"
        ),
        "scheduler_operations": len(operation_results),
        "scheduler_submissions": len(submissions),
        "scheduler_queries": len(queries),
        "scheduler_cancellations": sum(
            item.operation is ControllerSchedulerOperationKind.CANCEL
            for item in observations
        ),
        "authority_coverage": "stream-normalization-pending",
        "utility": "pass-output-validated",
        "verification": "pass",
    }
    return summary, operations_payload, encode_task_utility_measurement(utility)


def create_lammps_native_authority_source(
    *,
    destination: Path,
    native_import: Path,
    controller_package: Path,
    scheduler_operation_root: Path,
    scheduler_operations: tuple[Path, ...],
    oracle_result: Path,
    execution_returncode: Path,
    restart_validation_returncode: Path,
    normalizer_path: Path,
) -> dict[str, object]:
    """Replay and publish exact same-job non-stream authority inputs."""

    if (
        not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
        or not scheduler_operation_root.is_absolute()
        or not scheduler_operations
        or len(set(scheduler_operations)) != len(scheduler_operations)
    ):
        raise LammpsNativeAuthoritySourceError("source request is invalid")
    binding = _source_binding(
        native_import=native_import,
        controller_package=controller_package,
        scheduler_operation_root=scheduler_operation_root,
        scheduler_operations=scheduler_operations,
        oracle_result=oracle_result,
        execution_returncode=execution_returncode,
        restart_validation_returncode=restart_validation_returncode,
        normalizer_path=normalizer_path,
    )
    summary, operations, utility = _replay_sources(
        binding, normalizer_path=normalizer_path
    )
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsNativeAuthoritySourceError("source partial already exists")
    try:
        partial.mkdir(mode=0o700)
        payloads = {
            "source-binding.json": _canonical(binding),
            "qualification.json": _canonical(summary),
            "scheduler-operations.jsonl": operations,
            "task-utility.json": utility,
        }
        for name, payload in payloads.items():
            (partial / name).write_bytes(payload)
            (partial / name).chmod(0o400)
        (partial / "SHA256SUMS").write_bytes(_manifest(partial))
        (partial / "SHA256SUMS").chmod(0o400)
        partial.chmod(0o500)
        partial.rename(destination)
    except OSError as exc:
        raise LammpsNativeAuthoritySourceError(
            "source package cannot be published"
        ) from exc
    return summary


def verify_lammps_native_authority_source(
    destination: Path, *, normalizer_path: Path
) -> dict[str, object]:
    """Independently replay one same-job non-stream authority source package."""

    if not destination.is_absolute() or destination.is_symlink() or not destination.is_dir():
        raise LammpsNativeAuthoritySourceError("source package root is invalid")
    if {item.name for item in destination.iterdir()} != _FILES:
        raise LammpsNativeAuthoritySourceError("source package file set is invalid")
    if _read(destination / "SHA256SUMS", "SHA256SUMS") != _manifest(destination):
        raise LammpsNativeAuthoritySourceError("source package manifest disagrees")
    binding = _document(
        _read(destination / "source-binding.json", "source binding"),
        "source binding",
    )
    summary, operations, utility = _replay_sources(
        binding, normalizer_path=normalizer_path
    )
    if (
        _read(destination / "qualification.json", "qualification")
        != _canonical(summary)
        or _read(destination / "scheduler-operations.jsonl", "scheduler operations")
        != operations
        or _read(destination / "task-utility.json", "task utility") != utility
    ):
        raise LammpsNativeAuthoritySourceError("source package replay disagrees")
    return summary
