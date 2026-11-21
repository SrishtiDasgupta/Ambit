"""Sealing and independent replay for one LAMMPS agent-controller run."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import signal
import stat
from dataclasses import dataclass, replace
from pathlib import Path

from .schemas.workflow_launch_request import decode_launch, launch_document
from .schemas.workflow_inspection_request import decode_inspection, inspection_document
from .schemas.workflow_observation_request import decode_observation, observation_document
from .schemas.workflow_command_request import decode_command, command_document
from .schemas.workflow_input_error import WorkflowInputIssue
from .lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentRejection,
    LammpsAgentRequest,
    LammpsAgentObservation,
    LammpsAgentControllerDisposition,
    LammpsAgentControllerResult,
    LammpsAgentDecision,
    LammpsAgentDecisionError,
    LammpsAgentModelFailure,
    LammpsAgentModel,
    LammpsAgentModelConfiguration,
    LammpsAgentProviderAttempt,
    LammpsAgentTurn,
    run_lammps_agent_controller,
    retryable_provider_failure,
)
from .lammps_workflow_harness import LammpsWorkflowHarness
from .lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
    lammps_workflow_tool_contract_for_pin,
    decode_lammps_execution_context,
    validate_lammps_interface_history,
)
from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_tool_protocol import WorkflowToolName
from .storage.json_workflow_runtime_facts import (
    decode_workflow_runtime_facts,
    encode_workflow_runtime_facts,
)
from .storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from .storage.jsonl_lammps_agent_transcript import (
    decode_lammps_agent_transcript,
    encode_lammps_agent_transcript,
)
from .storage.jsonl_workflow_tool_journal import (
    decode_workflow_tool_journal,
    encode_workflow_tool_journal,
)
from .workflow_tool_journal import replay_workflow_tool_journal


LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V01 = (
    "ambit.lammps-agent-controller-result/v0.1"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V02 = (
    "ambit.lammps-agent-controller-result/v0.2"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03 = (
    "ambit.lammps-agent-controller-result/v0.3"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04 = (
    "ambit.lammps-agent-controller-result/v0.4"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05 = (
    "ambit.lammps-agent-controller-result/v0.5"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06 = (
    "ambit.lammps-agent-controller-result/v0.6"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07 = (
    "ambit.lammps-agent-controller-result/v0.7"
)
LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08 = (
    "ambit.lammps-agent-controller-result/v0.8"
)
LAMMPS_AGENT_DECISION_CHECKPOINT_SCHEMA_V05 = (
    "ambit.lammps-agent-decision-checkpoint/v0.5"
)
LAMMPS_AGENT_TURN_CHECKPOINT_SCHEMA_V01 = (
    "ambit.lammps-agent-turn-checkpoint/v0.1"
)
LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V01 = "ambit.lammps-agent-model-failure/v0.1"
LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V02 = "ambit.lammps-agent-model-failure/v0.2"
LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03 = "ambit.lammps-agent-model-failure/v0.3"
LAMMPS_AGENT_MODEL_CONFIGURATION_SCHEMA_V01 = (
    "ambit.lammps-agent-model-configuration/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_FILE_BYTES = 128 * 1024 * 1024
_PACKAGE_ENTRIES_V01 = {
    "SHA256SUMS",
    "agent-transcript.jsonl",
    "controller-result.json",
    "model-configuration.json",
    "runtime-facts.json",
    "sampling-parameters.json",
    "state-machine.json",
    "system-prompt.txt",
    "task-prompt.txt",
    "tool-contract.json",
    "workflow-tool-journal.jsonl",
}
_PACKAGE_ENTRIES_V02 = _PACKAGE_ENTRIES_V01 | {"model-failure.json"}
_PACKAGE_ENTRIES_V04 = _PACKAGE_ENTRIES_V02 | {"checkpoints"}


class LammpsAgentControllerPackageError(RuntimeError):
    """Raised when sealed agent evidence is unsafe or internally inconsistent."""


@dataclass(frozen=True)
class LammpsAgentControllerPackage:
    destination: Path
    controller: LammpsAgentControllerResult
    model_configuration: LammpsAgentModelConfiguration
    manifest_sha256: str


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


def _write_once(path: Path, payload: bytes, mode: int = 0o400) -> None:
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


def _write_or_require(path: Path, payload: bytes, mode: int = 0o400) -> None:
    if path.exists() or path.is_symlink():
        metadata = path.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISREG(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != mode
            or metadata.st_uid != os.geteuid()
            or _regular(path, path.name, allow_empty=not payload) != payload
        ):
            raise LammpsAgentControllerPackageError(
                "existing package output disagrees"
            )
        return
    _write_once(path, payload, mode)


def _encoded(payload: bytes) -> str:
    return base64.b64encode(payload).decode("ascii")


def _decoded(value: object, digest: object, field: str) -> bytes:
    if not isinstance(value, str) or not isinstance(digest, str):
        raise LammpsAgentControllerPackageError(f"{field} is invalid")
    try:
        payload = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise LammpsAgentControllerPackageError(f"{field} is invalid") from exc
    if (
        _encoded(payload) != value
        or hashlib.sha256(payload).hexdigest() != digest
    ):
        raise LammpsAgentControllerPackageError(f"{field} disagrees")
    return payload


def _decision_checkpoint_payload(
    sequence: int,
    decision: LammpsAgentDecision,
) -> bytes:
    action = decision.action
    return _canonical(
        {
            "action": {
                "artifact_ids": list(action.artifact_ids),
                "attempt_id": action.attempt_id,
                "launch": launch_document(action.launch),
                "inspection": inspection_document(action.inspection),
                "observation": observation_document(action.observation),
                "command": command_document(action.command),
                "operation_id": action.operation_id,
                "tool": action.tool.value,
            },
            "input_tokens": decision.input_tokens,
            "output_tokens": decision.output_tokens,
            "response_base64": _encoded(decision.response_payload),
            "response_sha256": hashlib.sha256(
                decision.response_payload
            ).hexdigest(),
            "schema_version": LAMMPS_AGENT_DECISION_CHECKPOINT_SCHEMA_V05,
            "sequence": sequence,
        }
    )


def _decode_decision_checkpoint(
    payload: bytes,
    *,
    sequence: int,
) -> LammpsAgentDecision:
    try:
        document = json.loads(payload)
        action_value = document["action"]
        response = _decoded(
            document["response_base64"],
            document["response_sha256"],
            "checkpoint response",
        )
        decision = LammpsAgentDecision(
            action=LammpsAgentAction(
                tool=WorkflowToolName(action_value["tool"]),
                artifact_ids=tuple(action_value["artifact_ids"]),
                operation_id=action_value["operation_id"],
                attempt_id=action_value["attempt_id"],
                launch=decode_launch(action_value["launch"]),
                inspection=decode_inspection(action_value["inspection"]),
                observation=decode_observation(action_value["observation"]),
                command=decode_command(action_value["command"]),
            ),
            response_payload=response,
            input_tokens=document["input_tokens"],
            output_tokens=document["output_tokens"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LammpsAgentControllerPackageError(
            "decision checkpoint is invalid"
        ) from exc
    if (
        document.get("schema_version")
        != LAMMPS_AGENT_DECISION_CHECKPOINT_SCHEMA_V05
        or document.get("sequence") != sequence
        or _decision_checkpoint_payload(sequence, decision) != payload
    ):
        raise LammpsAgentControllerPackageError(
            "decision checkpoint disagrees"
        )
    return decision


def _turn_checkpoint_payload(turn: LammpsAgentTurn) -> bytes:
    journal = encode_workflow_tool_journal((turn.exchange,))
    transcript = encode_lammps_agent_transcript((turn,))
    return _canonical(
        {
            "journal_base64": _encoded(journal),
            "journal_sha256": hashlib.sha256(journal).hexdigest(),
            "schema_version": LAMMPS_AGENT_TURN_CHECKPOINT_SCHEMA_V01,
            "sequence": turn.call.sequence,
            "transcript_base64": _encoded(transcript),
            "transcript_sha256": hashlib.sha256(transcript).hexdigest(),
        }
    )


def _decode_turn_checkpoint(
    payload: bytes,
    *,
    sequence: int,
) -> LammpsAgentTurn:
    try:
        document = json.loads(payload)
        journal = _decoded(
            document["journal_base64"],
            document["journal_sha256"],
            "checkpoint journal",
        )
        transcript = _decoded(
            document["transcript_base64"],
            document["transcript_sha256"],
            "checkpoint transcript",
        )
        exchanges = decode_workflow_tool_journal(journal)
        if len(exchanges) != 1:
            raise ValueError("exchange count")
        turns = decode_lammps_agent_transcript(
            transcript, exchanges=exchanges
        )
        if len(turns) != 1:
            raise ValueError("turn count")
        turn = turns[0]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LammpsAgentControllerPackageError(
            "turn checkpoint is invalid"
        ) from exc
    if (
        document.get("schema_version")
        != LAMMPS_AGENT_TURN_CHECKPOINT_SCHEMA_V01
        or document.get("sequence") != sequence
        or turn.call.sequence != sequence
        or _turn_checkpoint_payload(turn) != payload
    ):
        raise LammpsAgentControllerPackageError("turn checkpoint disagrees")
    return turn


def _read_checkpoints(
    root: Path,
    *,
    allow_pending: bool,
    trusted_uid: int | None = None,
) -> tuple[tuple[LammpsAgentTurn, ...], LammpsAgentDecision | None]:
    checkpoint_root = root / "checkpoints"
    try:
        metadata = checkpoint_root.lstat()
        names = sorted(item.name for item in checkpoint_root.iterdir())
    except OSError as exc:
        raise LammpsAgentControllerPackageError(
            "checkpoint directory is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or (trusted_uid is not None and metadata.st_uid != trusted_uid)
    ):
        raise LammpsAgentControllerPackageError(
            "checkpoint directory is unsafe"
        )
    decision_names = [name for name in names if name.startswith("decision-")]
    turn_names = [name for name in names if name.startswith("turn-")]
    rejection_names = [name for name in names if name.startswith("rejection-")]
    if len(decision_names) + len(turn_names) + len(rejection_names) != len(names):
        raise LammpsAgentControllerPackageError("checkpoint file set is invalid")
    if decision_names != [
        f"decision-{sequence:06d}.json"
        for sequence in range(1, len(decision_names) + 1)
    ] or turn_names != [
        f"turn-{sequence:06d}.json"
        for sequence in range(1, len(turn_names) + 1)
    ]:
        raise LammpsAgentControllerPackageError(
            "checkpoint sequence is incomplete"
        )
    if len(decision_names) not in {
        len(turn_names),
        len(turn_names) + (1 if allow_pending else 0),
    }:
        raise LammpsAgentControllerPackageError(
            "checkpoint decision and turn counts disagree"
        )
    decisions: list[LammpsAgentDecision] = []
    turns: list[LammpsAgentTurn] = []
    for sequence, name in enumerate(decision_names, start=1):
        path = checkpoint_root / name
        item_metadata = path.lstat()
        if (
            stat.S_ISLNK(item_metadata.st_mode)
            or not stat.S_ISREG(item_metadata.st_mode)
            or stat.S_IMODE(item_metadata.st_mode) != 0o400
            or (
                trusted_uid is not None
                and item_metadata.st_uid != trusted_uid
            )
        ):
            raise LammpsAgentControllerPackageError(
                "decision checkpoint is unsafe"
            )
        decisions.append(
            _decode_decision_checkpoint(
                _regular(path, name), sequence=sequence
            )
        )
    for sequence, name in enumerate(turn_names, start=1):
        path = checkpoint_root / name
        item_metadata = path.lstat()
        if (
            stat.S_ISLNK(item_metadata.st_mode)
            or not stat.S_ISREG(item_metadata.st_mode)
            or stat.S_IMODE(item_metadata.st_mode) != 0o400
            or (
                trusted_uid is not None
                and item_metadata.st_uid != trusted_uid
            )
        ):
            raise LammpsAgentControllerPackageError(
                "turn checkpoint is unsafe"
            )
        turn = _decode_turn_checkpoint(_regular(path, name), sequence=sequence)
        if turn.decision != decisions[sequence - 1]:
            raise LammpsAgentControllerPackageError(
                "turn checkpoint decision disagrees"
            )
        turns.append(turn)
    pending = decisions[-1] if len(decisions) > len(turns) else None
    return tuple(turns), pending


def _regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise LammpsAgentControllerPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise LammpsAgentControllerPackageError(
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
        raise LammpsAgentControllerPackageError(f"{field} changed while read")
    return payload


def _manifest(root: Path) -> bytes:
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        relative = path.relative_to(root)
        if relative == Path("SHA256SUMS"):
            continue
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsAgentControllerPackageError(
                "package contains a symlink"
            )
        if stat.S_ISDIR(metadata.st_mode):
            continue
        if not stat.S_ISREG(metadata.st_mode):
            raise LammpsAgentControllerPackageError(
                "package contains a non-regular entry"
            )
        payload = _regular(
            path,
            relative.as_posix(),
            allow_empty=relative.name
            in {"agent-transcript.jsonl", "workflow-tool-journal.jsonl"},
        )
        lines.append(
            f"{hashlib.sha256(payload).hexdigest()}  {relative.as_posix()}\n"
        )
    return "".join(lines).encode("ascii")


def _model_configuration_payload(
    value: LammpsAgentModelConfiguration,
) -> bytes:
    return _canonical(
        {
            "model_id": value.model_id,
            "provider": value.provider,
            "sampling_parameters_sha256": value.sampling_parameters_sha256,
            "schema_version": LAMMPS_AGENT_MODEL_CONFIGURATION_SCHEMA_V01,
        }
    )


def _decode_model_configuration(
    payload: bytes,
    sampling_parameters: bytes,
) -> LammpsAgentModelConfiguration:
    try:
        document = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsAgentControllerPackageError(
            "model configuration is invalid"
        ) from exc
    fields = {
        "model_id",
        "provider",
        "sampling_parameters_sha256",
        "schema_version",
    }
    if not isinstance(document, dict) or set(document) != fields:
        raise LammpsAgentControllerPackageError(
            "model configuration field set is invalid"
        )
    try:
        configuration = LammpsAgentModelConfiguration(
            provider=document["provider"],
            model_id=document["model_id"],
            sampling_parameters=sampling_parameters,
        )
    except (TypeError, ValueError) as exc:
        raise LammpsAgentControllerPackageError(
            "model configuration is invalid"
        ) from exc
    if (
        document["schema_version"]
        != LAMMPS_AGENT_MODEL_CONFIGURATION_SCHEMA_V01
        or document["sampling_parameters_sha256"]
        != configuration.sampling_parameters_sha256
        or _model_configuration_payload(configuration) != payload
    ):
        raise LammpsAgentControllerPackageError(
            "model configuration disagrees"
        )
    return configuration


def _result_payload(
    result: LammpsAgentControllerResult,
    *,
    runtime_facts_sha256: str,
    model_configuration_sha256: str,
    system_prompt_sha256: str,
    task_prompt_sha256: str,
    tool_journal_sha256: str,
    transcript_sha256: str,
    model_failure_sha256: str | None = None,
    package_schema: str | None = None,
) -> bytes:
    if package_schema is None:
        package_schema = (
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03
            if model_failure_sha256 is not None
            else LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V01
        )
    document = {
            "disposition": result.disposition.value,
            "final_stage": result.final_stage.value,
            "input_tokens": result.input_tokens,
            "model_configuration_sha256": model_configuration_sha256,
            "output_tokens": result.output_tokens,
            "reason": result.reason,
            "retry_count": result.retry_count,
            "run_id": result.run_id,
            "runtime_facts_sha256": runtime_facts_sha256,
            "schema_version": package_schema,
            "submission_count": result.submission_count,
            "system_prompt_sha256": system_prompt_sha256,
            "task_prompt_sha256": task_prompt_sha256,
            "tool_journal_sha256": tool_journal_sha256,
            "total_calls": result.total_calls,
            "transcript_sha256": transcript_sha256,
        }
    if model_failure_sha256 is not None:
        document["model_failure_sha256"] = model_failure_sha256
    if package_schema in {LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08}:
        document.update(
            decision_limit=result.decision_limit,
            rejected_decision_count=len(result.rejections),
            decision_attempt_count=len(result.turns) + len(result.rejections)
            + (1 if result.model_failure is not None else 0),
        )
    if package_schema == LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08:
        document['count_policy'] = result.count_policy
        document['final_elapsed_wall_time_seconds'] = result.final_elapsed_wall_time_seconds
    return _canonical(document)


def _rejection_payload(sequence: int, value: LammpsAgentRejection) -> bytes:
    return _canonical({
        'schema_version': ('ambit.lammps-agent-rejection/v0.4' if value.validation_issue is not None else
                           'ambit.lammps-agent-rejection/v0.3' if value.count_policy == 'time-bounded-v0.1' else
                           'ambit.lammps-agent-rejection/v0.2' if value.action_payload is None
                           else 'ambit.lammps-agent-rejection/v0.1'), 'sequence': sequence,
        'after_calls': value.after_calls, 'elapsed_wall_time_seconds': value.elapsed_wall_time_seconds,
        'decision_limit': value.decision_limit,
        **({'request_elapsed_wall_time_seconds': value.request_elapsed_wall_time_seconds}
           if value.request_elapsed_wall_time_seconds is not None else {}),
        **({'count_policy': value.count_policy} if value.count_policy == 'time-bounded-v0.1' else {}),
        'model_failure': json.loads(_model_failure_payload(value.failure)),
        'action_base64': None if value.action_payload is None else _encoded(value.action_payload),
        'action_sha256': None if value.action_payload is None else hashlib.sha256(value.action_payload).hexdigest(),
        'response_base64': _encoded(value.response_payload),
        'response_sha256': hashlib.sha256(value.response_payload).hexdigest(),
        **({'validation_issue': value.validation_issue.as_document()}
           if value.validation_issue is not None else {}),
    })


def _read_rejections(root: Path) -> tuple[LammpsAgentRejection, ...]:
    directory = root / 'checkpoints'
    if not directory.exists():
        return ()
    paths = sorted(directory.glob('rejection-*'))
    values = []
    for sequence, path in enumerate(paths, 1):
        if path.name != f'rejection-{sequence:06d}.json':
            raise LammpsAgentControllerPackageError('rejection sequence is incomplete')
        raw = _regular(path, 'rejection checkpoint')
        metadata = path.lstat()
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
                or stat.S_IMODE(metadata.st_mode) != 0o400
                or metadata.st_uid != directory.lstat().st_uid):
            raise LammpsAgentControllerPackageError('rejection checkpoint is unsafe')
        try:
            data = json.loads(raw)
            value = LammpsAgentRejection(
                failure=_decode_model_failure(_canonical(data['model_failure']),
                                              expected_schema=LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03),
                after_calls=data['after_calls'],
                elapsed_wall_time_seconds=data['elapsed_wall_time_seconds'],
                action_payload=(None if data['schema_version'] in {'ambit.lammps-agent-rejection/v0.2', 'ambit.lammps-agent-rejection/v0.3'}
                                and data['action_base64'] is None and data['action_sha256'] is None
                                else _decoded(data['action_base64'], data['action_sha256'], 'rejected action')),
                response_payload=_decoded(data['response_base64'], data['response_sha256'], 'rejected response'),
                decision_limit=data['decision_limit'],
                request_elapsed_wall_time_seconds=data.get('request_elapsed_wall_time_seconds'),
                count_policy=data.get('count_policy', 'bounded-v0.1'),
                validation_issue=(WorkflowInputIssue.from_document(data['validation_issue'])
                                  if data['schema_version'] == 'ambit.lammps-agent-rejection/v0.4' else None),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise LammpsAgentControllerPackageError('rejection checkpoint is invalid') from exc
        if raw != _rejection_payload(sequence, value):
            raise LammpsAgentControllerPackageError('rejection checkpoint disagrees')
        values.append(value)
    return tuple(values)


def _verify_rejections(rejections, *, turns, facts, configuration, system_prompt, task_prompt,
                       execution_context=None):
    from .lammps_agent_model_adapter import CanonicalLammpsAgentModel

    contract = lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256)
    policy = 'time-bounded-v0.1' if contract.action_limit is None else 'bounded-v0.1'
    if ((contract.action_limit is not None and len(rejections) > contract.action_limit)
            or any(value.count_policy != policy for value in rejections)):
        raise LammpsAgentControllerPackageError('rejection count policy disagrees with pinned contract')
    previous_elapsed = 0
    for sequence, value in enumerate(rejections, 1):
        if (value.after_calls > len(turns)
                or value.failure.turn != value.after_calls + sequence
                or (value.decision_limit is not None and value.failure.turn > value.decision_limit)
                or value.elapsed_wall_time_seconds < previous_elapsed):
            raise LammpsAgentControllerPackageError('rejection ordering disagrees')
        previous_elapsed = value.elapsed_wall_time_seconds
        prefix = turns[:value.after_calls]
        state = replay_workflow_tool_journal(
            contract=lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256), machine=lammps_workflow_state_machine(),
            run_id=facts.run_id, exchanges=tuple(item.exchange for item in prefix))
        if value.failure.stage is not state.stage or value.elapsed_wall_time_seconds < state.elapsed_wall_time_seconds:
            raise LammpsAgentControllerPackageError('rejection state disagrees')
        request_state = state
        if value.request_elapsed_wall_time_seconds is not None:
            if value.request_elapsed_wall_time_seconds < state.elapsed_wall_time_seconds:
                raise LammpsAgentControllerPackageError('format rejection request time predates its tool state')
            request_state = replace(state, elapsed_wall_time_seconds=value.request_elapsed_wall_time_seconds)
        request = LammpsAgentRequest(
            run_id=facts.run_id, turn=value.failure.turn, stage=state.stage,
            runtime_state=request_state, runtime_facts=facts, system_prompt=system_prompt,
            execution_context=execution_context,
            task_prompt=task_prompt, model_configuration=configuration,
            observations=tuple(LammpsAgentObservation(item.exchange, item.payload) for item in prefix),
            validation_feedback=tuple(item.feedback() for item in rejections[:sequence-1]),
            decision_limit=value.decision_limit)
        class RetainedResponse:
            def complete(self, payload, model_configuration):
                return value.response_payload
        try:
            CanonicalLammpsAgentModel(RetainedResponse()).decide(request)
        except LammpsAgentDecisionError as error:
            if (error.reason_code != value.failure.reason_code
                    or error.action_payload != value.action_payload
                    or (value.validation_issue is not None and error.validation_issue != value.validation_issue)
                    or error.provider_request != value.failure.provider_request
                    or error.provider_response != value.failure.provider_response
                    or error.input_tokens != value.failure.input_tokens
                    or error.output_tokens != value.failure.output_tokens
                    or (value.action_payload is None and (
                        error.http_status != value.failure.http_status
                        or error.provider_attempts != value.failure.provider_attempts
                        or error.response_payload != value.response_payload))):
                raise LammpsAgentControllerPackageError('rejection source replay disagrees') from error
        else:
            raise LammpsAgentControllerPackageError('rejected action is valid during replay')


def _model_failure_payload(
    value: LammpsAgentModelFailure | None,
    *,
    schema_version: str = LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03,
) -> bytes:
    failure: dict[str, object] | None = None
    if value is not None:
        failure = {
            "http_status": value.http_status,
            "provider_request_base64": (
                base64.b64encode(value.provider_request).decode("ascii")
                if value.provider_request is not None
                else None
            ),
            "provider_request_sha256": (
                hashlib.sha256(value.provider_request).hexdigest()
                if value.provider_request is not None
                else None
            ),
            "provider_response_base64": (
                base64.b64encode(value.provider_response).decode("ascii")
                if value.provider_response is not None
                else None
            ),
            "provider_response_sha256": (
                hashlib.sha256(value.provider_response).hexdigest()
                if value.provider_response is not None
                else None
            ),
            "reason_code": value.reason_code,
            "stage": value.stage.value,
            "turn": value.turn,
        }
        if schema_version == LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V02:
            failure["input_tokens"] = value.input_tokens
            failure["output_tokens"] = value.output_tokens
        elif schema_version == LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03:
            failure["input_tokens"] = value.input_tokens
            failure["output_tokens"] = value.output_tokens
            failure["provider_attempts"] = [
                {
                    "backoff_seconds": item.backoff_seconds,
                    "http_status": item.http_status,
                    "provider_request_base64": base64.b64encode(
                        item.provider_request
                    ).decode("ascii"),
                    "provider_request_sha256": hashlib.sha256(
                        item.provider_request
                    ).hexdigest(),
                    "provider_response_base64": (
                        base64.b64encode(item.provider_response).decode("ascii")
                        if item.provider_response is not None
                        else None
                    ),
                    "provider_response_sha256": (
                        hashlib.sha256(item.provider_response).hexdigest()
                        if item.provider_response is not None
                        else None
                    ),
                    "reason_code": item.reason_code,
                    "sequence": item.sequence,
                }
                for item in value.provider_attempts
            ]
    return _canonical(
        {
            "failure": failure,
            "schema_version": schema_version,
        }
    )


def _failure_bytes(value: object, digest: object, field: str) -> bytes | None:
    if value is None and digest is None:
        return None
    if not isinstance(value, str) or not isinstance(digest, str):
        raise LammpsAgentControllerPackageError(f"{field} is invalid")
    try:
        payload = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise LammpsAgentControllerPackageError(f"{field} is invalid") from exc
    if (
        base64.b64encode(payload).decode("ascii") != value
        or hashlib.sha256(payload).hexdigest() != digest
    ):
        raise LammpsAgentControllerPackageError(f"{field} disagrees")
    return payload


def _decode_model_failure(
    payload: bytes, *, expected_schema: str
) -> LammpsAgentModelFailure | None:
    try:
        document = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsAgentControllerPackageError(
            "model failure evidence is invalid"
        ) from exc
    if (
        not isinstance(document, dict)
        or set(document) != {"failure", "schema_version"}
        or document["schema_version"] != expected_schema
    ):
        raise LammpsAgentControllerPackageError(
            "model failure evidence field set is invalid"
        )
    value = document["failure"]
    if value is None:
        result = None
    else:
        fields = {
            "http_status",
            "provider_request_base64",
            "provider_request_sha256",
            "provider_response_base64",
            "provider_response_sha256",
            "reason_code",
            "stage",
            "turn",
        }
        if expected_schema in {
            LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V02,
            LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03,
        }:
            fields.update({"input_tokens", "output_tokens"})
        if expected_schema == LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03:
            fields.add("provider_attempts")
        if not isinstance(value, dict) or set(value) != fields:
            raise LammpsAgentControllerPackageError(
                "model failure field set is invalid"
            )
        try:
            provider_attempts: tuple[LammpsAgentProviderAttempt, ...] = ()
            if expected_schema == LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03:
                attempts = value["provider_attempts"]
                attempt_fields = {
                    "backoff_seconds",
                    "http_status",
                    "provider_request_base64",
                    "provider_request_sha256",
                    "provider_response_base64",
                    "provider_response_sha256",
                    "reason_code",
                    "sequence",
                }
                if not isinstance(attempts, list):
                    raise TypeError("provider attempts")
                provider_attempts = tuple(
                    LammpsAgentProviderAttempt(
                        sequence=item["sequence"],
                        reason_code=item["reason_code"],
                        provider_request=_failure_bytes(
                            item["provider_request_base64"],
                            item["provider_request_sha256"],
                            "provider attempt request",
                        ),
                        provider_response=_failure_bytes(
                            item["provider_response_base64"],
                            item["provider_response_sha256"],
                            "provider attempt response",
                        ),
                        http_status=item["http_status"],
                        backoff_seconds=item["backoff_seconds"],
                    )
                    for item in attempts
                    if isinstance(item, dict) and set(item) == attempt_fields
                )
                if len(provider_attempts) != len(attempts):
                    raise TypeError("provider attempts")
            result = LammpsAgentModelFailure(
                reason_code=value["reason_code"],
                turn=value["turn"],
                stage=WorkflowStageV02(value["stage"]),
                provider_request=_failure_bytes(
                    value["provider_request_base64"],
                    value["provider_request_sha256"],
                    "provider request failure evidence",
                ),
                provider_response=_failure_bytes(
                    value["provider_response_base64"],
                    value["provider_response_sha256"],
                    "provider response failure evidence",
                ),
                http_status=value["http_status"],
                input_tokens=value.get("input_tokens", 0),
                output_tokens=value.get("output_tokens", 0),
                provider_attempts=provider_attempts,
            )
        except (TypeError, ValueError) as exc:
            raise LammpsAgentControllerPackageError(
                "model failure evidence is invalid"
            ) from exc
        if provider_attempts and (
            result.provider_request is None
            or any(
                item.provider_request != result.provider_request
                or (
                    item.backoff_seconds > 0
                    and not retryable_provider_failure(item.reason_code, item.http_status)
                )
                or (item.reason_code != 'provider-http-error'
                    and (item.http_status is not None or item.provider_response is not None))
                for item in provider_attempts
            )
            or (
                result.reason_code == "provider-http-error"
                and (
                    provider_attempts[-1].backoff_seconds != 0
                    or provider_attempts[-1].http_status != result.http_status
                    or provider_attempts[-1].provider_response
                    != result.provider_response
                )
            )
            or (result.reason_code in {'provider-timeout', 'provider-connection-error',
                                      'provider-response-interrupted', 'provider-tls-error',
                                      'provider-transport-error'} and (
                provider_attempts[-1].reason_code != result.reason_code
                or provider_attempts[-1].backoff_seconds != 0
                or result.http_status is not None or result.provider_response is not None))
        ):
            raise LammpsAgentControllerPackageError(
                "model failure provider attempts disagree"
            )
    if _model_failure_payload(result, schema_version=expected_schema) != payload:
        raise LammpsAgentControllerPackageError(
            "model failure evidence is noncanonical"
        )
    return result


def verify_lammps_agent_controller_package(
    directory: Path,
) -> LammpsAgentControllerPackage:
    """Independently replay one sealed agent-controller evidence package."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise LammpsAgentControllerPackageError("package root is invalid")
    try:
        entries = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise LammpsAgentControllerPackageError("package cannot be listed") from exc
    if entries == _PACKAGE_ENTRIES_V01:
        package_schema = LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V01
        model_failure = None
        model_failure_payload = None
    elif entries in (_PACKAGE_ENTRIES_V02, _PACKAGE_ENTRIES_V04,
                     _PACKAGE_ENTRIES_V04 | {"execution-context.json"}):
        package_schema = None
        model_failure = None
        model_failure_payload = None
    else:
        raise LammpsAgentControllerPackageError("package file set is invalid")
    manifest = _regular(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(root):
        raise LammpsAgentControllerPackageError("package manifest disagrees")
    result_payload = _regular(
        root / "controller-result.json", "controller result"
    )
    try:
        document = json.loads(result_payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsAgentControllerPackageError(
            "controller result is invalid"
        ) from exc
    if package_schema is None:
        if not isinstance(document, dict) or document.get("schema_version") not in {
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V02,
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
            LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
        }:
            raise LammpsAgentControllerPackageError(
                "controller result schema is invalid"
            )
        package_schema = document["schema_version"]
    if package_schema in {
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V02,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
    }:
        model_failure_payload = _regular(
            root / "model-failure.json", "model failure evidence"
        )
        model_failure = _decode_model_failure(
            model_failure_payload,
            expected_schema=(
                LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V03
                if package_schema in {LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08}
                else LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V02
                if package_schema
                in {
                    LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
                    LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
                }
                else LAMMPS_AGENT_MODEL_FAILURE_SCHEMA_V01
            ),
        )

    contract_payload = _regular(root / "tool-contract.json", "tool contract")
    machine_payload = _regular(root / "state-machine.json", "state machine")
    try:
        contract = lammps_workflow_tool_contract_for_pin(hashlib.sha256(contract_payload).hexdigest())
    except ValueError as exc:
        raise LammpsAgentControllerPackageError("frozen protocol disagrees") from exc
    if (
        contract_payload
        != encode_workflow_tool_contract(contract)
        or machine_payload
        != encode_workflow_state_machine(lammps_workflow_state_machine())
    ):
        raise LammpsAgentControllerPackageError("frozen protocol disagrees")
    facts_payload = _regular(root / "runtime-facts.json", "runtime facts")
    facts = decode_workflow_runtime_facts(facts_payload)
    if facts.tool_contract_sha256 != hashlib.sha256(contract_payload).hexdigest():
        raise LammpsAgentControllerPackageError("runtime facts protocol pin disagrees")
    needs_context = contract.contract_version != "lammps-workflow-tools:0.8"
    if ("execution-context.json" in entries) != needs_context:
        raise LammpsAgentControllerPackageError("execution context inventory disagrees")
    execution_context = (_regular(root / "execution-context.json", "execution context")
                         if needs_context else None)
    if execution_context is not None:
        try:
            decode_lammps_execution_context(execution_context, facts)
        except (ValueError, TypeError) as exc:
            raise LammpsAgentControllerPackageError("execution context disagrees") from exc
    system_prompt = _regular(root / "system-prompt.txt", "system prompt")
    task_prompt = _regular(root / "task-prompt.txt", "task prompt")
    if (
        hashlib.sha256(system_prompt).hexdigest() != facts.system_prompt_sha256
        or hashlib.sha256(task_prompt).hexdigest() != facts.task_prompt_sha256
    ):
        raise LammpsAgentControllerPackageError("prompt identity disagrees")
    sampling = _regular(
        root / "sampling-parameters.json", "sampling parameters"
    )
    model_payload = _regular(
        root / "model-configuration.json", "model configuration"
    )
    configuration = _decode_model_configuration(model_payload, sampling)

    journal_payload = _regular(
        root / "workflow-tool-journal.jsonl",
        "workflow tool journal",
        allow_empty=True,
    )
    exchanges = decode_workflow_tool_journal(journal_payload)
    try:
        validate_lammps_interface_history(contract, exchanges)
    except ValueError as exc:
        raise LammpsAgentControllerPackageError("interface history disagrees") from exc
    state = replay_workflow_tool_journal(
        contract=contract,
        machine=lammps_workflow_state_machine(),
        run_id=facts.run_id,
        exchanges=exchanges,
    )
    transcript_payload = _regular(
        root / "agent-transcript.jsonl",
        "agent transcript",
        allow_empty=True,
    )
    turns = decode_lammps_agent_transcript(
        transcript_payload, exchanges=exchanges
    )
    rejections = _read_rejections(root)
    if package_schema != LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08 and bool(rejections) != (package_schema in {LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07}):
        raise LammpsAgentControllerPackageError('rejection schema or inventory disagrees')
    if package_schema != LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08 and (any(item.action_payload is None for item in rejections)
            != (package_schema == LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07)):
        raise LammpsAgentControllerPackageError('format rejection requires its explicit package schema')
    if (contract.action_limit is None) != (package_schema == LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08):
        raise LammpsAgentControllerPackageError('testing count policy requires its explicit package schema')
    _verify_rejections(rejections, turns=turns, facts=facts, configuration=configuration,
                       system_prompt=system_prompt, task_prompt=task_prompt,
                       execution_context=execution_context)
    if package_schema in {
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
    }:
        checkpoint_turns, pending = _read_checkpoints(
            root, allow_pending=False
        )
        if (
            pending is not None
            or checkpoint_turns != turns
            or tuple(item.exchange for item in checkpoint_turns) != exchanges
        ):
            raise LammpsAgentControllerPackageError(
                "sealed checkpoint history disagrees"
            )

    fields = {
        "disposition",
        "final_stage",
        "input_tokens",
        "model_configuration_sha256",
        "output_tokens",
        "reason",
        "retry_count",
        "run_id",
        "runtime_facts_sha256",
        "schema_version",
        "submission_count",
        "system_prompt_sha256",
        "task_prompt_sha256",
        "tool_journal_sha256",
        "total_calls",
        "transcript_sha256",
    }
    if package_schema in {LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07, LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08}:
        fields.update({'decision_limit', 'rejected_decision_count', 'decision_attempt_count'})
    if package_schema == LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08:
        fields.add('count_policy')
        fields.add('final_elapsed_wall_time_seconds')
    if package_schema in {
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V02,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
        LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
    }:
        fields.add("model_failure_sha256")
    if not isinstance(document, dict) or set(document) != fields:
        raise LammpsAgentControllerPackageError(
            "controller result field set is invalid"
        )
    try:
        controller = LammpsAgentControllerResult(
            run_id=document["run_id"],
            disposition=LammpsAgentControllerDisposition(
                document["disposition"]
            ),
            reason=document["reason"],
            final_stage=WorkflowStageV02(document["final_stage"]),
            total_calls=document["total_calls"],
            submission_count=document["submission_count"],
            retry_count=document["retry_count"],
            input_tokens=document["input_tokens"],
            output_tokens=document["output_tokens"],
            turns=turns,
            model_failure=model_failure,
            rejections=rejections,
            decision_limit=document.get('decision_limit'),
            count_policy=document.get('count_policy', 'bounded-v0.1'),
            final_elapsed_wall_time_seconds=document.get('final_elapsed_wall_time_seconds'),
        )
    except (TypeError, ValueError) as exc:
        raise LammpsAgentControllerPackageError(
            "controller result is invalid"
        ) from exc
    expected = _result_payload(
        controller,
        runtime_facts_sha256=hashlib.sha256(facts_payload).hexdigest(),
        model_configuration_sha256=hashlib.sha256(model_payload).hexdigest(),
        system_prompt_sha256=hashlib.sha256(system_prompt).hexdigest(),
        task_prompt_sha256=hashlib.sha256(task_prompt).hexdigest(),
        tool_journal_sha256=hashlib.sha256(journal_payload).hexdigest(),
        transcript_sha256=hashlib.sha256(transcript_payload).hexdigest(),
        model_failure_sha256=(
            hashlib.sha256(model_failure_payload).hexdigest()
            if model_failure_payload is not None
            else None
        ),
        package_schema=package_schema,
    )
    if (
        document["schema_version"] != package_schema
        or result_payload != expected
        or controller.run_id != facts.run_id
        or controller.final_stage is not state.stage
        or controller.total_calls != state.total_calls
        or controller.submission_count != state.submission_count
        or controller.retry_count != state.retry_count
        or controller.input_tokens
        != sum(item.decision.input_tokens for item in turns)
        + sum(item.failure.input_tokens for item in rejections)
        + (
            model_failure.input_tokens
            if package_schema
            in {
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
            }
            and model_failure is not None
            else 0
        )
        or controller.output_tokens
        != sum(item.decision.output_tokens for item in turns)
        + sum(item.failure.output_tokens for item in rejections)
        + (
            model_failure.output_tokens
            if package_schema
            in {
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
            }
            and model_failure is not None
            else 0
        )
        or (
            package_schema
            in {
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V02,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V03,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V04,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07,
                LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08,
            }
            and (
                (controller.reason == "model-decision-unavailable")
                != (controller.model_failure is not None)
                or (
                    controller.model_failure is not None
                    and (
                        controller.model_failure.turn != len(turns) + len(rejections) + 1
                        or controller.model_failure.stage is not state.stage
                    )
                )
            )
        )
    ):
        raise LammpsAgentControllerPackageError("controller result disagrees")
    if (
        controller.disposition is LammpsAgentControllerDisposition.SUCCEEDED
        and state.stage is not WorkflowStageV02.TERMINAL_SUCCESS
    ) or (
        controller.disposition is LammpsAgentControllerDisposition.TASK_FAILED
        and state.stage is not WorkflowStageV02.TERMINAL_FAILURE
    ):
        raise LammpsAgentControllerPackageError(
            "controller disposition disagrees"
        )
    if controller.reason == "workflow-time-limit-reached" and (
        controller.disposition is not LammpsAgentControllerDisposition.INCOMPLETE
        or (controller.final_elapsed_wall_time_seconds if package_schema == LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08
            else max([state.elapsed_wall_time_seconds] + [r.elapsed_wall_time_seconds for r in rejections]))
        < contract.wall_time_limit_seconds
    ):
        raise LammpsAgentControllerPackageError("controller budget expiry disagrees")
    if package_schema == LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08:
        if (controller.count_policy != 'time-bounded-v0.1' or controller.decision_limit is not None
                or any(item.decision_limit is not None for item in rejections)
                or controller.final_elapsed_wall_time_seconds < max([state.elapsed_wall_time_seconds] + [r.elapsed_wall_time_seconds for r in rejections])
                or controller.reason == 'agent-turn-limit-reached'):
            raise LammpsAgentControllerPackageError('time-bounded count policy disagrees')
    elif rejections:
        count = len(turns) + len(rejections) + (1 if model_failure is not None else 0)
        if (type(controller.decision_limit) is not int
                or not 1 <= controller.decision_limit <= lammps_workflow_tool_contract().action_limit
                or count > controller.decision_limit
                or any(r.decision_limit != controller.decision_limit for r in rejections)
                or (controller.reason == 'agent-turn-limit-reached' and count != controller.decision_limit)):
            raise LammpsAgentControllerPackageError('model decision budget disagrees')
    return LammpsAgentControllerPackage(
        destination=root,
        controller=controller,
        model_configuration=configuration,
        manifest_sha256=hashlib.sha256(manifest).hexdigest(),
    )


def run_lammps_agent_controller_package(
    *,
    harness: LammpsWorkflowHarness,
    model: LammpsAgentModel,
    model_configuration: LammpsAgentModelConfiguration,
    system_prompt: bytes,
    task_prompt: bytes,
    destination: Path,
    maximum_turns: int | None = None,
    qualification_kill_after_decision_checkpoint_sequence: int | None = None,
) -> LammpsAgentControllerPackage:
    """Run the agent controller and atomically publish replayable evidence."""

    final = Path(destination)
    partial = final.with_name(final.name + ".partial")
    if qualification_kill_after_decision_checkpoint_sequence is not None and (
        isinstance(
            qualification_kill_after_decision_checkpoint_sequence, bool
        )
        or not isinstance(
            qualification_kill_after_decision_checkpoint_sequence, int
        )
        or qualification_kill_after_decision_checkpoint_sequence < 1
        or qualification_kill_after_decision_checkpoint_sequence > 24
    ):
        raise LammpsAgentControllerPackageError(
            "qualification checkpoint kill sequence is invalid"
        )
    if (
        not final.is_absolute()
        or not final.parent.is_dir()
        or final.parent.is_symlink()
    ):
        raise LammpsAgentControllerPackageError(
            "destination parent is invalid"
        )
    if final.exists() or final.is_symlink():
        raise FileExistsError(final)
    if (
        hashlib.sha256(system_prompt).hexdigest()
        != harness.facts.system_prompt_sha256
        or hashlib.sha256(task_prompt).hexdigest()
        != harness.facts.task_prompt_sha256
    ):
        raise LammpsAgentControllerPackageError("prompt identity disagrees")
    facts_payload = encode_workflow_runtime_facts(harness.facts)
    model_payload = _model_configuration_payload(model_configuration)
    static_payloads = {
        "model-configuration.json": model_payload,
        "runtime-facts.json": facts_payload,
        "sampling-parameters.json": model_configuration.sampling_parameters,
        "state-machine.json": encode_workflow_state_machine(
            lammps_workflow_state_machine()
        ),
        "system-prompt.txt": system_prompt,
        "task-prompt.txt": task_prompt,
        "tool-contract.json": encode_workflow_tool_contract(
            lammps_workflow_tool_contract_for_pin(harness.facts.tool_contract_sha256)
        ),
    }
    if harness.execution_context is not None:
        static_payloads["execution-context.json"] = harness.execution_context
    initial_turns: tuple[LammpsAgentTurn, ...] = ()
    initial_rejections: tuple[LammpsAgentRejection, ...] = ()
    pending_decision: LammpsAgentDecision | None = None
    if partial.is_symlink():
        raise FileExistsError(partial)
    if not partial.exists():
        partial.mkdir(mode=0o700)
        (partial / "checkpoints").mkdir(mode=0o700)
        for name, payload in static_payloads.items():
            _write_once(partial / name, payload)
    else:
        try:
            metadata = partial.lstat()
            entries = {item.name for item in partial.iterdir()}
        except OSError as exc:
            raise FileExistsError(partial) from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
            or metadata.st_uid != os.geteuid()
        ):
            raise FileExistsError(partial)
        if not entries:
            (partial / "checkpoints").mkdir(mode=0o700)
            for name, payload in static_payloads.items():
                _write_once(partial / name, payload)
        else:
            allowed = set(static_payloads) | {
                "checkpoints",
                "agent-transcript.jsonl",
                "workflow-tool-journal.jsonl",
                "model-failure.json",
                "controller-result.json",
                "SHA256SUMS",
            }
            if not (set(static_payloads) | {"checkpoints"}) <= entries or not (
                entries <= allowed
            ):
                raise FileExistsError(partial)
            for name, payload in static_payloads.items():
                path = partial / name
                metadata = path.lstat()
                if (
                    stat.S_IMODE(metadata.st_mode) != 0o400
                    or metadata.st_uid != os.geteuid()
                    or _regular(path, name) != payload
                ):
                    raise LammpsAgentControllerPackageError(
                        "partial package identity disagrees"
                    )
            initial_turns, pending_decision = _read_checkpoints(
                partial, allow_pending=True, trusted_uid=os.geteuid()
            )
            initial_rejections = _read_rejections(partial)
            _verify_rejections(initial_rejections, turns=initial_turns, facts=harness.facts,
                               configuration=model_configuration, system_prompt=system_prompt, task_prompt=task_prompt,
                               execution_context=harness.execution_context)
            if (pending_decision is not None
                    and pending_decision.action.tool is WorkflowToolName.EXECUTE_COMMAND):
                raise LammpsAgentControllerPackageError(
                    "pending command outcome is unknown; retained partial package requires reconciliation, not reexecution"
                )
            harness.restore(tuple(item.exchange for item in initial_turns))

    checkpoint_root = partial / "checkpoints"

    def checkpoint_decision(
        sequence: int, decision: LammpsAgentDecision
    ) -> None:
        _write_once(
            checkpoint_root / f"decision-{sequence:06d}.json",
            _decision_checkpoint_payload(sequence, decision),
        )
        if sequence == qualification_kill_after_decision_checkpoint_sequence:
            os.kill(os.getpid(), signal.SIGKILL)
            raise AssertionError("SIGKILL returned")

    def checkpoint_turn(turn: LammpsAgentTurn) -> None:
        _write_once(
            checkpoint_root / f"turn-{turn.call.sequence:06d}.json",
            _turn_checkpoint_payload(turn),
        )

    def checkpoint_rejection(sequence: int, value: LammpsAgentRejection) -> None:
        _write_once(checkpoint_root / f'rejection-{sequence:06d}.json', _rejection_payload(sequence, value))
        directory = os.open(checkpoint_root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    controller = run_lammps_agent_controller(
        harness=harness,
        model=model,
        model_configuration=model_configuration,
        system_prompt=system_prompt,
        task_prompt=task_prompt,
        maximum_turns=maximum_turns,
        initial_turns=initial_turns,
        pending_decision=pending_decision,
        decision_checkpoint=checkpoint_decision,
        turn_checkpoint=checkpoint_turn,
        initial_rejections=initial_rejections,
        rejection_checkpoint=checkpoint_rejection,
    )
    checkpoint_turns, remaining_decision = _read_checkpoints(
        partial, allow_pending=False, trusted_uid=os.geteuid()
    )
    if remaining_decision is not None or checkpoint_turns != controller.turns:
        raise LammpsAgentControllerPackageError(
            "completed checkpoint history disagrees"
        )
    if _read_rejections(partial) != controller.rejections:
        raise LammpsAgentControllerPackageError('completed rejection history disagrees')
    journal_payload = encode_workflow_tool_journal(harness.exchanges)
    transcript_payload = encode_lammps_agent_transcript(controller.turns)
    model_failure_payload = _model_failure_payload(controller.model_failure)
    payloads = {
        "agent-transcript.jsonl": transcript_payload,
        "model-failure.json": model_failure_payload,
        "workflow-tool-journal.jsonl": journal_payload,
    }
    for name, payload in payloads.items():
        _write_or_require(partial / name, payload)
    result_payload = _result_payload(
        controller,
        runtime_facts_sha256=hashlib.sha256(facts_payload).hexdigest(),
        model_configuration_sha256=hashlib.sha256(model_payload).hexdigest(),
        system_prompt_sha256=hashlib.sha256(system_prompt).hexdigest(),
        task_prompt_sha256=hashlib.sha256(task_prompt).hexdigest(),
        tool_journal_sha256=hashlib.sha256(journal_payload).hexdigest(),
        transcript_sha256=hashlib.sha256(transcript_payload).hexdigest(),
        model_failure_sha256=hashlib.sha256(model_failure_payload).hexdigest(),
        package_schema=(LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V08 if controller.count_policy == 'time-bounded-v0.1'
                        else LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V07 if any(item.action_payload is None for item in controller.rejections)
                        else LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V06 if controller.rejections
                        else LAMMPS_AGENT_CONTROLLER_PACKAGE_SCHEMA_V05),
    )
    _write_or_require(partial / "controller-result.json", result_payload)
    _write_or_require(partial / "SHA256SUMS", _manifest(partial))
    verified = verify_lammps_agent_controller_package(partial)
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
