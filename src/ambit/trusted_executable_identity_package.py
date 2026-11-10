"""Atomic replay package for workload-neutral executable identity bindings."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
)
from .storage.json_trusted_executable_identity import (
    decode_trusted_executable_identity_observations,
)
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .trusted_executable_identity import (
    TrustedExecutableIdentityBindingError,
    bind_trusted_executable_identities,
)


SCHEMA = "ambit.trusted-executable-identity-package/v0.1"
STATUS = "trusted-executable-identities-bound"
_SOURCE_SCHEMA = "ambit.trusted-executable-identity-package-source/v0.1"
_MODULE_NAME = "src.ambit.trusted_executable_identity_package"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_TRUST_DOMAIN = re.compile(r"^[a-z][a-z0-9._:-]*$")
_MAX_BYTES = 256 * 1024 * 1024
_SOURCES = (
    "source_manifest",
    "process_stream",
    "process_projection",
    "observations",
)
_EMBEDDED = {
    "source_manifest": "source-manifest",
    "process_stream": "process-stream.jsonl",
    "process_projection": "process-projection.json",
    "observations": "trusted-executable-observations.jsonl",
}
_FILES = {
    "SHA256SUMS",
    "executable-bindings.json",
    "implementation.py",
    "observer-implementation",
    "process-projection.json",
    "process-stream.jsonl",
    "qualification.json",
    "source-binding.json",
    "source-manifest",
    "trusted-executable-observations.jsonl",
}


class TrustedExecutableIdentityPackageError(ValueError):
    """Raised when an exact executable identity package cannot replay."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _read(path: Path, field: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_BYTES
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise TrustedExecutableIdentityPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise TrustedExecutableIdentityPackageError(f"{field} changed while read")
    return payload


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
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
    return "".join(
        f"{_sha(_read(root / name, name))}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode("ascii")


def _implementation(path: Path) -> bytes:
    try:
        return require_loaded_module_source(
            module_name=_MODULE_NAME,
            declared_payload=_read(path, "runtime implementation"),
        )
    except RuntimeImplementationIdentityError as exc:
        raise TrustedExecutableIdentityPackageError(
            "runtime implementation disagrees with loaded implementation"
        ) from exc


def _derive(
    payloads: dict[str, bytes], trust_domain: str
) -> tuple[dict[str, object], bytes]:
    try:
        stream = decode_process_sensor_stream(payloads["process_stream"])
        projection = decode_pilot_task_process_projection(
            payloads["process_projection"]
        )
        observations = decode_trusted_executable_identity_observations(
            payloads["observations"]
        )
        if any(item.trust_domain != trust_domain for item in observations):
            raise TrustedExecutableIdentityPackageError(
                "trusted executable observation domain disagrees"
            )
        bindings = bind_trusted_executable_identities(
            run_id=projection.run_id,
            process_records=stream,
            process_projection=projection,
            observations=observations,
            process_stream_payload=payloads["process_stream"],
        )
    except (TypeError, ValueError, TrustedExecutableIdentityBindingError) as exc:
        raise TrustedExecutableIdentityPackageError(
            "trusted executable identity derivation failed"
        ) from exc
    binding_payload = _canonical(
        {
            "schema_version": "ambit.trusted-executable-bindings/v0.1",
            "run_id": projection.run_id,
            "bindings": [
                {
                    "source_sequence": sequence,
                    "executable_sha256": digest,
                }
                for sequence, digest in sorted(bindings.items())
            ],
        }
    )
    summary: dict[str, object] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "run_id": projection.run_id,
        "source_host": observations[0].source_host,
        "observation_count": len(observations),
        "bound_exec_count": len(bindings),
        "distinct_executable_count": len(set(bindings.values())),
        "verification": "pass",
    }
    return summary, binding_payload


def create_trusted_executable_identity_package(
    *,
    source_manifest: Path,
    process_stream: Path,
    process_projection: Path,
    observations: Path,
    observer_implementation: Path,
    runtime_implementation: Path,
    destination: Path,
    source_manifest_sha256: str,
    process_stream_sha256: str,
    process_projection_sha256: str,
    observations_sha256: str,
    observer_implementation_sha256: str,
    runtime_implementation_sha256: str,
    trust_domain: str,
) -> dict[str, object]:
    paths = {
        "source_manifest": source_manifest,
        "process_stream": process_stream,
        "process_projection": process_projection,
        "observations": observations,
    }
    expected = {
        "source_manifest": source_manifest_sha256,
        "process_stream": process_stream_sha256,
        "process_projection": process_projection_sha256,
        "observations": observations_sha256,
    }
    if (
        set(paths) != set(_SOURCES)
        or any(
            not item.is_absolute()
            for item in (
                *paths.values(),
                observer_implementation,
                runtime_implementation,
            )
        )
        or any(
            _SHA.fullmatch(item) is None
            for item in (
                *expected.values(),
                observer_implementation_sha256,
                runtime_implementation_sha256,
            )
        )
        or _TRUST_DOMAIN.fullmatch(trust_domain) is None
        or not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
    ):
        raise TrustedExecutableIdentityPackageError("creation request is invalid")
    payloads = {name: _read(paths[name], name) for name in _SOURCES}
    if any(_sha(payloads[name]) != expected[name] for name in _SOURCES):
        raise TrustedExecutableIdentityPackageError("source selector disagrees")
    observer_payload = _read(
        observer_implementation, "observer implementation"
    )
    if _sha(observer_payload) != observer_implementation_sha256:
        raise TrustedExecutableIdentityPackageError(
            "observer implementation selector disagrees"
        )
    implementation = _implementation(runtime_implementation)
    if _sha(implementation) != runtime_implementation_sha256:
        raise TrustedExecutableIdentityPackageError(
            "runtime implementation selector disagrees"
        )
    summary, bindings = _derive(payloads, trust_domain)
    source_binding = {
        "schema_version": _SOURCE_SCHEMA,
        **{name: str(paths[name]) for name in _SOURCES},
        **{f"{name}_sha256": expected[name] for name in _SOURCES},
        "runtime_implementation": str(runtime_implementation),
        "runtime_implementation_sha256": runtime_implementation_sha256,
        "observer_implementation": str(observer_implementation),
        "observer_implementation_sha256": observer_implementation_sha256,
        "trust_domain": trust_domain,
    }
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise TrustedExecutableIdentityPackageError("partial destination exists")
    try:
        partial.mkdir(mode=0o700)
        for name in _SOURCES:
            _write(partial / _EMBEDDED[name], payloads[name])
        _write(partial / "source-binding.json", _canonical(source_binding))
        _write(partial / "implementation.py", implementation)
        _write(partial / "observer-implementation", observer_payload)
        _write(partial / "executable-bindings.json", bindings)
        _write(partial / "qualification.json", _canonical(summary))
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_trusted_executable_identity_package(partial) != summary:
            raise TrustedExecutableIdentityPackageError("created replay disagrees")
        partial.rename(destination)
    except BaseException:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise
    return summary


def verify_trusted_executable_identity_package(
    directory: Path,
) -> dict[str, object]:
    root = Path(directory)
    if (
        not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or {item.name for item in root.iterdir()} != _FILES
        or _read(root / "SHA256SUMS", "SHA256SUMS") != _manifest(root)
    ):
        raise TrustedExecutableIdentityPackageError("package root is invalid")
    try:
        source = json.loads(_read(root / "source-binding.json", "source binding"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TrustedExecutableIdentityPackageError(
            "source binding is invalid"
        ) from exc
    fields = {
        "schema_version",
        "runtime_implementation",
        "runtime_implementation_sha256",
        "observer_implementation",
        "observer_implementation_sha256",
        "trust_domain",
        *_SOURCES,
        *(f"{name}_sha256" for name in _SOURCES),
    }
    if (
        not isinstance(source, dict)
        or set(source) != fields
        or source.get("schema_version") != _SOURCE_SCHEMA
        or _canonical(source) != _read(root / "source-binding.json", "source binding")
    ):
        raise TrustedExecutableIdentityPackageError("source binding is invalid")
    paths = {name: Path(str(source[name])) for name in _SOURCES}
    implementation_path = Path(str(source["runtime_implementation"]))
    observer_path = Path(str(source["observer_implementation"]))
    trust_domain = source.get("trust_domain")
    if (
        any(
            not item.is_absolute()
            for item in (*paths.values(), observer_path, implementation_path)
        )
        or not isinstance(trust_domain, str)
        or _TRUST_DOMAIN.fullmatch(trust_domain) is None
    ):
        raise TrustedExecutableIdentityPackageError("source binding is invalid")
    payloads = {name: _read(paths[name], name) for name in _SOURCES}
    if any(
        _sha(payloads[name]) != source.get(f"{name}_sha256")
        or payloads[name] != _read(root / _EMBEDDED[name], f"embedded {name}")
        for name in _SOURCES
    ):
        raise TrustedExecutableIdentityPackageError("source digest changed")
    implementation = _implementation(implementation_path)
    observer_payload = _read(observer_path, "observer implementation")
    if (
        _sha(implementation) != source.get("runtime_implementation_sha256")
        or implementation != _read(root / "implementation.py", "implementation")
    ):
        raise TrustedExecutableIdentityPackageError(
            "runtime implementation source changed"
        )
    if (
        _sha(observer_payload) != source.get("observer_implementation_sha256")
        or observer_payload
        != _read(root / "observer-implementation", "observer implementation")
    ):
        raise TrustedExecutableIdentityPackageError(
            "observer implementation source changed"
        )
    summary, bindings = _derive(payloads, trust_domain)
    if (
        _canonical(summary) != _read(root / "qualification.json", "qualification")
        or bindings != _read(root / "executable-bindings.json", "bindings")
    ):
        raise TrustedExecutableIdentityPackageError("package replay disagrees")
    return summary
