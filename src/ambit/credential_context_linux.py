"""Trusted Linux snapshot producer for environment credential presence."""

from __future__ import annotations

import os
import stat
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from .schemas.credential_context import (
    CredentialCarrierAnnotation,
    CredentialCarrierKind,
    CredentialContextSnapshot,
    CredentialSubjectIdentity,
    CredentialVisibility,
    derive_process_lifetime_identity,
)
from .schemas.credential_context_configuration import (
    CredentialClassificationManifest,
)
from .storage.json_credential_context_configuration import (
    credential_classification_manifest_sha256,
)
from .storage.json_credential_context import credential_subject_identity_sha256


_MAX_PROC_FILE_BYTES = 16 * 1024 * 1024


class CredentialContextLinuxError(RuntimeError):
    """Raised when a Linux credential snapshot cannot be trusted."""


def _stable_read(path: Path, label: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > _MAX_PROC_FILE_BYTES:
            raise OSError("unsafe")
        chunks: list[bytes] = []
        length = 0
        while True:
            chunk = os.read(
                descriptor,
                min(64 * 1024, _MAX_PROC_FILE_BYTES + 1 - length),
            )
            if not chunk:
                break
            chunks.append(chunk)
            length += len(chunk)
            if length > _MAX_PROC_FILE_BYTES:
                break
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise CredentialContextLinuxError(f"{label} is not safely readable") from exc
    finally:
        if "descriptor" in locals():
            os.close(descriptor)
    if (
        len(payload) > _MAX_PROC_FILE_BYTES
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
    ):
        raise CredentialContextLinuxError(f"{label} changed while read")
    return payload


def observe_credential_subject_identity(
    *,
    pid: int,
    cgroup_id: int | None = None,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
) -> CredentialSubjectIdentity:
    """Read stable kernel lifetime facts for one live credential subject."""

    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
        raise CredentialContextLinuxError("pid must be positive")
    if cgroup_id is not None and (
        isinstance(cgroup_id, bool)
        or not isinstance(cgroup_id, int)
        or cgroup_id < 1
    ):
        raise CredentialContextLinuxError("cgroup_id must be positive")
    root = Path(proc_root)
    if root.is_symlink() or not root.is_dir():
        raise CredentialContextLinuxError("proc_root must be a real directory")
    try:
        boot_id = _stable_read(
            root / "sys" / "kernel" / "random" / "boot_id",
            "kernel boot identity",
        ).decode("ascii").strip()
        parsed = uuid.UUID(boot_id)
    except (UnicodeDecodeError, ValueError) as exc:
        raise CredentialContextLinuxError("kernel boot identity is invalid") from exc
    if str(parsed) != boot_id:
        raise CredentialContextLinuxError("kernel boot identity is invalid")
    start_ticks = _start_ticks(
        _stable_read(root / str(pid) / "stat", "process stat"), pid
    )
    try:
        membership = _stable_read(
            root / str(pid) / "cgroup", "process cgroup membership"
        ).decode("ascii").strip().splitlines()
        if len(membership) != 1:
            raise ValueError("membership")
        hierarchy, controllers, cgroup_path = membership[0].split(":", 2)
        parts = cgroup_path.split("/")
        if (
            hierarchy != "0"
            or controllers != ""
            or not cgroup_path.startswith("/")
            or any(part in {"", ".", ".."} for part in parts[1:])
        ):
            raise ValueError("membership")
    except (UnicodeDecodeError, ValueError) as exc:
        raise CredentialContextLinuxError(
            "process cgroup v2 membership is invalid"
        ) from exc
    hierarchy_root = Path(cgroup_root)
    if hierarchy_root.is_symlink() or not hierarchy_root.is_dir():
        raise CredentialContextLinuxError("cgroup_root must be a real directory")
    target = hierarchy_root.joinpath(*parts[1:])
    try:
        target_stat = target.lstat()
    except OSError as exc:
        raise CredentialContextLinuxError(
            "process cgroup v2 directory is not safely readable"
        ) from exc
    if target.is_symlink() or not stat.S_ISDIR(target_stat.st_mode):
        raise CredentialContextLinuxError(
            "process cgroup v2 directory is not safely readable"
        )
    observed_cgroup_id = target_stat.st_ino
    if observed_cgroup_id < 1:
        raise CredentialContextLinuxError("process cgroup v2 identity is invalid")
    if cgroup_id is not None and cgroup_id != observed_cgroup_id:
        raise CredentialContextLinuxError("cgroup_id disagrees with process membership")
    cgroup_id = observed_cgroup_id
    return CredentialSubjectIdentity(
        boot_id=boot_id,
        tgid=pid,
        process_start_ticks=start_ticks,
        cgroup_id=cgroup_id,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=pid,
            process_start_ticks=start_ticks,
        ),
    )


def _start_ticks(payload: bytes, expected_pid: int) -> int:
    try:
        text = payload.decode("ascii").strip()
        opening = text.index("(")
        closing = text.rindex(")")
        if int(text[:opening].strip()) != expected_pid:
            raise ValueError("pid")
        fields = text[closing + 1 :].strip().split()
        value = int(fields[19])
    except (IndexError, UnicodeDecodeError, ValueError) as exc:
        raise CredentialContextLinuxError("process stat encoding is invalid") from exc
    if value < 1:
        raise CredentialContextLinuxError("process start identity is invalid")
    return value


def _environment_names(payload: bytes) -> set[str]:
    names: set[str] = set()
    entries = payload.split(b"\0")
    if entries and entries[-1] == b"":
        entries.pop()
    try:
        for entry in entries:
            name, separator, _value = entry.partition(b"=")
            if not separator or not name:
                raise ValueError("entry")
            decoded = name.decode("ascii")
            if decoded in names:
                raise ValueError("duplicate")
            names.add(decoded)
    except (UnicodeDecodeError, ValueError) as exc:
        raise CredentialContextLinuxError("process environment encoding is invalid") from exc
    return names


def capture_environment_credential_context(
    *,
    run_id: str,
    cluster_name: str,
    node_name: str,
    snapshot_sequence: int,
    subject: CredentialSubjectIdentity,
    classification_manifest: CredentialClassificationManifest,
    proc_root: Path = Path("/proc"),
    utc_clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    monotonic_ns: Callable[[], int] = time.monotonic_ns,
) -> CredentialContextSnapshot:
    """Capture classified environment-name presence without retaining any value."""

    if not isinstance(subject, CredentialSubjectIdentity):
        raise TypeError("subject must be CredentialSubjectIdentity")
    if not isinstance(classification_manifest, CredentialClassificationManifest):
        raise TypeError("classification_manifest must be CredentialClassificationManifest")
    root = Path(proc_root)
    if root.is_symlink() or not root.is_dir():
        raise CredentialContextLinuxError("proc_root must be a real directory")
    task = root / str(subject.tgid)
    stat_path = task / "stat"
    environment_path = task / "environ"

    before = _start_ticks(_stable_read(stat_path, "process stat"), subject.tgid)
    if before != subject.process_start_ticks:
        raise CredentialContextLinuxError("process start identity disagrees")
    names = _environment_names(_stable_read(environment_path, "process environment"))
    after = _start_ticks(_stable_read(stat_path, "process stat"), subject.tgid)
    if after != before:
        raise CredentialContextLinuxError("process start identity changed")

    observed_ns = monotonic_ns()
    annotations = tuple(
        CredentialCarrierAnnotation(
            sequence=index,
            subject=subject,
            carrier_label=rule.carrier_label,
            carrier_kind=CredentialCarrierKind.ENVIRONMENT_VARIABLE,
            credential_class=rule.credential_class,
            exposure=rule.exposure,
            visibility=CredentialVisibility.PROCESS_ENVIRONMENT,
            source_record_id=None,
            observed_at_monotonic_ns=observed_ns,
        )
        for index, rule in enumerate(
            (
                rule
                for rule in classification_manifest.rules
                if rule.environment_name in names
            ),
            start=1,
        )
    )
    return CredentialContextSnapshot(
        run_id=run_id,
        cluster_name=cluster_name,
        node_name=node_name,
        snapshot_sequence=snapshot_sequence,
        captured_at_utc=utc_clock(),
        target_cgroup_id=subject.cgroup_id,
        classification_manifest_sha256=(
            credential_classification_manifest_sha256(classification_manifest)
        ),
        subject_identity_sha256=credential_subject_identity_sha256(subject),
        annotations=annotations,
    )
