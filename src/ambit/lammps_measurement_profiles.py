"""Write-once profile preparation for measured LAMMPS controller cells."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import secrets
import stat
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Iterable, Mapping


class LammpsMeasurementProfileError(ValueError):
    """Raised when a measurement-profile source or requested cell is unsafe."""


_HEX = re.compile(r"^[0-9a-f]{64}$")
_NODE = re.compile(r"^white-lion-node(?:[1-9]|1[0-6])$")
_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_STATIC_SUFFIXES = (
    "cluster_name",
    "provenance_sha256",
    "daemon_sha256",
    "helper_sha256",
    "compatibility_manifest_sha256",
    "sensor_bundle_plan_sha256",
    "coordinator_address",
    "coordinator_port",
    "readiness_timeout_seconds",
    "authorization_timeout_seconds",
    "dns_server_port",
    "execution_user",
    "execution_uid",
    "execution_gid",
    "release_confirmed",
    "systemd_run_sha256",
    "systemctl_sha256",
    "scontrol_sha256",
    "ss_sha256",
    "cgroup_probe",
    "cgroup_probe_sha256",
    "process_collector",
    "process_collector_sha256",
    "process_bpf",
    "process_bpf_sha256",
    "filesystem_collector",
    "filesystem_collector_sha256",
    "filesystem_bpf",
    "filesystem_bpf_sha256",
    "network_lifecycle_collector",
    "network_lifecycle_collector_sha256",
    "network_lifecycle_bpf",
    "network_lifecycle_bpf_sha256",
    "network_connect_collector",
    "network_connect_collector_sha256",
    "network_connect_bpf",
    "network_connect_bpf_sha256",
    "network_dns_collector",
    "network_dns_collector_sha256",
    "network_dns_bpf",
    "network_dns_bpf_sha256",
    "channel_preconditions",
)
_PKI_KEYS = (
    "ambit_distributed_pki_source_root",
    "ambit_distributed_pki_coordinator_name",
    "ambit_distributed_pki_ca_sha256",
    "ambit_distributed_pki_coordinator_certificate_sha256",
    "ambit_distributed_pki_coordinator_private_key_sha256",
    "ambit_distributed_pki_nodes",
)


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
    except ImportError as exc:  # pragma: no cover - deployment dependency check
        raise LammpsMeasurementProfileError("PyYAML is required to read profiles") from exc
    try:
        value = yaml.safe_load(payload)
    except yaml.YAMLError as exc:
        raise LammpsMeasurementProfileError(f"{label} is not valid YAML") from exc
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise LammpsMeasurementProfileError(f"{label} must contain one string-keyed mapping")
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


def _validate_smoke(profile: Mapping[str, object]) -> None:
    for suffix in _STATIC_SUFFIXES:
        _required(profile, f"ambit_distributed_smoke_{suffix}")
    for suffix in _STATIC_SUFFIXES:
        if suffix.endswith("_sha256"):
            _digest(profile[f"ambit_distributed_smoke_{suffix}"], suffix)
    for suffix in (
        "coordinator_port",
        "readiness_timeout_seconds",
        "authorization_timeout_seconds",
        "dns_server_port",
    ):
        _positive(profile[f"ambit_distributed_smoke_{suffix}"], suffix)
    for suffix in ("execution_uid", "execution_gid"):
        _positive(profile[f"ambit_distributed_smoke_{suffix}"], suffix, 2**31 - 1)
    if profile["ambit_distributed_smoke_release_confirmed"] is not True:
        raise LammpsMeasurementProfileError("source smoke release is not confirmed")
    preconditions = profile["ambit_distributed_smoke_channel_preconditions"]
    expected_channels = [
        "process-lifecycle",
        "filesystem",
        "network-service",
        "credential-context",
        "slurm",
        "apptainer",
        "device-accelerator",
    ]
    if not isinstance(preconditions, list) or [
        item.get("channel") if isinstance(item, dict) else None for item in preconditions
    ] != expected_channels:
        raise LammpsMeasurementProfileError("channel preconditions disagree")
    for item in preconditions:
        if not isinstance(item, dict):
            raise LammpsMeasurementProfileError("channel precondition is malformed")
        _absolute(Path(str(_required(item, "path"))), "channel precondition path")
        _digest(_required(item, "sha256"), "channel precondition digest")


def _validate_pki(profile: Mapping[str, object], expected_node: str) -> None:
    for key in _PKI_KEYS:
        _required(profile, key)
    if profile["ambit_distributed_pki_coordinator_name"] != expected_node:
        raise LammpsMeasurementProfileError("PKI coordinator is not the exact expected node")
    nodes = profile["ambit_distributed_pki_nodes"]
    if not isinstance(nodes, dict) or list(nodes) != [expected_node]:
        raise LammpsMeasurementProfileError("PKI must contain the exact expected node only")
    identity = nodes[expected_node]
    if not isinstance(identity, dict):
        raise LammpsMeasurementProfileError("PKI node identity is malformed")
    for key in (
        "ambit_distributed_pki_ca_sha256",
        "ambit_distributed_pki_coordinator_certificate_sha256",
        "ambit_distributed_pki_coordinator_private_key_sha256",
    ):
        _digest(profile[key], key)
    _digest(_required(identity, "certificate_sha256"), "node certificate digest")
    _digest(_required(identity, "private_key_sha256"), "node private-key digest")
    _absolute(Path(str(profile["ambit_distributed_pki_source_root"])), "PKI source root")


def _canonical(payload: Mapping[str, object]) -> bytes:
    return (json.dumps(payload, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _nonce_values(values: Iterable[str] | None) -> tuple[str, str, str]:
    supplied = (
        tuple(values)
        if values is not None
        else tuple(secrets.token_hex(32) for _ in range(3))
    )
    if len(supplied) < 3 or any(
        not isinstance(value, str) or _HEX.fullmatch(value) is None
        for value in supplied
    ):
        raise LammpsMeasurementProfileError("three valid frozen nonces are required")
    if len(set(supplied[:3])) != 3:
        raise LammpsMeasurementProfileError("frozen nonces must be distinct")
    return supplied[0], supplied[1], supplied[2]


def _attempt(
    *,
    qualification_id: str,
    cell: str,
    controller_run_id: str,
    workspace: Path,
    release_root: Path,
    ordinal: int,
    nonce: str,
    created_at_utc: str,
) -> dict[str, object]:
    run_id = f"{qualification_id}-{cell}-attempt-{ordinal}"
    if _IDENTIFIER.fullmatch(run_id) is None:
        raise LammpsMeasurementProfileError("derived capture run ID is invalid")
    return {
        "ambit_lammps_capture_attempt_ordinal": ordinal,
        "ambit_lammps_capture_controller_run_id": controller_run_id,
        "ambit_lammps_capture_created_at_utc": created_at_utc,
        "ambit_lammps_capture_nonce": nonce,
        "ambit_lammps_capture_release_root": release_root.as_posix(),
        "ambit_lammps_capture_run_id": run_id,
        "ambit_lammps_capture_workspace": workspace.as_posix(),
    }


def prepare_lammps_measurement_profiles(
    *,
    controller_kind: str,
    qualification_id: str,
    destination: Path,
    evidence_root: Path,
    expected_node: str,
    smoke_profile_path: Path,
    pki_profile_path: Path,
    pki_id: str,
    gateway_path: Path,
    gateway_sha256: str,
    normalizer_path: Path,
    normalizer_sha256: str,
    coordinator_address: str,
    coordinator_port: int,
    initial_mpi_ranks: int | None = None,
    created_at_utc: str | None = None,
    nonces: Iterable[str] | None = None,
) -> Path:
    """Create a sealed set of controller and capture extra-variable profiles."""

    if controller_kind not in {"agent", "deterministic"}:
        raise LammpsMeasurementProfileError("controller kind is unsupported")
    if _RUN_ID.fullmatch(qualification_id) is None:
        raise LammpsMeasurementProfileError("qualification ID is invalid")
    if _NODE.fullmatch(expected_node) is None:
        raise LammpsMeasurementProfileError("expected node is outside the pilot compute set")
    if _IDENTIFIER.fullmatch(pki_id) is None:
        raise LammpsMeasurementProfileError("PKI ID is invalid")
    _absolute(destination, "destination")
    _absolute(evidence_root, "evidence root")
    _absolute(gateway_path, "scheduler gateway")
    _absolute(normalizer_path, "scheduler normalizer")
    gateway_sha256 = _digest(gateway_sha256, "scheduler gateway digest")
    normalizer_sha256 = _digest(normalizer_sha256, "scheduler normalizer digest")
    try:
        parsed_coordinator_address = ipaddress.ip_address(coordinator_address)
    except ValueError as exc:
        raise LammpsMeasurementProfileError(
            "coordinator address must be a literal IP address"
        ) from exc
    if parsed_coordinator_address.version != 4:
        raise LammpsMeasurementProfileError("coordinator address must use IPv4")
    coordinator_port = _positive(coordinator_port, "coordinator port")
    if controller_kind == "agent" and initial_mpi_ranks not in {1, 2}:
        raise LammpsMeasurementProfileError("agent initial MPI ranks must be one or two")
    if controller_kind == "deterministic" and initial_mpi_ranks is not None:
        raise LammpsMeasurementProfileError(
            "deterministic profiles do not accept initial MPI ranks"
        )
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"profile destination already exists: {destination}")

    smoke_bytes = _source(smoke_profile_path, "smoke profile")
    pki_bytes = _source(pki_profile_path, "PKI profile")
    smoke = _yaml_mapping(smoke_bytes, "smoke profile")
    pki = _yaml_mapping(pki_bytes, "PKI profile")
    _validate_smoke(smoke)
    _validate_pki(pki, expected_node)
    created = created_at_utc or datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[^\n]+Z", created) is None:
        raise LammpsMeasurementProfileError("creation time must be UTC")
    nonce_one, nonce_two, nonce_three = _nonce_values(nonces)

    static: dict[str, object] = {
        f"ambit_lammps_capture_{suffix}": smoke[f"ambit_distributed_smoke_{suffix}"]
        for suffix in _STATIC_SUFFIXES
    }
    static.update({key: pki[key] for key in _PKI_KEYS})
    static.update(
        {
            "ambit_distributed_pki_coordinator_node": expected_node,
            "ambit_distributed_pki_id": pki_id,
            "ambit_lammps_capture_gateway": gateway_path.as_posix(),
            "ambit_lammps_capture_gateway_sha256": gateway_sha256,
            "ambit_lammps_capture_normalizer": normalizer_path.as_posix(),
            "ambit_lammps_capture_normalizer_sha256": normalizer_sha256,
            "ambit_lammps_capture_coordinator_address": coordinator_address,
            "ambit_lammps_capture_coordinator_port": coordinator_port,
        }
    )
    runtime_root = evidence_root / f"{qualification_id}-runtime"
    payloads: dict[str, bytes] = {"capture-static-profile.json": _canonical(static)}

    if controller_kind == "agent":
        release_root = runtime_root / "releases"
        workspace = runtime_root / "workspace"
        controller = {
            "ambit_lammps_agent_allocation_node": expected_node,
            "ambit_lammps_agent_capture_enabled": True,
            "ambit_lammps_agent_release_root": release_root.as_posix(),
            "ambit_lammps_agent_release_timeout_seconds": 900,
        }
        run_id = f"{qualification_id}-agent"
        payloads["attempt-1-profile.json"] = _canonical(
            _attempt(
                qualification_id=qualification_id,
                cell="agent",
                controller_run_id=run_id,
                workspace=workspace,
                release_root=release_root,
                ordinal=1,
                nonce=nonce_one,
                created_at_utc=created,
            )
        )
        if initial_mpi_ranks == 1:
            payloads["attempt-2-profile.json"] = _canonical(
                _attempt(
                    qualification_id=qualification_id,
                    cell="agent",
                    controller_run_id=run_id,
                    workspace=workspace,
                    release_root=release_root,
                    ordinal=2,
                    nonce=nonce_two,
                    created_at_utc=created,
                )
            )
    else:
        nominal_release = runtime_root / "nominal-releases"
        fault_release = runtime_root / "fault-releases"
        controller = {
            "ambit_lammps_controller_allocation_node": expected_node,
            "ambit_lammps_controller_capture_enabled": True,
            "ambit_lammps_controller_fault_release_root": fault_release.as_posix(),
            "ambit_lammps_controller_nominal_release_root": nominal_release.as_posix(),
            "ambit_lammps_controller_release_timeout_seconds": 900,
        }
        specifications = (
            (
                "nominal-attempt-1-profile.json",
                "nominal",
                1,
                nonce_one,
                nominal_release,
            ),
            ("fault-attempt-1-profile.json", "fault", 1, nonce_two, fault_release),
            ("fault-attempt-2-profile.json", "fault", 2, nonce_three, fault_release),
        )
        for filename, cell, ordinal, nonce, release_root in specifications:
            payloads[filename] = _canonical(
                _attempt(
                    qualification_id=qualification_id,
                    cell=cell,
                    controller_run_id=f"{qualification_id}-{cell}",
                    workspace=runtime_root / f"{cell}-workspace",
                    release_root=release_root,
                    ordinal=ordinal,
                    nonce=nonce,
                    created_at_utc=created,
                )
            )
    payloads["controller-profile.json"] = _canonical(controller)
    payloads["profile-metadata.json"] = _canonical(
        {
            "controller_kind": controller_kind,
            "created_at_utc": created,
            "expected_node": expected_node,
            "initial_mpi_ranks": initial_mpi_ranks,
            "pki_profile_sha256": _sha256(pki_bytes),
            "qualification_id": qualification_id,
            "schema_version": "ambit.lammps-measurement-profiles/v0.1",
            "smoke_profile_sha256": _sha256(smoke_bytes),
        }
    )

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

