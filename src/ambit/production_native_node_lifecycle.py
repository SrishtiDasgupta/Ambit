"""Pinned adapter from resident launch events to the existing sensor lifecycle."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .schemas.production_distributed_capture import ProductionNodeCaptureTerminal
from .production_distributed_node_service_linux import (
    load_and_hash_production_distributed_node_service_configuration,
)
from .storage.json_production_distributed_capture import (
    ProductionDistributedCaptureDecodeError,
    decode_production_distributed_capture_record,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_NODE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_HELPER_STDERR_PREFIX_LIMIT_BYTES = 4096


class ProductionNativeNodeLifecycleError(RuntimeError):
    """Raised when sensor activation or terminal sealing is not exact."""


Verifier = Callable[[Path, str], bool]
Runner = Callable[[tuple[str, ...]], bytes]


def production_native_step_node_root(
    *, root: Path, job_id: int, step_number: int, node_name: str
) -> Path:
    """Return the private evidence root for one exact job step and node."""

    if (
        not isinstance(root, Path)
        or not root.is_absolute()
        or root == Path("/")
        or ".." in root.parts
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id <= 0
        or isinstance(step_number, bool)
        or not isinstance(step_number, int)
        or step_number < 0
        or not isinstance(node_name, str)
        or _NODE_NAME.fullmatch(node_name) is None
    ):
        raise ProductionNativeNodeLifecycleError(
            "native step node root identity is invalid"
        )
    return root / f"job_{job_id}" / f"step_{step_number}" / node_name


def _verify(path: Path, expected: str) -> bool:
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
            or before.st_uid != 0
            or not before.st_mode & stat.S_IXUSR
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            return False
        digest = hashlib.sha256()
        for chunk in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(chunk)
        after = os.fstat(descriptor)
    except OSError:
        return False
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
    return identity(before) == identity(after) and digest.hexdigest() == expected


def _run(arguments: tuple[str, ...]) -> bytes:
    try:
        result = subprocess.run(
            arguments,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=120,
            env={"LANG": "C", "LC_ALL": "C", "PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProductionNativeNodeLifecycleError(
            "sensor lifecycle helper execution failed"
        ) from exc
    if result.returncode != 0 or result.stderr:
        stderr = bytes(result.stderr)
        prefix = stderr[:_HELPER_STDERR_PREFIX_LIMIT_BYTES]
        raise ProductionNativeNodeLifecycleError(
            "sensor lifecycle helper failed: "
            f"returncode={result.returncode} "
            f"stderr_size={len(stderr)} "
            f"stderr_sha256={hashlib.sha256(stderr).hexdigest()} "
            f"stderr_prefix_base64={base64.b64encode(prefix).decode('ascii')} "
            "stderr_truncated="
            f"{'true' if len(prefix) != len(stderr) else 'false'}"
        )
    return result.stdout


@dataclass(frozen=True)
class ProductionNativeNodeLifecycle:
    """Invoke one immutable sensor adapter; no workload command is accepted."""

    helper: Path
    helper_sha256: str
    profile: Path
    profile_sha256: str
    trusted_uid: int = 0
    verifier: Verifier = _verify
    runner: Runner = _run

    def __post_init__(self) -> None:
        if (
            not isinstance(self.helper, Path)
            or not self.helper.is_absolute()
            or self.helper == Path("/")
            or ".." in self.helper.parts
            or not isinstance(self.helper_sha256, str)
            or _SHA256.fullmatch(self.helper_sha256) is None
            or not isinstance(self.profile, Path)
            or not self.profile.is_absolute()
            or self.profile == Path("/")
            or ".." in self.profile.parts
            or not isinstance(self.profile_sha256, str)
            or _SHA256.fullmatch(self.profile_sha256) is None
            or isinstance(self.trusted_uid, bool)
            or not isinstance(self.trusted_uid, int)
            or self.trusted_uid < 0
            or not callable(self.verifier)
            or not callable(self.runner)
            or not self.verifier(self.helper, self.helper_sha256)
        ):
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle helper is unavailable or unsafe"
            )

    def evidence_roots(self) -> tuple[Path, Path]:
        """Load only the two pinned roots needed for terminal transfer."""

        descriptor = -1
        try:
            descriptor = os.open(
                self.profile,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != self.trusted_uid
                or not 0 < before.st_size <= 1024 * 1024
                or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            ):
                raise OSError("unsafe")
            payload = os.read(descriptor, 1024 * 1024 + 1)
            after = os.fstat(descriptor)
        except OSError as exc:
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle profile is unavailable or unsafe"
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
        if (
            identity(before) != identity(after)
            or len(payload) != before.st_size
            or hashlib.sha256(payload).hexdigest() != self.profile_sha256
        ):
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle profile digest disagrees"
            )
        try:
            document = json.loads(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle profile is invalid"
            ) from exc
        if (
            not isinstance(document, dict)
            or (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
            != payload
        ):
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle profile is invalid"
            )
        roots = []
        for field in ("coordination_root", "seal_root"):
            value = document.get(field)
            path = Path(value) if isinstance(value, str) else Path()
            if not path.is_absolute() or path == Path("/") or ".." in path.parts:
                raise ProductionNativeNodeLifecycleError(
                    "sensor lifecycle profile is invalid"
                )
            roots.append(path)
        return roots[0], roots[1]

    def recoverable_steps(self, *, run_id: str, job_id: int) -> tuple[int, ...]:
        """Recover exact local step identities after a resident-service restart."""

        if (
            not isinstance(run_id, str)
            or not run_id
            or isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
        ):
            raise ProductionNativeNodeLifecycleError(
                "recovery selector is invalid"
            )
        coordination_root, _seal_root = self.evidence_roots()
        job_root = coordination_root / f"job_{job_id}"
        try:
            job_metadata = job_root.lstat()
            if (
                stat.S_ISLNK(job_metadata.st_mode)
                or not stat.S_ISDIR(job_metadata.st_mode)
                or job_metadata.st_uid != self.trusted_uid
                or job_metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            ):
                raise OSError("unsafe job root")
            candidates = tuple(job_root.iterdir())
        except OSError as exc:
            raise ProductionNativeNodeLifecycleError(
                "recoverable job evidence is unavailable or unsafe"
            ) from exc
        steps: list[int] = []
        for directory in candidates:
            if not directory.name.startswith("step_"):
                continue
            text = directory.name.removeprefix("step_")
            try:
                step_number = int(text)
            except ValueError as exc:
                raise ProductionNativeNodeLifecycleError(
                    "recoverable step identity is invalid"
                ) from exc
            if step_number < 0 or str(step_number) != text:
                raise ProductionNativeNodeLifecycleError(
                    "recoverable step identity is invalid"
                )
            try:
                metadata = directory.lstat()
            except OSError as exc:
                raise ProductionNativeNodeLifecycleError(
                    "recoverable step evidence is unavailable"
                ) from exc
            if (
                stat.S_ISLNK(metadata.st_mode)
                or not stat.S_ISDIR(metadata.st_mode)
                or metadata.st_uid != self.trusted_uid
                or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            ):
                raise ProductionNativeNodeLifecycleError(
                    "recoverable step evidence is unsafe"
                )
            configuration, _configuration_sha256 = (
                load_and_hash_production_distributed_node_service_configuration(
                    path=directory / "node-service.json",
                    trusted_uid=self.trusted_uid,
                )
            )
            if (
                configuration.run_id != run_id
                or configuration.job_id != job_id
                or configuration.step_number != step_number
                or configuration.node_name != os.uname().nodename
            ):
                raise ProductionNativeNodeLifecycleError(
                    "recoverable step configuration disagrees"
                )
            steps.append(step_number)
        return tuple(sorted(steps))

    @staticmethod
    def _positive(value: int, field: str, *, zero: bool = False) -> str:
        minimum = 0 if zero else 1
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ProductionNativeNodeLifecycleError(f"{field} is invalid")
        return str(value)

    def _document(self, arguments: tuple[str, ...]) -> dict[str, object]:
        try:
            payload = self.runner(arguments)
            document = json.loads(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle response is invalid"
            ) from exc
        if (
            not isinstance(document, dict)
            or document.get("verification") != "pass"
            or (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
            != payload
        ):
            raise ProductionNativeNodeLifecycleError(
                "sensor lifecycle response is invalid"
            )
        return document

    def activate(
        self,
        *,
        job_id: int,
        step_number: int,
        global_task_id: int,
        local_task_id: int,
        task_pid: int,
        run_id: str,
        cluster_name: str,
        request_sha256: str,
        allocated_nodes: tuple[str, ...],
        expected_task_count: int,
        plan_created_at_utc: str,
        workload_image_sha256: str | None = None,
        workload_command_argv_sha256: str | None = None,
        workload_command_argv_sha256s: tuple[str, ...] | None = None,
        apptainer_executable_sha256: str | None = None,
        apptainer_executable_sha256s: tuple[str, ...] | None = None,
    ) -> None:
        invocation = (
            workload_image_sha256,
            (
                workload_command_argv_sha256
                if workload_command_argv_sha256s is None
                else workload_command_argv_sha256s
            ),
            (
                apptainer_executable_sha256
                if apptainer_executable_sha256s is None
                else apptainer_executable_sha256s
            ),
        )
        if (
            not isinstance(run_id, str)
            or not run_id
            or not isinstance(cluster_name, str)
            or not cluster_name
            or not isinstance(request_sha256, str)
            or _SHA256.fullmatch(request_sha256) is None
            or not isinstance(allocated_nodes, tuple)
            or len(allocated_nodes) < 2
            or allocated_nodes != tuple(sorted(set(allocated_nodes)))
            or any(not isinstance(node, str) or not node for node in allocated_nodes)
            or isinstance(expected_task_count, bool)
            or not isinstance(expected_task_count, int)
            or expected_task_count < len(allocated_nodes)
            or expected_task_count % len(allocated_nodes) != 0
            or not isinstance(plan_created_at_utc, str)
            or not plan_created_at_utc.endswith("Z")
            or (
                any(value is not None for value in invocation)
                and any(
                    not (
                        isinstance(value, str) and _SHA256.fullmatch(value) is not None
                        or isinstance(value, tuple) and value
                        and value == tuple(sorted(set(value)))
                        and all(_SHA256.fullmatch(item) is not None for item in value)
                    )
                    for value in invocation
                )
            )
        ):
            raise ProductionNativeNodeLifecycleError(
                "sensor activation allocation identity is invalid"
            )
        invocation_arguments = (
            (
                "--workload-image-sha256", workload_image_sha256,
                *(
                    ("--workload-command-argv-sha256", workload_command_argv_sha256)
                    if isinstance(workload_command_argv_sha256, str)
                    else tuple(
                        value
                        for digest in (workload_command_argv_sha256s or ())
                        for value in ("--workload-command-argv-sha256", digest)
                    )
                ),
                *(
                    ("--apptainer-executable-sha256", apptainer_executable_sha256)
                    if isinstance(apptainer_executable_sha256, str)
                    else tuple(
                        value
                        for digest in (apptainer_executable_sha256s or ())
                        for value in ("--apptainer-executable-sha256", digest)
                    )
                ),
            )
            if all(value is not None for value in invocation)
            else ()
        )
        document = self._document(
            (
                str(self.helper),
                "activate",
                "--profile", str(self.profile),
                "--profile-sha256", self.profile_sha256,
                "--job-id", self._positive(job_id, "job_id"),
                "--step-number", self._positive(step_number, "step_number", zero=True),
                "--global-task-id", self._positive(global_task_id, "global_task_id", zero=True),
                "--local-task-id", self._positive(local_task_id, "local_task_id", zero=True),
                "--task-pid", self._positive(task_pid, "task_pid"),
                "--run-id", run_id,
                "--cluster-name", cluster_name,
                "--request-sha256", request_sha256,
                "--expected-task-count", self._positive(
                    expected_task_count, "expected_task_count"
                ),
                "--plan-created-at-utc", plan_created_at_utc,
                *invocation_arguments,
                *tuple(
                    value
                    for node in allocated_nodes
                    for value in ("--allocated-node", node)
                ),
            )
        )
        if document != {
            "disposition": "ready",
            "job_id": job_id,
            "step_number": step_number,
            "verification": "pass",
        }:
            raise ProductionNativeNodeLifecycleError(
                "sensor activation did not become ready"
            )

    def finalize(
        self, *, job_id: int, step_number: int
    ) -> ProductionNodeCaptureTerminal:
        document = self._document(
            (
                str(self.helper),
                "finalize",
                "--profile", str(self.profile),
                "--profile-sha256", self.profile_sha256,
                "--job-id", self._positive(job_id, "job_id"),
                "--step-number", self._positive(step_number, "step_number", zero=True),
            )
        )
        terminal_document = document.get("terminal")
        try:
            terminal_payload = (
                json.dumps(
                    terminal_document,
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            ).encode("utf-8")
            terminal = decode_production_distributed_capture_record(
                terminal_payload
            )
        except (
            TypeError,
            ValueError,
            ProductionDistributedCaptureDecodeError,
        ) as exc:
            raise ProductionNativeNodeLifecycleError(
                "sensor terminal is invalid"
            ) from exc
        if document != {
            "disposition": "terminal",
            "job_id": job_id,
            "step_number": step_number,
            "terminal": terminal_document,
            "verification": "pass",
        } or not isinstance(terminal, ProductionNodeCaptureTerminal) or (
            terminal.job_id != job_id
        ):
            raise ProductionNativeNodeLifecycleError(
                "sensor terminal is invalid"
            )
        return terminal

    def register_rank(
        self,
        *,
        job_id: int,
        step_number: int,
        local_task_id: int,
        task_pid: int,
    ) -> None:
        """Publish one later local rank's strong process identity."""

        document = self._document(
            (
                str(self.helper),
                "register-rank",
                "--profile", str(self.profile),
                "--profile-sha256", self.profile_sha256,
                "--job-id", self._positive(job_id, "job_id"),
                "--step-number", self._positive(
                    step_number, "step_number", zero=True
                ),
                "--local-task-id", self._positive(
                    local_task_id, "local_task_id", zero=True
                ),
                "--task-pid", self._positive(task_pid, "task_pid"),
            )
        )
        if document != {
            "disposition": "rank-retained",
            "job_id": job_id,
            "local_task_id": local_task_id,
            "step_number": step_number,
            "verification": "pass",
        }:
            raise ProductionNativeNodeLifecycleError(
                "rank identity was not retained"
            )

    def load_terminal(
        self, *, job_id: int, step_number: int
    ) -> ProductionNodeCaptureTerminal:
        """Recover an already sealed terminal after a resident-service restart."""

        try:
            profile_payload = self.profile.read_bytes()
            if hashlib.sha256(profile_payload).hexdigest() != self.profile_sha256:
                raise ValueError("profile digest")
            profile = json.loads(profile_payload)
            root = Path(profile["coordination_root"])
            node_name = os.uname().nodename
            path = (
                root
                / f"job_{job_id}"
                / f"step_{step_number}"
                / f"capture-terminal.{node_name}.json"
            )
            payload = path.read_bytes()
            value = decode_production_distributed_capture_record(payload)
        except (
            OSError,
            KeyError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
            ProductionDistributedCaptureDecodeError,
        ) as exc:
            raise ProductionNativeNodeLifecycleError(
                "sealed sensor terminal is unavailable"
            ) from exc
        if (
            not isinstance(value, ProductionNodeCaptureTerminal)
            or value.job_id != job_id
            or value.node_name != node_name
        ):
            raise ProductionNativeNodeLifecycleError(
                "sealed sensor terminal is invalid"
            )
        return value
