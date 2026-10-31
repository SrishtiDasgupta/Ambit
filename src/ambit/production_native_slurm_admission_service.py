"""Trusted held-job admission service for scheduler-selected allocations."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from .production_native_slurm_admission import (
    decode_production_native_slurm_admission_receipt,
    encode_production_native_slurm_admission_receipt,
    ProductionNativeSlurmAdmissionError,
    ProductionNativeSlurmAdmissionReceipt,
    ProductionNativeSlurmAdmissionRequest,
    encode_production_native_slurm_admission_request,
)


PRODUCTION_NATIVE_SLURM_ADMISSION_RECORD_SCHEMA_V02 = (
    "ambit.production-native-slurm-admission-record/v0.2"
)
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


@dataclass(frozen=True)
class ProductionNativeSlurmAdmissionServiceConfiguration:
    """Static cluster policy installed once, outside every measured run."""

    cluster_name: str
    admission_root: Path
    execution_uid: int
    execution_gid: int
    eligible_nodes: tuple[str, ...]

    def __post_init__(self) -> None:
        pure = PurePosixPath(self.admission_root.as_posix())
        if (
            not isinstance(self.cluster_name, str)
            or _NAME.fullmatch(self.cluster_name) is None
            or not isinstance(self.admission_root, Path)
            or not pure.is_absolute()
            or pure.as_posix() != self.admission_root.as_posix()
            or ".." in pure.parts
            or isinstance(self.execution_uid, bool)
            or not isinstance(self.execution_uid, int)
            or self.execution_uid < 1
            or isinstance(self.execution_gid, bool)
            or not isinstance(self.execution_gid, int)
            or self.execution_gid < 1
            or not isinstance(self.eligible_nodes, tuple)
            or len(self.eligible_nodes) < 2
            or len(set(self.eligible_nodes)) != len(self.eligible_nodes)
            or any(
                not isinstance(node, str) or _NAME.fullmatch(node) is None
                for node in self.eligible_nodes
            )
        ):
            raise ProductionNativeSlurmAdmissionError(
                "native admission service configuration is invalid"
            )


class ProductionNativeSlurmAdmissionSystem(Protocol):
    def inspect_job(self, job_id: int) -> bytes: ...
    def mark_job_admitted(self, job_id: int, marker: str) -> None: ...
    def release_job(self, job_id: int) -> None: ...
    def reconcile_job(self, job_id: int, marker: str) -> str: ...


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


def _held_job(
    payload: bytes,
    request: ProductionNativeSlurmAdmissionRequest,
    execution_uid: int,
) -> None:
    try:
        document = json.loads(payload)
        jobs = document["jobs"]
        if (
            document.get("errors") != []
            or not isinstance(jobs, list)
            or len(jobs) != 1
        ):
            raise ValueError("job set")
        job = jobs[0]
        node_count = _slurm_number(job.get("node_count"), "node_count")
        tasks = _slurm_number(job.get("tasks"), "tasks")
        tasks_per_node = _slurm_number(
            job.get("tasks_per_node"), "tasks_per_node"
        )
        cpus = _slurm_number(job.get("cpus"), "cpus")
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
            job.get("cluster") == request.cluster_name
            and job.get("job_id") == request.job_id
            and job.get("job_state") == ["PENDING"]
            and job.get("state_reason") == "JobHeldUser"
            and job.get("user_id") == execution_uid
            and job.get("required_nodes") == ""
            and node_count == request.nodes
            and tasks == request.mpi_ranks
            and tasks_per_node == request.mpi_ranks // request.nodes
            and cpus == request.mpi_ranks * request.cpus_per_task
            and cpus_per_task == request.cpus_per_task
            and memory_per_node * request.nodes == request.memory_mib
            and time_limit_minutes * 60 == request.time_limit_seconds
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeSlurmAdmissionError(
            "held scheduler job observation is invalid"
        ) from exc
    if not agreed:
        raise ProductionNativeSlurmAdmissionError(
            "held scheduler job disagrees with admission request"
        )


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _stable_record(path: Path, trusted_uid: int) -> bytes:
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
            or before.st_size < 1
            or before.st_size > 64 * 1024
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = os.read(descriptor, 64 * 1024 + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "prior admission record is unavailable or unsafe"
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
        raise ProductionNativeSlurmAdmissionError(
            "prior admission record changed while read"
        )
    return payload


def _prior_receipt(
    *,
    step: Path,
    request_payload: bytes,
    admission_payload: bytes,
    trusted_uid: int,
) -> ProductionNativeSlurmAdmissionReceipt | None:
    try:
        prior_request = _stable_record(step / "request.json", trusted_uid)
    except ProductionNativeSlurmAdmissionError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "prior admission is incomplete"
        ) from exc
    if prior_request != request_payload:
        raise ProductionNativeSlurmAdmissionError(
            "job-step admission identity was already used"
        )
    try:
        prior_admission = _stable_record(step / "admission.json", trusted_uid)
    except ProductionNativeSlurmAdmissionError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "prior admission is incomplete"
        ) from exc
    if prior_admission != admission_payload:
        raise ProductionNativeSlurmAdmissionError(
            "prior admission identity was already used"
        )
    try:
        receipt_payload = _stable_record(step / "receipt.json", trusted_uid)
    except ProductionNativeSlurmAdmissionError:
        return None
    return decode_production_native_slurm_admission_receipt(receipt_payload)


def admit_production_native_slurm_job(
    *,
    configuration: ProductionNativeSlurmAdmissionServiceConfiguration,
    request: ProductionNativeSlurmAdmissionRequest,
    peer_uid: int,
    system: ProductionNativeSlurmAdmissionSystem,
) -> ProductionNativeSlurmAdmissionReceipt:
    """Seal admission, then release one exact held job without choosing nodes."""

    if (
        not isinstance(configuration, ProductionNativeSlurmAdmissionServiceConfiguration)
        or not isinstance(request, ProductionNativeSlurmAdmissionRequest)
        or peer_uid != configuration.execution_uid
        or request.cluster_name != configuration.cluster_name
        or request.nodes > len(configuration.eligible_nodes)
    ):
        raise ProductionNativeSlurmAdmissionError(
            "native admission request identity is not authorized"
        )
    request_payload = encode_production_native_slurm_admission_request(request)
    request_sha256 = hashlib.sha256(request_payload).hexdigest()
    record = _canonical(
        {
            "schema_version": PRODUCTION_NATIVE_SLURM_ADMISSION_RECORD_SCHEMA_V02,
            "run_id": request.run_id,
            "cluster_name": request.cluster_name,
            "job_id": request.job_id,
            "step_number": request.step_number,
            "attempt_ordinal": request.attempt_ordinal,
            "attempt_plan_sha256": request.attempt_plan_sha256,
            "request_sha256": request_sha256,
            "nodes": request.nodes,
            "mpi_ranks": request.mpi_ranks,
            "cpus_per_task": request.cpus_per_task,
            "memory_mib": request.memory_mib,
            "time_limit_seconds": request.time_limit_seconds,
            "plan_created_at_utc": request.plan_created_at_utc,
            "placement_policy": "scheduler-selected",
            "allocated_nodes": None,
            "eligible_nodes": list(configuration.eligible_nodes),
            "concurrency_key": (
                f"{request.cluster_name}:{request.job_id}:"
                f"{request.step_number}:{request.run_id}"
            ),
            "scheduler_admission_marker": (
                "ambit-admission-v01:" + request_sha256 + ":" + request.run_id
            ),
        }
    )
    step = (
        configuration.admission_root
        / f"job_{request.job_id}"
        / f"step_{request.step_number}"
    )
    if step.exists():
        try:
            trusted_uid = configuration.admission_root.stat().st_uid
        except OSError as exc:
            raise ProductionNativeSlurmAdmissionError(
                "admission root is unavailable"
            ) from exc
        receipt = _prior_receipt(
            step=step,
            request_payload=request_payload,
            admission_payload=record,
            trusted_uid=trusted_uid,
        )
        marker = "ambit-admission-v01:" + request_sha256 + ":" + request.run_id
        if receipt is None:
            state = system.reconcile_job(request.job_id, marker)
            if state == "held-unmarked":
                system.mark_job_admitted(request.job_id, marker)
                system.release_job(request.job_id)
            elif state == "held-marked":
                system.release_job(request.job_id)
            elif state != "released":
                raise ProductionNativeSlurmAdmissionError(
                    "prior scheduler admission state is unsafe"
                )
            receipt = ProductionNativeSlurmAdmissionReceipt(
                disposition="admitted-and-released",
                run_id=request.run_id,
                cluster_name=request.cluster_name,
                job_id=request.job_id,
                step_number=request.step_number,
                request_sha256=request_sha256,
                admission_sha256=hashlib.sha256(record).hexdigest(),
            )
            try:
                _write_once(
                    step / "receipt.json",
                    encode_production_native_slurm_admission_receipt(receipt),
                )
            except OSError as exc:
                raise ProductionNativeSlurmAdmissionError(
                    "reconciled admission receipt could not be sealed"
                ) from exc
        if (
            receipt.run_id != request.run_id
            or receipt.cluster_name != request.cluster_name
            or receipt.job_id != request.job_id
            or receipt.step_number != request.step_number
            or receipt.request_sha256 != request_sha256
            or receipt.admission_sha256 != hashlib.sha256(record).hexdigest()
        ):
            raise ProductionNativeSlurmAdmissionError(
                "prior admission receipt disagrees"
            )
        return receipt
    observation = system.inspect_job(request.job_id)
    _held_job(observation, request, configuration.execution_uid)
    try:
        step.mkdir(parents=True, mode=0o700, exist_ok=False)
        _write_once(step / "request.json", request_payload)
        _write_once(step / "admission.json", record)
    except OSError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "job admission boundary is already used or unsafe"
        ) from exc
    system.mark_job_admitted(
        request.job_id,
        "ambit-admission-v01:" + request_sha256 + ":" + request.run_id,
    )
    system.release_job(request.job_id)
    receipt = ProductionNativeSlurmAdmissionReceipt(
        disposition="admitted-and-released",
        run_id=request.run_id,
        cluster_name=request.cluster_name,
        job_id=request.job_id,
        step_number=request.step_number,
        request_sha256=request_sha256,
        admission_sha256=hashlib.sha256(record).hexdigest(),
    )
    try:
        _write_once(
            step / "receipt.json",
            encode_production_native_slurm_admission_receipt(receipt),
        )
    except OSError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "released admission receipt could not be sealed"
        ) from exc
    return receipt
