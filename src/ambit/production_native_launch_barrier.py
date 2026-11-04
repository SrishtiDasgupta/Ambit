"""Rank-granular event barrier for scheduler-native task launch."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass

from .production_native_slurm_task_layout import (
    ProductionNativeSlurmTaskIdentity,
    ProductionNativeSlurmTaskLayout,
)


PRODUCTION_NATIVE_LAUNCH_EVENT_SCHEMA_V01 = (
    "ambit.production-native-launch-event/v0.1"
)
PRODUCTION_NATIVE_LAUNCH_AUTHORIZATION_SCHEMA_V02 = (
    "ambit.production-native-launch-authorization/v0.2"
)
PRODUCTION_NATIVE_LAUNCH_RELEASE_SCHEMA_V01 = (
    "ambit.production-native-launch-release/v0.1"
)
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ProductionNativeLaunchBarrierError(ValueError):
    """Raised when a task event conflicts with the scheduler allocation."""


def _identity(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise ProductionNativeLaunchBarrierError(f"{field} is invalid")


def _nonnegative(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProductionNativeLaunchBarrierError(f"{field} is invalid")


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True)
class ProductionNativeLaunchEvent:
    """One privileged Slurm callback before a specific rank executes."""

    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    request_sha256: str
    node_name: str
    global_task_id: int
    local_task_id: int
    task_pid: int
    callback_monotonic_ns: int
    schema_version: str = PRODUCTION_NATIVE_LAUNCH_EVENT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NATIVE_LAUNCH_EVENT_SCHEMA_V01:
            raise ProductionNativeLaunchBarrierError("event schema is unsupported")
        for field in ("run_id", "cluster_name", "node_name"):
            _identity(getattr(self, field), field)
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionNativeLaunchBarrierError("job_id is invalid")
        for field in ("step_number", "global_task_id", "local_task_id"):
            _nonnegative(getattr(self, field), field)
        if isinstance(self.task_pid, bool) or not isinstance(self.task_pid, int) or self.task_pid < 1:
            raise ProductionNativeLaunchBarrierError("task_pid is invalid")
        if (
            isinstance(self.callback_monotonic_ns, bool)
            or not isinstance(self.callback_monotonic_ns, int)
            or self.callback_monotonic_ns < 1
        ):
            raise ProductionNativeLaunchBarrierError(
                "callback_monotonic_ns is invalid"
            )
        if not isinstance(self.request_sha256, str) or _SHA256.fullmatch(
            self.request_sha256
        ) is None:
            raise ProductionNativeLaunchBarrierError("request_sha256 is invalid")


def encode_production_native_launch_event(
    value: ProductionNativeLaunchEvent,
) -> bytes:
    """Encode one privileged launch event canonically."""

    if not isinstance(value, ProductionNativeLaunchEvent):
        raise ProductionNativeLaunchBarrierError("launch event is invalid")
    return _canonical(value.__dict__)


@dataclass(frozen=True)
class ProductionNativeLaunchAuthorization:
    """Positive decision bound to exactly one observed rank event."""

    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    node_name: str
    global_task_id: int
    local_task_id: int
    task_pid: int
    request_sha256: str
    event_sha256: str
    authorized_monotonic_ns: int
    disposition: str = "authorized"
    schema_version: str = PRODUCTION_NATIVE_LAUNCH_AUTHORIZATION_SCHEMA_V02

    def __post_init__(self) -> None:
        if (
            self.schema_version
            != PRODUCTION_NATIVE_LAUNCH_AUTHORIZATION_SCHEMA_V02
            or self.disposition != "authorized"
        ):
            raise ProductionNativeLaunchBarrierError(
                "launch authorization is invalid"
            )
        for field in ("run_id", "cluster_name", "node_name"):
            _identity(getattr(self, field), field)
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionNativeLaunchBarrierError("job_id is invalid")
        for field in ("step_number", "global_task_id", "local_task_id"):
            _nonnegative(getattr(self, field), field)
        if isinstance(self.task_pid, bool) or not isinstance(self.task_pid, int) or self.task_pid < 1:
            raise ProductionNativeLaunchBarrierError("task_pid is invalid")
        for field in ("request_sha256", "event_sha256"):
            if not isinstance(getattr(self, field), str) or _SHA256.fullmatch(
                getattr(self, field)
            ) is None:
                raise ProductionNativeLaunchBarrierError(f"{field} is invalid")
        if (
            isinstance(self.authorized_monotonic_ns, bool)
            or not isinstance(self.authorized_monotonic_ns, int)
            or self.authorized_monotonic_ns < 1
        ):
            raise ProductionNativeLaunchBarrierError(
                "authorized_monotonic_ns is invalid"
            )


@dataclass(frozen=True)
class ProductionNativeLaunchRelease:
    """Same-node observation at the final privileged pre-exec boundary."""

    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    node_name: str
    global_task_id: int
    local_task_id: int
    task_pid: int
    request_sha256: str
    event_sha256: str
    released_monotonic_ns: int
    schema_version: str = PRODUCTION_NATIVE_LAUNCH_RELEASE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NATIVE_LAUNCH_RELEASE_SCHEMA_V01:
            raise ProductionNativeLaunchBarrierError("release schema is unsupported")
        for field in ("run_id", "cluster_name", "node_name"):
            _identity(getattr(self, field), field)
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionNativeLaunchBarrierError("job_id is invalid")
        for field in ("step_number", "global_task_id", "local_task_id"):
            _nonnegative(getattr(self, field), field)
        if isinstance(self.task_pid, bool) or not isinstance(self.task_pid, int) or self.task_pid < 1:
            raise ProductionNativeLaunchBarrierError("task_pid is invalid")
        for field in ("request_sha256", "event_sha256"):
            if not isinstance(getattr(self, field), str) or _SHA256.fullmatch(
                getattr(self, field)
            ) is None:
                raise ProductionNativeLaunchBarrierError(f"{field} is invalid")
        if (
            isinstance(self.released_monotonic_ns, bool)
            or not isinstance(self.released_monotonic_ns, int)
            or self.released_monotonic_ns < 1
        ):
            raise ProductionNativeLaunchBarrierError(
                "released_monotonic_ns is invalid"
            )


class ProductionNativeLaunchBarrier:
    """Thread-safe complete-rank barrier for one job-step identity."""

    def __init__(
        self,
        *,
        run_id: str,
        cluster_name: str,
        job_id: int,
        step_number: int,
        request_sha256: str,
        allocated_nodes: tuple[str, ...],
        expected_task_count: int,
        plan_created_at_utc: str,
        attempt_ordinal: int = 1,
        workload_image_sha256: str | None = None,
        workload_command_argv_sha256: str | None = None,
        workload_command_argv_sha256s: tuple[str, ...] | None = None,
        apptainer_executable_sha256: str | None = None,
        apptainer_executable_sha256s: tuple[str, ...] | None = None,
    ) -> None:
        if (
            not isinstance(allocated_nodes, tuple)
            or len(allocated_nodes) < 2
            or allocated_nodes != tuple(sorted(set(allocated_nodes)))
            or isinstance(expected_task_count, bool)
            or not isinstance(expected_task_count, int)
            or expected_task_count < len(allocated_nodes)
            or expected_task_count % len(allocated_nodes) != 0
            or not isinstance(plan_created_at_utc, str)
            or not plan_created_at_utc.endswith("Z")
            or isinstance(attempt_ordinal, bool)
            or not isinstance(attempt_ordinal, int)
            or attempt_ordinal < 1
            or (
                any(
                    value is not None
                    for value in (
                        workload_image_sha256,
                        workload_command_argv_sha256,
                        workload_command_argv_sha256s,
                        apptainer_executable_sha256,
                        apptainer_executable_sha256s,
                    )
                )
                and any(
                    not isinstance(value, str)
                    or _SHA256.fullmatch(value) is None
                    for value in (
                        workload_image_sha256,
                        (
                            workload_command_argv_sha256
                            if workload_command_argv_sha256s is None
                            else workload_command_argv_sha256s[0]
                            if workload_command_argv_sha256s
                            else None
                        ),
                        (
                            apptainer_executable_sha256
                            if apptainer_executable_sha256s is None
                            else apptainer_executable_sha256s[0]
                            if apptainer_executable_sha256s
                            else None
                        ),
                    )
                )
            )
            or (
                workload_command_argv_sha256s is not None
                and (
                    workload_command_argv_sha256 is not None
                    or workload_command_argv_sha256s
                    != tuple(sorted(set(workload_command_argv_sha256s)))
                    or any(
                        _SHA256.fullmatch(value) is None
                        for value in workload_command_argv_sha256s
                    )
                )
            )
            or (
                apptainer_executable_sha256s is not None
                and (
                    apptainer_executable_sha256 is not None
                    or apptainer_executable_sha256s
                    != tuple(sorted(set(apptainer_executable_sha256s)))
                    or any(_SHA256.fullmatch(value) is None for value in apptainer_executable_sha256s)
                )
            )
        ):
            raise ProductionNativeLaunchBarrierError(
                "allocation topology is invalid"
            )
        for value, field in ((run_id, "run_id"), (cluster_name, "cluster_name")):
            _identity(value, field)
        if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
            raise ProductionNativeLaunchBarrierError("job_id is invalid")
        _nonnegative(step_number, "step_number")
        if not isinstance(request_sha256, str) or _SHA256.fullmatch(
            request_sha256
        ) is None:
            raise ProductionNativeLaunchBarrierError("request_sha256 is invalid")
        for node in allocated_nodes:
            _identity(node, "allocated_nodes")
        self.run_id = run_id
        self.cluster_name = cluster_name
        self.job_id = job_id
        self.step_number = step_number
        self.request_sha256 = request_sha256
        self.allocated_nodes = allocated_nodes
        self.expected_task_count = expected_task_count
        self.plan_created_at_utc = plan_created_at_utc
        self.attempt_ordinal = attempt_ordinal
        self.workload_image_sha256 = workload_image_sha256
        self.workload_command_argv_sha256 = workload_command_argv_sha256
        self.workload_command_argv_sha256s = workload_command_argv_sha256s
        self.apptainer_executable_sha256 = apptainer_executable_sha256
        self.apptainer_executable_sha256s = apptainer_executable_sha256s
        self._events: dict[int, ProductionNativeLaunchEvent] = {}
        self._node_local: set[tuple[str, int]] = set()
        self._ready_nodes: set[str] = set()
        self._authorizations: dict[int, ProductionNativeLaunchAuthorization] = {}
        self._releases: dict[int, ProductionNativeLaunchRelease] = {}
        self._terminal_nodes: dict[str, bool] = {}
        self._layout: ProductionNativeSlurmTaskLayout | None = None
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)

    def register(
        self, event: ProductionNativeLaunchEvent
    ) -> ProductionNativeSlurmTaskLayout | None:
        """Register one event and return the layout only at full coverage."""

        if not isinstance(event, ProductionNativeLaunchEvent) or (
            event.run_id,
            event.cluster_name,
            event.job_id,
            event.step_number,
            event.request_sha256,
        ) != (
            self.run_id,
            self.cluster_name,
            self.job_id,
            self.step_number,
            self.request_sha256,
        ):
            raise ProductionNativeLaunchBarrierError(
                "launch event disagrees with barrier identity"
            )
        ranks_per_node = self.expected_task_count // len(self.allocated_nodes)
        if (
            event.node_name not in self.allocated_nodes
            or event.global_task_id >= self.expected_task_count
            or event.local_task_id >= ranks_per_node
        ):
            raise ProductionNativeLaunchBarrierError(
                "launch event is outside the allocation topology"
            )
        with self._lock:
            local_key = (event.node_name, event.local_task_id)
            prior = self._events.get(event.global_task_id)
            if prior is not None:
                if prior == event:
                    return self._layout
                raise ProductionNativeLaunchBarrierError(
                    "duplicate launch task identity"
                )
            if (
                local_key in self._node_local
                or self._layout is not None
            ):
                raise ProductionNativeLaunchBarrierError(
                    "duplicate launch task identity"
                )
            self._events[event.global_task_id] = event
            self._node_local.add(local_key)
            if len(self._events) != self.expected_task_count:
                return None
            self._layout = ProductionNativeSlurmTaskLayout(
                run_id=self.run_id,
                cluster_name=self.cluster_name,
                job_id=self.job_id,
                step_number=self.step_number,
                request_sha256=self.request_sha256,
                expected_nodes=self.allocated_nodes,
                tasks=tuple(
                    ProductionNativeSlurmTaskIdentity(
                        node_name=self._events[index].node_name,
                        global_task_id=index,
                        local_task_id=self._events[index].local_task_id,
                    )
                    for index in range(self.expected_task_count)
                ),
            )
            self._condition.notify_all()
            return self._layout

    def mark_node_ready(self, node_name: str) -> None:
        """Record readiness only from one authenticated allocated node."""

        _identity(node_name, "node_name")
        if node_name not in self.allocated_nodes:
            raise ProductionNativeLaunchBarrierError(
                "ready node is outside the allocation"
            )
        with self._condition:
            self._ready_nodes.add(node_name)
            self._condition.notify_all()

    def mark_node_terminal(self, node_name: str, *, qualified: bool) -> None:
        """Record one idempotent node terminal without hiding failure."""

        _identity(node_name, "node_name")
        if node_name not in self.allocated_nodes or not isinstance(qualified, bool):
            raise ProductionNativeLaunchBarrierError(
                "terminal node is outside the allocation"
            )
        with self._condition:
            prior = self._terminal_nodes.get(node_name)
            if prior is not None and prior != qualified:
                raise ProductionNativeLaunchBarrierError(
                    "terminal node disposition changed"
                )
            self._terminal_nodes[node_name] = qualified
            self._condition.notify_all()

    def authorize(self, *, global_task_id: int) -> ProductionNativeLaunchAuthorization:
        """Return a rank-bound decision only after complete layout reconciliation."""

        _nonnegative(global_task_id, "global_task_id")
        with self._lock:
            if (
                self._layout is None
                or set(self.allocated_nodes) != self._ready_nodes
                or global_task_id not in self._events
            ):
                raise ProductionNativeLaunchBarrierError(
                    "allocation task layout is incomplete"
                )
            event = self._events[global_task_id]
            prior = self._authorizations.get(global_task_id)
            if prior is not None:
                return prior
            authorization = ProductionNativeLaunchAuthorization(
                run_id=event.run_id,
                cluster_name=event.cluster_name,
                job_id=event.job_id,
                step_number=event.step_number,
                node_name=event.node_name,
                global_task_id=event.global_task_id,
                local_task_id=event.local_task_id,
                task_pid=event.task_pid,
                request_sha256=event.request_sha256,
                event_sha256=hashlib.sha256(
                    encode_production_native_launch_event(event)
                ).hexdigest(),
                authorized_monotonic_ns=time.monotonic_ns(),
            )
            self._authorizations[global_task_id] = authorization
            return authorization

    def restore_authorization(
        self, value: ProductionNativeLaunchAuthorization
    ) -> None:
        """Restore one sealed decision only when its exact event is present."""

        if not isinstance(value, ProductionNativeLaunchAuthorization):
            raise ProductionNativeLaunchBarrierError(
                "launch authorization is invalid"
            )
        with self._lock:
            event = self._events.get(value.global_task_id)
            if event is None or (
                value.run_id,
                value.cluster_name,
                value.job_id,
                value.step_number,
                value.node_name,
                value.local_task_id,
                value.task_pid,
                value.request_sha256,
                value.event_sha256,
            ) != (
                event.run_id,
                event.cluster_name,
                event.job_id,
                event.step_number,
                event.node_name,
                event.local_task_id,
                event.task_pid,
                event.request_sha256,
                hashlib.sha256(
                    encode_production_native_launch_event(event)
                ).hexdigest(),
            ):
                raise ProductionNativeLaunchBarrierError(
                    "launch authorization disagrees with its event"
                )
            prior = self._authorizations.get(value.global_task_id)
            if prior is not None and prior != value:
                raise ProductionNativeLaunchBarrierError(
                    "launch authorization identity changed"
                )
            self._authorizations[value.global_task_id] = value

    def record_release(self, value: ProductionNativeLaunchRelease) -> None:
        """Bind one final callback to its exact authorization and node clock."""

        if not isinstance(value, ProductionNativeLaunchRelease):
            raise ProductionNativeLaunchBarrierError("launch release is invalid")
        with self._lock:
            event = self._events.get(value.global_task_id)
            authorization = self._authorizations.get(value.global_task_id)
            if event is None or authorization is None or (
                value.run_id,
                value.cluster_name,
                value.job_id,
                value.step_number,
                value.node_name,
                value.local_task_id,
                value.task_pid,
                value.request_sha256,
                value.event_sha256,
            ) != (
                authorization.run_id,
                authorization.cluster_name,
                authorization.job_id,
                authorization.step_number,
                authorization.node_name,
                authorization.local_task_id,
                authorization.task_pid,
                authorization.request_sha256,
                authorization.event_sha256,
            ) or value.released_monotonic_ns < event.callback_monotonic_ns:
                raise ProductionNativeLaunchBarrierError(
                    "launch release disagrees with its authorization"
                )
            prior = self._releases.get(value.global_task_id)
            if prior is not None and prior != value:
                raise ProductionNativeLaunchBarrierError(
                    "launch release identity changed"
                )
            self._releases[value.global_task_id] = value

    def gate_duration_ns(self, global_task_id: int) -> int:
        """Return one same-node callback-to-release duration."""

        _nonnegative(global_task_id, "global_task_id")
        with self._lock:
            event = self._events.get(global_task_id)
            release = self._releases.get(global_task_id)
            if event is None or release is None:
                raise ProductionNativeLaunchBarrierError(
                    "launch release evidence is incomplete"
                )
            return release.released_monotonic_ns - event.callback_monotonic_ns

    def wait_authorization(
        self, *, global_task_id: int, timeout_seconds: float
    ) -> ProductionNativeLaunchAuthorization:
        """Block on the barrier event, never on periodic filesystem polling."""

        _nonnegative(global_task_id, "global_task_id")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 0 < timeout_seconds <= 300
        ):
            raise ProductionNativeLaunchBarrierError(
                "authorization timeout is invalid"
            )
        deadline = time.monotonic() + timeout_seconds
        with self._condition:
            while (
                self._layout is None
                or set(self.allocated_nodes) != self._ready_nodes
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not self._condition.wait(remaining):
                    raise ProductionNativeLaunchBarrierError(
                        "allocation task layout was not complete before the deadline"
                    )
        return self.authorize(global_task_id=global_task_id)

    @property
    def complete(self) -> bool:
        with self._lock:
            return self._layout is not None

    @property
    def ready(self) -> bool:
        with self._lock:
            return (
                self._layout is not None
                and set(self.allocated_nodes) == self._ready_nodes
            )

    @property
    def terminal_complete(self) -> bool:
        with self._lock:
            return set(self.allocated_nodes) == set(self._terminal_nodes)

    @property
    def terminal_qualified(self) -> bool:
        with self._lock:
            return self.terminal_complete and all(self._terminal_nodes.values())

    @property
    def terminal_nodes(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._terminal_nodes))

    @property
    def layout(self) -> ProductionNativeSlurmTaskLayout | None:
        with self._lock:
            return self._layout
