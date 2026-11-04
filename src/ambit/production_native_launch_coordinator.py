"""Persistent coordinator registry for concurrent native Slurm allocations."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from .production_native_launch_barrier import (
    ProductionNativeLaunchAuthorization,
    ProductionNativeLaunchBarrier,
    ProductionNativeLaunchBarrierError,
    ProductionNativeLaunchEvent,
    ProductionNativeLaunchRelease,
)
from .schemas.production_distributed_capture import ProductionNodeCaptureTerminal
from .production_native_slurm_task_layout import ProductionNativeSlurmTaskLayout


_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ProductionNativeLaunchCoordinatorError(RuntimeError):
    """Raised when a peer or task conflicts with trusted allocation state."""


@dataclass(frozen=True)
class ProductionNativeLaunchAdmission:
    """Trusted admission plus scheduler-selected allocation membership."""

    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    request_sha256: str
    allocated_nodes: tuple[str, ...]
    expected_task_count: int
    plan_created_at_utc: str
    attempt_ordinal: int = 1
    workload_image_sha256: str | None = None
    workload_command_argv_sha256: str | None = None
    workload_command_argv_sha256s: tuple[str, ...] | None = None
    apptainer_executable_sha256: str | None = None
    apptainer_executable_sha256s: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        try:
            created = datetime.fromisoformat(
                self.plan_created_at_utc.removesuffix("Z") + "+00:00"
            )
        except (AttributeError, TypeError, ValueError) as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "native launch admission is invalid"
            ) from exc
        if (
            not isinstance(self.run_id, str)
            or _TOKEN.fullmatch(self.run_id) is None
            or not isinstance(self.cluster_name, str)
            or _TOKEN.fullmatch(self.cluster_name) is None
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
            or isinstance(self.attempt_ordinal, bool)
            or not isinstance(self.attempt_ordinal, int)
            or self.attempt_ordinal < 1
            or not isinstance(self.request_sha256, str)
            or _SHA256.fullmatch(self.request_sha256) is None
            or not isinstance(self.allocated_nodes, tuple)
            or len(self.allocated_nodes) < 2
            or self.allocated_nodes != tuple(sorted(set(self.allocated_nodes)))
            or any(
                not isinstance(node, str) or _TOKEN.fullmatch(node) is None
                for node in self.allocated_nodes
            )
            or isinstance(self.expected_task_count, bool)
            or not isinstance(self.expected_task_count, int)
            or self.expected_task_count < len(self.allocated_nodes)
            or self.expected_task_count % len(self.allocated_nodes) != 0
            or not self.plan_created_at_utc.endswith("Z")
            or created.tzinfo is None
            or created.utcoffset() != timezone.utc.utcoffset(created)
            or (
                any(
                    value is not None
                    for value in (
                        self.workload_image_sha256,
                        self.workload_command_argv_sha256,
                        self.workload_command_argv_sha256s,
                        self.apptainer_executable_sha256,
                        self.apptainer_executable_sha256s,
                    )
                )
                and any(
                    not isinstance(value, str)
                    or _SHA256.fullmatch(value) is None
                    for value in (
                        self.workload_image_sha256,
                        (
                            self.workload_command_argv_sha256
                            if self.workload_command_argv_sha256s is None
                            else self.workload_command_argv_sha256s[0]
                            if self.workload_command_argv_sha256s
                            else None
                        ),
                        (
                            self.apptainer_executable_sha256
                            if self.apptainer_executable_sha256s is None
                            else self.apptainer_executable_sha256s[0]
                            if self.apptainer_executable_sha256s
                            else None
                        ),
                    )
                )
            )
            or (
                self.workload_command_argv_sha256s is not None
                and (
                    self.workload_command_argv_sha256 is not None
                    or self.workload_command_argv_sha256s
                    != tuple(sorted(set(self.workload_command_argv_sha256s)))
                    or any(
                        _SHA256.fullmatch(value) is None
                        for value in self.workload_command_argv_sha256s
                    )
                )
            )
            or (
                self.apptainer_executable_sha256s is not None
                and (
                    self.apptainer_executable_sha256 is not None
                    or self.apptainer_executable_sha256s
                    != tuple(sorted(set(self.apptainer_executable_sha256s)))
                    or any(_SHA256.fullmatch(value) is None for value in self.apptainer_executable_sha256s)
                )
            )
        ):
            raise ProductionNativeLaunchCoordinatorError(
                "native launch admission is invalid"
            )

    @property
    def has_workload_invocation(self) -> bool:
        """Whether all three v0.4 workload identities are frozen."""

        return self.workload_image_sha256 is not None


class ProductionNativeLaunchAdmissionResolver(Protocol):
    def resolve(
        self, job_id: int, step_number: int, *, run_id: str | None = None,
        attempt_ordinal: int | None = None
    ) -> ProductionNativeLaunchAdmission | None: ...


class ProductionNativeLaunchEvidence(Protocol):
    def bind(self, admission: ProductionNativeLaunchAdmission) -> None: ...
    def load_events(
        self, admission: ProductionNativeLaunchAdmission
    ) -> tuple[ProductionNativeLaunchEvent, ...]: ...
    def load_ready_nodes(
        self, admission: ProductionNativeLaunchAdmission
    ) -> tuple[str, ...]: ...
    def load_authorizations(
        self, admission: ProductionNativeLaunchAdmission
    ) -> tuple[ProductionNativeLaunchAuthorization, ...]: ...
    def load_releases(
        self, admission: ProductionNativeLaunchAdmission
    ) -> tuple[ProductionNativeLaunchRelease, ...]: ...
    def load_terminal_nodes(
        self, admission: ProductionNativeLaunchAdmission
    ) -> tuple[ProductionNodeCaptureTerminal, ...]: ...
    def record_event(self, value: ProductionNativeLaunchEvent) -> None: ...
    def record_ready(
        self, admission: ProductionNativeLaunchAdmission, node_name: str
    ) -> None: ...
    def record_authorization(
        self, value: ProductionNativeLaunchAuthorization
    ) -> None: ...
    def record_release(self, value: ProductionNativeLaunchRelease) -> None: ...
    def record_terminal(
        self,
        admission: ProductionNativeLaunchAdmission,
        terminal: ProductionNodeCaptureTerminal,
    ) -> None: ...
    def seal_report(self, admission: ProductionNativeLaunchAdmission) -> bytes: ...


class ProductionNativeLaunchCoordinator:
    """Multiplex disjoint job barriers behind one persistent coordinator."""

    def __init__(
        self,
        resolver: ProductionNativeLaunchAdmissionResolver,
        evidence: ProductionNativeLaunchEvidence | None = None,
    ) -> None:
        if not hasattr(resolver, "resolve"):
            raise ProductionNativeLaunchCoordinatorError("resolver is invalid")
        if evidence is not None and not all(
            hasattr(evidence, name)
            for name in (
                "bind", "load_events", "load_ready_nodes", "load_authorizations",
                "load_releases",
                "load_terminal_nodes", "record_event", "record_ready",
                "record_authorization", "record_release", "record_terminal",
                "seal_report",
            )
        ):
            raise ProductionNativeLaunchCoordinatorError("evidence store is invalid")
        self._resolver = resolver
        self._evidence = evidence
        self._barriers: dict[
            tuple[str, int, int, str], ProductionNativeLaunchBarrier
        ] = {}
        self._identity_by_job: dict[
            tuple[int, int], tuple[str, int, int, str]
        ] = {}
        self._lock = threading.Lock()

    def _barrier(
        self, *, job_id: int, step_number: int, peer_node: str,
        run_id: str | None = None, attempt_ordinal: int | None = None
    ) -> ProductionNativeLaunchBarrier:
        job_key = (job_id, step_number)
        with self._lock:
            existing_key = self._identity_by_job.get(job_key)
            existing = (
                None if existing_key is None else self._barriers.get(existing_key)
            )
        if existing is not None:
            if (
                peer_node not in existing.allocated_nodes
                or (run_id is not None and run_id != existing.run_id)
                or (
                    attempt_ordinal is not None
                    and attempt_ordinal != existing.attempt_ordinal
                )
            ):
                raise ProductionNativeLaunchCoordinatorError(
                    "selector or peer is outside the admitted allocation"
                )
            return existing
        admission = self._resolver.resolve(
            job_id,
            step_number,
            run_id=run_id,
            attempt_ordinal=attempt_ordinal,
        )
        if (
            admission is None
            or peer_node not in admission.allocated_nodes
            or (run_id is not None and run_id != admission.run_id)
            or (
                attempt_ordinal is not None
                and attempt_ordinal != admission.attempt_ordinal
            )
        ):
            raise ProductionNativeLaunchCoordinatorError(
                "selector or peer is outside the admitted allocation"
            )
        key = (
            admission.cluster_name,
            admission.job_id,
            admission.step_number,
            admission.run_id,
        )
        with self._lock:
            prior = self._identity_by_job.get(job_key)
            if prior is not None and prior != key:
                raise ProductionNativeLaunchCoordinatorError(
                    "job-step identity was already used"
                )
            barrier = self._barriers.get(key)
            if barrier is None:
                barrier = ProductionNativeLaunchBarrier(
                    run_id=admission.run_id,
                    cluster_name=admission.cluster_name,
                    job_id=admission.job_id,
                    step_number=admission.step_number,
                    request_sha256=admission.request_sha256,
                    allocated_nodes=admission.allocated_nodes,
                    expected_task_count=admission.expected_task_count,
                    plan_created_at_utc=admission.plan_created_at_utc,
                    attempt_ordinal=admission.attempt_ordinal,
                    workload_image_sha256=admission.workload_image_sha256,
                    workload_command_argv_sha256=(
                        admission.workload_command_argv_sha256
                    ),
                    workload_command_argv_sha256s=(
                        admission.workload_command_argv_sha256s
                    ),
                    apptainer_executable_sha256=(
                        admission.apptainer_executable_sha256
                    ),
                    apptainer_executable_sha256s=(
                        admission.apptainer_executable_sha256s
                    ),
                )
                if self._evidence is not None:
                    self._evidence.bind(admission)
                    for event in self._evidence.load_events(admission):
                        barrier.register(event)
                    for node_name in self._evidence.load_ready_nodes(admission):
                        barrier.mark_node_ready(node_name)
                    for authorization in self._evidence.load_authorizations(
                        admission
                    ):
                        barrier.restore_authorization(authorization)
                    for release in self._evidence.load_releases(admission):
                        barrier.record_release(release)
                    for terminal in self._evidence.load_terminal_nodes(admission):
                        barrier.mark_node_terminal(
                            terminal.node_name, qualified=terminal.qualified
                        )
                self._barriers[key] = barrier
                self._identity_by_job[job_key] = key
            return barrier

    @staticmethod
    def _admission(
        barrier: ProductionNativeLaunchBarrier,
    ) -> ProductionNativeLaunchAdmission:
        return ProductionNativeLaunchAdmission(
            run_id=barrier.run_id,
            cluster_name=barrier.cluster_name,
            job_id=barrier.job_id,
            step_number=barrier.step_number,
            request_sha256=barrier.request_sha256,
            allocated_nodes=barrier.allocated_nodes,
            expected_task_count=barrier.expected_task_count,
            plan_created_at_utc=barrier.plan_created_at_utc,
            attempt_ordinal=barrier.attempt_ordinal,
            workload_image_sha256=barrier.workload_image_sha256,
            workload_command_argv_sha256=(
                barrier.workload_command_argv_sha256
            ),
            workload_command_argv_sha256s=(
                barrier.workload_command_argv_sha256s
            ),
            apptainer_executable_sha256=(
                barrier.apptainer_executable_sha256
            ),
            apptainer_executable_sha256s=(
                barrier.apptainer_executable_sha256s
            ),
        )

    def probe(
        self, *, job_id: int, step_number: int, peer_node: str,
        run_id: str | None = None, attempt_ordinal: int | None = None
    ) -> bool:
        try:
            self._barrier(
                job_id=job_id, step_number=step_number, peer_node=peer_node,
                run_id=run_id, attempt_ordinal=attempt_ordinal
            )
        except (ProductionNativeLaunchCoordinatorError, ValueError):
            return False
        return True

    def admission(
        self, *, job_id: int, step_number: int, peer_node: str,
        run_id: str | None = None, attempt_ordinal: int | None = None
    ) -> ProductionNativeLaunchAdmission:
        """Return the exact cached admission for an authenticated node."""

        return self._admission(
            self._barrier(
                job_id=job_id, step_number=step_number, peer_node=peer_node,
                run_id=run_id, attempt_ordinal=attempt_ordinal
            )
        )

    def register(
        self, event: ProductionNativeLaunchEvent, *, peer_node: str
    ) -> None:
        if event.node_name != peer_node:
            raise ProductionNativeLaunchCoordinatorError(
                "event node disagrees with authenticated peer"
            )
        barrier = self._barrier(
            job_id=event.job_id,
            step_number=event.step_number,
            peer_node=peer_node,
        )
        try:
            if self._evidence is not None:
                self._evidence.record_event(event)
            barrier.register(event)
        except ProductionNativeLaunchBarrierError as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "task registration was rejected"
            ) from exc

    def register_callback(
        self,
        *,
        job_id: int,
        step_number: int,
        peer_node: str,
        global_task_id: int,
        local_task_id: int,
        task_pid: int,
        callback_monotonic_ns: int,
        run_id: str | None = None,
        attempt_ordinal: int | None = None,
    ) -> ProductionNativeLaunchEvent:
        """Bind an authenticated scheduler callback to sealed admission identity."""

        barrier = self._barrier(
            job_id=job_id, step_number=step_number, peer_node=peer_node,
            run_id=run_id, attempt_ordinal=attempt_ordinal
        )
        event = ProductionNativeLaunchEvent(
            run_id=barrier.run_id,
            cluster_name=barrier.cluster_name,
            job_id=job_id,
            step_number=step_number,
            request_sha256=barrier.request_sha256,
            node_name=peer_node,
            global_task_id=global_task_id,
            local_task_id=local_task_id,
            task_pid=task_pid,
            callback_monotonic_ns=callback_monotonic_ns,
        )
        self.register(event, peer_node=peer_node)
        return event

    def mark_node_ready(
        self, *, job_id: int, step_number: int, peer_node: str,
        run_id: str | None = None, attempt_ordinal: int | None = None
    ) -> None:
        """Bind collector readiness to the authenticated allocation node."""

        barrier = self._barrier(
            job_id=job_id, step_number=step_number, peer_node=peer_node,
            run_id=run_id, attempt_ordinal=attempt_ordinal
        )
        try:
            if self._evidence is not None:
                self._evidence.record_ready(self._admission(barrier), peer_node)
            barrier.mark_node_ready(peer_node)
        except ProductionNativeLaunchBarrierError as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "node readiness was rejected"
            ) from exc

    def mark_node_terminal(
        self,
        *,
        job_id: int,
        step_number: int,
        peer_node: str,
        terminal: ProductionNodeCaptureTerminal,
        run_id: str | None = None,
        attempt_ordinal: int | None = None,
    ) -> None:
        """Retain one node terminal, including an unqualified terminal."""

        barrier = self._barrier(
            job_id=job_id, step_number=step_number, peer_node=peer_node,
            run_id=run_id, attempt_ordinal=attempt_ordinal
        )
        if (
            not isinstance(terminal, ProductionNodeCaptureTerminal)
            or terminal.run_id != barrier.run_id
            or terminal.job_id != barrier.job_id
            or terminal.node_name != peer_node
        ):
            raise ProductionNativeLaunchCoordinatorError(
                "node terminal identity disagrees"
            )
        try:
            if self._evidence is not None:
                self._evidence.record_terminal(
                    self._admission(barrier), terminal
                )
            barrier.mark_node_terminal(peer_node, qualified=terminal.qualified)
            if self._evidence is not None and barrier.terminal_complete:
                self._evidence.seal_report(self._admission(barrier))
                key = (
                    barrier.cluster_name,
                    barrier.job_id,
                    barrier.step_number,
                    barrier.run_id,
                )
                with self._lock:
                    if self._barriers.get(key) is barrier:
                        self._barriers.pop(key, None)
                        self._identity_by_job.pop(
                            (barrier.job_id, barrier.step_number), None
                        )
        except ProductionNativeLaunchBarrierError as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "node terminal was rejected"
            ) from exc

    def authorize(
        self,
        event: ProductionNativeLaunchEvent,
        *,
        peer_node: str,
        timeout_seconds: float,
        run_id: str | None = None,
        attempt_ordinal: int | None = None,
    ) -> ProductionNativeLaunchAuthorization:
        if event.node_name != peer_node:
            raise ProductionNativeLaunchCoordinatorError(
                "authorization node disagrees with authenticated peer"
            )
        barrier = self._barrier(
            job_id=event.job_id,
            step_number=event.step_number,
            peer_node=peer_node,
            run_id=run_id,
            attempt_ordinal=attempt_ordinal,
        )
        try:
            authorization = barrier.wait_authorization(
                global_task_id=event.global_task_id,
                timeout_seconds=timeout_seconds,
            )
        except ProductionNativeLaunchBarrierError as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "task authorization was not available"
            ) from exc
        if (
            authorization.node_name != event.node_name
            or authorization.local_task_id != event.local_task_id
            or authorization.task_pid != event.task_pid
        ):
            raise ProductionNativeLaunchCoordinatorError(
                "authorization disagrees with task event"
            )
        if self._evidence is not None:
            self._evidence.record_authorization(authorization)
        return authorization

    def authorize_callback(
        self,
        *,
        job_id: int,
        step_number: int,
        peer_node: str,
        global_task_id: int,
        local_task_id: int,
        task_pid: int,
        timeout_seconds: float,
        run_id: str | None = None,
        attempt_ordinal: int | None = None,
    ) -> ProductionNativeLaunchAuthorization:
        """Authorize the already registered callback after complete rank coverage."""

        barrier = self._barrier(
            job_id=job_id, step_number=step_number, peer_node=peer_node,
            run_id=run_id, attempt_ordinal=attempt_ordinal
        )
        try:
            authorization = barrier.wait_authorization(
                global_task_id=global_task_id,
                timeout_seconds=timeout_seconds,
            )
        except ProductionNativeLaunchBarrierError as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "task authorization was not available"
            ) from exc
        if (
            authorization.node_name != peer_node
            or authorization.local_task_id != local_task_id
            or authorization.task_pid != task_pid
        ):
            raise ProductionNativeLaunchCoordinatorError(
                "authorization disagrees with scheduler callback"
            )
        if self._evidence is not None:
            self._evidence.record_authorization(authorization)
        return authorization

    def record_release_callback(
        self,
        *,
        job_id: int,
        step_number: int,
        peer_node: str,
        global_task_id: int,
        local_task_id: int,
        task_pid: int,
        released_monotonic_ns: int,
        run_id: str | None = None,
        attempt_ordinal: int | None = None,
    ) -> ProductionNativeLaunchRelease:
        """Retain the same-node final pre-exec boundary for one rank."""

        barrier = self._barrier(
            job_id=job_id, step_number=step_number, peer_node=peer_node,
            run_id=run_id, attempt_ordinal=attempt_ordinal
        )
        authorization = barrier.authorize(global_task_id=global_task_id)
        release = ProductionNativeLaunchRelease(
            run_id=authorization.run_id,
            cluster_name=authorization.cluster_name,
            job_id=job_id,
            step_number=step_number,
            node_name=peer_node,
            global_task_id=global_task_id,
            local_task_id=local_task_id,
            task_pid=task_pid,
            request_sha256=authorization.request_sha256,
            event_sha256=authorization.event_sha256,
            released_monotonic_ns=released_monotonic_ns,
        )
        try:
            barrier.record_release(release)
        except ProductionNativeLaunchBarrierError as exc:
            raise ProductionNativeLaunchCoordinatorError(
                "task release observation was rejected"
            ) from exc
        if self._evidence is not None:
            self._evidence.record_release(release)
        return release

    def layout(
        self, *, job_id: int, step_number: int
    ) -> ProductionNativeSlurmTaskLayout:
        with self._lock:
            key = self._identity_by_job.get((job_id, step_number))
            barrier = None if key is None else self._barriers.get(key)
        if barrier is None or barrier.layout is None:
            raise ProductionNativeLaunchCoordinatorError(
                "task layout is incomplete"
            )
        return barrier.layout
