"""Independent verification of a sealed production-network lifecycle campaign."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .network_channel_lifecycle_qualification import (
    NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_MANIFEST_SCHEMA_V01,
    NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_PROVENANCE_SCHEMA_V01,
    NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_RESULT_SCHEMA_V01,
    NetworkChannelLifecycleQualificationError,
    NetworkChannelLifecycleScenario,
    validate_network_channel_lifecycle_failure,
)


NETWORK_CHANNEL_LIFECYCLE_CAMPAIGN_SCHEMA_V01 = (
    "ambit.network-channel-lifecycle-campaign/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_FILE_BYTES = 268_435_456


class NetworkChannelLifecycleCampaignError(ValueError):
    """Raised when a lifecycle campaign is incomplete or internally inconsistent."""


@dataclass(frozen=True)
class VerifiedNetworkChannelLifecycleCampaign:
    root: Path
    run_id: str
    node_name: str
    scenarios: tuple[NetworkChannelLifecycleScenario, ...]
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _regular_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    try:
        for path in root.rglob("*"):
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode):
                raise OSError("symlink")
            if stat.S_ISDIR(metadata.st_mode):
                continue
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > _MAXIMUM_FILE_BYTES:
                raise OSError("unsafe file")
            name = str(path.relative_to(root))
            if name in files or "\n" in name or "\r" in name:
                raise OSError("unsafe name")
            files[name] = path
    except OSError as exc:
        raise NetworkChannelLifecycleCampaignError(
            "campaign contains an unsafe entry"
        ) from exc
    return files


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAXIMUM_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelLifecycleCampaignError(
            "campaign artifact cannot be read"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkChannelLifecycleCampaignError(
            "campaign artifact changed while reading"
        )
    return payload


def _json(path: Path, fields: set[str], label: str) -> tuple[dict[str, object], bytes]:
    payload = _read(path)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelLifecycleCampaignError(f"{label} is invalid") from exc
    if not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload:
        raise NetworkChannelLifecycleCampaignError(f"{label} is invalid")
    return value, payload


def _bindings(value: object, label: str) -> dict[str, tuple[str, int]]:
    if not isinstance(value, list):
        raise NetworkChannelLifecycleCampaignError(f"{label} is invalid")
    result: dict[str, tuple[str, int]] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "size_bytes"}:
            raise NetworkChannelLifecycleCampaignError(f"{label} is invalid")
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or not name
            or name.startswith("/")
            or any(part in {"", ".", ".."} for part in name.split("/"))
            or name in result
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise NetworkChannelLifecycleCampaignError(f"{label} is invalid")
        result[name] = (digest, size)
    return result


def _verify_sha256sums(root: Path, files: dict[str, Path]) -> bytes:
    payload = _read(root / "SHA256SUMS")
    observed: dict[str, str] = {}
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise NetworkChannelLifecycleCampaignError("campaign checksum manifest is invalid") from exc
    for line in lines:
        if len(line) < 68 or line[64:68] != "  ./":
            raise NetworkChannelLifecycleCampaignError("campaign checksum manifest is invalid")
        digest, name = line[:64], line[68:]
        if _SHA256.fullmatch(digest) is None or not name or name in observed:
            raise NetworkChannelLifecycleCampaignError("campaign checksum manifest is invalid")
        observed[name] = digest
    expected = set(files) - {"SHA256SUMS"}
    if set(observed) != expected or list(observed) != sorted(observed):
        raise NetworkChannelLifecycleCampaignError(
            "campaign checksum manifest does not cover the exact file set"
        )
    for name, digest in observed.items():
        if hashlib.sha256(_read(files[name], allow_empty=True)).hexdigest() != digest:
            raise NetworkChannelLifecycleCampaignError("campaign checksum mismatch")
    return payload


def _provenance(root: Path, run_id: str) -> tuple[str, int, int]:
    try:
        lines = _read(root / "campaign-provenance.txt").decode("ascii").splitlines()
        pairs = [line.split("=", 1) for line in lines]
    except (UnicodeDecodeError, ValueError) as exc:
        raise NetworkChannelLifecycleCampaignError("campaign provenance is invalid") from exc
    if any(len(pair) != 2 for pair in pairs):
        raise NetworkChannelLifecycleCampaignError("campaign provenance is invalid")
    values = {key: value for key, value in pairs}
    expected_scenarios = ",".join(item.value for item in NetworkChannelLifecycleScenario)
    if (
        len(values) != len(pairs)
        or set(values)
        != {
            "schema", "run_id", "node", "scenarios",
            "runtime_source_manifest_sha256", "build_provenance_sha256",
            "readiness_timeout_seconds", "stop_timeout_seconds",
        }
        or values["schema"] != NETWORK_CHANNEL_LIFECYCLE_CAMPAIGN_SCHEMA_V01
        or values["run_id"] != run_id
        or not values["node"]
        or values["scenarios"] != expected_scenarios
        or _SHA256.fullmatch(values["runtime_source_manifest_sha256"]) is None
        or _SHA256.fullmatch(values["build_provenance_sha256"]) is None
        or not values["readiness_timeout_seconds"].isdigit()
        or int(values["readiness_timeout_seconds"]) < 1
        or not values["stop_timeout_seconds"].isdigit()
        or int(values["stop_timeout_seconds"]) < 1
    ):
        raise NetworkChannelLifecycleCampaignError("campaign provenance is invalid")
    return (
        values["node"],
        int(values["readiness_timeout_seconds"]),
        int(values["stop_timeout_seconds"]),
    )


def _verify_cell(
    root: Path,
    campaign_run_id: str,
    scenario: NetworkChannelLifecycleScenario,
    readiness_timeout_seconds: int,
    stop_timeout_seconds: int,
) -> None:
    cell = root / f"{scenario.value}-r1"
    run_id = f"{campaign_run_id}-{scenario.value}-r1"
    if cell.is_symlink() or not cell.is_dir():
        raise NetworkChannelLifecycleCampaignError("campaign cell is missing")
    files = _regular_files(cell)
    manifest, _ = _json(
        cell / "manifest.json", {"schema_version", "run_id", "scenario", "files"},
        "cell manifest",
    )
    if (
        manifest["schema_version"]
        != NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_MANIFEST_SCHEMA_V01
        or manifest["run_id"] != run_id
        or manifest["scenario"] != scenario.value
    ):
        raise NetworkChannelLifecycleCampaignError("cell manifest binding is invalid")
    bindings = _bindings(manifest["files"], "cell manifest")
    if set(bindings) != set(files) - {"manifest.json"}:
        raise NetworkChannelLifecycleCampaignError("cell manifest coverage is incomplete")
    for name, (digest, size) in bindings.items():
        payload = _read(files[name], allow_empty=True)
        if len(payload) != size or hashlib.sha256(payload).hexdigest() != digest:
            raise NetworkChannelLifecycleCampaignError("cell manifest checksum mismatch")
    result, _ = _json(
        cell / "qualification-result.json",
        {"schema_version", "scenario", "disposition", "failure_code", "failed_role", "failures"},
        "qualification result",
    )
    if (
        result["schema_version"]
        != NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_RESULT_SCHEMA_V01
        or result["scenario"] != scenario.value
        or result["disposition"] != "pass"
        or result["failures"] != []
    ):
        raise NetworkChannelLifecycleCampaignError("qualification result is not passing")
    provenance, _ = _json(
        cell / "provenance.json",
        {
            "schema_version", "run_id", "scenario", "cgroup_id", "cgroup_path",
            "readiness_timeout_seconds", "stop_timeout_seconds", "inputs",
            "build_provenance_sha256", "runtime_source_manifest_sha256",
        },
        "cell provenance",
    )
    if (
        provenance["schema_version"]
        != NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_PROVENANCE_SCHEMA_V01
        or provenance["run_id"] != run_id
        or provenance["scenario"] != scenario.value
        or isinstance(provenance["cgroup_id"], bool)
        or not isinstance(provenance["cgroup_id"], int)
        or provenance["cgroup_id"] < 1
        or not isinstance(provenance["cgroup_path"], str)
        or not provenance["cgroup_path"].startswith("/")
        or isinstance(provenance["readiness_timeout_seconds"], bool)
        or not isinstance(provenance["readiness_timeout_seconds"], int)
        or provenance["readiness_timeout_seconds"] < 1
        or provenance["readiness_timeout_seconds"] != readiness_timeout_seconds
        or isinstance(provenance["stop_timeout_seconds"], bool)
        or not isinstance(provenance["stop_timeout_seconds"], int)
        or provenance["stop_timeout_seconds"] < 1
        or provenance["stop_timeout_seconds"] != stop_timeout_seconds
        or not isinstance(provenance["build_provenance_sha256"], str)
        or provenance["build_provenance_sha256"]
        != hashlib.sha256(_read(cell / "build-provenance.txt")).hexdigest()
        or not isinstance(provenance["runtime_source_manifest_sha256"], str)
        or provenance["runtime_source_manifest_sha256"]
        != hashlib.sha256(_read(cell / "runtime-source-SHA256SUMS")).hexdigest()
    ):
        raise NetworkChannelLifecycleCampaignError("cell provenance binding is invalid")
    inputs = provenance["inputs"]
    if not isinstance(inputs, list):
        raise NetworkChannelLifecycleCampaignError("cell provenance inputs are invalid")
    expected_inputs = {
        "cgroup-probe", "lifecycle-fault-collector", "lifecycle-bpf",
        "connect-collector", "connect-bpf", "dns-collector", "dns-bpf",
        "subject-executable", "runtime-identity",
    }
    observed_inputs: set[str] = set()
    for item in inputs:
        if not isinstance(item, dict) or set(item) != {"name", "path", "sha256"}:
            raise NetworkChannelLifecycleCampaignError("cell provenance inputs are invalid")
        name, path, digest = item["name"], item["path"], item["sha256"]
        if (
            not isinstance(name, str)
            or name in observed_inputs
            or not isinstance(path, str)
            or not path.startswith("/")
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
        ):
            raise NetworkChannelLifecycleCampaignError("cell provenance inputs are invalid")
        observed_inputs.add(name)
    if observed_inputs != expected_inputs:
        raise NetworkChannelLifecycleCampaignError("cell provenance inputs are incomplete")
    try:
        verified = validate_network_channel_lifecycle_failure(
            cell / "runtime-evidence", run_id, scenario
        )
    except NetworkChannelLifecycleQualificationError as exc:
        raise NetworkChannelLifecycleCampaignError(
            "runtime failure package is invalid"
        ) from exc
    if verified.disposition != "pass":
        raise NetworkChannelLifecycleCampaignError("runtime failure does not match cell")
    if (
        result["failure_code"] != verified.failure_code
        or result["failed_role"] != verified.failed_role
    ):
        raise NetworkChannelLifecycleCampaignError(
            "qualification result disagrees with runtime failure"
        )


def verify_network_channel_lifecycle_campaign(
    root: Path, run_id: str
) -> VerifiedNetworkChannelLifecycleCampaign:
    """Verify exact campaign membership, checksums, cell packages, and semantics."""

    directory = Path(root)
    if (
        not directory.is_absolute()
        or directory.is_symlink()
        or not directory.is_dir()
        or not isinstance(run_id, str)
        or not run_id
        or run_id != run_id.strip()
    ):
        raise NetworkChannelLifecycleCampaignError("campaign inputs are invalid")
    files = _regular_files(directory)
    if "SHA256SUMS" not in files or "campaign-provenance.txt" not in files:
        raise NetworkChannelLifecycleCampaignError("campaign control files are missing")
    manifest = _verify_sha256sums(directory, files)
    node_name, readiness_timeout_seconds, stop_timeout_seconds = _provenance(
        directory, run_id
    )
    expected_directories = {f"{item.value}-r1" for item in NetworkChannelLifecycleScenario}
    observed_directories = {
        path.name for path in directory.iterdir() if path.is_dir() and not path.is_symlink()
    }
    if observed_directories != expected_directories:
        raise NetworkChannelLifecycleCampaignError("campaign scenario set is incomplete")
    for scenario in NetworkChannelLifecycleScenario:
        _verify_cell(
            directory,
            run_id,
            scenario,
            readiness_timeout_seconds,
            stop_timeout_seconds,
        )
    return VerifiedNetworkChannelLifecycleCampaign(
        directory,
        run_id,
        node_name,
        tuple(NetworkChannelLifecycleScenario),
        hashlib.sha256(manifest).hexdigest(),
    )
