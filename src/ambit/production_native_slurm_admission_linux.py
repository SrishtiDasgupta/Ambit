"""Pinned Linux/Slurm boundary for the native held-job admission service."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionError,
    ProductionNativeSlurmAdmissionRequest,
    encode_production_native_slurm_admission_request,
)
from .production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    run_attempt_resources_match,
)
from .schemas.network_operation_records import derive_network_address_identity
from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkResolvedAddress,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_HOST_SELECTOR = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9_](?:[A-Za-z0-9_.-]*[A-Za-z0-9_])?$"
)
Runner = Callable[[tuple[str, ...]], bytes]
Verifier = Callable[[Path, str], bool]


def _verify(path: Path, expected_sha256: str) -> bool:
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
    return identity(before) == identity(after) and digest.hexdigest() == expected_sha256


def _run(arguments: tuple[str, ...]) -> bytes:
    try:
        result = subprocess.run(
            arguments,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            env={"LANG": "C", "LC_ALL": "C", "PATH": "/usr/bin:/bin"},
            timeout=15,
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ProductionNativeSlurmAdmissionError(
            "pinned platform command execution failed"
        ) from exc
    if result.returncode != 0 or result.stderr:
        raise ProductionNativeSlurmAdmissionError(
            "pinned platform command execution disagrees"
        )
    return result.stdout


def _slurm_number(value: object, field: str) -> int:
    """Decode one finite explicitly-set Slurm 25.05 numeric wrapper."""

    if (
        not isinstance(value, dict)
        or set(value) != {"set", "infinite", "number"}
        or value.get("set") is not True
        or value.get("infinite") is not False
        or isinstance(value.get("number"), bool)
        or not isinstance(value.get("number"), int)
        or value["number"] < 0
    ):
        raise ValueError(field)
    return value["number"]


@dataclass(frozen=True)
class ProductionNativeSlurmAdmissionLinuxSystem:
    """Exact scheduler observer/releaser used by the resident root service."""

    scontrol: Path
    scontrol_sha256: str
    address_resolver: Path
    address_resolver_sha256: str
    runner: Runner = _run
    verifier: Verifier = _verify

    def __post_init__(self) -> None:
        if (
            not isinstance(self.scontrol, Path)
            or not self.scontrol.is_absolute()
            or self.scontrol == Path("/")
            or ".." in self.scontrol.parts
            or not isinstance(self.scontrol_sha256, str)
            or _DIGEST.fullmatch(self.scontrol_sha256) is None
            or not isinstance(self.address_resolver, Path)
            or not self.address_resolver.is_absolute()
            or self.address_resolver == Path("/")
            or ".." in self.address_resolver.parts
            or not isinstance(self.address_resolver_sha256, str)
            or _DIGEST.fullmatch(self.address_resolver_sha256) is None
            or not callable(self.runner)
            or not callable(self.verifier)
            or not self.verifier(self.scontrol, self.scontrol_sha256)
            or not self.verifier(
                self.address_resolver, self.address_resolver_sha256
            )
        ):
            raise ProductionNativeSlurmAdmissionError(
                "pinned scontrol or address resolver is unavailable or unsafe"
            )

    def inspect_job(self, job_id: int) -> bytes:
        if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
            raise ProductionNativeSlurmAdmissionError("job_id is invalid")
        return self.runner(
            (str(self.scontrol), "show", "job", str(job_id), "--json")
        )

    def release_job(self, job_id: int) -> None:
        if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
            raise ProductionNativeSlurmAdmissionError("job_id is invalid")
        output = self.runner((str(self.scontrol), "release", str(job_id)))
        if output not in (b"", b"\n"):
            raise ProductionNativeSlurmAdmissionError(
                "scontrol release emitted unexpected output"
            )

    def mark_job_admitted(self, job_id: int, marker: str) -> None:
        if (
            isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
            or not isinstance(marker, str)
            or not marker.startswith("ambit-admission-v01:")
            or len(marker) > 512
            or any(character.isspace() for character in marker)
        ):
            raise ProductionNativeSlurmAdmissionError(
                "scheduler admission marker is invalid"
            )
        output = self.runner(
            (
                str(self.scontrol),
                "update",
                f"JobId={job_id}",
                f"AdminComment={marker}",
            )
        )
        if output not in (b"", b"\n"):
            raise ProductionNativeSlurmAdmissionError(
                "scontrol admission marker emitted unexpected output"
            )

    def reconcile_job(self, job_id: int, marker: str) -> str:
        """Classify an exact durable admission after a service interruption."""

        if (
            isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
            or not isinstance(marker, str)
            or not marker.startswith("ambit-admission-v01:")
        ):
            raise ProductionNativeSlurmAdmissionError(
                "scheduler reconciliation identity is invalid"
            )
        try:
            document = json.loads(self.inspect_job(job_id))
            jobs = document["jobs"]
            if document.get("errors") != [] or len(jobs) != 1:
                raise ValueError("job set")
            job = jobs[0]
            states = job["job_state"]
            reason = job.get("state_reason")
            comment = job.get("admin_comment")
            if (
                job.get("job_id") != job_id
                or not isinstance(states, list)
                or len(states) != 1
                or comment not in (None, "", marker)
            ):
                raise ValueError("identity")
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeSlurmAdmissionError(
                "scheduler reconciliation observation is invalid"
            ) from exc
        state = states[0]
        if state == "PENDING" and reason == "JobHeldUser":
            return "held-marked" if comment == marker else "held-unmarked"
        if comment == marker and state in {
            "PENDING",
            "CONFIGURING",
            "RUNNING",
            "COMPLETING",
            "COMPLETED",
        }:
            return "released"
        raise ProductionNativeSlurmAdmissionError(
            "scheduler reconciliation state is unsafe"
        )

    def allocated_nodes(
        self, request: ProductionNativeSlurmAdmissionRequest, marker: str
    ) -> tuple[str, ...]:
        """Observe the running job and expand only Slurm's selected node list."""

        request_sha256 = hashlib.sha256(
            encode_production_native_slurm_admission_request(request)
        ).hexdigest() if isinstance(request, ProductionNativeSlurmAdmissionRequest) else ""
        if (
            not isinstance(request, ProductionNativeSlurmAdmissionRequest)
            or marker
            != f"ambit-admission-v01:{request_sha256}:{request.run_id}"
        ):
            raise ProductionNativeSlurmAdmissionError(
                "allocation observation identity is invalid"
            )
        try:
            document = json.loads(self.inspect_job(request.job_id))
            jobs = document["jobs"]
            if (
                document.get("errors") != []
                or not isinstance(jobs, list)
                or len(jobs) != 1
            ):
                raise ValueError("job set")
            job = jobs[0]
            nodelist = job["nodes"]
            node_count = _slurm_number(job.get("node_count"), "node_count")
            tasks = _slurm_number(job.get("tasks"), "tasks")
            cpus_per_task = _slurm_number(
                job.get("cpus_per_task"), "cpus_per_task"
            )
            agreed = (
                job.get("cluster") == request.cluster_name
                and job.get("job_id") == request.job_id
                and job.get("job_state") in (["RUNNING"], ["COMPLETING"])
                and job.get("admin_comment") == marker
                and job.get("required_nodes") == ""
                and node_count == request.nodes
                and tasks == request.mpi_ranks
                and cpus_per_task == request.cpus_per_task
                and isinstance(nodelist, str)
                and bool(nodelist)
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeSlurmAdmissionError(
                "running scheduler allocation is invalid"
            ) from exc
        if not agreed:
            raise ProductionNativeSlurmAdmissionError(
                "running scheduler allocation disagrees with admission"
            )
        output = self.runner(
            (str(self.scontrol), "show", "hostnames", nodelist)
        )
        try:
            nodes = tuple(
                line.decode("ascii") for line in output.splitlines() if line
            )
        except UnicodeDecodeError as exc:
            raise ProductionNativeSlurmAdmissionError(
                "allocated node list is invalid"
            ) from exc
        if (
            len(nodes) != request.nodes
            or len(set(nodes)) != len(nodes)
            or any(
                not node or any(character.isspace() for character in node)
                for node in nodes
            )
        ):
            raise ProductionNativeSlurmAdmissionError(
                "allocated node list is incomplete"
            )
        return tuple(sorted(nodes))

    def allocated_node_address_binding(
        self, nodes: tuple[str, ...]
    ) -> tuple[
        tuple[tuple[str, str], ...],
        tuple[tuple[str, str], ...],
        tuple[tuple[str, str], ...],
    ]:
        """Bind Slurm selectors to exact canonical IP identities pre-execution."""

        if (
            not isinstance(nodes, tuple)
            or not nodes
            or nodes != tuple(sorted(set(nodes)))
            or any(
                not isinstance(node, str)
                or not node
                or any(character.isspace() for character in node)
                for node in nodes
            )
        ):
            raise ProductionNativeSlurmAdmissionError(
                "allocated node address request is invalid"
            )
        result: list[tuple[str, str]] = []
        selectors: list[tuple[str, str]] = []
        values: list[tuple[str, str]] = []
        for node in nodes:
            payload = self.runner(
                (str(self.scontrol), "show", "node", node, "--oneliner")
            )
            try:
                text = payload.decode("ascii").strip()
                fields: dict[str, str] = {}
                for token in text.split():
                    if "=" not in token:
                        continue
                    key, value = token.split("=", 1)
                    if key in fields:
                        raise ValueError("duplicate field")
                    fields[key] = value
                if fields.get("NodeName") != node:
                    raise ValueError("node identity")
                selector = fields["NodeAddr"]
                if not selector or any(character.isspace() for character in selector):
                    raise ValueError("node address selector")
                try:
                    parsed_addresses = (ipaddress.ip_address(selector),)
                except ValueError:
                    if _HOST_SELECTOR.fullmatch(selector) is None:
                        raise ValueError("node address selector")
                    resolved = self.runner(
                        (str(self.address_resolver), "ahosts", selector)
                    )
                    parsed_addresses = tuple(
                        sorted(
                            {
                                ipaddress.ip_address(line.split()[0])
                                for line in resolved.decode("ascii").splitlines()
                                if line.split()
                            },
                            key=lambda value: (value.version, value.packed),
                        )
                    )
                if (
                    len(parsed_addresses) != 1
                    or parsed_addresses[0].is_unspecified
                    or parsed_addresses[0].is_multicast
                    or parsed_addresses[0].is_loopback
                ):
                    raise ValueError("node address")
                parsed = parsed_addresses[0]
            except (KeyError, UnicodeDecodeError, ValueError) as exc:
                raise ProductionNativeSlurmAdmissionError(
                    "scheduler node address is invalid"
                ) from exc
            family = (
                NetworkAddressFamily.IPV4
                if isinstance(parsed, ipaddress.IPv4Address)
                else NetworkAddressFamily.IPV6
            )
            identity = derive_network_address_identity(
                NetworkResolvedAddress(family, str(parsed).encode("ascii"))
            )
            result.append((node, identity))
            selectors.append((node, selector))
            values.append((node, str(parsed)))
        if len({identity for _, identity in result}) != len(nodes):
            raise ProductionNativeSlurmAdmissionError(
                "scheduler node addresses are not unique"
            )
        return tuple(result), tuple(selectors), tuple(values)

    def allocated_node_addresses(
        self, nodes: tuple[str, ...]
    ) -> tuple[tuple[str, str], ...]:
        """Compatibility accessor for the canonical identity projection."""

        return self.allocated_node_address_binding(nodes)[0]

    def observe_allocation(
        self,
        *,
        plan: ProductionNativeRunPlan,
        attempt: ProductionNativeRunAttempt,
        job_id: int,
        step_number: int,
    ) -> ProductionNativeRunBinding:
        """Observe an ordinary running job selected by a frozen run plan."""

        if (
            not isinstance(plan, ProductionNativeRunPlan)
            or not isinstance(attempt, ProductionNativeRunAttempt)
            or attempt not in plan.attempts
            or isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
            or isinstance(step_number, bool)
            or not isinstance(step_number, int)
            or step_number < 0
        ):
            raise ProductionNativeSlurmAdmissionError(
                "run allocation observation identity is invalid"
            )
        try:
            document = json.loads(self.inspect_job(job_id))
            jobs = document["jobs"]
            if (
                document.get("errors") != []
                or not isinstance(jobs, list)
                or len(jobs) != 1
            ):
                raise ValueError("job set")
            job = jobs[0]
            nodelist = job["nodes"]
            node_count = _slurm_number(job.get("node_count"), "node_count")
            tasks = _slurm_number(job.get("tasks"), "tasks")
            cpus_per_task = _slurm_number(
                job.get("cpus_per_task"), "cpus_per_task"
            )
            memory_per_node = _slurm_number(
                job.get("memory_per_node"), "memory_per_node"
            )
            time_limit_minutes = _slurm_number(
                job.get("time_limit"), "time_limit"
            )
            agreed = (
                job.get("cluster") == plan.cluster_name
                and job.get("job_id") == job_id
                and job.get("job_state") in (["CONFIGURING"], ["RUNNING"])
                and job.get("user_id") == plan.execution_uid
                and job.get("required_nodes") == ""
                and run_attempt_resources_match(
                    plan, attempt, nodes=node_count, mpi_ranks=tasks,
                    cpus_per_task=cpus_per_task, memory_mib=memory_per_node * node_count,
                    time_limit_seconds=time_limit_minutes * 60,
                )
                and isinstance(nodelist, str)
                and bool(nodelist)
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeSlurmAdmissionError(
                "ordinary scheduler allocation is invalid"
            ) from exc
        if not agreed:
            raise ProductionNativeSlurmAdmissionError(
                "ordinary scheduler allocation disagrees with run plan"
            )
        output = self.runner(
            (str(self.scontrol), "show", "hostnames", nodelist)
        )
        try:
            nodes = tuple(
                line.decode("ascii") for line in output.splitlines() if line
            )
        except UnicodeDecodeError as exc:
            raise ProductionNativeSlurmAdmissionError(
                "ordinary allocated node list is invalid"
            ) from exc
        if (
            len(nodes) != node_count
            or len(set(nodes)) != len(nodes)
            or any(
                not node or any(character.isspace() for character in node)
                for node in nodes
            )
        ):
            raise ProductionNativeSlurmAdmissionError(
                "ordinary allocated node list is incomplete"
            )
        ordered_nodes = tuple(sorted(nodes))
        addresses, selectors, values = self.allocated_node_address_binding(
            ordered_nodes
        )
        return ProductionNativeRunBinding(
            schema_version=PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
            run_id=plan.run_id,
            attempt_ordinal=attempt.ordinal,
            cluster_name=plan.cluster_name,
            job_id=job_id,
            step_number=step_number,
            execution_uid=plan.execution_uid,
            allocated_nodes=ordered_nodes,
            expected_task_count=tasks,
            allocated_node_addresses=addresses,
            allocated_node_address_selectors=selectors,
            allocated_node_address_values=values,
            address_resolver_sha256=self.address_resolver_sha256,
        )
