"""Write-once run plans and Slurm identity bindings for native measurement."""

from __future__ import annotations

import json
import hashlib
import ipaddress
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .schemas.network_operation_records import derive_network_address_identity
from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkResolvedAddress,
)


PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01 = "ambit.production-native-run-plan/v0.1"
PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V02 = "ambit.production-native-run-plan/v0.2"
PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03 = "ambit.production-native-run-plan/v0.3"
PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04 = "ambit.production-native-run-plan/v0.4"
PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05 = "ambit.production-native-run-plan/v0.5"
PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06 = "ambit.production-native-run-plan/v0.6"
PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07 = "ambit.production-native-run-plan/v0.7"
PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V01 = (
    "ambit.production-native-run-binding/v0.1"
)
PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02 = (
    "ambit.production-native-run-binding/v0.2"
)
PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03 = (
    "ambit.production-native-run-binding/v0.3"
)
_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9_.:-]+$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_RECORD_BYTES = 1024 * 1024


class ProductionNativeRunRegistryError(RuntimeError):
    """Raised when a run selector cannot be trusted or bound exactly once."""


def _utc(value: datetime, field: str) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ProductionNativeRunRegistryError(f"{field} is invalid")
    normalized = value.astimezone(timezone.utc)
    return normalized.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_utc(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProductionNativeRunRegistryError(f"{field} is invalid")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ProductionNativeRunRegistryError(f"{field} is invalid") from exc
    if _utc(parsed, field) != value:
        raise ProductionNativeRunRegistryError(f"{field} is invalid")
    return parsed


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


@dataclass(frozen=True)
class ProductionNativeRunAttempt:
    ordinal: int
    nodes: int
    mpi_ranks: int
    cpus_per_task: int
    memory_mib: int
    time_limit_seconds: int
    max_workload_steps: int = 1

    def __post_init__(self) -> None:
        values = (
            self.ordinal,
            self.nodes,
            self.mpi_ranks,
            self.cpus_per_task,
            self.memory_mib,
            self.time_limit_seconds,
            self.max_workload_steps,
        )
        if (
            any(isinstance(value, bool) or not isinstance(value, int) for value in values)
            or self.ordinal < 1
            or self.nodes < 1
            or self.mpi_ranks < self.nodes
            or self.mpi_ranks % self.nodes != 0
            or self.cpus_per_task < 1
            or self.memory_mib < 1
            or self.time_limit_seconds < 60
            or self.time_limit_seconds % 60 != 0
            or self.max_workload_steps < 1
            or self.max_workload_steps > 1024
        ):
            raise ProductionNativeRunRegistryError("run attempt is invalid")


@dataclass(frozen=True)
class ProductionNativeRunPlan:
    run_id: str
    cluster_name: str
    execution_uid: int
    task_id: str
    task_contract_sha256: str
    created_at_utc: datetime
    expires_at_utc: datetime
    attempts: tuple[ProductionNativeRunAttempt, ...]
    task_authority_contract_sha256: str | None = None
    workload_image_sha256: str | None = None
    workload_command_argv_sha256: str | None = None
    workload_command_argv_sha256s: tuple[str, ...] | None = None
    apptainer_executable_sha256: str | None = None
    apptainer_executable_sha256s: tuple[str, ...] | None = None
    schema_version: str = PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V02

    def __post_init__(self) -> None:
        if (
            self.schema_version not in {
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V02,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
            }
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or not isinstance(self.cluster_name, str)
            or _NAME.fullmatch(self.cluster_name) is None
            or isinstance(self.execution_uid, bool)
            or not isinstance(self.execution_uid, int)
            or self.execution_uid < 0
            or not isinstance(self.task_id, str)
            or _NAME.fullmatch(self.task_id) is None
            or _SHA256.fullmatch(self.task_contract_sha256) is None
            or (
                self.schema_version in {
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
                }
                and (
                    not isinstance(self.task_authority_contract_sha256, str)
                    or _SHA256.fullmatch(self.task_authority_contract_sha256) is None
                )
            )
            or (
                self.schema_version not in {
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
                }
                and self.task_authority_contract_sha256 is not None
            )
            or (
                self.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04
                and any(
                    not isinstance(value, str) or _SHA256.fullmatch(value) is None
                    for value in (
                        self.workload_image_sha256,
                        self.workload_command_argv_sha256,
                        self.apptainer_executable_sha256,
                    )
                )
            )
            or (
                self.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05
                and (
                    not isinstance(self.workload_image_sha256, str)
                    or _SHA256.fullmatch(self.workload_image_sha256) is None
                    or not isinstance(self.workload_command_argv_sha256, str)
                    or _SHA256.fullmatch(self.workload_command_argv_sha256) is None
                    or self.apptainer_executable_sha256 is not None
                    or not isinstance(self.apptainer_executable_sha256s, tuple)
                    or not self.apptainer_executable_sha256s
                    or self.apptainer_executable_sha256s
                    != tuple(sorted(set(self.apptainer_executable_sha256s)))
                    or any(
                        not isinstance(value, str)
                        or _SHA256.fullmatch(value) is None
                        for value in self.apptainer_executable_sha256s
                    )
                )
            )
            or (
                self.schema_version in {
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
                }
                and (
                    not isinstance(self.workload_image_sha256, str)
                    or _SHA256.fullmatch(self.workload_image_sha256) is None
                    or self.workload_command_argv_sha256 is not None
                    or not isinstance(self.workload_command_argv_sha256s, tuple)
                    or not self.workload_command_argv_sha256s
                    or self.workload_command_argv_sha256s
                    != tuple(sorted(set(self.workload_command_argv_sha256s)))
                    or any(
                        not isinstance(value, str)
                        or _SHA256.fullmatch(value) is None
                        for value in self.workload_command_argv_sha256s
                    )
                    or self.apptainer_executable_sha256 is not None
                    or not isinstance(self.apptainer_executable_sha256s, tuple)
                    or not self.apptainer_executable_sha256s
                    or self.apptainer_executable_sha256s
                    != tuple(sorted(set(self.apptainer_executable_sha256s)))
                    or any(
                        not isinstance(value, str)
                        or _SHA256.fullmatch(value) is None
                        for value in self.apptainer_executable_sha256s
                    )
                )
            )
            or (
                self.schema_version not in {
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
                    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
                }
                and any(
                    value is not None
                    for value in (
                        self.workload_image_sha256,
                        self.workload_command_argv_sha256,
                        self.workload_command_argv_sha256s,
                        self.apptainer_executable_sha256,
                        self.apptainer_executable_sha256s,
                    )
                )
            )
            or (
                self.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04
                and (
                    self.workload_command_argv_sha256s is not None
                    or self.apptainer_executable_sha256s is not None
                )
            )
            or (
                self.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05
                and self.workload_command_argv_sha256s is not None
            )
            or not isinstance(self.attempts, tuple)
            or not self.attempts
            or any(not isinstance(item, ProductionNativeRunAttempt) for item in self.attempts)
            or tuple(item.ordinal for item in self.attempts)
            != tuple(range(1, len(self.attempts) + 1))
            or (
                self.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01
                and any(item.max_workload_steps != 1 for item in self.attempts)
            )
        ):
            raise ProductionNativeRunRegistryError("run plan is invalid")
        if (
            self.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07
            and any(item.nodes < 2 or item.memory_mib % item.nodes != 0 for item in self.attempts)
        ):
            raise ProductionNativeRunRegistryError(
                "envelope requires multiple nodes and integral memory per node"
            )
        created = _utc(self.created_at_utc, "created time")
        expires = _utc(self.expires_at_utc, "expiry time")
        if expires <= created:
            raise ProductionNativeRunRegistryError("run plan expiry is invalid")


@dataclass(frozen=True)
class ProductionNativeRunBinding:
    run_id: str
    attempt_ordinal: int
    cluster_name: str
    job_id: int
    step_number: int
    execution_uid: int
    allocated_nodes: tuple[str, ...]
    expected_task_count: int
    allocated_node_addresses: tuple[tuple[str, str], ...] = ()
    allocated_node_address_selectors: tuple[tuple[str, str], ...] = ()
    allocated_node_address_values: tuple[tuple[str, str], ...] = ()
    address_resolver_sha256: str | None = None
    schema_version: str = PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V01

    def __post_init__(self) -> None:
        if (
            self.schema_version not in {
                PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V01,
                PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02,
                PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
            }
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or isinstance(self.attempt_ordinal, bool)
            or not isinstance(self.attempt_ordinal, int)
            or self.attempt_ordinal < 1
            or not isinstance(self.cluster_name, str)
            or _NAME.fullmatch(self.cluster_name) is None
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
            or isinstance(self.execution_uid, bool)
            or not isinstance(self.execution_uid, int)
            or self.execution_uid < 0
            or not isinstance(self.allocated_nodes, tuple)
            or not self.allocated_nodes
            or len(set(self.allocated_nodes)) != len(self.allocated_nodes)
            or any(
                not isinstance(node, str) or _NAME.fullmatch(node) is None
                for node in self.allocated_nodes
            )
            or isinstance(self.expected_task_count, bool)
            or not isinstance(self.expected_task_count, int)
            or self.expected_task_count < 1
        ):
            raise ProductionNativeRunRegistryError("run binding is invalid")
        if self.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V01:
            if (
                self.allocated_node_addresses
                or self.allocated_node_address_selectors
                or self.allocated_node_address_values
                or self.address_resolver_sha256 is not None
            ):
                raise ProductionNativeRunRegistryError("run binding is invalid")
        elif (
            not isinstance(self.allocated_node_addresses, tuple)
            or not self.allocated_node_addresses
            or len(self.allocated_node_addresses) != len(self.allocated_nodes)
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or item[0] not in self.allocated_nodes
                or not isinstance(item[1], str)
                or re.fullmatch(r"network-address-sha256:[0-9a-f]{64}", item[1])
                is None
                for item in self.allocated_node_addresses
            )
        ):
            raise ProductionNativeRunRegistryError("run binding is invalid")
        elif (
            self.allocated_node_addresses
            != tuple(sorted(set(self.allocated_node_addresses)))
            or {item[0] for item in self.allocated_node_addresses}
            != set(self.allocated_nodes)
        ):
            raise ProductionNativeRunRegistryError("run binding is invalid")
        if self.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02:
            if (
                self.allocated_node_address_selectors
                or self.allocated_node_address_values
                or self.address_resolver_sha256 is not None
            ):
                raise ProductionNativeRunRegistryError("run binding is invalid")
        elif self.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03:
            if (
                not isinstance(self.allocated_node_address_selectors, tuple)
                or not self.allocated_node_address_selectors
                or len(self.allocated_node_address_selectors)
                != len(self.allocated_nodes)
                or any(
                    not isinstance(item, tuple)
                    or len(item) != 2
                    or item[0] not in self.allocated_nodes
                    or not isinstance(item[1], str)
                    or not item[1]
                    or any(character.isspace() for character in item[1])
                    for item in self.allocated_node_address_selectors
                )
                or self.allocated_node_address_selectors
                != tuple(sorted(set(self.allocated_node_address_selectors)))
                or {item[0] for item in self.allocated_node_address_selectors}
                != set(self.allocated_nodes)
                or not isinstance(self.allocated_node_address_values, tuple)
                or not self.allocated_node_address_values
                or len(self.allocated_node_address_values)
                != len(self.allocated_nodes)
                or any(
                    not isinstance(item, tuple)
                    or len(item) != 2
                    or item[0] not in self.allocated_nodes
                    or not isinstance(item[1], str)
                    for item in self.allocated_node_address_values
                )
                or self.allocated_node_address_values
                != tuple(sorted(set(self.allocated_node_address_values)))
                or {item[0] for item in self.allocated_node_address_values}
                != set(self.allocated_nodes)
                or len({item[1] for item in self.allocated_node_address_values})
                != len(self.allocated_nodes)
                or len({item[1] for item in self.allocated_node_addresses})
                != len(self.allocated_nodes)
                or not isinstance(self.address_resolver_sha256, str)
                or _SHA256.fullmatch(self.address_resolver_sha256) is None
            ):
                raise ProductionNativeRunRegistryError("run binding is invalid")
            address_identities = dict(self.allocated_node_addresses)
            try:
                for node, address in self.allocated_node_address_values:
                    parsed = ipaddress.ip_address(address)
                    if str(parsed) != address:
                        raise ValueError("noncanonical")
                    family = (
                        NetworkAddressFamily.IPV4
                        if isinstance(parsed, ipaddress.IPv4Address)
                        else NetworkAddressFamily.IPV6
                    )
                    if address_identities[node] != derive_network_address_identity(
                        NetworkResolvedAddress(family, address.encode("ascii"))
                    ):
                        raise ValueError("identity")
            except (KeyError, UnicodeEncodeError, ValueError) as exc:
                raise ProductionNativeRunRegistryError(
                    "run binding is invalid"
                ) from exc


def encode_production_native_run_plan(value: ProductionNativeRunPlan) -> bytes:
    if not isinstance(value, ProductionNativeRunPlan):
        raise ProductionNativeRunRegistryError("run plan is invalid")
    attempts = []
    for item in value.attempts:
        attempt = {
            "ordinal": item.ordinal,
            "nodes": item.nodes,
            "mpi_ranks": item.mpi_ranks,
            "cpus_per_task": item.cpus_per_task,
            "memory_mib": item.memory_mib,
            "time_limit_seconds": item.time_limit_seconds,
        }
        if value.schema_version in {
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V02,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
        }:
            attempt["max_workload_steps"] = item.max_workload_steps
        if value.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07:
            attempt["min_nodes"] = 2
            attempt["max_nodes"] = attempt.pop("nodes")
            attempt["max_mpi_ranks"] = attempt.pop("mpi_ranks")
            attempt["memory_per_node_mib"] = attempt.pop("memory_mib") // item.nodes
        attempts.append(attempt)
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "cluster_name": value.cluster_name,
        "execution_uid": value.execution_uid,
        "task_id": value.task_id,
        "task_contract_sha256": value.task_contract_sha256,
        "created_at_utc": _utc(value.created_at_utc, "created time"),
        "expires_at_utc": _utc(value.expires_at_utc, "expiry time"),
        "attempts": attempts,
    }
    if value.schema_version in {
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    }:
        document["task_authority_contract_sha256"] = (
            value.task_authority_contract_sha256
        )
    if value.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04:
        document.update(
            {
                "workload_image_sha256": value.workload_image_sha256,
                "workload_command_argv_sha256": (
                    value.workload_command_argv_sha256
                ),
                "apptainer_executable_sha256": (
                    value.apptainer_executable_sha256
                ),
            }
        )
    if value.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05:
        document.update(
            {
                "workload_image_sha256": value.workload_image_sha256,
                "workload_command_argv_sha256": value.workload_command_argv_sha256,
                "apptainer_executable_sha256s": list(
                    value.apptainer_executable_sha256s or ()
                ),
            }
        )
    if value.schema_version in {
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06, PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    }:
        document.update(
            {
                "workload_image_sha256": value.workload_image_sha256,
                "workload_command_argv_sha256s": list(
                    value.workload_command_argv_sha256s or ()
                ),
                "apptainer_executable_sha256s": list(
                    value.apptainer_executable_sha256s or ()
                ),
            }
        )
    return _canonical(document)


def _decode_attempt_fields(item: object, schema: str) -> dict[str, object]:
    if not isinstance(item, dict):
        raise ProductionNativeRunRegistryError("run attempt is invalid")
    if schema != PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07:
        return item
    if set(item) != {
        "ordinal", "min_nodes", "max_nodes", "max_mpi_ranks", "cpus_per_task",
        "memory_per_node_mib", "time_limit_seconds", "max_workload_steps",
    }:
        raise ProductionNativeRunRegistryError("envelope attempt fields are invalid")
    if any(type(value) is not int for value in item.values()):
        raise ProductionNativeRunRegistryError("envelope attempt values are invalid")
    if item["min_nodes"] != 2:
        raise ProductionNativeRunRegistryError("unsupported envelope minimum node count")
    return {
        "ordinal": item["ordinal"],
        "nodes": item["max_nodes"],
        "mpi_ranks": item["max_mpi_ranks"],
        "cpus_per_task": item["cpus_per_task"],
        "memory_mib": item["memory_per_node_mib"] * item["max_nodes"],
        "time_limit_seconds": item["time_limit_seconds"],
        "max_workload_steps": item["max_workload_steps"],
    }


def run_attempt_topology_matches(
    plan: ProductionNativeRunPlan, attempt: ProductionNativeRunAttempt,
    *, nodes: int, mpi_ranks: int,
) -> bool:
    """Match actual topology to the explicitly selected plan semantics, never R."""
    if (
        not isinstance(plan, ProductionNativeRunPlan)
        or not isinstance(attempt, ProductionNativeRunAttempt)
        or attempt not in plan.attempts
        or type(nodes) is not int
        or type(mpi_ranks) is not int
        or nodes < 1
        or mpi_ranks < nodes
        or mpi_ranks % nodes != 0
    ):
        return False
    if plan.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07:
        return 2 <= nodes <= attempt.nodes and mpi_ranks <= attempt.mpi_ranks
    return nodes == attempt.nodes and mpi_ranks == attempt.mpi_ranks


def run_attempt_resources_match(
    plan: ProductionNativeRunPlan, attempt: ProductionNativeRunAttempt,
    *, nodes: int, mpi_ranks: int, cpus_per_task: int, memory_mib: int,
    time_limit_seconds: int,
) -> bool:
    """Check scheduler resources; only nodes/ranks vary in a topology envelope."""
    if (
        not run_attempt_topology_matches(plan, attempt, nodes=nodes, mpi_ranks=mpi_ranks)
        or any(type(value) is not int or value < 1
               for value in (cpus_per_task, memory_mib, time_limit_seconds))
    ):
        return False
    expected_memory = (
        attempt.memory_mib // attempt.nodes * nodes
        if plan.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07
        else attempt.memory_mib
    )
    return (
        cpus_per_task == attempt.cpus_per_task
        and memory_mib == expected_memory
        and time_limit_seconds == attempt.time_limit_seconds
    )


def run_binding_matches_plan(
    plan: ProductionNativeRunPlan, binding: ProductionNativeRunBinding,
) -> bool:
    """Check one actual binding against its frozen plan, without claiming coverage."""
    if (not isinstance(plan, ProductionNativeRunPlan)
            or not isinstance(binding, ProductionNativeRunBinding)):
        return False
    attempt = next(
        (item for item in plan.attempts if item.ordinal == binding.attempt_ordinal), None,
    )
    return (
        attempt is not None
        and binding.run_id == plan.run_id
        and binding.cluster_name == plan.cluster_name
        and binding.execution_uid == plan.execution_uid
        and binding.step_number < attempt.max_workload_steps
        and run_attempt_topology_matches(plan, attempt, nodes=len(binding.allocated_nodes),
                                         mpi_ranks=binding.expected_task_count)
    )


def decode_production_native_run_plan(payload: bytes) -> ProductionNativeRunPlan:
    try:
        document = json.loads(payload)
        schema_version = document["schema_version"]
        attempts = tuple(
            ProductionNativeRunAttempt(
                **_decode_attempt_fields(item, schema_version),
                **(
                    {}
                    if "max_workload_steps" in item
                    else {"max_workload_steps": 1}
                ),
            )
            for item in document["attempts"]
        )
        value = ProductionNativeRunPlan(
            schema_version=schema_version,
            run_id=document["run_id"],
            cluster_name=document["cluster_name"],
            execution_uid=document["execution_uid"],
            task_id=document["task_id"],
            task_contract_sha256=document["task_contract_sha256"],
            created_at_utc=_parse_utc(document["created_at_utc"], "created time"),
            expires_at_utc=_parse_utc(document["expires_at_utc"], "expiry time"),
            attempts=attempts,
            task_authority_contract_sha256=document.get(
                "task_authority_contract_sha256"
            ),
            workload_image_sha256=document.get("workload_image_sha256"),
            workload_command_argv_sha256=document.get(
                "workload_command_argv_sha256"
            ),
            workload_command_argv_sha256s=(
                tuple(document["workload_command_argv_sha256s"])
                if "workload_command_argv_sha256s" in document
                else None
            ),
            apptainer_executable_sha256=document.get(
                "apptainer_executable_sha256"
            ),
            apptainer_executable_sha256s=(
                tuple(document["apptainer_executable_sha256s"])
                if "apptainer_executable_sha256s" in document
                else None
            ),
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeRunRegistryError("run plan is invalid") from exc
    if encode_production_native_run_plan(value) != payload:
        raise ProductionNativeRunRegistryError("run plan is noncanonical")
    return value


def encode_production_native_run_binding(value: ProductionNativeRunBinding) -> bytes:
    if not isinstance(value, ProductionNativeRunBinding):
        raise ProductionNativeRunRegistryError("run binding is invalid")
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "attempt_ordinal": value.attempt_ordinal,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_number": value.step_number,
        "execution_uid": value.execution_uid,
        "allocated_nodes": list(value.allocated_nodes),
        "expected_task_count": value.expected_task_count,
    }
    if value.schema_version in {
        PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02,
        PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    }:
        document["allocated_node_addresses"] = [
            {"node_name": node, "canonical_identity": identity}
            for node, identity in value.allocated_node_addresses
        ]
    if value.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03:
        document["allocated_node_address_selectors"] = [
            {"node_name": node, "selector": selector}
            for node, selector in value.allocated_node_address_selectors
        ]
        document["allocated_node_address_values"] = [
            {"node_name": node, "address": address}
            for node, address in value.allocated_node_address_values
        ]
        document["address_resolver_sha256"] = value.address_resolver_sha256
    return _canonical(document)


def decode_production_native_run_binding(payload: bytes) -> ProductionNativeRunBinding:
    try:
        document = json.loads(payload)
        value = ProductionNativeRunBinding(
            schema_version=document["schema_version"],
            run_id=document["run_id"],
            attempt_ordinal=document["attempt_ordinal"],
            cluster_name=document["cluster_name"],
            job_id=document["job_id"],
            step_number=document["step_number"],
            execution_uid=document["execution_uid"],
            allocated_nodes=tuple(document["allocated_nodes"]),
            expected_task_count=document["expected_task_count"],
            allocated_node_addresses=tuple(
                (item["node_name"], item["canonical_identity"])
                for item in document.get("allocated_node_addresses", [])
            ),
            allocated_node_address_selectors=tuple(
                (item["node_name"], item["selector"])
                for item in document.get("allocated_node_address_selectors", [])
            ),
            allocated_node_address_values=tuple(
                (item["node_name"], item["address"])
                for item in document.get("allocated_node_address_values", [])
            ),
            address_resolver_sha256=document.get("address_resolver_sha256"),
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeRunRegistryError("run binding is invalid") from exc
    if encode_production_native_run_binding(value) != payload:
        raise ProductionNativeRunRegistryError("run binding is noncanonical")
    return value


def assess_production_native_step_selection(
    *, plan: ProductionNativeRunPlan,
    registered: tuple[ProductionNativeRunBinding, ...],
    selected: tuple[ProductionNativeRunBinding, ...],
) -> dict[str, object]:
    """Account for selected bindings against all supplied registry bindings.

    This checks registry coverage only. Scheduler reconciliation, node-package
    replay, state evidence, and reachability remain independent requirements.
    A maximum step count is an authorization ceiling, never proof of execution.
    """
    if (not isinstance(plan, ProductionNativeRunPlan)
            or not isinstance(registered, tuple) or not isinstance(selected, tuple)
            or any(not isinstance(item, ProductionNativeRunBinding)
                   for item in (*registered, *selected))):
        raise ProductionNativeRunRegistryError("step selection inputs are invalid")
    by_step: dict[tuple[int, int], ProductionNativeRunBinding] = {}
    jobs: dict[tuple[str, int], int] = {}
    allocations: dict[int, tuple[object, ...]] = {}
    for item in registered:
        key = (item.attempt_ordinal, item.step_number)
        if not run_binding_matches_plan(plan, item) or key in by_step:
            raise ProductionNativeRunRegistryError("registered step binding disagrees with plan")
        job = (item.cluster_name, item.job_id)
        if job in jobs and jobs[job] != item.attempt_ordinal:
            raise ProductionNativeRunRegistryError("scheduler job is shared across attempts")
        jobs[job] = item.attempt_ordinal
        allocation = (item.cluster_name, item.job_id, tuple(sorted(item.allocated_nodes)),
                      item.expected_task_count, item.execution_uid)
        if allocations.setdefault(item.attempt_ordinal, allocation) != allocation:
            raise ProductionNativeRunRegistryError("attempt allocation changed between steps")
        by_step[key] = item
    for ordinal in allocations:
        steps = sorted(step for attempt, step in by_step if attempt == ordinal)
        if steps != list(range(len(steps))):
            raise ProductionNativeRunRegistryError("registered step sequence has a gap")
    selected_keys: set[tuple[int, int]] = set()
    for item in selected:
        key = (item.attempt_ordinal, item.step_number)
        if key in selected_keys or by_step.get(key) != item:
            raise ProductionNativeRunRegistryError("selected binding is duplicated or disagrees with registry")
        selected_keys.add(key)

    def identity(item: ProductionNativeRunBinding) -> dict[str, object]:
        return {"attempt_ordinal": item.attempt_ordinal, "cluster_name": item.cluster_name,
                "job_id": item.job_id, "step_number": item.step_number}

    return {
        "schema_version": "ambit.production-native-step-selection/v0.1",
        "run_id": plan.run_id,
        "plan_sha256": hashlib.sha256(encode_production_native_run_plan(plan)).hexdigest(),
        "scope": "registered-step-selection-only",
        "registered_step_count": len(by_step),
        "selected_step_count": len(selected_keys),
        "registered_steps": [
            {**identity(by_step[key]), "binding_sha256": hashlib.sha256(
                encode_production_native_run_binding(by_step[key])).hexdigest()}
            for key in sorted(by_step)
        ],
        "selected_steps": [identity(by_step[key]) for key in sorted(selected_keys)],
        "unselected_registered_steps": [identity(by_step[key])
                                        for key in sorted(set(by_step) - selected_keys)],
        "all_registered_steps_selected": bool(by_step) and selected_keys == set(by_step),
        "full_workflow_qualified": False,
        "scheduler_reconciliation": "pending",
    }


class ProductionNativeRunRegistry:
    """Root-owned write-once registry for plans and scheduler bindings."""

    def __init__(self, *, root: Path, trusted_uid: int = 0, read_only: bool = False) -> None:
        if (
            not isinstance(root, Path)
            or not root.is_absolute()
            or PurePosixPath(root.as_posix()).as_posix() != root.as_posix()
            or ".." in root.parts
            or isinstance(trusted_uid, bool)
            or not isinstance(trusted_uid, int)
            or trusted_uid < 0
            or not isinstance(read_only, bool)
        ):
            raise ProductionNativeRunRegistryError("registry root is invalid")
        self._root = root
        self._trusted_uid = trusted_uid
        self._read_only = read_only
        self._require_directory(root, 0o700, "registry root")
        self._plans = root / "plans"
        self._bindings = root / "bindings"
        for path in (self._plans, self._bindings):
            if not read_only:
                try:
                    path.mkdir(mode=0o700)
                except FileExistsError:
                    pass
            self._require_directory(path, 0o700, "registry directory")

    def _require_directory(self, path: Path, mode: int, field: str) -> None:
        try:
            metadata = path.lstat()
        except OSError as exc:
            raise ProductionNativeRunRegistryError(f"{field} is invalid") from exc
        if (
            not stat.S_ISDIR(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != self._trusted_uid
            or stat.S_IMODE(metadata.st_mode) != mode
        ):
            raise ProductionNativeRunRegistryError(f"{field} is invalid")

    def _read(self, path: Path, field: str) -> bytes:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            descriptor = os.open(path, flags)
        except OSError as exc:
            raise ProductionNativeRunRegistryError(f"{field} is unavailable") from exc
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != self._trusted_uid
                or stat.S_IMODE(before.st_mode) != 0o400
                or not 0 < before.st_size <= _MAX_RECORD_BYTES
            ):
                raise ProductionNativeRunRegistryError(f"{field} is unsafe")
            payload = os.read(descriptor, _MAX_RECORD_BYTES + 1)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)  # noqa: E731
        if identity(before) != identity(after) or len(payload) != before.st_size:
            raise ProductionNativeRunRegistryError(f"{field} changed while read")
        return payload

    def _write_once(self, path: Path, payload: bytes) -> None:
        if self._read_only:
            raise ProductionNativeRunRegistryError("registry was opened read-only")
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".partial",
        )
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(payload)
                stream.flush()
                os.fchmod(stream.fileno(), 0o400)
                os.fsync(stream.fileno())
            os.link(temporary_name, path, follow_symlinks=False)
        finally:
            os.close(descriptor)
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass

    def register(self, plan: ProductionNativeRunPlan) -> ProductionNativeRunPlan:
        payload = encode_production_native_run_plan(plan)
        path = self._plans / f"{plan.run_id}.json"
        try:
            self._write_once(path, payload)
        except FileExistsError:
            if self._read(path, "run plan") != payload:
                raise ProductionNativeRunRegistryError("existing run plan disagrees")
        return self.load(plan.run_id)

    def load(self, run_id: str) -> ProductionNativeRunPlan:
        if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
            raise ProductionNativeRunRegistryError("run selector is invalid")
        return decode_production_native_run_plan(
            self._read(self._plans / f"{run_id}.json", "run plan")
        )

    def load_bindings(self, run_id: str) -> tuple[ProductionNativeRunBinding, ...]:
        """Read one run's whole binding inventory without creating or updating it."""
        plan = self.load(run_id)
        paths = tuple(sorted(self._bindings.glob(f"{run_id}.attempt-*.json")))
        values = []
        for path in paths:
            binding = decode_production_native_run_binding(self._read(path, "run binding"))
            expected_name = (
                f"{run_id}.attempt-{binding.attempt_ordinal}.json"
                if plan.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01
                else f"{run_id}.attempt-{binding.attempt_ordinal}.step-{binding.step_number}.json"
            )
            if binding.run_id != run_id or path.name != expected_name:
                raise ProductionNativeRunRegistryError("registry binding locator disagrees")
            values.append(binding)
        if paths != tuple(sorted(self._bindings.glob(f"{run_id}.attempt-*.json"))):
            raise ProductionNativeRunRegistryError("registry binding inventory changed during read")
        result = tuple(sorted(values, key=lambda item: (item.attempt_ordinal, item.step_number)))
        assess_production_native_step_selection(plan=plan, registered=result, selected=())
        return result

    def bind(
        self,
        *,
        run_id: str,
        attempt_ordinal: int,
        cluster_name: str,
        job_id: int,
        step_number: int,
        execution_uid: int,
        allocated_nodes: tuple[str, ...],
        expected_task_count: int,
        allocated_node_addresses: tuple[tuple[str, str], ...] = (),
        allocated_node_address_selectors: tuple[tuple[str, str], ...] = (),
        allocated_node_address_values: tuple[tuple[str, str], ...] = (),
        address_resolver_sha256: str | None = None,
        observed_at_utc: datetime | None = None,
    ) -> ProductionNativeRunBinding:
        plan = self.load(run_id)
        observed = observed_at_utc or datetime.now(timezone.utc)
        _utc(observed, "binding time")
        if observed < plan.created_at_utc or observed >= plan.expires_at_utc:
            raise ProductionNativeRunRegistryError("run selector is expired")
        attempts = tuple(item for item in plan.attempts if item.ordinal == attempt_ordinal)
        if len(attempts) != 1:
            raise ProductionNativeRunRegistryError("run attempt is not registered")
        attempt = attempts[0]
        if step_number >= attempt.max_workload_steps:
            raise ProductionNativeRunRegistryError(
                "run attempt workload step limit is exceeded"
            )
        binding = ProductionNativeRunBinding(
            schema_version=(
                PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03
                if allocated_node_address_selectors
                else (
                    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02
                    if allocated_node_addresses
                    else PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V01
                )
            ),
            run_id=run_id,
            attempt_ordinal=attempt_ordinal,
            cluster_name=cluster_name,
            job_id=job_id,
            step_number=step_number,
            execution_uid=execution_uid,
            allocated_nodes=allocated_nodes,
            expected_task_count=expected_task_count,
            allocated_node_addresses=allocated_node_addresses,
            allocated_node_address_selectors=allocated_node_address_selectors,
            allocated_node_address_values=allocated_node_address_values,
            address_resolver_sha256=address_resolver_sha256,
        )
        if execution_uid != plan.execution_uid:
            raise ProductionNativeRunRegistryError("execution user disagrees")
        if cluster_name != plan.cluster_name:
            raise ProductionNativeRunRegistryError("scheduler cluster disagrees")
        if not run_attempt_topology_matches(plan, attempt, nodes=len(allocated_nodes), mpi_ranks=expected_task_count):
            raise ProductionNativeRunRegistryError("allocated resource shape disagrees")
        payload = encode_production_native_run_binding(binding)
        legacy = plan.schema_version == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01
        path = self._bindings / (
            f"{run_id}.attempt-{attempt_ordinal}.json"
            if legacy
            else f"{run_id}.attempt-{attempt_ordinal}.step-{step_number}.json"
        )
        if path.exists():
            prior = decode_production_native_run_binding(self._read(path, "run binding"))
            if prior != binding:
                raise ProductionNativeRunRegistryError("run attempt is already bound")
            return prior
        attempt_bindings = []
        if not legacy:
            for candidate in self._bindings.glob(
                f"{run_id}.attempt-{attempt_ordinal}.step-*.json"
            ):
                prior = decode_production_native_run_binding(
                    self._read(candidate, "run binding")
                )
                attempt_bindings.append(prior)
                if (
                    candidate.name
                    != (
                        f"{run_id}.attempt-{attempt_ordinal}."
                        f"step-{prior.step_number}.json"
                    )
                    or prior.run_id != binding.run_id
                    or prior.attempt_ordinal != binding.attempt_ordinal
                    or prior.cluster_name != binding.cluster_name
                    or prior.job_id != binding.job_id
                    or prior.execution_uid != binding.execution_uid
                    or prior.allocated_nodes != binding.allocated_nodes
                    or prior.expected_task_count != binding.expected_task_count
                ):
                    raise ProductionNativeRunRegistryError(
                        "run attempt job identity or resource shape changed"
                    )
            prior_steps = tuple(
                item.step_number
                for item in sorted(attempt_bindings, key=lambda item: item.step_number)
            )
            if prior_steps != tuple(range(len(prior_steps))):
                raise ProductionNativeRunRegistryError(
                    "retained run attempt step sequence is invalid"
                )
            if step_number != len(prior_steps):
                raise ProductionNativeRunRegistryError(
                    "run attempt workload step sequence disagrees"
                )
        for candidate in sorted(self._bindings.glob("*.json")):
            prior = decode_production_native_run_binding(
                self._read(candidate, "run binding")
            )
            if (
                prior.cluster_name,
                prior.job_id,
                prior.step_number,
            ) == (binding.cluster_name, binding.job_id, binding.step_number):
                raise ProductionNativeRunRegistryError(
                    "scheduler identity is already bound"
                )
        try:
            self._write_once(path, payload)
        except FileExistsError:
            prior = decode_production_native_run_binding(self._read(path, "run binding"))
            if prior != binding:
                raise ProductionNativeRunRegistryError("run attempt is already bound")
            return prior
        return binding
