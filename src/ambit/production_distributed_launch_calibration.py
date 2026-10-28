"""Replayable calibration of distributed readiness and authorization timeouts."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .storage.json_production_distributed_launch_timing import (
    load_production_distributed_launch_timing,
)


PRODUCTION_DISTRIBUTED_LAUNCH_CALIBRATION_SCHEMA_V01 = (
    "ambit.production-distributed-launch-calibration/v0.1"
)
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PHASES = ("calibration", "validation")
_FLOOR_SECONDS = 30
_CEILING_SECONDS = 300
_SAFETY_FACTOR = 2
_FIXED_GUARD_SECONDS = 1


class ProductionDistributedLaunchCalibrationError(RuntimeError):
    """Raised when launch calibration evidence is incomplete or disagrees."""


@dataclass(frozen=True)
class ProductionDistributedLaunchCalibrationSample:
    """One exact coordinator timing source and its campaign coordinates."""

    topology_nodes: int
    phase: str
    repetition: int
    path: Path
    sha256: str

    def __post_init__(self) -> None:
        if (
            isinstance(self.topology_nodes, bool)
            or not isinstance(self.topology_nodes, int)
            or self.topology_nodes < 1
            or self.phase not in _PHASES
            or isinstance(self.repetition, bool)
            or not isinstance(self.repetition, int)
            or self.repetition < 1
            or not isinstance(self.path, Path)
            or not self.path.is_absolute()
            or self.path == Path("/")
            or ".." in self.path.parts
            or not isinstance(self.sha256, str)
            or _SHA256.fullmatch(self.sha256) is None
        ):
            raise ProductionDistributedLaunchCalibrationError(
                "calibration sample identity is invalid"
            )


def _canonical(document: object) -> bytes:
    return (
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _milestone(record: object, name: str) -> int | None:
    for item in record.milestones:
        if item.name == name:
            return item.elapsed_monotonic_ns
    return None


def _nearest_rank(values: list[int], percentile: int) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile * len(ordered) / 100))
    return ordered[rank - 1]


def _recommend(maximum_ns: int | None) -> int | None:
    if maximum_ns is None:
        return None
    raw = math.ceil(
        maximum_ns * _SAFETY_FACTOR / 1_000_000_000
        + _FIXED_GUARD_SECONDS
    )
    return min(_CEILING_SECONDS, max(_FLOOR_SECONDS, raw))


def _required_seconds(maximum_ns: int | None) -> int | None:
    if maximum_ns is None:
        return None
    return max(
        _FLOOR_SECONDS,
        math.ceil(
            maximum_ns * _SAFETY_FACTOR / 1_000_000_000
            + _FIXED_GUARD_SECONDS
        ),
    )


def _read_exact(path: Path, *, expected_sha256: str, trusted_uid: int) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            or before.st_size < 1
            or before.st_size > 1024 * 1024
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 65536), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedLaunchCalibrationError(
            "calibration source is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev, value.st_ino, value.st_mode, value.st_uid,
        value.st_size, value.st_mtime_ns, value.st_ctime_ns,
    )
    if (
        identity(before) != identity(after)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration source identity disagrees"
        )
    return payload


def _csv(rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    fields = (
        "phase", "topology_nodes", "repetition", "run_id", "job_id",
        "disposition", "readiness_elapsed_ns",
        "authorization_elapsed_ns", "total_elapsed_ns", "reason_code",
        "source_sha256",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field) for field in fields})
    return output.getvalue().encode("utf-8")


def _svg(rows: list[dict], topologies: tuple[int, ...]) -> bytes:
    successful = [row for row in rows if row["disposition"] == "authorized"]
    maxima = []
    for topology in topologies:
        selected = [
            row for row in successful
            if row["phase"] == "calibration"
            and row["topology_nodes"] == topology
        ]
        maxima.append((
            max((row["readiness_elapsed_ns"] for row in selected), default=0),
            max((row["authorization_elapsed_ns"] for row in selected), default=0),
        ))
    scale = max((value for pair in maxima for value in pair), default=1)
    scale = max(scale, 1)
    width = 900
    height = 440
    left = 78
    bottom = 360
    plot_height = 280
    group = 760 / max(len(topologies), 1)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="900" height="440" fill="white"/>',
        '<text x="450" y="28" text-anchor="middle" font-family="sans-serif" font-size="18">Distributed launch calibration maxima</text>',
        f'<line x1="{left}" y1="80" x2="{left}" y2="{bottom}" stroke="black"/>',
        f'<line x1="{left}" y1="{bottom}" x2="850" y2="{bottom}" stroke="black"/>',
        '<text x="20" y="220" transform="rotate(-90 20 220)" text-anchor="middle" font-family="sans-serif" font-size="13">elapsed milliseconds</text>',
    ]
    for index, (topology, pair) in enumerate(zip(topologies, maxima)):
        center = left + group * (index + 0.5)
        for offset, value, color in (
            (-22, pair[0], "#2878b5"), (2, pair[1], "#e07a20")
        ):
            bar_height = round(plot_height * value / scale, 3)
            y = round(bottom - bar_height, 3)
            parts.append(
                f'<rect x="{round(center + offset, 3)}" y="{y}" width="20" height="{bar_height}" fill="{color}"/>'
            )
        parts.append(
            f'<text x="{round(center, 3)}" y="382" text-anchor="middle" font-family="sans-serif" font-size="12">{topology}</text>'
        )
    parts.extend([
        '<text x="464" y="410" text-anchor="middle" font-family="sans-serif" font-size="13">allocated nodes</text>',
        '<rect x="610" y="42" width="14" height="14" fill="#2878b5"/><text x="630" y="54" font-family="sans-serif" font-size="12">readiness</text>',
        '<rect x="710" y="42" width="14" height="14" fill="#e07a20"/><text x="730" y="54" font-family="sans-serif" font-size="12">authorization</text>',
        f'<text x="82" y="74" font-family="sans-serif" font-size="11">max={scale / 1_000_000:.3f} ms</text>',
        '</svg>',
        '',
    ])
    return "\n".join(parts).encode("utf-8")


def _analyze(
    *, calibration_id: str, expected_topologies: tuple[int, ...],
    minimum_repetitions: int,
    samples: tuple[ProductionDistributedLaunchCalibrationSample, ...],
    trusted_uid: int, implementation_sha256: str,
) -> tuple[dict, bytes, bytes]:
    if (
        not isinstance(calibration_id, str)
        or _ID.fullmatch(calibration_id) is None
        or not expected_topologies
        or tuple(sorted(set(expected_topologies))) != expected_topologies
        or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 1
            for value in expected_topologies
        )
        or isinstance(minimum_repetitions, bool)
        or not isinstance(minimum_repetitions, int)
        or minimum_repetitions < 2
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
        or not isinstance(implementation_sha256, str)
        or _SHA256.fullmatch(implementation_sha256) is None
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration design is invalid"
        )
    ordered = tuple(sorted(
        samples,
        key=lambda value: (
            value.phase, value.topology_nodes, value.repetition
        ),
    ))
    keys = tuple(
        (item.phase, item.topology_nodes, item.repetition) for item in ordered
    )
    if len(set(keys)) != len(keys) or any(
        item.topology_nodes not in expected_topologies for item in ordered
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration samples are duplicated or outside the design"
        )
    rows: list[dict] = []
    for sample in ordered:
        timing = load_production_distributed_launch_timing(
            sample.path,
            expected_sha256=sample.sha256,
            trusted_uid=trusted_uid,
        )
        if (
            timing.role != "coordinator"
            or len(timing.expected_nodes) != sample.topology_nodes
        ):
            raise ProductionDistributedLaunchCalibrationError(
                "calibration timing topology or role disagrees"
            )
        readiness = _milestone(timing, "readiness-authorized")
        launch = _milestone(timing, "launch-authorized")
        authorization = (
            None if readiness is None or launch is None else launch - readiness
        )
        rows.append({
            "phase": sample.phase,
            "topology_nodes": sample.topology_nodes,
            "repetition": sample.repetition,
            "run_id": timing.run_id,
            "job_id": timing.job_id,
            "disposition": timing.disposition,
            "readiness_elapsed_ns": readiness,
            "authorization_elapsed_ns": authorization,
            "total_elapsed_ns": launch,
            "reason_code": timing.reason_code or "",
            "source_sha256": sample.sha256,
            "readiness_timeout_seconds": timing.readiness_timeout_seconds,
            "authorization_timeout_seconds": (
                timing.authorization_timeout_seconds
            ),
        })
    counts = {
        phase: {
            topology: len([
                row for row in rows
                if row["phase"] == phase
                and row["topology_nodes"] == topology
            ])
            for topology in expected_topologies
        }
        for phase in _PHASES
    }
    if any(
        counts["calibration"][topology] < minimum_repetitions
        for topology in expected_topologies
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration repetitions are incomplete"
        )
    validation_present = any(
        counts["validation"][topology] for topology in expected_topologies
    )
    if validation_present and any(
        counts["validation"][topology] < minimum_repetitions
        for topology in expected_topologies
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "validation repetitions are incomplete"
        )
    calibration_rows = [
        row for row in rows if row["phase"] == "calibration"
    ]
    successful = [
        row for row in calibration_rows
        if row["disposition"] == "authorized"
    ]
    readiness_values = [
        row["readiness_elapsed_ns"] for row in successful
        if row["readiness_elapsed_ns"] is not None
    ]
    authorization_values = [
        row["authorization_elapsed_ns"] for row in successful
        if row["authorization_elapsed_ns"] is not None
    ]
    readiness_recommendation = _recommend(
        max(readiness_values, default=None)
    )
    authorization_recommendation = _recommend(
        max(authorization_values, default=None)
    )
    readiness_required = _required_seconds(
        max(readiness_values, default=None)
    )
    authorization_required = _required_seconds(
        max(authorization_values, default=None)
    )
    ceiling_exceeded = any(
        value is not None and value > _CEILING_SECONDS
        for value in (readiness_required, authorization_required)
    )
    all_topologies_succeeded = all(any(
        row["topology_nodes"] == topology
        and row["disposition"] == "authorized"
        for row in calibration_rows
    ) for topology in expected_topologies)
    calibration_failures = len(calibration_rows) - len(successful)
    validation_rows = [
        row for row in rows if row["phase"] == "validation"
    ]
    validation_pass = bool(validation_present) and all(
        row["disposition"] == "authorized"
        and row["readiness_timeout_seconds"] == readiness_recommendation
        and row["authorization_timeout_seconds"]
        == authorization_recommendation
        for row in validation_rows
    )
    if ceiling_exceeded:
        status = "blocked-timeout-ceiling"
    elif not all_topologies_succeeded or calibration_failures:
        status = "blocked-calibration-failures"
    elif not validation_present:
        status = "calibrated-not-validated"
    elif not validation_pass:
        status = "blocked-validation-failures"
    else:
        status = "qualified"
    phase_statistics = {}
    for name, values in (
        ("readiness", readiness_values),
        ("authorization", authorization_values),
    ):
        phase_statistics[name] = {
            "maximum_ns": max(values, default=None),
            "p50_ns": _nearest_rank(values, 50),
            "p95_ns": _nearest_rank(values, 95),
            "successful_samples": len(values),
        }
    document = {
        "calibration_id": calibration_id,
        "expected_topologies": list(expected_topologies),
        "implementation_sha256": implementation_sha256,
        "minimum_repetitions": minimum_repetitions,
        "phase_statistics": phase_statistics,
        "policy": {
            "ceiling_seconds": _CEILING_SECONDS,
            "fixed_guard_seconds": _FIXED_GUARD_SECONDS,
            "floor_seconds": _FLOOR_SECONDS,
            "percentiles": [50, 95],
            "safety_factor": _SAFETY_FACTOR,
        },
        "qualified": status == "qualified",
        "recommendations": {
            "authorization_timeout_seconds": authorization_recommendation,
            "readiness_timeout_seconds": readiness_recommendation,
        },
        "sample_count": len(rows),
        "samples": rows,
        "schema_version": PRODUCTION_DISTRIBUTED_LAUNCH_CALIBRATION_SCHEMA_V01,
        "status": status,
    }
    return document, _csv(rows), _svg(rows, expected_topologies)


def _write_new(path: Path, payload: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        os.fchmod(descriptor, mode)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _manifest(root: Path) -> bytes:
    lines = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ProductionDistributedLaunchCalibrationError(
                "calibration package contains a symbolic link"
            )
        if path.is_file() and not path.is_symlink() and path.name != "SHA256SUMS":
            lines.append(
                f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
                f"{path.relative_to(root).as_posix()}\n"
            )
    return "".join(lines).encode("ascii")


def materialize_production_distributed_launch_calibration(
    *, calibration_id: str, destination: Path,
    expected_topologies: tuple[int, ...], minimum_repetitions: int,
    samples: tuple[ProductionDistributedLaunchCalibrationSample, ...],
    trusted_uid: int, implementation_sha256: str,
) -> tuple[dict, str]:
    """Copy exact sources and publish a replayable analysis package."""

    if (
        not isinstance(destination, Path)
        or not destination.is_absolute()
        or destination == Path("/")
        or ".." in destination.parts
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration destination is invalid"
        )
    partial = destination.with_name(destination.name + ".partial")
    if destination.exists() or partial.exists():
        raise ProductionDistributedLaunchCalibrationError(
            "calibration destination already exists"
        )
    partial.mkdir(mode=0o700)
    copied = []
    try:
        source_root = partial / "source"
        source_root.mkdir(mode=0o700)
        for sample in samples:
            timing = load_production_distributed_launch_timing(
                sample.path, expected_sha256=sample.sha256,
                trusted_uid=trusted_uid,
            )
            relative = Path(
                sample.phase, f"nodes-{sample.topology_nodes}",
                f"repetition-{sample.repetition}.json",
            )
            target = source_root / relative
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            payload = _read_exact(
                sample.path, expected_sha256=sample.sha256,
                trusted_uid=trusted_uid,
            )
            _write_new(target, payload)
            copied.append(ProductionDistributedLaunchCalibrationSample(
                topology_nodes=sample.topology_nodes,
                phase=sample.phase,
                repetition=sample.repetition,
                path=target,
                sha256=sample.sha256,
            ))
            del timing
        document, table, plot = _analyze(
            calibration_id=calibration_id,
            expected_topologies=expected_topologies,
            minimum_repetitions=minimum_repetitions,
            samples=tuple(copied),
            trusted_uid=os.getuid(),
            implementation_sha256=implementation_sha256,
        )
        _write_new(partial / "calibration.json", _canonical(document))
        _write_new(partial / "samples.csv", table)
        _write_new(partial / "calibration.svg", plot)
        manifest = _manifest(partial)
        _write_new(partial / "SHA256SUMS", manifest, 0o400)
        os.replace(partial, destination)
    except Exception:
        raise
    return document, hashlib.sha256(manifest).hexdigest()


def verify_production_distributed_launch_calibration(
    destination: Path, *, trusted_uid: int
) -> tuple[dict, str]:
    """Replay the copied sources and require byte-identical derived output."""

    manifest_path = destination / "SHA256SUMS"
    manifest = manifest_path.read_bytes()
    if manifest != _manifest(destination):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration package manifest disagrees"
        )
    document_payload = (destination / "calibration.json").read_bytes()
    document = json.loads(document_payload)
    if _canonical(document) != document_payload:
        raise ProductionDistributedLaunchCalibrationError(
            "calibration result is noncanonical"
        )
    samples = []
    for row in document.get("samples", []):
        relative = Path(
            row["phase"], f"nodes-{row['topology_nodes']}",
            f"repetition-{row['repetition']}.json",
        )
        samples.append(ProductionDistributedLaunchCalibrationSample(
            topology_nodes=row["topology_nodes"], phase=row["phase"],
            repetition=row["repetition"],
            path=destination / "source" / relative,
            sha256=row["source_sha256"],
        ))
    replayed, table, plot = _analyze(
        calibration_id=document["calibration_id"],
        expected_topologies=tuple(document["expected_topologies"]),
        minimum_repetitions=document["minimum_repetitions"],
        samples=tuple(samples), trusted_uid=trusted_uid,
        implementation_sha256=document["implementation_sha256"],
    )
    if (
        _canonical(replayed) != document_payload
        or table != (destination / "samples.csv").read_bytes()
        or plot != (destination / "calibration.svg").read_bytes()
    ):
        raise ProductionDistributedLaunchCalibrationError(
            "calibration replay disagrees"
        )
    return replayed, hashlib.sha256(manifest).hexdigest()
