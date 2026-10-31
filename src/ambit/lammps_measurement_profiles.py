"""Write-once cluster-native profiles for measured LAMMPS controller cells."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Mapping


class LammpsMeasurementProfileError(ValueError):
    """Raised when a measurement-profile source or resource request is unsafe."""


_HEX = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _absolute(path: Path, label: str) -> Path:
    if not isinstance(path, Path) or not path.is_absolute():
        raise LammpsMeasurementProfileError(f"{label} must be absolute")
    pure = PurePosixPath(path.as_posix())
    if ".." in pure.parts or pure.as_posix() != path.as_posix():
        raise LammpsMeasurementProfileError(f"{label} is unsafe")
    return path


def _source(path: Path, label: str) -> bytes:
    _absolute(path, label)
    metadata = path.lstat()
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise LammpsMeasurementProfileError(f"{label} is unavailable or unsafe")
    if metadata.st_size < 1 or metadata.st_size > 1024 * 1024:
        raise LammpsMeasurementProfileError(f"{label} has an invalid size")
    return path.read_bytes()


def _yaml_mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise LammpsMeasurementProfileError("PyYAML is required to read profiles") from exc
    try:
        value = yaml.safe_load(payload)
    except yaml.YAMLError as exc:
        raise LammpsMeasurementProfileError(f"{label} is not valid YAML") from exc
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise LammpsMeasurementProfileError(
            f"{label} must contain one string-keyed mapping"
        )
    return value


def _required(mapping: Mapping[str, object], key: str) -> object:
    if key not in mapping:
        raise LammpsMeasurementProfileError(f"required profile value is missing: {key}")
    return mapping[key]


def _digest(value: object, label: str) -> str:
    if not isinstance(value, str) or _HEX.fullmatch(value) is None:
        raise LammpsMeasurementProfileError(f"{label} must be lowercase SHA-256")
    return value


def _positive(value: object, label: str, maximum: int = 65535) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 1
        or value > maximum
    ):
        raise LammpsMeasurementProfileError(f"{label} is outside its admitted range")
    return value


def _validate_deployment(
    profile: Mapping[str, object],
) -> tuple[str, tuple[str, ...], int]:
    for key in (
        "ambit_native_admission_cluster_name",
        "ambit_native_admission_provenance_sha256",
        "ambit_native_admission_daemon_sha256",
        "ambit_native_admission_helper_sha256",
        "ambit_native_admission_compatibility_manifest_sha256",
        "ambit_native_admission_sensor_bundle_plan_sha256",
        "ambit_native_admission_identity_deployment_id",
        "ambit_native_admission_eligible_nodes",
        "ambit_native_admission_release_confirmed",
        "ambit_distributed_smoke_execution_uid",
    ):
        _required(profile, key)
    for key in (
        "ambit_native_admission_provenance_sha256",
        "ambit_native_admission_daemon_sha256",
        "ambit_native_admission_helper_sha256",
        "ambit_native_admission_compatibility_manifest_sha256",
        "ambit_native_admission_sensor_bundle_plan_sha256",
    ):
        _digest(profile[key], key)
    if profile["ambit_native_admission_release_confirmed"] is not True:
        raise LammpsMeasurementProfileError("source deployment is not confirmed")
    cluster = profile["ambit_native_admission_cluster_name"]
    deployment_id = profile["ambit_native_admission_identity_deployment_id"]
    nodes = profile["ambit_native_admission_eligible_nodes"]
    if (
        not isinstance(cluster, str)
        or _IDENTIFIER.fullmatch(cluster) is None
        or not isinstance(deployment_id, str)
        or _IDENTIFIER.fullmatch(deployment_id) is None
    ):
        raise LammpsMeasurementProfileError("deployment identity is invalid")
    if (
        not isinstance(nodes, list)
        or len(nodes) < 2
        or len(nodes) != len(set(nodes))
        or any(
            not isinstance(node, str) or _IDENTIFIER.fullmatch(node) is None
            for node in nodes
        )
    ):
        raise LammpsMeasurementProfileError("eligible compute-node set is invalid")
    execution_uid = profile["ambit_distributed_smoke_execution_uid"]
    if (
        isinstance(execution_uid, bool)
        or not isinstance(execution_uid, int)
        or execution_uid < 1
    ):
        raise LammpsMeasurementProfileError("execution UID is invalid")
    return cluster, tuple(nodes), execution_uid


def _canonical(payload: Mapping[str, object]) -> bytes:
    return (
        json.dumps(payload, allow_nan=False, separators=(",", ":"), sort_keys=True)
        + "\n"
    ).encode("utf-8")


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def prepare_lammps_measurement_profiles(
    *,
    controller_kind: str,
    qualification_id: str,
    destination: Path,
    evidence_root: Path,
    deployment_profile_path: Path,
    gateway_path: Path,
    gateway_sha256: str,
    normalizer_path: Path,
    normalizer_sha256: str,
    nodes: int,
    mpi_ranks: int,
    time_limit_seconds: int,
    initial_mpi_ranks: int | None = None,
    created_at_utc: str | None = None,
) -> Path:
    """Create a sealed controller profile without choosing an allocation node."""

    if controller_kind not in {"agent", "deterministic"}:
        raise LammpsMeasurementProfileError("controller kind is unsupported")
    if _RUN_ID.fullmatch(qualification_id) is None:
        raise LammpsMeasurementProfileError("qualification ID is invalid")
    _absolute(destination, "destination")
    _absolute(evidence_root, "evidence root")
    _absolute(gateway_path, "scheduler gateway")
    _absolute(normalizer_path, "scheduler normalizer")
    gateway_sha256 = _digest(gateway_sha256, "scheduler gateway digest")
    normalizer_sha256 = _digest(normalizer_sha256, "scheduler normalizer digest")
    nodes = _positive(nodes, "node count")
    mpi_ranks = _positive(mpi_ranks, "MPI rank count", maximum=4096)
    time_limit_seconds = _positive(
        time_limit_seconds, "scheduler time limit", maximum=2_147_483_647
    )
    if time_limit_seconds < 60 or time_limit_seconds % 60 != 0:
        raise LammpsMeasurementProfileError(
            "scheduler time limit must contain whole Slurm minutes"
        )
    if (
        nodes < 4
        or mpi_ranks < nodes * 2
        or mpi_ranks % nodes != 0
    ):
        raise LammpsMeasurementProfileError(
            "requested topology must use at least four nodes and two integral ranks per node"
        )
    if controller_kind == "agent":
        if initial_mpi_ranks not in {nodes, mpi_ranks}:
            raise LammpsMeasurementProfileError(
                "agent initial MPI ranks must select nominal or controlled fault"
            )
    elif initial_mpi_ranks is not None:
        raise LammpsMeasurementProfileError(
            "deterministic profiles do not accept initial MPI ranks"
        )
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"profile destination already exists: {destination}")

    deployment_bytes = _source(
        deployment_profile_path, "native deployment profile"
    )
    deployment = _yaml_mapping(deployment_bytes, "native deployment profile")
    cluster_name, eligible_nodes, execution_uid = _validate_deployment(deployment)
    if nodes > len(eligible_nodes):
        raise LammpsMeasurementProfileError(
            "requested node count exceeds the eligible compute pool"
        )
    created = created_at_utc or datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[^\n]+Z", created) is None:
        raise LammpsMeasurementProfileError("creation time must be UTC")

    prefix = (
        "ambit_lammps_agent"
        if controller_kind == "agent"
        else "ambit_lammps_controller"
    )
    controller = {
        f"{prefix}_scheduler_cluster": cluster_name,
        f"{prefix}_nodes": nodes,
        f"{prefix}_mpi_ranks": mpi_ranks,
        f"{prefix}_time_limit_seconds": time_limit_seconds,
        "ambit_native_run_registry_root": "/var/lib/ambit/native-run-registry",
        "ambit_native_run_registration_executable": (
            "/opt/ambit/native-launch/"
            + str(deployment["ambit_native_admission_provenance_sha256"])
            + "/ambit-native-launch-service-v01.pyz"
        ),
        "ambit_native_run_registration_executable_sha256": deployment[
            "ambit_native_admission_daemon_sha256"
        ],
        "ambit_native_run_execution_uid": execution_uid,
    }
    if controller_kind == "agent":
        controller[f"{prefix}_initial_mpi_ranks"] = initial_mpi_ranks
    payloads = {
        "controller-profile.json": _canonical(controller),
        "profile-metadata.json": _canonical(
            {
                "schema_version": "ambit.lammps-measurement-profiles/v0.5",
                "controller_kind": controller_kind,
                "qualification_id": qualification_id,
                "created_at_utc": created,
                "nodes": nodes,
                "mpi_ranks": mpi_ranks,
                "time_limit_seconds": time_limit_seconds,
                "ranks_per_node": mpi_ranks // nodes,
                "initial_mpi_ranks": initial_mpi_ranks,
                "placement_policy": "scheduler-selected",
                "admission_mode": "preregistered-selector-ordinary-sbatch",
                "identity_deployment_id": deployment[
                    "ambit_native_admission_identity_deployment_id"
                ],
                "eligible_nodes": list(eligible_nodes),
                "deployment_profile_sha256": _sha256(deployment_bytes),
                "gateway_path": gateway_path.as_posix(),
                "gateway_sha256": gateway_sha256,
                "normalizer_path": normalizer_path.as_posix(),
                "normalizer_sha256": normalizer_sha256,
                "evidence_root": evidence_root.as_posix(),
            }
        ),
    }

    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(f"partial profile destination already exists: {partial}")
    partial.mkdir(mode=0o700)
    for filename, payload in sorted(payloads.items()):
        _write(partial / filename, payload)
    manifest = b"".join(
        f"{_sha256(payloads[name])}  {name}\n".encode("ascii")
        for name in sorted(payloads)
    )
    _write(partial / "SHA256SUMS", manifest)
    partial.rename(destination)
    return destination
