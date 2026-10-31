"""Resolve sealed held-job admission into a running scheduler allocation."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path, PurePosixPath
from typing import Protocol

from .production_native_launch_coordinator import ProductionNativeLaunchAdmission
from .production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionError,
    ProductionNativeSlurmAdmissionRequest,
    decode_production_native_slurm_admission_receipt,
    decode_production_native_slurm_admission_request,
)
from .production_native_slurm_admission_service import (
    PRODUCTION_NATIVE_SLURM_ADMISSION_RECORD_SCHEMA_V02,
)


class ProductionNativeLaunchAllocationSystem(Protocol):
    def allocated_nodes(
        self, request: ProductionNativeSlurmAdmissionRequest, marker: str
    ) -> tuple[str, ...]: ...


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
            or not 0 < before.st_size <= 64 * 1024
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = os.read(descriptor, 64 * 1024 + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "sealed admission source is unavailable or unsafe"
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
            "sealed admission source changed while read"
        )
    return payload


class ProductionNativeLaunchAdmissionResolver:
    """Bind durable admission bytes to the scheduler's actual node choice."""

    def __init__(
        self,
        *,
        admission_root: Path,
        trusted_uid: int,
        system: ProductionNativeLaunchAllocationSystem,
    ) -> None:
        pure = PurePosixPath(admission_root.as_posix())
        if (
            not admission_root.is_absolute()
            or pure.as_posix() != admission_root.as_posix()
            or ".." in pure.parts
            or isinstance(trusted_uid, bool)
            or not isinstance(trusted_uid, int)
            or trusted_uid < 0
            or not hasattr(system, "allocated_nodes")
        ):
            raise ProductionNativeSlurmAdmissionError(
                "launch admission resolver is invalid"
            )
        self._root = admission_root
        self._trusted_uid = trusted_uid
        self._system = system

    def resolve(
        self, job_id: int, step_number: int, *, run_id: str | None = None,
        attempt_ordinal: int | None = None
    ) -> ProductionNativeLaunchAdmission | None:
        if (
            isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
            or isinstance(step_number, bool)
            or not isinstance(step_number, int)
            or step_number < 0
        ):
            raise ProductionNativeSlurmAdmissionError(
                "job-step identity is invalid"
            )
        step = self._root / f"job_{job_id}" / f"step_{step_number}"
        if not step.exists():
            return None
        request_payload = _stable(step / "request.json", self._trusted_uid)
        admission_payload = _stable(step / "admission.json", self._trusted_uid)
        receipt_payload = _stable(step / "receipt.json", self._trusted_uid)
        request = decode_production_native_slurm_admission_request(request_payload)
        receipt = decode_production_native_slurm_admission_receipt(receipt_payload)
        try:
            admission = json.loads(admission_payload)
            marker = admission["scheduler_admission_marker"]
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ProductionNativeSlurmAdmissionError(
                "admission record is invalid"
            ) from exc
        request_sha256 = hashlib.sha256(request_payload).hexdigest()
        if (
            admission.get("schema_version")
            != PRODUCTION_NATIVE_SLURM_ADMISSION_RECORD_SCHEMA_V02
            or admission.get("request_sha256") != request_sha256
            or not isinstance(marker, str)
            or receipt.run_id != request.run_id
            or receipt.cluster_name != request.cluster_name
            or receipt.job_id != request.job_id
            or receipt.step_number != request.step_number
            or receipt.request_sha256 != request_sha256
            or receipt.admission_sha256
            != hashlib.sha256(admission_payload).hexdigest()
            or (run_id is not None and request.run_id != run_id)
            or (
                attempt_ordinal is not None
                and request.attempt_ordinal != attempt_ordinal
            )
        ):
            raise ProductionNativeSlurmAdmissionError(
                "sealed admission chain disagrees"
            )
        nodes = self._system.allocated_nodes(request, marker)
        if (
            not isinstance(nodes, tuple)
            or len(nodes) != request.nodes
            or nodes != tuple(sorted(set(nodes)))
        ):
            raise ProductionNativeSlurmAdmissionError(
                "scheduler allocation membership disagrees"
            )
        return ProductionNativeLaunchAdmission(
            run_id=request.run_id,
            cluster_name=request.cluster_name,
            job_id=request.job_id,
            step_number=request.step_number,
            request_sha256=request_sha256,
            allocated_nodes=nodes,
            expected_task_count=request.mpi_ranks,
            plan_created_at_utc=request.plan_created_at_utc,
            attempt_ordinal=request.attempt_ordinal,
        )
