"""Durable write-once evidence for scheduler-native launch coordination."""

from __future__ import annotations

import json
import os
import stat
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from .production_native_launch_barrier import (
    ProductionNativeLaunchAuthorization,
    ProductionNativeLaunchEvent,
    ProductionNativeLaunchRelease,
    encode_production_native_launch_event,
)
from .schemas.production_distributed_capture import ProductionNodeCaptureTerminal
from .storage.json_production_distributed_capture import (
    ProductionDistributedCaptureDecodeError,
    decode_production_distributed_capture_record,
    encode_production_distributed_capture_record,
)

if TYPE_CHECKING:
    from .production_native_launch_coordinator import ProductionNativeLaunchAdmission


class ProductionNativeLaunchEvidenceError(RuntimeError):
    """Raised when durable native launch evidence changes identity."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _stable(path: Path, trusted_uid: int) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or not 0 < before.st_size <= 1024 * 1024
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = os.read(descriptor, 1024 * 1024 + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeLaunchEvidenceError(
            "native launch evidence is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNativeLaunchEvidenceError(
            "native launch evidence changed while read"
        )
    return payload


def _optional_stable(path: Path, trusted_uid: int) -> bytes | None:
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ProductionNativeLaunchEvidenceError(
            "native launch evidence cannot be inspected"
        ) from exc
    return _stable(path, trusted_uid)


def _write_once(path: Path, payload: bytes, trusted_uid: int) -> None:
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o400,
        )
    except FileExistsError:
        if _stable(path, trusted_uid) != payload:
            raise ProductionNativeLaunchEvidenceError(
                "native launch evidence identity was already used"
            )
        return
    try:
        os.fchmod(descriptor, 0o400)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _directory(path: Path, trusted_uid: int) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionNativeLaunchEvidenceError(
            "native launch evidence directory is unavailable"
        ) from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_ISLNK(metadata.st_mode)
        or metadata.st_uid != trusted_uid
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionNativeLaunchEvidenceError(
            "native launch evidence directory is unsafe"
        )


class ProductionNativeLaunchEvidenceStore:
    """Retain exact rank and node lifecycle records across service restarts."""

    def __init__(self, *, root: Path, trusted_uid: int = 0) -> None:
        pure = PurePosixPath(root.as_posix())
        try:
            metadata = root.lstat()
        except OSError as exc:
            raise ProductionNativeLaunchEvidenceError(
                "native launch evidence root is unavailable"
            ) from exc
        if (
            not root.is_absolute()
            or pure.as_posix() != root.as_posix()
            or ".." in pure.parts
            or isinstance(trusted_uid, bool)
            or not isinstance(trusted_uid, int)
            or trusted_uid < 0
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != trusted_uid
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionNativeLaunchEvidenceError(
                "native launch evidence root is unsafe"
            )
        self.root = root
        self.trusted_uid = trusted_uid

    @staticmethod
    def _admission_payload(admission: "ProductionNativeLaunchAdmission") -> bytes:
        if not all(
            hasattr(admission, field)
            for field in (
                "run_id", "cluster_name", "job_id", "step_number",
                "request_sha256", "allocated_nodes", "expected_task_count",
                "plan_created_at_utc", "attempt_ordinal",
            )
        ):
            raise ProductionNativeLaunchEvidenceError("admission is invalid")
        document = asdict(admission)
        invocation_fields = (
            "workload_image_sha256",
            "workload_command_argv_sha256",
            "apptainer_executable_sha256",
        )
        invocation = tuple(document[field] for field in invocation_fields)
        command_set = document.pop("workload_command_argv_sha256s", None)
        executable_set = document.pop("apptainer_executable_sha256s", None)
        if (
            isinstance(command_set, tuple)
            and command_set
            and all(isinstance(value, str) for value in command_set)
            and isinstance(executable_set, tuple)
            and executable_set
            and all(isinstance(value, str) for value in executable_set)
            and isinstance(invocation[0], str)
            and invocation[1] is None
            and invocation[2] is None
        ):
            schema = "ambit.production-native-launch-evidence/v0.5"
            document.pop("workload_command_argv_sha256")
            document.pop("apptainer_executable_sha256")
            document["workload_command_argv_sha256s"] = list(command_set)
            document["apptainer_executable_sha256s"] = list(executable_set)
        elif (
            isinstance(executable_set, tuple)
            and executable_set
            and all(isinstance(value, str) for value in executable_set)
            and all(isinstance(value, str) for value in invocation[:2])
            and invocation[2] is None
        ):
            schema = "ambit.production-native-launch-evidence/v0.4"
            document.pop("apptainer_executable_sha256")
            document["apptainer_executable_sha256s"] = list(executable_set)
        elif all(isinstance(value, str) for value in invocation):
            schema = "ambit.production-native-launch-evidence/v0.3"
        elif all(value is None for value in invocation):
            schema = "ambit.production-native-launch-evidence/v0.2"
            for field in invocation_fields:
                document.pop(field)
        else:
            raise ProductionNativeLaunchEvidenceError(
                "admission workload invocation is incomplete"
            )
        return _canonical(
            {
                "schema_version": schema,
                **document,
                "allocated_nodes": list(admission.allocated_nodes),
            }
        )

    def _step(self, admission: "ProductionNativeLaunchAdmission") -> Path:
        return self.root / f"job_{admission.job_id}" / f"step_{admission.step_number}"

    def bind(self, admission: "ProductionNativeLaunchAdmission") -> None:
        step = self._step(admission)
        try:
            step.parent.mkdir(mode=0o700, exist_ok=True)
            step.mkdir(mode=0o700, exist_ok=True)
            for name in ("events", "ready", "authorizations", "releases", "terminal"):
                (step / name).mkdir(mode=0o700, exist_ok=True)
        except OSError as exc:
            raise ProductionNativeLaunchEvidenceError(
                "native launch evidence boundary cannot be prepared"
            ) from exc
        for path in (
            step.parent,
            step,
            step / "events",
            step / "ready",
            step / "authorizations",
            step / "releases",
            step / "terminal",
        ):
            _directory(path, self.trusted_uid)
        _write_once(
            step / "admission.json",
            self._admission_payload(admission),
            self.trusted_uid,
        )

    def record_event(self, value: ProductionNativeLaunchEvent) -> None:
        step = self.root / f"job_{value.job_id}" / f"step_{value.step_number}"
        document = self._bound_document(value.job_id, value.step_number)
        if (
            document.get("run_id") != value.run_id
            or document.get("cluster_name") != value.cluster_name
            or document.get("request_sha256") != value.request_sha256
            or value.node_name not in self._bound_nodes(value.job_id, value.step_number)
            or value.global_task_id >= self._bound_task_count(value.job_id, value.step_number)
        ):
            raise ProductionNativeLaunchEvidenceError(
                "native launch event disagrees with bound admission"
            )
        _write_once(
            step / "events" / f"task_{value.global_task_id}.json",
            encode_production_native_launch_event(value),
            self.trusted_uid,
        )

    def record_ready(
        self, admission: "ProductionNativeLaunchAdmission", node_name: str
    ) -> None:
        self.bind(admission)
        _write_once(
            self._step(admission) / "ready" / f"{node_name}.json",
            _canonical({
                "job_id": admission.job_id,
                "node_name": node_name,
                "request_sha256": admission.request_sha256,
                "run_id": admission.run_id,
                "schema_version": "ambit.production-native-node-ready/v0.1",
                "step_number": admission.step_number,
            }),
            self.trusted_uid,
        )

    def record_authorization(
        self, value: ProductionNativeLaunchAuthorization
    ) -> None:
        step = self.root / f"job_{value.job_id}" / f"step_{value.step_number}"
        _write_once(
            step / "authorizations" / f"task_{value.global_task_id}.json",
            _canonical(asdict(value)),
            self.trusted_uid,
        )

    def record_release(self, value: ProductionNativeLaunchRelease) -> None:
        step = self.root / f"job_{value.job_id}" / f"step_{value.step_number}"
        _write_once(
            step / "releases" / f"task_{value.global_task_id}.json",
            _canonical(asdict(value)),
            self.trusted_uid,
        )

    def record_terminal(
        self,
        admission: "ProductionNativeLaunchAdmission",
        terminal: ProductionNodeCaptureTerminal,
    ) -> None:
        if (
            not isinstance(terminal, ProductionNodeCaptureTerminal)
            or terminal.run_id != admission.run_id
            or terminal.job_id != admission.job_id
            or terminal.node_name not in admission.allocated_nodes
        ):
            raise ProductionNativeLaunchEvidenceError(
                "native launch terminal disagrees with bound admission"
            )
        self.bind(admission)
        _write_once(
            self._step(admission) / "terminal" / f"{terminal.node_name}.json",
            encode_production_distributed_capture_record(terminal),
            self.trusted_uid,
        )

    def _bound_document(self, job_id: int, step_number: int) -> dict[str, object]:
        payload = _stable(
            self.root / f"job_{job_id}" / f"step_{step_number}" / "admission.json",
            self.trusted_uid,
        )
        try:
            document = json.loads(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeLaunchEvidenceError(
                "native launch admission evidence is invalid"
            ) from exc
        required = {
            "allocated_nodes", "cluster_name", "expected_task_count", "job_id",
            "plan_created_at_utc", "request_sha256", "run_id", "schema_version",
            "step_number", "attempt_ordinal",
        }
        invocation_fields = {
            "workload_image_sha256", "workload_command_argv_sha256",
            "apptainer_executable_sha256",
        }
        invocation_set_fields = {
            "workload_image_sha256", "workload_command_argv_sha256",
            "apptainer_executable_sha256s",
        }
        invocation_double_set_fields = {
            "workload_image_sha256", "workload_command_argv_sha256s",
            "apptainer_executable_sha256s",
        }
        fields = set(document) if isinstance(document, dict) else set()
        schema = document.get("schema_version") if isinstance(document, dict) else None
        if (
            not isinstance(document, dict)
            or (
                schema == "ambit.production-native-launch-evidence/v0.2"
                and fields != required
            )
            or (
                schema == "ambit.production-native-launch-evidence/v0.3"
                and fields != required | invocation_fields
            )
            or (
                schema == "ambit.production-native-launch-evidence/v0.4"
                and fields != required | invocation_set_fields
            )
            or (
                schema == "ambit.production-native-launch-evidence/v0.5"
                and fields != required | invocation_double_set_fields
            )
            or schema not in {
                "ambit.production-native-launch-evidence/v0.2",
                "ambit.production-native-launch-evidence/v0.3",
                "ambit.production-native-launch-evidence/v0.4",
                "ambit.production-native-launch-evidence/v0.5",
            }
            or _canonical(document) != payload
            or document.get("job_id") != job_id
            or document.get("step_number") != step_number
        ):
            raise ProductionNativeLaunchEvidenceError(
                "native launch admission evidence is invalid"
            )
        return document

    def load_admission(
        self, *, job_id: int, step_number: int
    ) -> "ProductionNativeLaunchAdmission":
        """Reload the exact sealed allocation identity without scheduler inference."""

        from .production_native_launch_coordinator import (
            ProductionNativeLaunchAdmission,
        )

        document = self._bound_document(job_id, step_number)
        return ProductionNativeLaunchAdmission(
            run_id=document["run_id"],  # type: ignore[arg-type]
            cluster_name=document["cluster_name"],  # type: ignore[arg-type]
            job_id=document["job_id"],  # type: ignore[arg-type]
            step_number=document["step_number"],  # type: ignore[arg-type]
            request_sha256=document["request_sha256"],  # type: ignore[arg-type]
            allocated_nodes=tuple(document["allocated_nodes"]),  # type: ignore[arg-type]
            expected_task_count=document["expected_task_count"],  # type: ignore[arg-type]
            plan_created_at_utc=document["plan_created_at_utc"],  # type: ignore[arg-type]
            attempt_ordinal=document["attempt_ordinal"],  # type: ignore[arg-type]
            workload_image_sha256=document.get("workload_image_sha256"),  # type: ignore[arg-type]
            workload_command_argv_sha256=document.get("workload_command_argv_sha256"),  # type: ignore[arg-type]
            workload_command_argv_sha256s=(
                tuple(document["workload_command_argv_sha256s"])
                if "workload_command_argv_sha256s" in document else None
            ),
            apptainer_executable_sha256=document.get("apptainer_executable_sha256"),  # type: ignore[arg-type]
            apptainer_executable_sha256s=(
                tuple(document["apptainer_executable_sha256s"])
                if "apptainer_executable_sha256s" in document else None
            ),
        )

    def _bound_nodes(self, job_id: int, step_number: int) -> tuple[str, ...]:
        value = self._bound_document(job_id, step_number).get("allocated_nodes")
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ProductionNativeLaunchEvidenceError("allocated nodes are invalid")
        return tuple(value)

    def _bound_task_count(self, job_id: int, step_number: int) -> int:
        value = self._bound_document(job_id, step_number).get("expected_task_count")
        if isinstance(value, bool) or not isinstance(value, int):
            raise ProductionNativeLaunchEvidenceError("task count is invalid")
        return value

    def load_events(
        self, admission: "ProductionNativeLaunchAdmission"
    ) -> tuple[ProductionNativeLaunchEvent, ...]:
        self.bind(admission)
        values = []
        for path in sorted((self._step(admission) / "events").glob("task_*.json")):
            try:
                payload = _stable(path, self.trusted_uid)
                document = json.loads(payload)
                value = ProductionNativeLaunchEvent(**document)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ProductionNativeLaunchEvidenceError(
                    "native launch rank evidence is invalid"
                ) from exc
            if (
                encode_production_native_launch_event(value) != payload
                or value.run_id != admission.run_id
                or value.cluster_name != admission.cluster_name
                or value.job_id != admission.job_id
                or value.step_number != admission.step_number
                or value.request_sha256 != admission.request_sha256
                or value.node_name not in admission.allocated_nodes
                or value.global_task_id >= admission.expected_task_count
                or path.name != f"task_{value.global_task_id}.json"
            ):
                raise ProductionNativeLaunchEvidenceError(
                    "native launch rank evidence is invalid"
                )
            values.append(value)
        return tuple(values)

    def load_ready_nodes(
        self, admission: "ProductionNativeLaunchAdmission"
    ) -> tuple[str, ...]:
        self.bind(admission)
        values = []
        for node_name in admission.allocated_nodes:
            path = self._step(admission) / "ready" / f"{node_name}.json"
            payload = _optional_stable(path, self.trusted_uid)
            if payload is None:
                continue
            try:
                document = json.loads(payload)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ProductionNativeLaunchEvidenceError(
                    "native launch readiness evidence is invalid"
                ) from exc
            if (
                _canonical(document) != payload
                or document.get("schema_version")
                != "ambit.production-native-node-ready/v0.1"
                or document.get("job_id") != admission.job_id
                or document.get("step_number") != admission.step_number
                or document.get("run_id") != admission.run_id
                or document.get("request_sha256") != admission.request_sha256
                or document.get("node_name") != node_name
            ):
                raise ProductionNativeLaunchEvidenceError(
                    "native launch readiness evidence is invalid"
                )
            values.append(node_name)
        return tuple(values)

    def load_authorizations(
        self, admission: "ProductionNativeLaunchAdmission"
    ) -> tuple[ProductionNativeLaunchAuthorization, ...]:
        self.bind(admission)
        values = []
        directory = self._step(admission) / "authorizations"
        for path in sorted(directory.glob("task_*.json")):
            payload = _stable(path, self.trusted_uid)
            try:
                document = json.loads(payload)
                value = ProductionNativeLaunchAuthorization(**document)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ProductionNativeLaunchEvidenceError(
                    "native launch authorization evidence is invalid"
                ) from exc
            if (
                _canonical(document) != payload
                or value.run_id != admission.run_id
                or value.cluster_name != admission.cluster_name
                or value.job_id != admission.job_id
                or value.step_number != admission.step_number
                or value.request_sha256 != admission.request_sha256
                or value.node_name not in admission.allocated_nodes
                or value.global_task_id >= admission.expected_task_count
                or path.name != f"task_{value.global_task_id}.json"
            ):
                raise ProductionNativeLaunchEvidenceError(
                    "native launch authorization evidence is invalid"
                )
            values.append(value)
        return tuple(values)

    def load_releases(
        self, admission: "ProductionNativeLaunchAdmission"
    ) -> tuple[ProductionNativeLaunchRelease, ...]:
        self.bind(admission)
        values = []
        directory = self._step(admission) / "releases"
        for path in sorted(directory.glob("task_*.json")):
            payload = _stable(path, self.trusted_uid)
            try:
                document = json.loads(payload)
                value = ProductionNativeLaunchRelease(**document)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ProductionNativeLaunchEvidenceError(
                    "native launch release evidence is invalid"
                ) from exc
            if (
                _canonical(document) != payload
                or value.run_id != admission.run_id
                or value.cluster_name != admission.cluster_name
                or value.job_id != admission.job_id
                or value.step_number != admission.step_number
                or value.request_sha256 != admission.request_sha256
                or value.node_name not in admission.allocated_nodes
                or value.global_task_id >= admission.expected_task_count
                or path.name != f"task_{value.global_task_id}.json"
            ):
                raise ProductionNativeLaunchEvidenceError(
                    "native launch release evidence is invalid"
                )
            values.append(value)
        return tuple(values)

    def load_terminal_nodes(
        self, admission: "ProductionNativeLaunchAdmission"
    ) -> tuple[ProductionNodeCaptureTerminal, ...]:
        self.bind(admission)
        values = []
        for expected_node in admission.allocated_nodes:
            path = self._step(admission) / "terminal" / f"{expected_node}.json"
            payload = _optional_stable(path, self.trusted_uid)
            if payload is None:
                continue
            try:
                terminal = decode_production_distributed_capture_record(payload)
            except (
                TypeError,
                ValueError,
                ProductionDistributedCaptureDecodeError,
            ) as exc:
                raise ProductionNativeLaunchEvidenceError(
                    "native launch terminal evidence is invalid"
                ) from exc
            if (
                not isinstance(terminal, ProductionNodeCaptureTerminal)
                or terminal.job_id != admission.job_id
                or terminal.run_id != admission.run_id
                or terminal.node_name != expected_node
            ):
                raise ProductionNativeLaunchEvidenceError(
                    "native launch terminal evidence is invalid"
                )
            values.append(terminal)
        return tuple(values)

    def seal_report(self, admission: "ProductionNativeLaunchAdmission") -> bytes:
        """Replay and seal one derived report after the terminal set closes."""

        from .production_native_launch_report import (
            build_production_native_launch_report,
        )

        payload = build_production_native_launch_report(
            admission=admission,
            events=self.load_events(admission),
            ready_nodes=self.load_ready_nodes(admission),
            authorizations=self.load_authorizations(admission),
            releases=self.load_releases(admission),
            terminal_nodes=self.load_terminal_nodes(admission),
        )
        _write_once(
            self._step(admission) / "report.json", payload, self.trusted_uid
        )
        return payload

    def verify_report(self, admission: "ProductionNativeLaunchAdmission") -> bytes:
        """Read-only replay of the sealed report from its exact control records."""

        from .production_native_launch_report import (
            build_production_native_launch_report,
        )

        observed = _stable(
            self._step(admission) / "report.json", self.trusted_uid
        )
        expected = build_production_native_launch_report(
            admission=admission,
            events=self.load_events(admission),
            ready_nodes=self.load_ready_nodes(admission),
            authorizations=self.load_authorizations(admission),
            releases=self.load_releases(admission),
            terminal_nodes=self.load_terminal_nodes(admission),
        )
        if observed != expected:
            raise ProductionNativeLaunchEvidenceError(
                "native launch report replay disagrees"
            )
        return observed
