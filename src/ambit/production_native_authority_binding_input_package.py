"""Atomic replay package for trusted native dynamic-binding inputs."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from .production_native_authority_binding_inputs import (
    ProductionNativeAuthorityBindingInputError,
    decode_native_identity_evidence_set,
    derive_production_native_authority_binding_inputs,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.dynamic_authority_bindings import (
    DynamicAuthorityBindingValidationError,
)
from .storage.json_dynamic_authority_bindings import (
    decode_dynamic_authority_binding_plan,
    encode_trusted_binding_input_set,
)


SCHEMA = "ambit.production-native-authority-binding-input-package/v0.2"
STATUS = "trusted-native-binding-inputs-complete"
_SOURCE_SCHEMA = (
    "ambit.production-native-authority-binding-input-package-source/v0.2"
)
_MODULE_NAME = "src.ambit.production_native_authority_binding_input_package"
_PRODUCER_MODULE_NAME = "src.ambit.production_native_authority_binding_inputs"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_MAX_BYTES = 64 * 1024 * 1024
_SOURCES = (
    "binding_plan",
    "native_run_plan",
    "native_run_binding",
    "native_identity_evidence",
)
_EMBEDDED = {
    "binding_plan": "binding-plan.json",
    "native_run_plan": "native-run-plan.json",
    "native_run_binding": "native-run-binding.json",
    "native_identity_evidence": "native-identity-evidence.json",
}
_FILES = {
    "SHA256SUMS",
    "binding-plan.json",
    "implementation.py",
    "native-identity-evidence.json",
    "native-run-binding.json",
    "native-run-plan.json",
    "producer-implementation.py",
    "qualification.json",
    "source-binding.json",
    "trusted-binding-inputs.json",
}


class ProductionNativeAuthorityBindingInputPackageError(ValueError):
    """Raised when native binding inputs cannot be packaged or replayed."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _pairs(values: tuple[object, ...]) -> tuple[tuple[str, object], ...]:
    if len(values) != len(_SOURCES):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native source accounting is incomplete"
        )
    return tuple((_SOURCES[index], values[index]) for index in range(len(_SOURCES)))


def _read(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_BYTES
            or (before.st_size < 1 and not allow_empty)
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeAuthorityBindingInputPackageError(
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
        raise ProductionNativeAuthorityBindingInputPackageError(
            f"{field} changed while read"
        )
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


def _implementation(path: Path, module_name: str, field: str) -> bytes:
    try:
        return require_loaded_module_source(
            module_name=module_name,
            declared_payload=_read(path, field),
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNativeAuthorityBindingInputPackageError(
            f"{field} disagrees with loaded implementation"
        ) from exc


def _manifest(root: Path) -> bytes:
    return "".join(
        f"{_sha(_read(root / name, name, allow_empty=True))}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode("ascii")


def _derive(
    payloads: tuple[bytes, ...],
    *,
    run_binding_source_artifact_id: str,
    run_binding_trust_domain: str,
    run_binding_address_trust_domain: str,
) -> tuple[dict[str, object], bytes]:
    if len(payloads) != 4:
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native source accounting is incomplete"
        )
    plan_payload, run_plan_payload, binding_payload, evidence_payload = payloads
    try:
        plan = decode_dynamic_authority_binding_plan(plan_payload)
        evidence = decode_native_identity_evidence_set(evidence_payload)
        result = derive_production_native_authority_binding_inputs(
            plan=plan,
            run_plan_payload=run_plan_payload,
            run_plan_sha256=_sha(run_plan_payload),
            run_binding_payload=binding_payload,
            run_binding_source_artifact_id=run_binding_source_artifact_id,
            run_binding_sha256=_sha(binding_payload),
            run_binding_trust_domain=run_binding_trust_domain,
            run_binding_address_trust_domain=run_binding_address_trust_domain,
            supplemental_evidence=evidence,
        )
    except (
        DynamicAuthorityBindingValidationError,
        ProductionNativeAuthorityBindingInputError,
    ) as exc:
        raise ProductionNativeAuthorityBindingInputPackageError(
            "trusted native binding input derivation failed"
        ) from exc
    encoded = encode_trusted_binding_input_set(result)
    summary: dict[str, object] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "run_id": result.run_id,
        "task_id": result.task_id,
        "plan_sha256": result.plan_sha256,
        "contract_sha256": result.contract_sha256,
        "binding_count": len(result.inputs),
        "binding_names": [item.binding_name for item in result.inputs],
        "verification": "pass",
    }
    return summary, encoded


def create_production_native_authority_binding_input_package(
    *,
    binding_plan: Path,
    native_run_plan: Path,
    native_run_binding: Path,
    native_identity_evidence: Path,
    runtime_implementation: Path,
    producer_implementation: Path,
    destination: Path,
    binding_plan_sha256: str,
    native_run_plan_sha256: str,
    native_run_binding_sha256: str,
    native_identity_evidence_sha256: str,
    runtime_implementation_sha256: str,
    producer_implementation_sha256: str,
    run_binding_source_artifact_id: str,
    run_binding_trust_domain: str,
    run_binding_address_trust_domain: str,
) -> dict[str, object]:
    paths = (
        binding_plan,
        native_run_plan,
        native_run_binding,
        native_identity_evidence,
    )
    expected = (
        binding_plan_sha256,
        native_run_plan_sha256,
        native_run_binding_sha256,
        native_identity_evidence_sha256,
    )
    if (
        any(
            not path.is_absolute()
            for path in (
                *paths,
                runtime_implementation,
                producer_implementation,
            )
        )
        or any(
            _SHA.fullmatch(item) is None
            for item in (
                *expected,
                runtime_implementation_sha256,
                producer_implementation_sha256,
            )
        )
        or not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
        or not run_binding_source_artifact_id.strip()
        or run_binding_source_artifact_id != run_binding_source_artifact_id.strip()
        or not run_binding_trust_domain.strip()
        or run_binding_trust_domain != run_binding_trust_domain.strip()
        or not run_binding_address_trust_domain.strip()
        or run_binding_address_trust_domain
        != run_binding_address_trust_domain.strip()
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native binding input package request is invalid"
        )
    payloads = tuple(_read(path, name) for name, path in _pairs(paths))
    actual = tuple(_sha(payload) for payload in payloads)
    if actual != expected:
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native source selector disagrees"
        )
    implementation = _implementation(
        runtime_implementation,
        _MODULE_NAME,
        "runtime implementation",
    )
    if _sha(implementation) != runtime_implementation_sha256:
        raise ProductionNativeAuthorityBindingInputPackageError(
            "runtime implementation selector disagrees"
        )
    producer = _implementation(
        producer_implementation,
        _PRODUCER_MODULE_NAME,
        "producer implementation",
    )
    if _sha(producer) != producer_implementation_sha256:
        raise ProductionNativeAuthorityBindingInputPackageError(
            "producer implementation selector disagrees"
        )
    summary, trusted_inputs = _derive(
        payloads,
        run_binding_source_artifact_id=run_binding_source_artifact_id,
        run_binding_trust_domain=run_binding_trust_domain,
        run_binding_address_trust_domain=run_binding_address_trust_domain,
    )
    source = {
        "schema_version": _SOURCE_SCHEMA,
        **{name: str(path) for name, path in _pairs(paths)},
        **{f"{name}_sha256": digest for name, digest in _pairs(actual)},
        "runtime_implementation": str(runtime_implementation),
        "runtime_implementation_sha256": runtime_implementation_sha256,
        "producer_implementation": str(producer_implementation),
        "producer_implementation_sha256": producer_implementation_sha256,
        "run_binding_source_artifact_id": run_binding_source_artifact_id,
        "run_binding_trust_domain": run_binding_trust_domain,
        "run_binding_address_trust_domain": run_binding_address_trust_domain,
    }
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise ProductionNativeAuthorityBindingInputPackageError(
            "partial destination exists"
        )
    try:
        partial.mkdir(mode=0o700)
        for name, payload in _pairs(payloads):
            _write(partial / _EMBEDDED[name], payload)
        _write(partial / "source-binding.json", _canonical(source))
        _write(partial / "implementation.py", implementation)
        _write(partial / "producer-implementation.py", producer)
        _write(partial / "trusted-binding-inputs.json", trusted_inputs)
        _write(partial / "qualification.json", _canonical(summary))
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_production_native_authority_binding_input_package(partial) != summary:
            raise ProductionNativeAuthorityBindingInputPackageError(
                "created native binding input replay disagrees"
            )
        partial.rename(destination)
    except BaseException:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise
    return summary


def verify_production_native_authority_binding_input_package(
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
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native binding input package root is invalid"
        )
    try:
        source = json.loads(_read(root / "source-binding.json", "source binding"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native source binding is invalid"
        ) from exc
    expected_fields = {
        "schema_version",
        "runtime_implementation",
        "runtime_implementation_sha256",
        "producer_implementation",
        "producer_implementation_sha256",
        "run_binding_source_artifact_id",
        "run_binding_trust_domain",
        "run_binding_address_trust_domain",
        *_SOURCES,
        *(f"{name}_sha256" for name in _SOURCES),
    }
    if (
        not isinstance(source, dict)
        or set(source) != expected_fields
        or source.get("schema_version") != _SOURCE_SCHEMA
        or _canonical(source) != _read(root / "source-binding.json", "source binding")
        or any(
            not isinstance(source.get(name), str)
            or not str(source[name]).strip()
            or source[name] != str(source[name]).strip()
            for name in (
                *_SOURCES,
                "runtime_implementation",
                "producer_implementation",
                "run_binding_source_artifact_id",
                "run_binding_trust_domain",
                "run_binding_address_trust_domain",
            )
        )
        or any(
            not isinstance(source.get(f"{name}_sha256"), str)
            or _SHA.fullmatch(str(source[f"{name}_sha256"])) is None
            for name in (
                *_SOURCES,
                "runtime_implementation",
                "producer_implementation",
            )
        )
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native source binding is invalid"
        )
    paths = tuple(Path(str(source[name])) for name in _SOURCES)
    implementation_path = Path(str(source["runtime_implementation"]))
    producer_path = Path(str(source["producer_implementation"]))
    if any(
        not path.is_absolute()
        for path in (*paths, implementation_path, producer_path)
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native source binding is invalid"
        )
    payloads = tuple(_read(path, name) for name, path in _pairs(paths))
    if any(
        _sha(payloads[index]) != source[f"{name}_sha256"]
        for index, name in enumerate(_SOURCES)
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "source digest changed"
        )
    if any(
        _read(root / _EMBEDDED[name], f"embedded {name}") != payload
        for name, payload in _pairs(payloads)
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "embedded native source disagrees"
        )
    implementation = _implementation(
        implementation_path,
        _MODULE_NAME,
        "runtime implementation",
    )
    if (
        _sha(implementation) != source["runtime_implementation_sha256"]
        or _read(root / "implementation.py", "embedded implementation")
        != implementation
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "runtime implementation source changed"
        )
    producer = _implementation(
        producer_path,
        _PRODUCER_MODULE_NAME,
        "producer implementation",
    )
    if (
        _sha(producer) != source["producer_implementation_sha256"]
        or _read(root / "producer-implementation.py", "embedded producer")
        != producer
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "producer implementation source changed"
        )
    summary, trusted_inputs = _derive(
        payloads,
        run_binding_source_artifact_id=str(
            source["run_binding_source_artifact_id"]
        ),
        run_binding_trust_domain=str(source["run_binding_trust_domain"]),
        run_binding_address_trust_domain=str(
            source["run_binding_address_trust_domain"]
        ),
    )
    if (
        _read(root / "qualification.json", "qualification") != _canonical(summary)
        or _read(root / "trusted-binding-inputs.json", "trusted inputs")
        != trusted_inputs
    ):
        raise ProductionNativeAuthorityBindingInputPackageError(
            "native binding input package replay disagrees"
        )
    return summary
