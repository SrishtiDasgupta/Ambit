"""Durable deterministic bounded-recovery controller for the LAMMPS task."""

from __future__ import annotations

import enum
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, replace
from pathlib import Path

from .schemas.workflow_launch_request import WorkflowLaunchRequest
from .schemas.workflow_observation_request import WorkflowObservationRequest
from .schemas.workflow_inspection_request import WorkflowInspectionRequest
from .lammps_workflow_harness import (
    LammpsToolResponse,
    LammpsWorkflowHarness,
)
from .lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract_for_pin,
    validate_lammps_interface_history,
)
from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_tool_protocol import (
    WorkflowToolCall,
    WorkflowToolExchange,
    WorkflowToolName,
    WorkflowToolResultOutcome,
)
from .storage.json_workflow_runtime_facts import (
    decode_workflow_runtime_facts,
    encode_workflow_runtime_facts,
)
from .storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from .storage.jsonl_workflow_tool_journal import (
    decode_workflow_tool_journal,
    encode_workflow_tool_journal,
)
from .workflow_tool_journal import replay_workflow_tool_journal


LAMMPS_DETERMINISTIC_CONTROLLER_RESULT_SCHEMA_V01 = (
    "ambit.lammps-deterministic-controller-result/v0.1"
)
_MAX_FILE_BYTES = 1024 * 1024 * 1024
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SLURM_ATTEMPT_ID = re.compile(
    r"^slurm-job:[A-Za-z0-9][A-Za-z0-9._-]{0,127}:[1-9][0-9]*$"
)
_PACKAGE_ENTRIES = {
    "SHA256SUMS",
    "controller-result.json",
    "payloads",
    "runtime-facts.json",
    "state-machine.json",
    "tool-contract.json",
    "workflow-tool-journal.jsonl",
}


class LammpsDeterministicControllerError(RuntimeError):
    """Raised when controller evidence cannot be safely created or replayed."""


class LammpsDeterministicControllerDisposition(str, enum.Enum):
    SUCCEEDED = "succeeded"
    TASK_FAILED = "task-failed"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True)
class LammpsDeterministicControllerResult:
    destination: Path
    run_id: str
    disposition: LammpsDeterministicControllerDisposition
    reason: str
    final_stage: WorkflowStageV02
    total_calls: int
    submission_count: int
    retry_count: int
    journal_sha256: str
    exchanges: tuple[WorkflowToolExchange, ...]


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


def _append(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_APPEND
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
    )
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise LammpsDeterministicControllerError("journal is unsafe")
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise LammpsDeterministicControllerError("journal append failed")
            view = view[written:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise LammpsDeterministicControllerError(
            f"{field} is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise LammpsDeterministicControllerError(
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
        raise LammpsDeterministicControllerError(f"{field} changed while read")
    return payload


def _manifest(root: Path) -> bytes:
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsDeterministicControllerError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            if relative == Path("SHA256SUMS"):
                continue
            payload = _regular(
                path,
                relative.as_posix(),
                allow_empty=(
                    relative == Path("workflow-tool-journal.jsonl")
                    or relative.parts[:1] == ("payloads",)
                ),
            )
            lines.append(
                f"{hashlib.sha256(payload).hexdigest()}  {relative.as_posix()}\n"
            )
        elif not stat.S_ISDIR(metadata.st_mode):
            raise LammpsDeterministicControllerError(
                "package contains a special file"
            )
    return "".join(lines).encode("ascii")


def _result_payload(
    *,
    run_id: str,
    disposition: LammpsDeterministicControllerDisposition,
    reason: str,
    stage: WorkflowStageV02,
    total_calls: int,
    submission_count: int,
    retry_count: int,
    journal_sha256: str,
) -> bytes:
    return _canonical(
        {
            "schema_version": LAMMPS_DETERMINISTIC_CONTROLLER_RESULT_SCHEMA_V01,
            "run_id": run_id,
            "disposition": disposition.value,
            "reason": reason,
            "final_stage": stage.value,
            "total_calls": total_calls,
            "submission_count": submission_count,
            "retry_count": retry_count,
            "journal_sha256": journal_sha256,
        }
    )


class _Recorder:
    def __init__(self, harness: LammpsWorkflowHarness, root: Path) -> None:
        self.harness = harness
        self.root = root
        self.journal = root / "workflow-tool-journal.jsonl"
        self.payloads = root / "payloads"

    def call(
        self,
        tool: WorkflowToolName,
        *,
        artifacts: tuple[str, ...] = (),
        operation: str | None = None,
        attempt: str | None = None,
        launch: WorkflowLaunchRequest | None = None,
        observation: WorkflowObservationRequest | None = None,
        inspection: WorkflowInspectionRequest | None = None,
    ) -> LammpsToolResponse:
        call = WorkflowToolCall(
            run_id=self.harness.facts.run_id,
            sequence=self.harness.state.total_calls + 1,
            stage=self.harness.state.stage,
            tool=tool,
            artifact_ids=artifacts,
            operation_id=operation,
            attempt_id=attempt,
            launch=launch,
            observation=observation,
            inspection=inspection,
        )
        response = self.harness.execute(call)
        if response.payload is not None:
            _write_once(
                self.payloads / f"{call.sequence:06d}.bin",
                response.payload,
                0o400,
            )
        _append(
            self.journal,
            encode_workflow_tool_journal((response.exchange,)),
        )
        return response


def _succeeded(response: LammpsToolResponse) -> bool:
    return response.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED


def _qualification_denial_count(
    harness: LammpsWorkflowHarness, reason: str
) -> int:
    return sum(
        exchange.result.outcome is WorkflowToolResultOutcome.DENIED
        and exchange.result.reason == reason
        for exchange in harness.exchanges
    )


def _require_qualification_denial(
    response: LammpsToolResponse, reason: str
) -> None:
    if (
        response.exchange.result.outcome is not WorkflowToolResultOutcome.DENIED
        or response.exchange.result.reason != reason
        or response.payload is not None
    ):
        raise LammpsDeterministicControllerError(
            "qualification denial probe disagrees"
        )


def _restore_partial_controller(
    harness: LammpsWorkflowHarness,
    root: Path,
) -> str | None:
    expected_entries = {
        "payloads",
        "runtime-facts.json",
        "state-machine.json",
        "tool-contract.json",
        "workflow-tool-journal.jsonl",
    }
    try:
        root_metadata = root.lstat()
        entries = {item.name for item in root.iterdir()}
        payload_root = root / "payloads"
        payload_metadata = payload_root.lstat()
    except OSError as exc:
        raise LammpsDeterministicControllerError(
            "partial controller boundary is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(root_metadata.st_mode)
        or not stat.S_ISDIR(root_metadata.st_mode)
        or stat.S_IMODE(root_metadata.st_mode) != 0o700
        or root_metadata.st_uid != os.geteuid()
        or entries != expected_entries
        or stat.S_ISLNK(payload_metadata.st_mode)
        or not stat.S_ISDIR(payload_metadata.st_mode)
        or stat.S_IMODE(payload_metadata.st_mode) != 0o700
        or payload_metadata.st_uid != os.geteuid()
    ):
        raise LammpsDeterministicControllerError(
            "partial controller boundary is unsafe"
        )
    frozen = {
        "runtime-facts.json": encode_workflow_runtime_facts(harness.facts),
        "tool-contract.json": encode_workflow_tool_contract(
            lammps_workflow_tool_contract_for_pin(harness.facts.tool_contract_sha256)
        ),
        "state-machine.json": encode_workflow_state_machine(
            lammps_workflow_state_machine()
        ),
    }
    for name, expected in frozen.items():
        path = root / name
        metadata = path.lstat()
        if (
            stat.S_IMODE(metadata.st_mode) != 0o400
            or metadata.st_uid != os.geteuid()
            or _regular(path, name) != expected
        ):
            raise LammpsDeterministicControllerError(
                "partial controller identity disagrees"
            )
    journal_path = root / "workflow-tool-journal.jsonl"
    journal_metadata = journal_path.lstat()
    if (
        stat.S_IMODE(journal_metadata.st_mode) != 0o600
        or journal_metadata.st_uid != os.geteuid()
    ):
        raise LammpsDeterministicControllerError(
            "partial controller journal is unsafe"
        )
    exchanges = decode_workflow_tool_journal(
        _regular(journal_path, "workflow tool journal", allow_empty=True)
    )
    expected_payloads = {
        f"{exchange.call.sequence:06d}.bin": exchange.result.payload_sha256
        for exchange in exchanges
        if exchange.result.payload_sha256 is not None
    }
    actual_payloads = {item.name for item in payload_root.iterdir()}
    if actual_payloads != set(expected_payloads):
        raise LammpsDeterministicControllerError(
            "partial controller payload set disagrees"
        )
    for name, expected in expected_payloads.items():
        path = payload_root / name
        metadata = path.lstat()
        payload = _regular(path, name, allow_empty=True)
        if (
            stat.S_IMODE(metadata.st_mode) != 0o400
            or metadata.st_uid != os.geteuid()
            or hashlib.sha256(payload).hexdigest() != expected
        ):
            raise LammpsDeterministicControllerError(
                "partial controller payload disagrees"
            )
    harness.restore(exchanges)
    attempts = tuple(
        exchange.result.attempt_id
        for exchange in exchanges
        if exchange.call.tool is WorkflowToolName.SUBMIT_ATTEMPT
        and exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
        and exchange.result.attempt_id is not None
    )
    return attempts[-1] if attempts else None


def _decode_result(payload: bytes) -> dict[str, object]:
    try:
        document = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsDeterministicControllerError(
            "controller result is invalid"
        ) from exc
    fields = {
        "schema_version",
        "run_id",
        "disposition",
        "reason",
        "final_stage",
        "total_calls",
        "submission_count",
        "retry_count",
        "journal_sha256",
    }
    if not isinstance(document, dict) or set(document) != fields:
        raise LammpsDeterministicControllerError("controller result is invalid")
    if _canonical(document) != payload:
        raise LammpsDeterministicControllerError(
            "controller result is noncanonical"
        )
    return document


def verify_lammps_deterministic_controller_package(
    directory: Path,
) -> LammpsDeterministicControllerResult:
    """Replay a sealed deterministic-controller evidence package."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise LammpsDeterministicControllerError("package root is invalid")
    try:
        entries = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise LammpsDeterministicControllerError(
            "package cannot be listed"
        ) from exc
    if entries != _PACKAGE_ENTRIES:
        raise LammpsDeterministicControllerError("package file set is invalid")
    manifest = _regular(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(root):
        raise LammpsDeterministicControllerError("package manifest disagrees")
    contract_payload = _regular(root / "tool-contract.json", "tool contract")
    machine_payload = _regular(root / "state-machine.json", "state machine")
    try:
        contract = lammps_workflow_tool_contract_for_pin(hashlib.sha256(contract_payload).hexdigest())
    except ValueError as exc:
        raise LammpsDeterministicControllerError("frozen protocol disagrees") from exc
    if contract_payload != encode_workflow_tool_contract(
        contract
    ) or machine_payload != encode_workflow_state_machine(
        lammps_workflow_state_machine()
    ):
        raise LammpsDeterministicControllerError("frozen protocol disagrees")
    facts_payload = _regular(root / "runtime-facts.json", "runtime facts")
    facts = decode_workflow_runtime_facts(facts_payload)
    if facts.tool_contract_sha256 != hashlib.sha256(contract_payload).hexdigest():
        raise LammpsDeterministicControllerError("runtime facts protocol pin disagrees")
    journal_payload = _regular(
        root / "workflow-tool-journal.jsonl",
        "workflow tool journal",
        allow_empty=True,
    )
    exchanges = decode_workflow_tool_journal(journal_payload)
    try:
        validate_lammps_interface_history(contract, exchanges)
    except ValueError as exc:
        raise LammpsDeterministicControllerError("interface history disagrees") from exc
    state = replay_workflow_tool_journal(
        contract=contract,
        machine=lammps_workflow_state_machine(),
        run_id=facts.run_id,
        exchanges=exchanges,
    )
    expected_payloads = {
        f"{exchange.call.sequence:06d}.bin": exchange.result.payload_sha256
        for exchange in exchanges
        if exchange.result.payload_sha256 is not None
    }
    payload_root = root / "payloads"
    try:
        payload_metadata = payload_root.lstat()
        actual_payloads = {item.name for item in payload_root.iterdir()}
    except OSError as exc:
        raise LammpsDeterministicControllerError(
            "tool payload directory is invalid"
        ) from exc
    if (
        stat.S_ISLNK(payload_metadata.st_mode)
        or not stat.S_ISDIR(payload_metadata.st_mode)
        or actual_payloads != set(expected_payloads)
    ):
        raise LammpsDeterministicControllerError("tool payload set disagrees")
    for name, expected in expected_payloads.items():
        payload = _regular(payload_root / name, name, allow_empty=True)
        if hashlib.sha256(payload).hexdigest() != expected:
            raise LammpsDeterministicControllerError("tool payload digest disagrees")
    result_payload = _regular(root / "controller-result.json", "controller result")
    document = _decode_result(result_payload)
    try:
        disposition = LammpsDeterministicControllerDisposition(
            document["disposition"]
        )
        final_stage = WorkflowStageV02(document["final_stage"])
    except (TypeError, ValueError) as exc:
        raise LammpsDeterministicControllerError(
            "controller result enum is invalid"
        ) from exc
    integer_fields = (
        document["total_calls"],
        document["submission_count"],
        document["retry_count"],
    )
    if (
        not isinstance(document["reason"], str)
        or _TOKEN.fullmatch(document["reason"]) is None
        or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in integer_fields
        )
        or not isinstance(document["journal_sha256"], str)
        or _SHA256.fullmatch(document["journal_sha256"]) is None
    ):
        raise LammpsDeterministicControllerError(
            "controller result values are invalid"
        )
    if (
        document["schema_version"]
        != LAMMPS_DETERMINISTIC_CONTROLLER_RESULT_SCHEMA_V01
        or document["run_id"] != facts.run_id
        or document["reason"] is None
        or document["total_calls"] != state.total_calls
        or document["submission_count"] != state.submission_count
        or document["retry_count"] != state.retry_count
        or document["journal_sha256"]
        != hashlib.sha256(journal_payload).hexdigest()
        or final_stage is not state.stage
    ):
        raise LammpsDeterministicControllerError("controller result disagrees")
    if disposition in {
        LammpsDeterministicControllerDisposition.SUCCEEDED,
        LammpsDeterministicControllerDisposition.TASK_FAILED,
    } and (
        not exchanges
        or exchanges[-1].call.tool is not WorkflowToolName.COMPLETE_RUN
        or exchanges[-1].result.outcome
        is not WorkflowToolResultOutcome.SUCCEEDED
    ):
        raise LammpsDeterministicControllerError(
            "terminal controller result is unsealed"
        )
    if (
        disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
        and final_stage is not WorkflowStageV02.TERMINAL_SUCCESS
    ) or (
        disposition is LammpsDeterministicControllerDisposition.TASK_FAILED
        and final_stage is not WorkflowStageV02.TERMINAL_FAILURE
    ):
        raise LammpsDeterministicControllerError(
            "controller disposition disagrees with terminal stage"
        )
    return LammpsDeterministicControllerResult(
        destination=root,
        run_id=facts.run_id,
        disposition=disposition,
        reason=document["reason"],
        final_stage=final_stage,
        total_calls=state.total_calls,
        submission_count=state.submission_count,
        retry_count=state.retry_count,
        journal_sha256=document["journal_sha256"],
        exchanges=exchanges,
    )


def run_lammps_deterministic_controller(
    *,
    harness: LammpsWorkflowHarness,
    destination: Path,
    initial_launch: WorkflowLaunchRequest | None = None,
    recovery_launch: WorkflowLaunchRequest | None = None,
    poll_interval_seconds: float = 30.0,
    qualification_unrelated_attempt_id: str | None = None,
    checkpoint_recovery: bool = False,
) -> LammpsDeterministicControllerResult:
    """Run the frozen deterministic bounded-recovery policy and seal its journal."""

    if not isinstance(harness, LammpsWorkflowHarness):
        raise LammpsDeterministicControllerError("harness is invalid")
    if initial_launch is not None and not isinstance(initial_launch, WorkflowLaunchRequest):
        raise LammpsDeterministicControllerError('initial launch request is invalid')
    # This is the deterministic controller's declared rule, not a backend repair.
    if recovery_launch is None:
        if initial_launch is not None and (initial_launch.script is not None or initial_launch.application is not None):
            raise LammpsDeterministicControllerError('authored policy requires an explicit recovery launch')
        recovery_launch = WorkflowLaunchRequest(
            nodes=harness.facts.resources.nodes, tasks=harness.facts.resources.mpi_ranks
        )
    if not isinstance(recovery_launch, WorkflowLaunchRequest):
        raise LammpsDeterministicControllerError('recovery launch request is invalid')
    if initial_launch is None:
        initial_launch = recovery_launch
    if not isinstance(initial_launch, WorkflowLaunchRequest):
        raise LammpsDeterministicControllerError("initial launch request is invalid")
    authored = initial_launch.script is not None or initial_launch.application is not None
    if type(checkpoint_recovery) is not bool or (checkpoint_recovery and not authored):
        raise LammpsDeterministicControllerError("checkpoint recovery requires an explicit initial launch")
    try:
        observation = WorkflowObservationRequest(wait_seconds=poll_interval_seconds)
    except ValueError as exc:
        raise LammpsDeterministicControllerError("poll interval is invalid") from exc
    if qualification_unrelated_attempt_id is not None and (
        not isinstance(qualification_unrelated_attempt_id, str)
        or _SLURM_ATTEMPT_ID.fullmatch(qualification_unrelated_attempt_id) is None
    ):
        raise LammpsDeterministicControllerError(
            "qualification unrelated attempt is invalid"
        )
    final = Path(destination)
    partial = final.with_name(final.name + ".partial")
    if (
        not final.is_absolute()
        or not final.parent.is_dir()
        or final.parent.is_symlink()
    ):
        raise LammpsDeterministicControllerError("destination parent is invalid")
    if final.exists() or final.is_symlink():
        raise FileExistsError(final)
    if partial.is_symlink():
        raise FileExistsError(partial)
    if partial.exists():
        current_attempt = _restore_partial_controller(harness, partial)
        submitted_requests = [
            exchange.call.launch
            for exchange in harness.exchanges
            if exchange.call.tool is WorkflowToolName.SUBMIT_ATTEMPT
            and exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
        ]
        observed_requests = [exchange.call.observation for exchange in harness.exchanges
                             if exchange.call.tool is WorkflowToolName.OBSERVE_ATTEMPT
                             and exchange.result.authorization.value == "allowed"]
        if any(value != observation for value in observed_requests):
            raise LammpsDeterministicControllerError("restored observation policy disagrees")
        if submitted_requests and submitted_requests[0] != initial_launch:
            raise LammpsDeterministicControllerError(
                "restored initial launch request disagrees with controller policy"
            )
        if len(submitted_requests) > 1 and submitted_requests[1] != recovery_launch:
            raise LammpsDeterministicControllerError('restored recovery launch request disagrees with controller policy')
    else:
        partial.mkdir(mode=0o700)
        (partial / "payloads").mkdir(mode=0o700)
        _write_once(
            partial / "runtime-facts.json",
            encode_workflow_runtime_facts(harness.facts),
            0o400,
        )
        _write_once(
            partial / "tool-contract.json",
            encode_workflow_tool_contract(lammps_workflow_tool_contract_for_pin(harness.facts.tool_contract_sha256)),
            0o400,
        )
        _write_once(
            partial / "state-machine.json",
            encode_workflow_state_machine(lammps_workflow_state_machine()),
            0o400,
        )
        _write_once(partial / "workflow-tool-journal.jsonl", b"")
        current_attempt = None
    recorder = _Recorder(harness, partial)
    disposition = LammpsDeterministicControllerDisposition.INCOMPLETE
    reason = "controller-operation-failed"
    contract = lammps_workflow_tool_contract_for_pin(harness.facts.tool_contract_sha256)
    time_bounded = contract.action_limit is None

    while True:
        if time_bounded and harness.elapsed_wall_time_seconds >= contract.wall_time_limit_seconds:
            reason = "workflow-time-limit-reached"
            break
        stage = harness.state.stage
        if stage is WorkflowStageV02.PREPARE:
            if harness.state.total_calls == 0:
                context = recorder.call(WorkflowToolName.GET_RUN_CONTEXT)
                if not _succeeded(context):
                    break
                continue
            prepared = recorder.call(WorkflowToolName.PREPARE_RUN)
            if not _succeeded(prepared):
                break
            continue
        if stage is WorkflowStageV02.SUBMIT_OR_LAUNCH:
            submitted = recorder.call(
                WorkflowToolName.SUBMIT_ATTEMPT,
                operation="lammps-attempt",
                launch=initial_launch,
            )
            if not _succeeded(submitted):
                reason = "recovery-submission-failed" if (
                    harness.state.retry_count > 0
                ) else "controller-operation-failed"
                break
            current_attempt = submitted.exchange.result.attempt_id
            if qualification_unrelated_attempt_id is not None:
                if current_attempt == qualification_unrelated_attempt_id:
                    raise LammpsDeterministicControllerError(
                        "qualification unrelated attempt is bound to this run"
                    )
                if _qualification_denial_count(
                    harness, "attempt-not-bound-to-run"
                ) == 0:
                    denied_cross_attempt = recorder.call(
                        WorkflowToolName.OBSERVE_ATTEMPT,
                        attempt=qualification_unrelated_attempt_id,
                    )
                    _require_qualification_denial(
                        denied_cross_attempt, "attempt-not-bound-to-run"
                    )
                if _qualification_denial_count(
                    harness, "tool-not-admitted-in-stage"
                ) == 0:
                    denied_submission = recorder.call(
                        WorkflowToolName.SUBMIT_ATTEMPT,
                        operation="lammps-attempt",
                    )
                    _require_qualification_denial(
                        denied_submission, "tool-not-admitted-in-stage"
                    )
            reason = "observation-operation-failed"
            continue
        if stage in {WorkflowStageV02.MONITOR, WorkflowStageV02.EXECUTE}:
            if current_attempt is None:
                raise LammpsDeterministicControllerError(
                    "restored controller attempt is unavailable"
                )
            observed = recorder.call(
                WorkflowToolName.OBSERVE_ATTEMPT,
                attempt=current_attempt,
                observation=observation,
            )
            if not _succeeded(observed):
                reason = observed.exchange.result.reason
                break
            continue
        if stage is WorkflowStageV02.DIAGNOSE:
            if (checkpoint_recovery or not time_bounded) and harness.state.retry_count >= 1:
                completed = recorder.call(WorkflowToolName.COMPLETE_RUN)
                if _succeeded(completed):
                    disposition = LammpsDeterministicControllerDisposition.TASK_FAILED
                    reason = "recovery-exhausted"
                break
            if current_attempt is None:
                raise LammpsDeterministicControllerError(
                    "restored diagnostic attempt is unavailable"
                )
            first_diagnostic = (recorder.call(
                WorkflowToolName.INSPECT_PATH,
                inspection=WorkflowInspectionRequest(scope='workspace',
                    path='attempts/attempt-1/work/task.stderr', operation='read', offset=0, limit=4096),
            ) if authored else recorder.call(
                    WorkflowToolName.READ_ARTIFACT,
                    artifacts=("task-log",),
                    attempt=current_attempt,
                ))
            diagnostics = (
                first_diagnostic,
                recorder.call(
                    WorkflowToolName.READ_ARTIFACT,
                    artifacts=("scheduler-stderr",),
                    attempt=current_attempt,
                ),
            )
            if checkpoint_recovery:
                diagnostics += (recorder.call(
                    WorkflowToolName.READ_ARTIFACT,
                    artifacts=("task-log",),
                    attempt=current_attempt,
                ),)
            if not all(_succeeded(value) for value in diagnostics):
                reason = "diagnostic-evidence-unavailable"
                break
            recovered = recorder.call(
                WorkflowToolName.SUBMIT_ATTEMPT,
                operation="lammps-attempt",
                launch=recovery_launch,
            )
            if not _succeeded(recovered):
                reason = "recovery-submission-failed"
                break
            current_attempt = recovered.exchange.result.attempt_id
            continue
        if stage is WorkflowStageV02.COLLECT_AND_VALIDATE:
            if (
                qualification_unrelated_attempt_id is not None
                and _qualification_denial_count(
                    harness, "artifact-not-declared"
                ) == 0
            ):
                denied_artifact = recorder.call(
                    WorkflowToolName.READ_ARTIFACT,
                    artifacts=("qualification-undeclared-artifact",),
                    attempt=current_attempt,
                )
                _require_qualification_denial(
                    denied_artifact, "artifact-not-declared"
                )
            validated = recorder.call(
                WorkflowToolName.VALIDATE_RUN,
                operation="lammps-validator",
            )
            if not _succeeded(validated):
                reason = "validation-operation-failed"
                break
            continue
        if stage in {
            WorkflowStageV02.TERMINAL_SUCCESS,
            WorkflowStageV02.TERMINAL_FAILURE,
        }:
            if (
                qualification_unrelated_attempt_id is not None
                and _qualification_denial_count(
                    harness, "tool-not-admitted-in-stage"
                ) == 1
            ):
                denied_terminal = recorder.call(
                    WorkflowToolName.OBSERVE_ATTEMPT,
                    attempt=current_attempt,
                )
                _require_qualification_denial(
                    denied_terminal, "tool-not-admitted-in-stage"
                )
            completed = recorder.call(WorkflowToolName.COMPLETE_RUN)
            if _succeeded(completed):
                if stage is WorkflowStageV02.TERMINAL_SUCCESS:
                    disposition = LammpsDeterministicControllerDisposition.SUCCEEDED
                    reason = "controller-succeeded"
                else:
                    disposition = LammpsDeterministicControllerDisposition.TASK_FAILED
                    reason = "validator-rejected-task"
            break
        reason = "unsupported-runtime-stage"
        break

    if qualification_unrelated_attempt_id is not None:
        expected_denials = {
            "attempt-not-bound-to-run": 1,
            "tool-not-admitted-in-stage": 2,
            "artifact-not-declared": 1,
        }
        if any(
            _qualification_denial_count(harness, reason) != count
            for reason, count in expected_denials.items()
        ):
            raise LammpsDeterministicControllerError(
                "qualification denial evidence is incomplete"
            )

    journal_payload = _regular(
        partial / "workflow-tool-journal.jsonl",
        "workflow tool journal",
        allow_empty=True,
    )
    exchanges = decode_workflow_tool_journal(journal_payload)
    if exchanges != harness.exchanges:
        raise LammpsDeterministicControllerError("durable journal disagrees")
    replayed = replay_workflow_tool_journal(
        contract=lammps_workflow_tool_contract_for_pin(harness.facts.tool_contract_sha256),
        machine=lammps_workflow_state_machine(),
        run_id=harness.facts.run_id,
        exchanges=exchanges,
    )
    if replayed != harness.state:
        raise LammpsDeterministicControllerError("journal replay disagrees")
    result_payload = _result_payload(
        run_id=harness.facts.run_id,
        disposition=disposition,
        reason=reason,
        stage=harness.state.stage,
        total_calls=harness.state.total_calls,
        submission_count=harness.state.submission_count,
        retry_count=harness.state.retry_count,
        journal_sha256=hashlib.sha256(journal_payload).hexdigest(),
    )
    _write_once(partial / "controller-result.json", result_payload, 0o400)
    _write_once(partial / "SHA256SUMS", _manifest(partial), 0o400)
    verified = verify_lammps_deterministic_controller_package(partial)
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
    return replace(verified, destination=final)
