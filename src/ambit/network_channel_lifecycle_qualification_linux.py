"""Real-Linux failure-cell executor for the production network lifecycle."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import socket
import stat
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .network_channel_lifecycle_qualification import (
    NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_MANIFEST_SCHEMA_V01,
    NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_PROVENANCE_SCHEMA_V01,
    NetworkChannelLifecycleQualificationError,
    NetworkChannelLifecycleScenario,
    encode_network_channel_lifecycle_qualification_result,
    validate_network_channel_lifecycle_failure,
)
from .network_channel_qualification_linux import (
    NetworkChannelQualificationLinuxError,
    _canonical,
    _digest,
    _publish,
    _read_regular,
    _read_token,
    _recursive_bindings,
    _subject,
)
from .network_channel_runtime import (
    NetworkChannelRuntimeConfiguration,
    NetworkChannelRuntimeError,
    NetworkChannelRuntimeSession,
    activate_network_channel_runtime,
)
from .network_channel_runtime_linux import (
    NetworkChannelLinuxSystem,
    NetworkChannelLinuxSystemConfiguration,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)


class NetworkChannelLifecycleQualificationLinuxError(RuntimeError):
    """Raised when a real lifecycle failure cell fails closed."""


@dataclass(frozen=True)
class NetworkChannelLifecycleQualificationLinuxConfiguration:
    run_id: str
    output_directory: Path
    scenario: NetworkChannelLifecycleScenario
    cluster_name: str
    cgroup_parent: Path
    cgroup_probe: Path
    lifecycle_fault_collector: Path
    lifecycle_bpf: Path
    connect_collector: Path
    connect_bpf: Path
    dns_collector: Path
    dns_bpf: Path
    subject_executable: Path
    runtime_identity: Path
    build_provenance: Path
    runtime_source_manifest: Path
    readiness_timeout_seconds: int = 10
    stop_timeout_seconds: int = 2

    def validate(self) -> None:
        if (
            not self.run_id
            or self.run_id != self.run_id.strip()
            or not isinstance(self.scenario, NetworkChannelLifecycleScenario)
            or not self.cluster_name
            or not self.cluster_name.isascii()
        ):
            raise NetworkChannelLifecycleQualificationLinuxError(
                "lifecycle qualification identity is invalid"
            )
        paths = (
            "output_directory", "cgroup_parent", "cgroup_probe",
            "lifecycle_fault_collector", "lifecycle_bpf", "connect_collector",
            "connect_bpf", "dns_collector", "dns_bpf", "subject_executable",
            "runtime_identity", "build_provenance", "runtime_source_manifest",
        )
        if any(
            not isinstance(getattr(self, name), Path)
            or not getattr(self, name).is_absolute()
            for name in paths
        ):
            raise NetworkChannelLifecycleQualificationLinuxError(
                "lifecycle qualification paths must be absolute"
            )
        try:
            parent = self.output_directory.parent.lstat()
            cgroup_parent = self.cgroup_parent.lstat()
        except OSError as exc:
            raise NetworkChannelLifecycleQualificationLinuxError(
                "lifecycle qualification parent is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(parent.st_mode)
            or not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(cgroup_parent.st_mode)
            or not stat.S_ISDIR(cgroup_parent.st_mode)
        ):
            raise NetworkChannelLifecycleQualificationLinuxError(
                "lifecycle qualification parent is unsafe"
            )
        for name in paths[2:]:
            path = getattr(self, name)
            try:
                metadata = path.lstat()
            except OSError as exc:
                raise NetworkChannelLifecycleQualificationLinuxError(
                    f"{name} is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
                raise NetworkChannelLifecycleQualificationLinuxError(
                    f"{name} is unsafe"
                )
        for name in (
            "cgroup_probe", "lifecycle_fault_collector", "connect_collector",
            "dns_collector", "subject_executable", "runtime_identity",
        ):
            if not os.access(getattr(self, name), os.X_OK):
                raise NetworkChannelLifecycleQualificationLinuxError(
                    f"{name} is not executable"
                )
        for value in (self.readiness_timeout_seconds, self.stop_timeout_seconds):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise NetworkChannelLifecycleQualificationLinuxError(
                    "lifecycle timeout is invalid"
                )


@dataclass(frozen=True)
class NetworkChannelLifecycleQualificationLinuxResult:
    output_directory: Path
    run_id: str
    scenario: NetworkChannelLifecycleScenario
    manifest_sha256: str


def _context(
    configuration: NetworkChannelLifecycleQualificationLinuxConfiguration,
    cgroup: Path,
    cgroup_id: int,
) -> NetworkSensorContext:
    return NetworkSensorContext(
        f"network-sensor:{uuid.uuid4()}",
        configuration.cluster_name,
        socket.gethostname(),
        os.getpid(),
        os.geteuid(),
        Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "ambit-network-channel",
        "0.1",
        _digest(configuration.runtime_identity),
        os.uname().release,
        _digest(Path("/sys/kernel/btf/vmlinux")),
        "ambit.network-capture/v0.2",
        NetworkSensorScopeType.CGROUP_V2,
        NetworkSensorScopeMatch.EXACT,
        262_144,
        1_000,
        253,
        108,
        cgroup_id,
        str(cgroup),
        datetime.now(timezone.utc),
        time.clock_gettime_ns(time.CLOCK_BOOTTIME),
    )


def _stop_subject(process: subprocess.Popen[bytes], timeout: int) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def execute_network_channel_lifecycle_failure(
    configuration: NetworkChannelLifecycleQualificationLinuxConfiguration,
) -> NetworkChannelLifecycleQualificationLinuxResult:
    """Execute and seal one declared real-process lifecycle failure cell."""

    configuration.validate()
    final = configuration.output_directory
    partial = Path(f"{final}.partial")
    if final.exists() or final.is_symlink() or partial.exists() or partial.is_symlink():
        raise FileExistsError(final if final.exists() else partial)
    partial.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-network-failure-{uuid.uuid4().hex}"
    runtime_evidence = partial / "runtime-evidence"
    subject_stderr_path = partial / "subject.stderr"
    subject_process: subprocess.Popen[bytes] | None = None
    session: NetworkChannelRuntimeSession | None = None
    system = NetworkChannelLinuxSystem(
        NetworkChannelLinuxSystemConfiguration(configuration.cgroup_probe)
    )
    ready_read = -1
    try:
        cgroup.mkdir(mode=0o755)
        cgroup_id = system.cgroup_id(cgroup)
        ready_read, ready_write = os.pipe()
        subject_stderr = subject_stderr_path.open("xb", buffering=0)
        try:
            subject_process = subprocess.Popen(
                (
                    str(configuration.subject_executable),
                    str(cgroup / "cgroup.procs"),
                    str(ready_write),
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subject_stderr,
                pass_fds=(ready_write,),
            )
        finally:
            subject_stderr.close()
            os.close(ready_write)
        _read_token(ready_read, configuration.readiness_timeout_seconds)
        ready_read = -1
        subject = _subject(subject_process, cgroup, 5353)
        runtime_configuration = NetworkChannelRuntimeConfiguration(
            configuration.run_id,
            runtime_evidence,
            _context(configuration, cgroup, cgroup_id),
            cgroup,
            configuration.lifecycle_fault_collector,
            configuration.lifecycle_bpf,
            configuration.connect_collector,
            configuration.connect_bpf,
            configuration.dns_collector,
            configuration.dns_bpf,
            subject,
            configuration.readiness_timeout_seconds,
            configuration.stop_timeout_seconds,
            cgroup_id,
        )
        observed_failure = False
        try:
            session = activate_network_channel_runtime(runtime_configuration, system=system)
            if configuration.scenario in {
                NetworkChannelLifecycleScenario.READINESS_EXIT,
                NetworkChannelLifecycleScenario.READINESS_TIMEOUT,
            }:
                session.abort("unexpected-lifecycle-activation")
                session = None
                raise NetworkChannelLifecycleQualificationLinuxError(
                    "readiness failure scenario unexpectedly activated"
                )
            session.stop()
            session = None
        except NetworkChannelRuntimeError:
            observed_failure = True
            session = None
        if not observed_failure:
            raise NetworkChannelLifecycleQualificationLinuxError(
                "declared lifecycle failure was not observed"
            )
        result = validate_network_channel_lifecycle_failure(
            runtime_evidence, configuration.run_id, configuration.scenario
        )
        if result.disposition != "pass":
            raise NetworkChannelLifecycleQualificationLinuxError(
                "lifecycle failure evidence disagrees with scenario"
            )
        _publish(
            partial / "qualification-result.json",
            encode_network_channel_lifecycle_qualification_result(result),
        )
        build = _read_regular(configuration.build_provenance)
        sources = _read_regular(configuration.runtime_source_manifest)
        _publish(partial / "build-provenance.txt", build)
        _publish(partial / "runtime-source-SHA256SUMS", sources)
        provenance = _canonical(
            {
                "schema_version": NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_PROVENANCE_SCHEMA_V01,
                "run_id": configuration.run_id,
                "scenario": configuration.scenario.value,
                "cgroup_id": cgroup_id,
                "cgroup_path": str(cgroup),
                "readiness_timeout_seconds": configuration.readiness_timeout_seconds,
                "stop_timeout_seconds": configuration.stop_timeout_seconds,
                "inputs": [
                    {
                        "name": name,
                        "path": str(path),
                        "sha256": _digest(path),
                    }
                    for name, path in (
                        ("cgroup-probe", configuration.cgroup_probe),
                        ("lifecycle-fault-collector", configuration.lifecycle_fault_collector),
                        ("lifecycle-bpf", configuration.lifecycle_bpf),
                        ("connect-collector", configuration.connect_collector),
                        ("connect-bpf", configuration.connect_bpf),
                        ("dns-collector", configuration.dns_collector),
                        ("dns-bpf", configuration.dns_bpf),
                        ("subject-executable", configuration.subject_executable),
                        ("runtime-identity", configuration.runtime_identity),
                    )
                ],
                "build_provenance_sha256": hashlib.sha256(build).hexdigest(),
                "runtime_source_manifest_sha256": hashlib.sha256(sources).hexdigest(),
            }
        )
        _publish(partial / "provenance.json", provenance)
        manifest = _canonical(
            {
                "schema_version": NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_MANIFEST_SCHEMA_V01,
                "run_id": configuration.run_id,
                "scenario": configuration.scenario.value,
                "files": _recursive_bindings(partial, {"manifest.json"}),
            }
        )
        _publish(partial / "manifest.json", manifest)
        os.rename(partial, final)
        return NetworkChannelLifecycleQualificationLinuxResult(
            final, configuration.run_id, configuration.scenario,
            hashlib.sha256(manifest).hexdigest(),
        )
    except (
        NetworkChannelLifecycleQualificationError,
        NetworkChannelQualificationLinuxError,
        NetworkChannelRuntimeError,
        OSError,
    ) as exc:
        raise NetworkChannelLifecycleQualificationLinuxError(str(exc)) from exc
    finally:
        if ready_read >= 0:
            os.close(ready_read)
        if session is not None:
            try:
                session.abort("lifecycle-qualification-executor-failed")
            except Exception:
                pass
        if subject_process is not None:
            _stop_subject(subject_process, configuration.stop_timeout_seconds)
        try:
            cgroup.rmdir()
        except OSError:
            pass
