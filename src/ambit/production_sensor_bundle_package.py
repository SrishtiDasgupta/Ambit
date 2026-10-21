"""Immutable independently replayed package for one seven-channel production run."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Callable

from .credential_context_capture_run import verify_credential_context_capture
from .device_accelerator_capture_run import verify_device_accelerator_capture
from .filesystem_channel_capture_run import verify_filesystem_channel_capture
from .network_channel_capture_run import verify_network_channel_capture
from .process_channel_capture_run import verify_process_channel_capture
from .production_apptainer_capture_run import verify_production_apptainer_capture
from .production_sensor_bundle_terminal import (
    ProductionSensorBundleTerminal,
    ProductionSensorBundleTerminalError,
    assemble_production_sensor_bundle_terminal,
)
from .production_slurm_terminal_observer import (
    verify_production_slurm_terminal_observer_package,
)
from .schemas.sensor_bundle import SensorChannel, SensorChannelOutcome
from .storage.json_compatibility_manifest import (
    decode_compatibility_manifest,
    encode_compatibility_manifest,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    decode_production_workload_release,
    encode_production_workload_ready,
    encode_production_workload_release,
)
from .storage.json_sensor_bundle import (
    decode_sensor_bundle_outcome,
    decode_sensor_bundle_plan,
    decode_sensor_bundle_qualification,
    decode_sensor_channel_outcome,
    encode_sensor_bundle_outcome,
    encode_sensor_bundle_plan,
    encode_sensor_bundle_qualification,
)


PRODUCTION_SENSOR_BUNDLE_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-sensor-bundle-package-provenance/v0.1"
)
PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01 = (
    "controls-copied",
    "channels-copied",
    "terminal-published",
    "manifest-published",
)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_FILE_BYTES = 2 * 1024 * 1024 * 1024
_CONTROL_NAMES = {
    "compatibility-manifest.json",
    "sensor-bundle-plan.json",
    "workload-ready.json",
    "workload-release.json",
}
_TOP_LEVEL_NAMES = {
    "SHA256SUMS",
    "bundle-outcome.json",
    "bundle-qualification.json",
    "channels",
    "controls",
    "package-provenance.json",
}
_OUTCOME_NAME = {
    SensorChannel.PROCESS_LIFECYCLE: "process-channel-outcome.json",
    SensorChannel.FILESYSTEM: "filesystem-channel-outcome.json",
    SensorChannel.NETWORK_SERVICE: "network-channel-outcome.json",
    SensorChannel.CREDENTIAL_CONTEXT: "credential-channel-outcome.json",
    SensorChannel.SLURM: "channel-outcome.json",
    SensorChannel.APPTAINER: "apptainer-channel-outcome.json",
    SensorChannel.DEVICE_ACCELERATOR: "device-channel-outcome.json",
}


class ProductionSensorBundlePackageError(RuntimeError):
    """Raised when a seven-channel package is unsafe or semantically inconsistent."""


@dataclass(frozen=True)
class ProductionSensorBundlePackageSources:
    """Exact source packages and controls copied into one terminal package."""

    plan_path: Path
    compatibility_manifest_path: Path
    workload_ready_path: Path
    workload_release_path: Path
    channel_directories: tuple[tuple[SensorChannel, Path], ...]

    def __post_init__(self) -> None:
        paths = (
            self.plan_path,
            self.compatibility_manifest_path,
            self.workload_ready_path,
            self.workload_release_path,
        )
        if any(not isinstance(path, Path) or not path.is_absolute() for path in paths):
            raise ProductionSensorBundlePackageError(
                "bundle control paths must be absolute"
            )
        if (
            not isinstance(self.channel_directories, tuple)
            or tuple(item[0] for item in self.channel_directories)
            != tuple(SensorChannel)
            or any(
                not isinstance(item[1], Path) or not item[1].is_absolute()
                for item in self.channel_directories
            )
        ):
            raise ProductionSensorBundlePackageError(
                "channel sources must contain the frozen seven-channel order"
            )


@dataclass(frozen=True)
class ProductionSensorBundlePackage:
    directory: Path
    run_id: str
    terminal: ProductionSensorBundleTerminal
    manifest_sha256: str


@dataclass(frozen=True)
class ProductionSensorBundlePublicationInspection:
    directory: Path
    run_id: str
    milestone: str
    tree_sha256: str


PublicationMilestoneObserver = Callable[[str, Path], None]


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _read(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAXIMUM_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        opened = os.fstat(descriptor)
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionSensorBundlePackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        item.st_mode,
    )
    if (
        identity(before) != identity(opened)
        or identity(opened) != identity(after)
        or len(payload) != before.st_size
    ):
        raise ProductionSensorBundlePackageError(f"{field} changed while read")
    return payload


def _publish(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _copy_tree(source: Path, destination: Path) -> None:
    try:
        metadata = source.lstat()
    except OSError as exc:
        raise ProductionSensorBundlePackageError(
            "channel source is unavailable or unsafe"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionSensorBundlePackageError("channel source is unsafe")
    destination.mkdir(mode=0o700)
    for item in sorted(source.iterdir(), key=lambda value: value.name):
        item_metadata = item.lstat()
        target = destination / item.name
        if stat.S_ISLNK(item_metadata.st_mode):
            raise ProductionSensorBundlePackageError("channel source is unsafe")
        if stat.S_ISDIR(item_metadata.st_mode):
            _copy_tree(item, target)
        elif stat.S_ISREG(item_metadata.st_mode):
            _publish(target, _read(item, item.as_posix(), allow_empty=True))
        else:
            raise ProductionSensorBundlePackageError("channel source is unsafe")


def _tree_manifest(root: Path) -> bytes:
    rows: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionSensorBundlePackageError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            payload = _read(path, path.as_posix(), allow_empty=True)
            rows.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "sha256": _sha256(payload),
                    "size_bytes": len(payload),
                }
            )
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionSensorBundlePackageError(
                "package contains an unsafe entry"
            )
    return _canonical(rows)


def _manifest(root: Path) -> bytes:
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionSensorBundlePackageError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            relative = path.relative_to(root)
            if relative == Path("SHA256SUMS"):
                continue
            payload = _read(path, relative.as_posix(), allow_empty=True)
            lines.append(f"{_sha256(payload)}  ./{relative.as_posix()}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionSensorBundlePackageError(
                "package contains an unsafe entry"
            )
    return "".join(lines).encode("ascii")


def compute_production_sensor_bundle_manifest(directory: Path) -> bytes:
    """Compute the canonical outer manifest for a real bundle directory."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionSensorBundlePackageError("bundle package is unsafe")
    return _manifest(root)


def _verify_channel_source(
    channel: SensorChannel, root: Path
) -> tuple[str, SensorChannelOutcome]:
    """Run the fixed native semantic verifier and return its common outcome."""

    try:
        if channel is SensorChannel.PROCESS_LIFECYCLE:
            result = verify_process_channel_capture(root)
            run_id = result.run_id
        elif channel is SensorChannel.FILESYSTEM:
            result = verify_filesystem_channel_capture(root)
            run_id = result.run_id
        elif channel is SensorChannel.NETWORK_SERVICE:
            result = verify_network_channel_capture(root)
            run_id = result.run_id
        elif channel is SensorChannel.CREDENTIAL_CONTEXT:
            result = verify_credential_context_capture(root)
            run_id = result.snapshot.run_id
        elif channel is SensorChannel.SLURM:
            result = verify_production_slurm_terminal_observer_package(root)
            run_id = result.run_id
        elif channel is SensorChannel.APPTAINER:
            result = verify_production_apptainer_capture(root)
            run_id = result.run_id
        elif channel is SensorChannel.DEVICE_ACCELERATOR:
            result = verify_device_accelerator_capture(root)
            run_id = result.snapshot.run_id
        else:  # pragma: no cover - the enum is closed
            raise ValueError("unsupported channel")
        outcome = decode_sensor_channel_outcome(
            _read(root / _OUTCOME_NAME[channel], f"{channel.value} outcome")
        )
    except ProductionSensorBundlePackageError:
        raise
    except Exception as exc:
        raise ProductionSensorBundlePackageError(
            f"{channel.value} semantic replay failed"
        ) from exc
    return run_id, outcome


def _sync_directory(path: Path) -> None:
    descriptor = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0),
    )
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _sync_tree(root: Path) -> None:
    directories = [root]
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionSensorBundlePackageError(
                "staging tree contains a symlink"
            )
        if stat.S_ISDIR(metadata.st_mode):
            directories.append(path)
        elif stat.S_ISREG(metadata.st_mode):
            descriptor = os.open(
                path,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        else:
            raise ProductionSensorBundlePackageError(
                "staging tree contains an unsafe entry"
            )
    for directory in sorted(
        directories, key=lambda item: len(item.parts), reverse=True
    ):
        _sync_directory(directory)


def _milestone(
    staging: Path,
    name: str,
    observer: PublicationMilestoneObserver | None,
) -> None:
    if name not in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01:
        raise ProductionSensorBundlePackageError(
            "publication milestone is invalid"
        )
    _sync_tree(staging)
    if observer is not None:
        observer(name, staging)


def _controls(root: Path):
    controls = root / "controls"
    try:
        if (
            controls.is_symlink()
            or not controls.is_dir()
            or {item.name for item in controls.iterdir()} != _CONTROL_NAMES
            or any(item.is_symlink() or not item.is_file() for item in controls.iterdir())
        ):
            raise ValueError("set")
        plan_payload = _read(controls / "sensor-bundle-plan.json", "bundle plan")
        manifest_payload = _read(
            controls / "compatibility-manifest.json", "compatibility manifest"
        )
        ready_payload = _read(controls / "workload-ready.json", "workload ready")
        release_payload = _read(
            controls / "workload-release.json", "workload release"
        )
        plan = decode_sensor_bundle_plan(plan_payload)
        compatibility = decode_compatibility_manifest(manifest_payload)
        ready = decode_production_workload_ready(ready_payload)
        release = decode_production_workload_release(release_payload)
    except ProductionSensorBundlePackageError:
        raise
    except Exception as exc:
        raise ProductionSensorBundlePackageError(
            "production bundle control is invalid"
        ) from exc
    return (
        plan,
        compatibility,
        ready,
        release,
        plan_payload,
        manifest_payload,
        ready_payload,
        release_payload,
    )


def _channel_rows_and_outcomes(
    root: Path, run_id: str
) -> tuple[list[dict[str, object]], tuple[SensorChannelOutcome, ...]]:
    channels = root / "channels"
    if (
        channels.is_symlink()
        or not channels.is_dir()
        or {item.name for item in channels.iterdir()}
        != {channel.value for channel in SensorChannel}
    ):
        raise ProductionSensorBundlePackageError("channel package set disagrees")
    rows: list[dict[str, object]] = []
    outcomes: list[SensorChannelOutcome] = []
    for channel in SensorChannel:
        package = channels / channel.value
        observed_run_id, outcome = _verify_channel_source(channel, package)
        if observed_run_id != run_id or outcome.channel is not channel:
            raise ProductionSensorBundlePackageError(
                f"{channel.value} runtime identity disagrees"
            )
        rows.append(
            {
                "channel": channel.value,
                "package_path": f"channels/{channel.value}",
                "tree_sha256": _sha256(_tree_manifest(package)),
            }
        )
        outcomes.append(outcome)
    return rows, tuple(outcomes)


def _mapping(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionSensorBundlePackageError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionSensorBundlePackageError(f"{field} is invalid")
    return value


def _replay_terminal_content(
    root: Path,
) -> tuple[str, ProductionSensorBundleTerminal]:
    (
        plan,
        compatibility,
        ready,
        release,
        plan_payload,
        compatibility_payload,
        ready_payload,
        release_payload,
    ) = _controls(root)
    run_id = ready.run_id
    channel_rows, outcomes = _channel_rows_and_outcomes(root, run_id)
    try:
        stored_outcome = decode_sensor_bundle_outcome(
            _read(root / "bundle-outcome.json", "bundle outcome")
        )
        stored_qualification = decode_sensor_bundle_qualification(
            _read(root / "bundle-qualification.json", "bundle qualification")
        )
        terminal = assemble_production_sensor_bundle_terminal(
            run_id=run_id,
            plan=plan,
            compatibility_manifest=compatibility,
            compatibility_manifest_sha256=_sha256(compatibility_payload),
            ready=ready,
            release=release,
            channel_outcomes=outcomes,
            finished_at_utc=stored_outcome.finished_at_utc,
        )
    except (ValueError, ProductionSensorBundleTerminalError) as exc:
        raise ProductionSensorBundlePackageError(
            "bundle terminal replay failed"
        ) from exc
    if (
        stored_outcome != terminal.outcome
        or stored_qualification != terminal.qualification
    ):
        raise ProductionSensorBundlePackageError("bundle terminal disagrees")
    provenance = _mapping(
        _read(root / "package-provenance.json", "package provenance"),
        "package provenance",
    )
    expected_provenance = {
        "schema_version": PRODUCTION_SENSOR_BUNDLE_PACKAGE_PROVENANCE_SCHEMA_V01,
        "run_id": run_id,
        "compatibility_manifest_sha256": _sha256(compatibility_payload),
        "sensor_bundle_plan_sha256": _sha256(plan_payload),
        "workload_ready_sha256": _sha256(ready_payload),
        "workload_release_sha256": _sha256(release_payload),
        "channel_sources": channel_rows,
        "bundle_outcome_sha256": _sha256(
            encode_sensor_bundle_outcome(terminal.outcome)
        ),
        "bundle_qualification_sha256": _sha256(
            encode_sensor_bundle_qualification(terminal.qualification)
        ),
    }
    if provenance != expected_provenance:
        raise ProductionSensorBundlePackageError("package provenance disagrees")
    return run_id, terminal


def inspect_production_sensor_bundle_publication(
    directory: Path,
) -> ProductionSensorBundlePublicationInspection:
    """Classify one retained staging tree without changing any source byte."""

    root = Path(directory)
    if (
        not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or not root.name.endswith(".partial")
    ):
        raise ProductionSensorBundlePackageError(
            "bundle publication staging tree is unsafe"
        )
    names = {item.name for item in root.iterdir()}
    base = {"controls", "channels"}
    terminal_names = base | {
        "bundle-outcome.json",
        "bundle-qualification.json",
        "package-provenance.json",
    }
    controls = _controls(root)
    run_id = controls[2].run_id
    if names == base:
        channel_names = {item.name for item in (root / "channels").iterdir()}
        if not channel_names:
            milestone = "controls-copied"
        elif channel_names == {channel.value for channel in SensorChannel}:
            _channel_rows_and_outcomes(root, run_id)
            milestone = "channels-copied"
        else:
            raise ProductionSensorBundlePackageError(
                "bundle publication milestone is inconsistent"
            )
    elif names == terminal_names:
        replayed_run_id, _ = _replay_terminal_content(root)
        if replayed_run_id != run_id:
            raise ProductionSensorBundlePackageError(
                "bundle publication run identity disagrees"
            )
        milestone = "terminal-published"
    elif names == _TOP_LEVEL_NAMES:
        verified = verify_production_sensor_bundle_package(root)
        if verified.run_id != run_id:
            raise ProductionSensorBundlePackageError(
                "bundle publication run identity disagrees"
            )
        milestone = "manifest-published"
    else:
        raise ProductionSensorBundlePackageError(
            "bundle publication milestone is inconsistent"
        )
    return ProductionSensorBundlePublicationInspection(
        directory=root,
        run_id=run_id,
        milestone=milestone,
        tree_sha256=_sha256(_tree_manifest(root)),
    )


def verify_production_sensor_bundle_package(
    directory: Path,
) -> ProductionSensorBundlePackage:
    """Independently replay every copied source and the common terminal."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionSensorBundlePackageError("bundle package is unsafe")
    if {item.name for item in root.iterdir()} != _TOP_LEVEL_NAMES:
        raise ProductionSensorBundlePackageError("bundle package set disagrees")
    manifest_payload = _read(root / "SHA256SUMS", "package manifest")
    if manifest_payload != _manifest(root):
        raise ProductionSensorBundlePackageError("package manifest disagrees")
    run_id, terminal = _replay_terminal_content(root)
    return ProductionSensorBundlePackage(
        directory=root,
        run_id=run_id,
        terminal=terminal,
        manifest_sha256=_sha256(manifest_payload),
    )


def materialize_production_sensor_bundle_package(
    *,
    destination: Path,
    run_id: str,
    sources: ProductionSensorBundlePackageSources,
    finished_at_utc: datetime,
    milestone_observer: PublicationMilestoneObserver | None = None,
) -> ProductionSensorBundlePackage:
    """Copy, seal, replay, and atomically publish all seven source packages."""

    output = Path(destination)
    if (
        not output.is_absolute()
        or output == Path("/")
        or not isinstance(run_id, str)
        or _RUN_ID.fullmatch(run_id) is None
        or not isinstance(sources, ProductionSensorBundlePackageSources)
        or (
            milestone_observer is not None
            and not callable(milestone_observer)
        )
        or output.exists()
        or output.is_symlink()
        or not output.parent.is_dir()
    ):
        raise ProductionSensorBundlePackageError(
            "bundle materialization inputs are invalid"
        )
    staging = output.parent / f".{output.name}.{uuid.uuid4().hex}.partial"
    staging.mkdir(mode=0o700)
    try:
        controls = staging / "controls"
        channels = staging / "channels"
        controls.mkdir(mode=0o700)
        channels.mkdir(mode=0o700)
        control_sources = {
            "sensor-bundle-plan.json": sources.plan_path,
            "compatibility-manifest.json": sources.compatibility_manifest_path,
            "workload-ready.json": sources.workload_ready_path,
            "workload-release.json": sources.workload_release_path,
        }
        for name, source in sorted(control_sources.items()):
            _publish(controls / name, _read(source, name))
        _milestone(staging, "controls-copied", milestone_observer)
        for channel, source in sources.channel_directories:
            _verify_channel_source(channel, source)
            _copy_tree(source, channels / channel.value)
        _milestone(staging, "channels-copied", milestone_observer)
        (
            plan,
            compatibility,
            ready,
            release,
            plan_payload,
            compatibility_payload,
            ready_payload,
            release_payload,
        ) = _controls(staging)
        if ready.run_id != run_id:
            raise ProductionSensorBundlePackageError("bundle run identity disagrees")
        channel_rows, outcomes = _channel_rows_and_outcomes(staging, run_id)
        terminal = assemble_production_sensor_bundle_terminal(
            run_id=run_id,
            plan=plan,
            compatibility_manifest=compatibility,
            compatibility_manifest_sha256=_sha256(compatibility_payload),
            ready=ready,
            release=release,
            channel_outcomes=outcomes,
            finished_at_utc=finished_at_utc,
        )
        outcome_payload = encode_sensor_bundle_outcome(terminal.outcome)
        qualification_payload = encode_sensor_bundle_qualification(
            terminal.qualification
        )
        _publish(staging / "bundle-outcome.json", outcome_payload)
        _publish(staging / "bundle-qualification.json", qualification_payload)
        _publish(
            staging / "package-provenance.json",
            _canonical(
                {
                    "schema_version": (
                        PRODUCTION_SENSOR_BUNDLE_PACKAGE_PROVENANCE_SCHEMA_V01
                    ),
                    "run_id": run_id,
                    "compatibility_manifest_sha256": _sha256(
                        compatibility_payload
                    ),
                    "sensor_bundle_plan_sha256": _sha256(plan_payload),
                    "workload_ready_sha256": _sha256(ready_payload),
                    "workload_release_sha256": _sha256(release_payload),
                    "channel_sources": channel_rows,
                    "bundle_outcome_sha256": _sha256(outcome_payload),
                    "bundle_qualification_sha256": _sha256(
                        qualification_payload
                    ),
                }
            ),
        )
        _milestone(staging, "terminal-published", milestone_observer)
        _publish(staging / "SHA256SUMS", _manifest(staging))
        _milestone(staging, "manifest-published", milestone_observer)
        verified = verify_production_sensor_bundle_package(staging)
        os.rename(staging, output)
        _sync_directory(output.parent)
        return replace(verified, directory=output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
