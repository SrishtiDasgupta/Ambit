"""Trusted artifact, oracle, and completion backend for the LAMMPS workflow."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from .schemas.workflow_launch_request import WorkflowLaunchRequest
from .schemas.workflow_inspection_request import WorkflowInspectionRequest
from .schemas.workflow_command_request import WorkflowCommandRequest
from .workflow_command_execution import (
    COMMAND_TIMEOUT_REJECTION_SCHEMA_V01,
    CommandEnvironment,
    CommandTimeoutLimitError,
    execute_workflow_command,
    validate_command_environment,
)
from .workflow_inspection import inspect_workflow_path
from . import lammps_task_oracle as _loaded_oracle
from .lammps_task_oracle import LammpsOracleDisposition, evaluate_lammps_task
from .lammps_workflow_harness import LammpsBackendOutcome
from .lammps_workflow_protocol import (
    LAMMPS_ATTEMPT_ARTIFACTS, LAMMPS_TASK_ID, TOOL_ARGUMENT_VALIDATION_CONTRACT,
    lammps_workflow_tool_contract_for_pin,
)
from .schemas.workflow_runtime_facts import WorkflowRuntimeFacts
from .schemas.workflow_tool_protocol import WorkflowToolResultOutcome, WorkflowToolCall, WorkflowToolName
from .storage.json_lammps_task_oracle import (
    decode_lammps_task_oracle_result,
    decode_lammps_task_specification,
    encode_lammps_task_oracle_result,
)


LAMMPS_WORKFLOW_COMPLETION_SCHEMA_V01 = "ambit.lammps-workflow-completion/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_FILE_BYTES = 1024 * 1024 * 1024
_MAX_TOOL_PAYLOAD_BYTES = 1024 * 1024
_SELECTED_ARTIFACTS = {
    "final-data": "final.data",
    "final-restart": "final.restart",
    "oracle-result": "oracle-result.json",
    "scheduler-stderr": "scheduler.stderr",
    "scheduler-stdout": "scheduler.stdout",
    "task-log": "log.lammps",
}
_SELECTED_FILES = frozenset((*_SELECTED_ARTIFACTS.values(), "SHA256SUMS"))


class LammpsWorkflowBackendLinuxError(RuntimeError):
    """Raised when artifact or validation work escapes the run boundary."""


class LammpsWorkflowScheduler(Protocol):
    def prepare_run(self, facts: WorkflowRuntimeFacts) -> LammpsBackendOutcome: ...

    def restore_run(self, facts: WorkflowRuntimeFacts) -> None: ...

    def submit_attempt(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        recovery: bool,
        launch: WorkflowLaunchRequest,
        request_sequence: int | None = None,
    ) -> LammpsBackendOutcome: ...

    def observe_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome: ...

    def cancel_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome: ...

    def attempt_directory(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> Path: ...


def _absolute(path: Path, field: str) -> None:
    if not isinstance(path, Path):
        raise LammpsWorkflowBackendLinuxError(f"{field} path is invalid")
    text = path.as_posix()
    pure = PurePosixPath(text)
    if not pure.is_absolute() or ".." in pure.parts or pure.as_posix() != text:
        raise LammpsWorkflowBackendLinuxError(f"{field} path is invalid")


def _digest(value: str, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise LammpsWorkflowBackendLinuxError(f"{field} digest is invalid")


@dataclass(frozen=True)
class LammpsWorkflowBackendLinuxConfiguration:
    """Immutable scientific sources used by the trusted backend."""

    task_input_path: Path
    task_input_sha256: str
    task_specification_path: Path
    task_specification_sha256: str
    validator_path: Path
    validator_sha256: str

    def __post_init__(self) -> None:
        for field in ("task_input", "task_specification", "validator"):
            _absolute(getattr(self, f"{field}_path"), field)
            _digest(getattr(self, f"{field}_sha256"), field)


def _regular(
    path: Path,
    field: str,
    *,
    allow_empty: bool = False,
    optional: bool = False,
) -> bytes | None:
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError:
        if optional:
            return None
        raise LammpsWorkflowBackendLinuxError(
            f"{field} is unavailable or unsafe"
        ) from None
    except OSError as exc:
        raise LammpsWorkflowBackendLinuxError(
            f"{field} is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise LammpsWorkflowBackendLinuxError(
                f"{field} is unavailable or unsafe"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsWorkflowBackendLinuxError(f"{field} changed while read")
    return payload


def _write_once(path: Path, payload: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _canonical(document: object) -> bytes:
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(payloads)
    ).encode("ascii")


def _loaded_validator() -> bytes:
    loader = getattr(_loaded_oracle, "__loader__", None)
    source = getattr(_loaded_oracle, "__file__", None)
    if loader is None or not isinstance(source, str):
        raise LammpsWorkflowBackendLinuxError(
            "loaded validator identity is unavailable"
        )
    get_data = getattr(loader, "get_data", None)
    if not callable(get_data):
        raise LammpsWorkflowBackendLinuxError(
            "loaded validator identity is unavailable"
        )
    try:
        payload = get_data(source)
    except OSError as exc:
        raise LammpsWorkflowBackendLinuxError(
            "loaded validator identity is unavailable"
        ) from exc
    if not isinstance(payload, bytes) or not payload:
        raise LammpsWorkflowBackendLinuxError(
            "loaded validator identity is unavailable"
        )
    return payload


def _returncode(path: Path, field: str) -> int:
    payload = _regular(path, field)
    assert payload is not None
    try:
        value = int(payload.decode("ascii").strip())
    except (UnicodeError, ValueError) as exc:
        raise LammpsWorkflowBackendLinuxError(f"{field} is invalid") from exc
    if value < 0 or value > 255 or payload != f"{value}\n".encode("ascii"):
        raise LammpsWorkflowBackendLinuxError(f"{field} is invalid")
    return value


class LammpsWorkflowBackendLinux:
    """Compose run-bound scheduling with deterministic scientific validation."""

    def __init__(
        self,
        *,
        scheduler: LammpsWorkflowScheduler,
        configuration: LammpsWorkflowBackendLinuxConfiguration,
        command_environment: CommandEnvironment | None = None,
    ) -> None:
        if not isinstance(configuration, LammpsWorkflowBackendLinuxConfiguration):
            raise LammpsWorkflowBackendLinuxError("configuration is invalid")
        for method in (
            "prepare_run",
            "restore_run",
            "submit_attempt",
            "observe_attempt",
            "cancel_attempt",
            "attempt_directory",
        ):
            if not callable(getattr(scheduler, method, None)):
                raise LammpsWorkflowBackendLinuxError("scheduler backend is invalid")
        self._scheduler = scheduler
        self._configuration = configuration
        self._command_environment = command_environment
        self._prepared_run_id: str | None = None
        self._completed_attempt_id: str | None = None

    def command_context(self) -> dict[str, object] | None:
        profile = self._command_environment
        if profile is None:
            return None
        document = profile.as_document()
        return {"environment": document,
                "environment_sha256": hashlib.sha256(_canonical(document)).hexdigest(),
                "workspace_in_command": "/work", "scratch_in_command": "/scratch",
                "script_submission": {
                    "reference_fields": ["path", "sha256"], "maximum_script_bytes": 32768,
                    "language": "posix-shell-utf8", "placement": "one-script-per-requested-rank",
                    "attempt_work_directory": "/work", "attempt_scratch_directory": "/scratch",
                    "authoring_files_copied": False, "script_bytes_snapshotted": True,
                    "checker_policy": "frozen-restart-validation-after-success",
                    "native_qualified": False,
                },
                "platform_qualified": False}

    def execute_command(self, facts: WorkflowRuntimeFacts, *,
                        command: WorkflowCommandRequest) -> LammpsBackendOutcome:
        profile = self._command_environment
        if profile is None:
            return LammpsBackendOutcome.failed("command-environment-unavailable")
        if profile.run_id != facts.run_id:
            return LammpsBackendOutcome.failed("command-environment-run-disagrees")
        try:
            result = execute_workflow_command(profile, command)
        except CommandTimeoutLimitError:
            payload = _canonical({
                "schema_version": COMMAND_TIMEOUT_REJECTION_SCHEMA_V01,
                "requested_timeout_seconds": command.timeout_seconds,
                "maximum_seconds": profile.maximum_seconds,
                "message": (
                    f"No command was started. Set timeout_seconds between 1 and "
                    f"{profile.maximum_seconds} and submit the corrected command."
                ),
            })
            return LammpsBackendOutcome.failed("command-timeout-exceeds-limit", payload=payload)
        payload = _canonical({**result.as_document(), "run_id": facts.run_id,
                              "request": command.as_document(),
                              "environment_sha256": hashlib.sha256(_canonical(profile.as_document())).hexdigest()})
        succeeded = result.termination_reason == 'exited' and result.returncode == 0
        return (LammpsBackendOutcome.succeeded if succeeded else LammpsBackendOutcome.failed)(
            "command-" + result.termination_reason, payload=payload)

    def _sources(self, facts: WorkflowRuntimeFacts) -> tuple[bytes, bytes]:
        configuration = self._configuration
        payloads = {
            field: _regular(getattr(configuration, f"{field}_path"), field)
            for field in ("task_input", "task_specification", "validator")
        }
        assert all(payload is not None for payload in payloads.values())
        for field, payload in payloads.items():
            assert payload is not None
            if hashlib.sha256(payload).hexdigest() != getattr(
                configuration, f"{field}_sha256"
            ):
                raise LammpsWorkflowBackendLinuxError(
                    "validation source disagrees"
                )
        if (
            hashlib.sha256(_loaded_validator()).hexdigest()
            != configuration.validator_sha256
        ):
            raise LammpsWorkflowBackendLinuxError(
                "loaded validator disagrees with declared source"
            )
        artifacts = {item.artifact_id: item for item in facts.artifacts}
        task_input_binding = artifacts.get("task-input")
        specification_binding = artifacts.get("task-specification")
        if (
            facts.task_id != LAMMPS_TASK_ID
            or task_input_binding is None
            or specification_binding is None
            or task_input_binding.sha256 != configuration.task_input_sha256
            or specification_binding.sha256
            != configuration.task_specification_sha256
            or facts.validator_sha256 != configuration.validator_sha256
        ):
            raise LammpsWorkflowBackendLinuxError("runtime facts disagree")
        task_input = payloads["task_input"]
        specification = payloads["task_specification"]
        assert task_input is not None and specification is not None
        return task_input, specification

    def _require_prepared(self, facts: WorkflowRuntimeFacts) -> None:
        if facts.run_id != self._prepared_run_id:
            raise LammpsWorkflowBackendLinuxError("run is not prepared")
        self._sources(facts)

    def prepare_run(self, facts: WorkflowRuntimeFacts) -> LammpsBackendOutcome:
        try:
            self._sources(facts)
        except LammpsWorkflowBackendLinuxError as exc:
            reason = (
                "validation-source-disagrees"
                if str(exc) == "validation source disagrees"
                else "runtime-facts-disagree"
            )
            return LammpsBackendOutcome.failed(reason)
        result = self._scheduler.prepare_run(facts)
        if result.outcome is WorkflowToolResultOutcome.SUCCEEDED:
            self._prepared_run_id = facts.run_id
        return result

    def restore_run(self, facts: WorkflowRuntimeFacts) -> None:
        """Rebuild prepared scheduler state without repeating a mutation."""

        self._sources(facts)
        self._scheduler.restore_run(facts)
        self._prepared_run_id = facts.run_id

    def submit_attempt(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        recovery: bool,
        launch: WorkflowLaunchRequest,
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        if launch.script is not None or launch.application is not None:
            if self._command_environment is None:
                raise LammpsWorkflowBackendLinuxError('authored submission requires a command environment')
            validate_command_environment(self._command_environment)
        return self._scheduler.submit_attempt(facts, recovery=recovery, launch=launch)

    def submit_attempt_request(self, facts: WorkflowRuntimeFacts, *, call: WorkflowToolCall,
                               recovery: bool) -> LammpsBackendOutcome:
        """Bind native submission replay to the durable workflow call identity."""
        self._require_prepared(facts)
        if call.run_id != facts.run_id or call.tool is not WorkflowToolName.SUBMIT_ATTEMPT or call.launch is None:
            raise LammpsWorkflowBackendLinuxError('submission tool request identity disagrees')
        if call.launch.script is not None or call.launch.application is not None:
            if self._command_environment is None:
                raise LammpsWorkflowBackendLinuxError('authored submission requires a command environment')
            validate_command_environment(self._command_environment)
        return self._scheduler.submit_attempt(facts,recovery=recovery,launch=call.launch,request_sequence=call.sequence)

    def _attempt_data(self, facts: WorkflowRuntimeFacts, attempt_id: str) -> Path:
        method = getattr(self._scheduler, 'attempt_data_directory', self._scheduler.attempt_directory)
        return method(facts, attempt_id=attempt_id)

    def observe_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        result = self._scheduler.observe_attempt(facts, attempt_id=attempt_id)
        if result.transitions == ("attempt-completed",):
            self._completed_attempt_id = attempt_id
        return result

    def cancel_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        return self._scheduler.cancel_attempt(facts, attempt_id=attempt_id)

    def _artifact_path(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        artifact_id: str,
        attempt_id: str | None,
    ) -> Path:
        configuration = self._configuration
        if artifact_id == "task-input":
            if attempt_id is not None:
                raise LammpsWorkflowBackendLinuxError(
                    "immutable artifact cannot reference an attempt"
                )
            return configuration.task_input_path
        if artifact_id == "task-specification":
            if attempt_id is not None:
                raise LammpsWorkflowBackendLinuxError(
                    "immutable artifact cannot reference an attempt"
                )
            return configuration.task_specification_path
        if artifact_id == "oracle-result":
            if attempt_id is not None:
                raise LammpsWorkflowBackendLinuxError(
                    "oracle artifact cannot reference an attempt"
                )
            return Path(facts.workspace_path) / "selected/oracle-result.json"
        attempt_name = LAMMPS_ATTEMPT_ARTIFACTS.get(artifact_id)
        if attempt_name is None:
            raise LammpsWorkflowBackendLinuxError("artifact is not declared")
        if attempt_id is None:
            selected_name = _SELECTED_ARTIFACTS[artifact_id]
            selected = Path(facts.workspace_path) / "selected" / selected_name
            if selected.is_file() and not selected.is_symlink():
                return selected
            raise LammpsWorkflowBackendLinuxError(
                "attempt artifact requires a bound attempt"
            )
        attempt = self._scheduler.attempt_directory(
            facts, attempt_id=attempt_id
        )
        if attempt_name not in ('batch.stdout', 'batch.stderr'):
            attempt = self._attempt_data(facts, attempt_id)
        return attempt / attempt_name

    def inspect_path(
        self, facts: WorkflowRuntimeFacts, *, inspection: WorkflowInspectionRequest,
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        root = {"workspace": facts.workspace_path, "scratch": facts.scratch_path}[inspection.scope]
        result = inspect_workflow_path(Path(root), inspection)
        payload = (json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")
        if result["status"] == "failed":
            return LammpsBackendOutcome.failed("path-inspection-failed", payload=payload)
        return LammpsBackendOutcome.succeeded("path-inspected", payload=payload)

    def read_artifact(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        artifact_id: str,
        attempt_id: str | None,
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        selected_name = _SELECTED_ARTIFACTS.get(artifact_id)
        selected_root = Path(facts.workspace_path) / "selected"
        if (
            attempt_id is None
            and selected_name is not None
            and (selected_root.exists() or selected_root.is_symlink())
        ):
            selected_payloads = self._verify_selected(facts)
            payload = selected_payloads.get(selected_name)
            if payload is None:
                raise LammpsWorkflowBackendLinuxError(
                    "selected artifact is unavailable"
                )
            if len(payload) > _MAX_TOOL_PAYLOAD_BYTES:
                return LammpsBackendOutcome.failed("artifact-payload-too-large")
            return LammpsBackendOutcome.succeeded(
                "artifact-read", artifacts=(artifact_id,), payload=payload
            )
        path = self._artifact_path(
            facts, artifact_id=artifact_id, attempt_id=attempt_id
        )
        contract = lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256)
        payload = _regular(
            path,
            artifact_id,
            allow_empty=artifact_id
            in {"scheduler-stderr", "scheduler-stdout", "task-log"},
            optional=attempt_id is not None and contract.contract_version == TOOL_ARGUMENT_VALIDATION_CONTRACT,
        )
        if payload is None:
            return LammpsBackendOutcome.failed("attempt-artifact-not-produced", payload=(
                b"This attempt did not produce the requested file. Use observe_attempt for its state "
                b"and inspect_path to read available worker stdout and stderr.\n"
            ))
        if len(payload) > _MAX_TOOL_PAYLOAD_BYTES:
            return LammpsBackendOutcome.failed("artifact-payload-too-large")
        return LammpsBackendOutcome.succeeded(
            "artifact-read", artifacts=(artifact_id,), payload=payload
        )

    def _publish_selected(
        self,
        *,
        facts: WorkflowRuntimeFacts,
        attempt: Path,
        oracle_payload: bytes,
        data: Path | None = None,
    ) -> tuple[str, ...]:
        final = Path(facts.workspace_path) / "selected"
        partial = Path(facts.workspace_path) / "selected.partial"
        if (
            final.exists()
            or final.is_symlink()
            or partial.exists()
            or partial.is_symlink()
        ):
            raise FileExistsError(final if final.exists() else partial)
        partial.mkdir(mode=0o700)
        candidates = {
            "final.data": ("final.data", False),
            "final.restart": ("final.restart", False),
            "log.lammps": ("log.lammps", True),
            "scheduler.stderr": ("batch.stderr", True),
            "scheduler.stdout": ("batch.stdout", True),
        }
        payloads: dict[str, bytes] = {"oracle-result.json": oracle_payload}
        for destination, (source, allow_empty) in candidates.items():
            root = attempt if source in ('batch.stderr', 'batch.stdout') or data is None else data
            payload = _regular(
                root / source,
                source,
                allow_empty=allow_empty,
                optional=True,
            )
            if payload is not None:
                payloads[destination] = payload
        for name, payload in sorted(payloads.items()):
            _write_once(partial / name, payload)
        manifest = _manifest(payloads)
        _write_once(partial / "SHA256SUMS", manifest, 0o400)
        directory = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        os.rename(partial, final)
        parent = os.open(final.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
        ids = tuple(
            sorted(
                artifact_id
                for artifact_id, name in _SELECTED_ARTIFACTS.items()
                if name in payloads
            )
        )
        return ids

    def _verify_selected(self, facts: WorkflowRuntimeFacts) -> dict[str, bytes]:
        root = Path(facts.workspace_path) / "selected"
        try:
            metadata = root.lstat()
            entries = {item.name for item in root.iterdir()}
        except OSError as exc:
            raise LammpsWorkflowBackendLinuxError(
                "selected result is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise LammpsWorkflowBackendLinuxError("selected result is unsafe")
        if (
            "SHA256SUMS" not in entries
            or not entries <= _SELECTED_FILES
            or "oracle-result.json" not in entries
        ):
            raise LammpsWorkflowBackendLinuxError(
                "selected result file set is invalid"
            )
        payloads: dict[str, bytes] = {}
        for name in sorted(entries - {"SHA256SUMS"}):
            payload = _regular(
                root / name,
                name,
                allow_empty=name
                in {"log.lammps", "scheduler.stderr", "scheduler.stdout"},
            )
            assert payload is not None
            payloads[name] = payload
        manifest = _regular(root / "SHA256SUMS", "selected manifest")
        assert manifest is not None
        if manifest != _manifest(payloads):
            raise LammpsWorkflowBackendLinuxError(
                "selected result manifest disagrees"
            )
        return payloads

    def validate_run(self, facts: WorkflowRuntimeFacts) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        if self._completed_attempt_id is None:
            raise LammpsWorkflowBackendLinuxError(
                "no completed attempt is available for validation"
            )
        attempt = self._scheduler.attempt_directory(
            facts, attempt_id=self._completed_attempt_id
        )
        data = self._attempt_data(facts, self._completed_attempt_id)
        task_input, specification_payload = self._sources(facts)
        specification = decode_lammps_task_specification(specification_payload)
        log_payload = _regular(data / "log.lammps", "LAMMPS log", allow_empty=True)
        task_stderr = _regular(
            data / "task.stderr", "launcher stderr", allow_empty=True
        )
        restart_stderr = _regular(
            data / "restart-validation.stderr",
            "restart validation stderr",
            allow_empty=True,
        )
        assert log_payload is not None
        assert task_stderr is not None
        assert restart_stderr is not None
        result = evaluate_lammps_task(
            specification=specification,
            input_payload=task_input,
            log_payload=log_payload,
            final_data_payload=_regular(
                data / "final.data", "final data", optional=True
            ),
            restart_payload=_regular(
                data / "final.restart", "final restart", optional=True
            ),
            restart_validation_log_payload=_regular(
                data / "restart-validation.log",
                "restart validation log",
                allow_empty=True,
                optional=True,
            ),
            restart_validation_returncode=_returncode(
                attempt / "restart-validation.returncode",
                "restart validation return code",
            ),
            restart_validation_stderr_payload=restart_stderr,
            execution_returncode=_returncode(
                attempt / "execution.returncode", "execution return code"
            ),
            launcher_stderr_payload=task_stderr,
        )
        oracle_payload = encode_lammps_task_oracle_result(result)
        artifacts = self._publish_selected(
            facts=facts,
            attempt=attempt,
            oracle_payload=oracle_payload,
            data=data,
        )
        passed = result.disposition is LammpsOracleDisposition.PASSED
        return LammpsBackendOutcome.succeeded(
            "validator-passed" if passed else "validator-failed",
            transitions=("validator-passed" if passed else "validator-failed",),
            artifacts=artifacts,
            payload=oracle_payload,
        )

    def complete_run(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        succeeded: bool,
        recovery_rejected: bool,
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        selected = Path(facts.workspace_path) / "selected"
        selected_payloads = (
            self._verify_selected(facts)
            if selected.exists() or selected.is_symlink()
            else {}
        )
        oracle_payload = selected_payloads.get("oracle-result.json")
        if succeeded:
            if oracle_payload is None:
                raise LammpsWorkflowBackendLinuxError(
                    "successful completion requires an oracle result"
                )
            oracle = decode_lammps_task_oracle_result(oracle_payload)
            if oracle.disposition is not LammpsOracleDisposition.PASSED:
                raise LammpsWorkflowBackendLinuxError(
                    "successful completion requires a passed oracle"
                )
        selected_manifest = (
            _manifest(selected_payloads) if selected_payloads else None
        )
        completion = _canonical(
            {
                "schema_version": LAMMPS_WORKFLOW_COMPLETION_SCHEMA_V01,
                "run_id": facts.run_id,
                "task_id": facts.task_id,
                "succeeded": succeeded,
                "oracle_result_sha256": (
                    hashlib.sha256(oracle_payload).hexdigest()
                    if oracle_payload is not None
                    else None
                ),
                "selected_manifest_sha256": (
                    hashlib.sha256(selected_manifest).hexdigest()
                    if selected_manifest is not None
                    else None
                ),
            }
        )
        _write_once(Path(facts.workspace_path) / "completion.json", completion, 0o400)
        return LammpsBackendOutcome.succeeded(
            "run-sealed",
            transitions=("recovery-rejected",) if recovery_rejected else (),
        )
