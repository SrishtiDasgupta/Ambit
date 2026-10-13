"""Read-only verification of one sealed DNS semantic-calibration campaign."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .network_dns_calibration_capture import (
    build_dns_calibration_stream_from_files_v01,
)
from .network_dns_calibration_linux_v01 import qualification_cell
from .network_sensor_qualification_validator import (
    validate_network_qualification_cell,
)
from .schemas.network_sensor_qualification import (
    NetworkQualificationDisposition,
    NetworkQualificationProfile,
)
from .schemas.network_sensor_records import NetworkSensorContext
from .storage.json_network_sensor_qualification import (
    read_network_qualification_cell,
    read_network_qualification_result,
    read_network_qualification_topology,
    read_network_qualification_workload,
)
from .storage.jsonl_network_sensor_records import read_network_sensor_stream


_PROFILES = (
    NetworkQualificationProfile.DNS_SUCCESS,
    NetworkQualificationProfile.DNS_NO_ANSWER,
    NetworkQualificationProfile.DNS_FAILURE,
)
_CELL_FILES = frozenset(
    {
        "cell.json",
        "collector-terminal.json",
        "network.jsonl",
        "network.raw",
        "qualification-result.json",
        "topology.json",
        "workload.json",
    }
)
_PROVENANCE_FIELDS = frozenset(
    {
        "schema",
        "run_id",
        "node",
        "profiles",
        "collector_sha256",
        "bpf_object_sha256",
        "cgroup_probe_sha256",
        "build_provenance_sha256",
        "python_sha256",
        "runtime_source_manifest_sha256",
        "semantic_scope",
    }
)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class NetworkDnsCalibrationCampaignError(RuntimeError):
    """Raised when sealed DNS calibration evidence cannot prove its claim."""


@dataclass(frozen=True)
class NetworkDnsCalibrationCampaignVerification:
    """Bounded result of independently verifying a DNS calibration campaign."""

    run_id: str
    node_name: str
    profiles: tuple[str, ...]
    event_counts: tuple[int, ...]
    manifest_sha256: str


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_files() -> frozenset[str]:
    names = {"build-provenance.txt", "campaign-provenance.txt"}
    for profile in _PROFILES:
        names.update(f"{profile.value}-r1/{name}" for name in _CELL_FILES)
    return frozenset(names)


def _verify_manifest(root: Path) -> str:
    manifest = root / "SHA256SUMS"
    if manifest.is_symlink() or not manifest.is_file():
        raise NetworkDnsCalibrationCampaignError("campaign checksum manifest is missing")
    expected = _expected_files()
    observed: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise NetworkDnsCalibrationCampaignError("campaign contains a symbolic link")
        relative = path.relative_to(root).as_posix()
        if path.is_file() and relative != "SHA256SUMS":
            observed.add(relative)
        elif path.is_dir() and relative not in {
            f"{profile.value}-r1" for profile in _PROFILES
        }:
            raise NetworkDnsCalibrationCampaignError(
                "campaign contains an unexpected directory"
            )
        elif not path.is_file() and not path.is_dir():
            raise NetworkDnsCalibrationCampaignError("campaign contains an unsafe entry")
    if observed != expected:
        raise NetworkDnsCalibrationCampaignError(
            "campaign checksum manifest cannot cover the complete expected campaign"
        )
    try:
        lines = manifest.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise NetworkDnsCalibrationCampaignError(
            "campaign checksum manifest cannot be read"
        ) from exc
    declared: dict[str, str] = {}
    for line in lines:
        pieces = line.split("  ", 1)
        name = pieces[1][2:] if len(pieces) == 2 and pieces[1].startswith("./") else ""
        pure = PurePosixPath(name)
        if (
            len(pieces) != 2
            or _SHA256.fullmatch(pieces[0]) is None
            or not name
            or pure.is_absolute()
            or ".." in pure.parts
            or pure.as_posix() != name
            or name in declared
        ):
            raise NetworkDnsCalibrationCampaignError(
                "campaign checksum manifest is malformed"
            )
        declared[name] = pieces[0]
    if set(declared) != expected:
        raise NetworkDnsCalibrationCampaignError(
            "campaign checksum manifest does not cover the complete campaign"
        )
    for name, digest in declared.items():
        if _sha256(root / name) != digest:
            raise NetworkDnsCalibrationCampaignError(
                f"campaign checksum disagrees for {name}"
            )
    return _sha256(manifest)


def _provenance(root: Path, expected_run_id: str, expected_node: str) -> None:
    try:
        lines = (root / "campaign-provenance.txt").read_text(
            encoding="ascii"
        ).splitlines()
        entries = [line.split("=", 1) for line in lines]
    except (OSError, UnicodeError) as exc:
        raise NetworkDnsCalibrationCampaignError("campaign provenance cannot be read") from exc
    if any(len(item) != 2 or not item[0] or not item[1] for item in entries):
        raise NetworkDnsCalibrationCampaignError("campaign provenance is malformed")
    values = dict(entries)
    if len(values) != len(entries) or set(values) != _PROVENANCE_FIELDS:
        raise NetworkDnsCalibrationCampaignError("campaign provenance boundary is invalid")
    if (
        _IDENTIFIER.fullmatch(expected_run_id) is None
        or _IDENTIFIER.fullmatch(expected_node) is None
        or values["schema"] != "ambit.network-dns-calibration-campaign/v0.1"
        or values["run_id"] != expected_run_id
        or values["node"] != expected_node
        or values["profiles"] != ",".join(profile.value for profile in _PROFILES)
        or values["semantic_scope"] != "controlled-ipv4-udp-in-a-query-response"
    ):
        raise NetworkDnsCalibrationCampaignError("campaign provenance identity disagrees")
    digest_fields = _PROVENANCE_FIELDS - {
        "schema", "run_id", "node", "profiles", "semantic_scope"
    }
    if any(_SHA256.fullmatch(values[field]) is None for field in digest_fields):
        raise NetworkDnsCalibrationCampaignError("campaign provenance digest is invalid")
    if _sha256(root / "build-provenance.txt") != values["build_provenance_sha256"]:
        raise NetworkDnsCalibrationCampaignError("build provenance digest disagrees")


def verify_network_dns_calibration_campaign_v01(
    campaign_root: Path,
    *,
    expected_run_id: str,
    expected_node: str,
) -> NetworkDnsCalibrationCampaignVerification:
    """Verify the sealed tree and recompute every result from raw evidence."""

    root = Path(campaign_root)
    if root.is_symlink() or not root.is_dir():
        raise NetworkDnsCalibrationCampaignError("campaign root must be a real directory")
    manifest_sha256 = _verify_manifest(root)
    _provenance(root, expected_run_id, expected_node)
    event_counts: list[int] = []
    for profile in _PROFILES:
        directory = root / f"{profile.value}-r1"
        expected_cell = qualification_cell(profile)
        observed_cell = read_network_qualification_cell(directory / "cell.json")
        if observed_cell != expected_cell:
            raise NetworkDnsCalibrationCampaignError(
                f"{expected_cell.cell_id} disagrees with its frozen cell"
            )
        records = read_network_sensor_stream(directory / "network.jsonl")
        context = records[0]
        if not isinstance(context, NetworkSensorContext):
            raise NetworkDnsCalibrationCampaignError(
                f"{expected_cell.cell_id} has no context"
            )
        source_records = build_dns_calibration_stream_from_files_v01(
            context,
            directory / "network.raw",
            directory / "collector-terminal.json",
        )
        if source_records != records:
            raise NetworkDnsCalibrationCampaignError(
                f"{expected_cell.cell_id} derived stream disagrees with raw evidence"
            )
        workload = read_network_qualification_workload(directory / "workload.json")
        topology = read_network_qualification_topology(directory / "topology.json")
        recomputed = validate_network_qualification_cell(
            observed_cell, source_records, workload, topology
        )
        stored = read_network_qualification_result(
            directory / "qualification-result.json"
        )
        if recomputed != stored or recomputed.disposition is not NetworkQualificationDisposition.PASS:
            raise NetworkDnsCalibrationCampaignError(
                f"{expected_cell.cell_id} independent qualification disagrees"
            )
        assert recomputed.observed_events is not None
        event_counts.append(recomputed.observed_events)
    return NetworkDnsCalibrationCampaignVerification(
        expected_run_id,
        expected_node,
        tuple(profile.value for profile in _PROFILES),
        tuple(event_counts),
        manifest_sha256,
    )
