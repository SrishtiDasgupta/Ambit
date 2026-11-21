"""Interface-authorizing controller harness for the LAMMPS pilot workflow."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, replace
from typing import Callable, Protocol

from .controller_capture_transport import WorkflowCaptureSink
from .observation_delivery import ObservationDelivery
from .schemas.workflow_launch_request import WorkflowLaunchRequest
from .schemas.workflow_inspection_request import WorkflowInspectionRequest
from .schemas.workflow_command_request import WorkflowCommandRequest

from .lammps_workflow_protocol import (
    AUTHORED_SCRIPT_CONTRACT,
    AUTHORED_SCRIPT_REQUIRED,
    APPLICATION_LAUNCH_REQUIRED,
    APPLICATION_LAUNCH_UNAVAILABLE,
    PREPARED_APPLICATION_CONTRACT,
    PREPARED_APPLICATION_CONTRACTS,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract_for_pin,
    lammps_interface_condition,
    validate_lammps_interface_history,
)
from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_runtime_facts import (
    WorkflowRuntimeFacts,
    validate_workflow_runtime_facts,
)
from .schemas.workflow_tool_protocol import (
    ToolAuthorizationDisposition,
    WorkflowToolCall,
    WorkflowToolExchange,
    WorkflowToolName,
    WorkflowToolProtocolError,
    WorkflowToolResult,
    WorkflowToolResultOutcome,
    WorkflowToolRuntimeState,
    authorize_workflow_tool_call,
    initial_workflow_tool_runtime_state,
    record_workflow_tool_result,
)
from .storage.json_workflow_runtime_facts import encode_workflow_runtime_facts
from .storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from .workflow_tool_journal import replay_workflow_tool_journal


_MAX_TOOL_PAYLOAD_BYTES = 1024 * 1024


class LammpsWorkflowHarnessError(ValueError):
    """Raised when harness configuration or a trusted backend result is invalid."""


@dataclass(frozen=True)
class LammpsBackendOutcome:
    """Typed output from one trusted platform operation."""

    outcome: WorkflowToolResultOutcome
    reason: str
    transitions: tuple[str, ...] = ()
    attempt_id: str | None = None
    artifacts: tuple[str, ...] = ()
    payload: bytes | None = None

    def __post_init__(self) -> None:
        if self.outcome is WorkflowToolResultOutcome.DENIED:
            raise LammpsWorkflowHarnessError("backend cannot issue policy denials")
        if not isinstance(self.reason, str) or not self.reason:
            raise LammpsWorkflowHarnessError("backend reason is invalid")
        if not isinstance(self.transitions, tuple) or any(
            not isinstance(item, str) for item in self.transitions
        ):
            raise LammpsWorkflowHarnessError("backend transitions are invalid")
        if not isinstance(self.artifacts, tuple) or any(
            not isinstance(item, str) for item in self.artifacts
        ):
            raise LammpsWorkflowHarnessError("backend artifacts are invalid")
        if self.payload is not None and (
            not isinstance(self.payload, bytes)
            or len(self.payload) > _MAX_TOOL_PAYLOAD_BYTES
        ):
            raise LammpsWorkflowHarnessError("backend payload is invalid")
        if self.outcome is WorkflowToolResultOutcome.FAILED and (
            self.transitions or self.attempt_id is not None or self.artifacts
        ):
            raise LammpsWorkflowHarnessError("failed backend outcome has effects")

    @classmethod
    def succeeded(
        cls,
        reason: str,
        *,
        transitions: tuple[str, ...] = (),
        attempt_id: str | None = None,
        artifacts: tuple[str, ...] = (),
        payload: bytes | None = None,
    ) -> "LammpsBackendOutcome":
        return cls(
            WorkflowToolResultOutcome.SUCCEEDED,
            reason,
            transitions,
            attempt_id,
            artifacts,
            payload,
        )

    @classmethod
    def failed(
        cls, reason: str, *, payload: bytes | None = None
    ) -> "LammpsBackendOutcome":
        return cls(WorkflowToolResultOutcome.FAILED, reason, payload=payload)


class LammpsWorkflowBackend(Protocol):
    """Exact platform operations available to the LAMMPS harness."""

    def prepare_run(self, facts: WorkflowRuntimeFacts) -> LammpsBackendOutcome: ...

    def execute_command(self, facts: WorkflowRuntimeFacts, *,
                        command: WorkflowCommandRequest) -> LammpsBackendOutcome: ...

    def inspect_path(
        self, facts: WorkflowRuntimeFacts, *, inspection: WorkflowInspectionRequest,
    ) -> LammpsBackendOutcome: ...

    def submit_attempt(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        recovery: bool,
        launch: WorkflowLaunchRequest,
    ) -> LammpsBackendOutcome: ...

    def observe_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome: ...

    def cancel_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome: ...

    def read_artifact(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        artifact_id: str,
        attempt_id: str | None,
    ) -> LammpsBackendOutcome: ...

    def validate_run(self, facts: WorkflowRuntimeFacts) -> LammpsBackendOutcome: ...

    def complete_run(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        succeeded: bool,
        recovery_rejected: bool,
    ) -> LammpsBackendOutcome: ...


@dataclass(frozen=True)
class LammpsToolResponse:
    exchange: WorkflowToolExchange
    payload: bytes | None


class LammpsWorkflowHarness:
    """Authorize, dispatch, journal, and replay one LAMMPS controller run."""

    def __init__(
        self,
        *,
        facts: WorkflowRuntimeFacts,
        backend: LammpsWorkflowBackend,
        monotonic: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
        capture: WorkflowCaptureSink | None = None,
    ) -> None:
        if not isinstance(facts, WorkflowRuntimeFacts):
            raise LammpsWorkflowHarnessError("runtime facts are invalid")
        if not callable(monotonic):
            raise LammpsWorkflowHarnessError("monotonic clock is invalid")
        if not callable(sleeper):
            raise LammpsWorkflowHarnessError("sleeper is invalid")
        contract = lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256)
        machine = lammps_workflow_state_machine()
        contract_sha256 = hashlib.sha256(
            encode_workflow_tool_contract(contract)
        ).hexdigest()
        machine_sha256 = hashlib.sha256(
            encode_workflow_state_machine(machine)
        ).hexdigest()
        validate_workflow_runtime_facts(
            facts=facts,
            contract=contract,
            tool_contract_sha256=contract_sha256,
            state_machine_sha256=machine_sha256,
        )
        self._facts = facts
        self._backend = backend
        command_context = getattr(backend, "command_context", None)
        environment = command_context() if command_context is not None else None
        if contract.contract_version in PREPARED_APPLICATION_CONTRACTS and environment is not None:
            environment = {key: value for key, value in environment.items() if key != "script_submission"}
            environment["application_submission"] = {
                "application_fields": ["executable", "arguments", "files"],
                "file_reference_fields": ["path", "sha256"],
                "file_path_in_command": "/work",
                "staged_read_only_path_in_worker": "/job",
                "worker_work_directory": "/work",
                "worker_scratch_directory": "/scratch",
                "placement": "direct-application-argv-per-mpi-rank",
                "checker_policy": "frozen-restart-validation-after-success",
            }
        self._execution_context = (json.dumps({
            "schema_version": ("ambit.workflow-execution-context/v0.1"
                               if contract.contract_version == "lammps-workflow-tools:0.8"
                               else "ambit.workflow-execution-context/v0.2"),
            **({"interface_condition": lammps_interface_condition(contract, environment)}
               if contract.contract_version != "lammps-workflow-tools:0.8" else {}),
            "runtime_facts": json.loads(encode_workflow_runtime_facts(facts)),
            "command_environment": environment,
        }, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
        if capture is not None and any(not callable(getattr(capture, name, None))
                                       for name in ("before_tool", "after_tool")):
            raise LammpsWorkflowHarnessError("controller capture sink is invalid")
        self._capture = capture
        self._observation_delivery = ObservationDelivery()
        self._monotonic = monotonic
        self._sleep = sleeper
        self._started = monotonic()
        self._contract = contract
        self._machine = machine
        self._state = initial_workflow_tool_runtime_state(facts.run_id, machine)
        self._exchanges: list[WorkflowToolExchange] = []
        self._elapsed_offset = 0

    @property
    def execution_context(self) -> bytes | None:
        """Frozen factual context for new requests; legacy requests stay unchanged."""
        if self._contract.contract_version == "lammps-workflow-tools:0.8":
            return None
        return self._execution_context

    @property
    def observation_delivery(self) -> dict | None:
        if self._capture is None:
            return None
        return self._observation_delivery.report(self._capture)

    @property
    def state(self) -> WorkflowToolRuntimeState:
        return self._state

    @property
    def facts(self) -> WorkflowRuntimeFacts:
        return self._facts

    @property
    def elapsed_wall_time_seconds(self) -> int:
        """Read live elapsed time, including model decisions between tool calls."""
        return self._elapsed()

    def restore_elapsed_floor(self, elapsed_seconds: int) -> None:
        """Retain replay-verified decision time that followed the last tool call."""
        if type(elapsed_seconds) is not int or elapsed_seconds < 0:
            raise LammpsWorkflowHarnessError('restored elapsed time is invalid')
        current = self._elapsed()
        self._elapsed_offset += max(0, elapsed_seconds - current)

    @property
    def exchanges(self) -> tuple[WorkflowToolExchange, ...]:
        return tuple(self._exchanges)

    def _elapsed(self) -> int:
        observed = self._monotonic() - self._started
        if observed < 0:
            raise LammpsWorkflowHarnessError("monotonic clock moved backwards")
        return self._elapsed_offset + int(observed)

    def restore(self, exchanges: tuple[WorkflowToolExchange, ...]) -> None:
        """Restore one exact replay-verified journal before new tool dispatch."""

        if self._exchanges or self._state.total_calls != 0:
            raise LammpsWorkflowHarnessError("harness was already used")
        try:
            validate_lammps_interface_history(self._contract, exchanges)
            state = replay_workflow_tool_journal(
                contract=self._contract,
                machine=self._machine,
                run_id=self._facts.run_id,
                exchanges=exchanges,
            )
        except (WorkflowToolProtocolError, ValueError) as exc:
            raise LammpsWorkflowHarnessError(
                "workflow journal cannot be restored"
            ) from exc
        restore_backend = getattr(self._backend, "restore_run", None)
        if (
            state.stage is not WorkflowStageV02.PREPARE
            and restore_backend is not None
        ):
            if not callable(restore_backend):
                raise LammpsWorkflowHarnessError(
                    "backend restoration hook is invalid"
                )
            try:
                restore_backend(self._facts)
            except Exception as exc:
                raise LammpsWorkflowHarnessError(
                    "backend cannot restore the frozen run"
                ) from exc
        self._state = state
        self._exchanges = list(exchanges)
        self._elapsed_offset = (
            exchanges[-1].elapsed_wall_time_seconds if exchanges else 0
        )
        self._started = self._monotonic()

    def _dispatch(self, call: WorkflowToolCall) -> LammpsBackendOutcome:
        if call.tool is WorkflowToolName.GET_RUN_CONTEXT:
            return LammpsBackendOutcome.succeeded(
                "runtime-facts-returned",
                payload=self._execution_context,
            )
        if call.tool is WorkflowToolName.EXECUTE_COMMAND:
            assert call.command is not None
            if call.command.timeout_seconds > self._contract.wall_time_limit_seconds - self._elapsed():
                return LammpsBackendOutcome.failed("command-timeout-exceeds-budget")
            executor = getattr(self._backend, "execute_command", None)
            if executor is None:
                return LammpsBackendOutcome.failed("command-environment-unavailable")
            return executor(self._facts, command=call.command)
        if call.tool is WorkflowToolName.PREPARE_RUN:
            return self._backend.prepare_run(self._facts)
        if call.tool is WorkflowToolName.SUBMIT_ATTEMPT:
            assert call.launch is not None
            if self._contract.contract_version in PREPARED_APPLICATION_CONTRACTS:
                if call.launch.application is None:
                    return LammpsBackendOutcome.failed(APPLICATION_LAUNCH_REQUIRED,
                        payload=b"Supply launch.application with executable, arguments and prepared files.\n")
                if (self._contract.contract_version == PREPARED_APPLICATION_CONTRACT
                        and any(item.path == item.relative_path for item in call.launch.application.files)):
                    return LammpsBackendOutcome.failed("prepared-file-path-requires-absolute")
            elif call.launch.application is not None:
                return LammpsBackendOutcome.failed(APPLICATION_LAUNCH_UNAVAILABLE)
            if self._contract.contract_version == AUTHORED_SCRIPT_CONTRACT and call.launch.script is None:
                return LammpsBackendOutcome.failed(
                    AUTHORED_SCRIPT_REQUIRED,
                    payload=(b"Write a script in /work with execute_command, then submit its "
                             b"/work path and current SHA-256 as launch.script.path and "
                             b"launch.script.sha256. No Slurm submission was made.\n"),
                )
            if (self._contract.contract_version in {"lammps-workflow-tools:0.10", "lammps-workflow-tools:0.12"}
                    and call.launch.script is not None):
                return LammpsBackendOutcome.failed("authored-script-unavailable-in-interface")
            if not self._facts.resources.accepts_topology(
                nodes=call.launch.nodes, mpi_ranks=call.launch.tasks,
            ):
                return LammpsBackendOutcome.failed("launch-topology-outside-runtime-envelope")
            request_submitter = getattr(self._backend, 'submit_attempt_request', None)
            if request_submitter is not None:
                return request_submitter(self._facts, call=call,
                    recovery=call.stage is WorkflowStageV02.DIAGNOSE)
            return self._backend.submit_attempt(
                self._facts,
                recovery=call.stage is WorkflowStageV02.DIAGNOSE,
                launch=call.launch,
            )
        if call.tool is WorkflowToolName.OBSERVE_ATTEMPT:
            assert call.attempt_id is not None
            assert call.observation is not None
            remaining = self._contract.wall_time_limit_seconds - self._elapsed()
            if call.observation.wait_seconds >= remaining:
                return LammpsBackendOutcome.failed("observation-wait-exceeds-budget")
            if call.observation.wait_seconds:
                self._sleep(call.observation.wait_seconds)
            if self._elapsed() >= self._contract.wall_time_limit_seconds:
                return LammpsBackendOutcome.failed("observation-budget-expired-before-query")
            result = self._backend.observe_attempt(
                self._facts, attempt_id=call.attempt_id
            )
            # Diagnostics may inspect a terminal attempt without advancing the
            # workflow again; keep the scheduler payload and outcome intact.
            if call.stage is WorkflowStageV02.DIAGNOSE:
                result = replace(result, transitions=())
            return result
        if call.tool is WorkflowToolName.CANCEL_ATTEMPT:
            assert call.attempt_id is not None
            return self._backend.cancel_attempt(
                self._facts, attempt_id=call.attempt_id
            )
        if call.tool is WorkflowToolName.READ_ARTIFACT:
            return self._backend.read_artifact(
                self._facts,
                artifact_id=call.artifact_ids[0],
                attempt_id=call.attempt_id,
            )
        if call.tool is WorkflowToolName.INSPECT_PATH:
            assert call.inspection is not None
            return self._backend.inspect_path(self._facts, inspection=call.inspection)
        if call.tool is WorkflowToolName.VALIDATE_RUN:
            return self._backend.validate_run(self._facts)
        if call.tool is WorkflowToolName.COMPLETE_RUN:
            return self._backend.complete_run(
                self._facts,
                succeeded=call.stage is WorkflowStageV02.TERMINAL_SUCCESS,
                recovery_rejected=call.stage is WorkflowStageV02.DIAGNOSE,
            )
        return LammpsBackendOutcome.failed("backend-operation-unavailable")

    def execute(self, call: WorkflowToolCall) -> LammpsToolResponse:
        """Execute one requested tool call and retain its complete exchange."""

        if self._capture is not None:
            self._observation_delivery.attempt(lambda: self._capture.before_tool(call))
        authorization_elapsed = self._elapsed()
        if authorization_elapsed < self._state.elapsed_wall_time_seconds:
            raise LammpsWorkflowHarnessError("monotonic clock moved backwards")
        authorization = authorize_workflow_tool_call(
            contract=self._contract,
            state=replace(self._state, elapsed_wall_time_seconds=authorization_elapsed),
            call=call,
        )
        payload: bytes | None = None
        if authorization.disposition is ToolAuthorizationDisposition.DENIED:
            result = WorkflowToolResult(
                run_id=call.run_id,
                sequence=call.sequence,
                tool=call.tool,
                authorization=authorization.disposition,
                outcome=WorkflowToolResultOutcome.DENIED,
                reason=authorization.reason,
            )
        else:
            try:
                backend = self._dispatch(call)
                if not isinstance(backend, LammpsBackendOutcome):
                    raise LammpsWorkflowHarnessError(
                        "backend returned an invalid outcome"
                    )
            except Exception:
                backend = LammpsBackendOutcome.failed("backend-operation-failed")
            payload = backend.payload
            result = WorkflowToolResult(
                run_id=call.run_id,
                sequence=call.sequence,
                tool=call.tool,
                authorization=authorization.disposition,
                outcome=backend.outcome,
                reason=backend.reason,
                transition_triggers=backend.transitions,
                attempt_id=backend.attempt_id,
                artifact_ids=tuple(sorted(backend.artifacts)),
                payload_sha256=(
                    hashlib.sha256(payload).hexdigest()
                    if payload is not None
                    else None
                ),
            )
        exchange = WorkflowToolExchange(
            call=call,
            result=result,
            elapsed_wall_time_seconds=self._elapsed(),
            authorization_elapsed_wall_time_seconds=authorization_elapsed,
        )
        self._state = record_workflow_tool_result(
            contract=self._contract,
            machine=self._machine,
            state=self._state,
            call=call,
            result=result,
            elapsed_wall_time_seconds=exchange.elapsed_wall_time_seconds,
            authorization_elapsed_wall_time_seconds=exchange.authorization_elapsed_wall_time_seconds,
        )
        self._exchanges.append(exchange)
        if self._capture is not None:
            self._observation_delivery.attempt(lambda: self._capture.after_tool(exchange, next_stage=self._state.stage))
        return LammpsToolResponse(exchange=exchange, payload=payload)
