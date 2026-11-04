"""Authenticated persistent coordinator request handling."""

from __future__ import annotations

import json
from typing import Protocol

from .production_native_launch_client import (
    ProductionNativeLaunchClientError,
    decode_production_native_launch_client_request,
)


class ProductionNativeLaunchCoordinatorServiceError(RuntimeError):
    """Raised when an authenticated coordinator request is invalid."""


class Coordinator(Protocol):
    def probe(self, **values: object) -> bool: ...
    def admission(self, **values: object) -> object: ...
    def register_callback(self, **values: object) -> object: ...
    def authorize_callback(self, **values: object) -> object: ...
    def record_release_callback(self, **values: object) -> object: ...
    def mark_node_ready(self, **values: object) -> object: ...
    def mark_node_terminal(self, **values: object) -> object: ...


def _response(disposition: str) -> bytes:
    return (
        json.dumps(
            {"disposition": disposition, "verification": "pass"},
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _admitted_response(admission: object) -> bytes:
    required = (
        "run_id", "cluster_name", "job_id", "step_number",
        "request_sha256", "allocated_nodes", "expected_task_count",
        "plan_created_at_utc", "attempt_ordinal",
    )
    if not all(hasattr(admission, field) for field in required):
        raise ProductionNativeLaunchCoordinatorServiceError(
            "coordinator admission is incomplete"
        )
    document = {
        "allocated_nodes": list(admission.allocated_nodes),
        "attempt_ordinal": admission.attempt_ordinal,
        "cluster_name": admission.cluster_name,
        "disposition": "admitted",
        "expected_task_count": admission.expected_task_count,
        "job_id": admission.job_id,
        "plan_created_at_utc": admission.plan_created_at_utc,
        "request_sha256": admission.request_sha256,
        "run_id": admission.run_id,
        "step_number": admission.step_number,
        "verification": "pass",
    }
    invocation = tuple(
        getattr(admission, field, None)
        for field in (
            "workload_image_sha256",
            "workload_command_argv_sha256",
            "apptainer_executable_sha256",
        )
    )
    executable_set = getattr(admission, "apptainer_executable_sha256s", None)
    command_set = getattr(admission, "workload_command_argv_sha256s", None)
    if (
        any(value is not None for value in invocation)
        or executable_set is not None
        or command_set is not None
    ):
        executable = invocation[2] if executable_set is None else executable_set
        command = invocation[1] if command_set is None else command_set
        if not all(isinstance(value, str) for value in invocation):
            if not (
                isinstance(invocation[0], str)
                and (
                    isinstance(command, str)
                    or isinstance(command, tuple)
                    and command
                    and all(isinstance(value, str) for value in command)
                )
                and isinstance(executable, tuple)
                and executable
                and all(isinstance(value, str) for value in executable)
            ):
                raise ProductionNativeLaunchCoordinatorServiceError(
                    "coordinator workload invocation is incomplete"
                )
        document.update(
            {
                "workload_image_sha256": invocation[0],
                **(
                    {"workload_command_argv_sha256": command}
                    if isinstance(command, str)
                    else {"workload_command_argv_sha256s": list(command)}
                ),
                **(
                    {"apptainer_executable_sha256": executable}
                    if isinstance(executable, str)
                    else {"apptainer_executable_sha256s": list(executable)}
                ),
            }
        )
    return (
        json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def handle_production_native_launch_coordinator_request(
    *,
    coordinator: Coordinator,
    peer_node: str,
    payload: bytes,
    authorization_timeout_seconds: int,
) -> bytes:
    """Handle one TLS-authenticated callback without trusting payload identity."""

    try:
        request = decode_production_native_launch_client_request(payload)
    except ProductionNativeLaunchClientError as exc:
        raise ProductionNativeLaunchCoordinatorServiceError(
            "coordinator request is invalid"
        ) from exc
    common = {
        "run_id": request.run_id,
        "attempt_ordinal": request.attempt_ordinal,
        "job_id": request.job_id,
        "step_number": request.step_number,
        "peer_node": peer_node,
    }
    if request.action == "probe":
        if not coordinator.probe(**common):
            return _response("not-admitted")
        return _admitted_response(coordinator.admission(**common))
    if request.action == "ready":
        coordinator.mark_node_ready(**common)
        return _response("ready")
    if request.action == "finalize":
        if request.terminal is None:
            raise ProductionNativeLaunchCoordinatorServiceError(
                "terminal request lacks exact terminal evidence"
            )
        if request.terminal.node_name != peer_node:
            raise ProductionNativeLaunchCoordinatorServiceError(
                "terminal evidence disagrees with authenticated peer"
            )
        coordinator.mark_node_terminal(**common, terminal=request.terminal)
        return _response("terminal-retained")
    task = {
        **common,
        "global_task_id": request.global_task_id,
        "local_task_id": request.local_task_id,
        "task_pid": request.task_pid,
    }
    if request.action == "register":
        coordinator.register_callback(
            **task,
            callback_monotonic_ns=request.callback_monotonic_ns,
        )
        return _response("registered")
    if request.action == "authorize":
        coordinator.authorize_callback(
            **task,
            timeout_seconds=authorization_timeout_seconds,
        )
        return _response("authorized")
    if request.action == "released":
        coordinator.record_release_callback(
            **common,
            global_task_id=request.global_task_id,
            local_task_id=request.local_task_id,
            task_pid=request.task_pid,
            released_monotonic_ns=request.released_monotonic_ns,
        )
        return _response("release-retained")
    raise ProductionNativeLaunchCoordinatorServiceError(
        "coordinator request action is unsupported"
    )
