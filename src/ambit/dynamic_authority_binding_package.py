"""Atomic replay package for workload-neutral dynamic authority bindings."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path
from typing import TypeVar

from .dynamic_authority_bindings import (
    DynamicAuthorityBindingError,
    materialize_dynamic_authority_bindings,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.authority_resource_policy import (
    AuthorityResourcePolicyValidationError,
)
from .schemas.dynamic_authority_bindings import (
    BindingSourceKind,
    DynamicAuthorityBindingValidationError,
)
from .schemas.task_authority import TaskAuthorityValidationError
from .storage.json_authority_resource_policy import (
    decode_authority_resource_policy,
)
from .storage.json_dynamic_authority_bindings import (
    decode_dynamic_authority_binding_plan,
    decode_trusted_binding_input_set,
    encode_dynamic_authority_bindings,
)
from .storage.json_task_authority import decode_task_authority_contract


SCHEMA = "ambit.dynamic-authority-binding-package/v0.1"
STATUS = "dynamic-authority-bindings-complete"
_SOURCE_BINDING_SCHEMA = "ambit.dynamic-authority-binding-package-source/v0.1"
_MODULE_NAME = "src.ambit.dynamic_authority_binding_package"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_MAX_BYTES = 64 * 1024 * 1024
_SOURCES = (
    "binding_plan",
    "resource_policy",
    "task_contract",
    "trusted_inputs",
)
_EMBEDDED = {
    "binding_plan": "binding-plan.json",
    "resource_policy": "resource-policy.json",
    "task_contract": "task-contract.json",
    "trusted_inputs": "trusted-inputs.json",
}
_FILES = {
    "SHA256SUMS",
    "binding-plan.json",
    "dynamic-bindings.json",
    "implementation.py",
    "qualification.json",
    "resource-policy.json",
    "source-binding.json",
    "task-contract.json",
    "trusted-inputs.json",
}
_SourceValue = TypeVar("_SourceValue")


class DynamicAuthorityBindingPackageError(ValueError):
    """Raised when a binding package cannot be created or replayed exactly."""


def _source_pairs(
    values: tuple[_SourceValue, ...],
) -> tuple[tuple[str, _SourceValue], ...]:
    if len(values) != len(_SOURCES):
        raise DynamicAuthorityBindingPackageError(
            "binding source accounting is incomplete"
        )
    return tuple((_SOURCES[index], values[index]) for index in range(len(_SOURCES)))


def _bound_implementation(path: Path) -> bytes:
    try:
        return require_loaded_module_source(
            module_name=_MODULE_NAME,
            declared_payload=_read(path, "runtime implementation"),
        )
    except RuntimeImplementationIdentityError as exc:
        raise DynamicAuthorityBindingPackageError(
            "runtime implementation disagrees with loaded implementation"
        ) from exc


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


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
        raise DynamicAuthorityBindingPackageError(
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
        raise DynamicAuthorityBindingPackageError(f"{field} changed while read")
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
        f"{_sha(_read(root / name, name, allow_empty=True))}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode("ascii")


def _binding_names(contract: object) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                selector.binding_name
                for rule in contract.rules  # type: ignore[attr-defined]
                for selector in (rule.initiator, rule.resource)
                if selector.binding_name is not None
            }
        )
    )


def _derive(
    plan_payload: bytes,
    policy_payload: bytes,
    contract_payload: bytes,
    inputs_payload: bytes,
) -> tuple[dict[str, object], bytes]:
    try:
        plan = decode_dynamic_authority_binding_plan(plan_payload)
        policy = decode_authority_resource_policy(policy_payload)
        contract = decode_task_authority_contract(contract_payload)
        inputs = decode_trusted_binding_input_set(inputs_payload)
    except (
        AuthorityResourcePolicyValidationError,
        DynamicAuthorityBindingValidationError,
        TaskAuthorityValidationError,
    ) as exc:
        raise DynamicAuthorityBindingPackageError("binding source is invalid") from exc
    plan_sha256 = _sha(plan_payload)
    contract_sha256 = _sha(contract_payload)
    policy_sha256 = _sha(policy_payload)
    if (
        plan.task_id != contract.task_id
        or policy.task_id != contract.task_id
        or inputs.task_id != contract.task_id
        or plan.contract_sha256 != contract_sha256
        or policy.contract_sha256 != contract_sha256
        or inputs.contract_sha256 != contract_sha256
        or inputs.plan_sha256 != plan_sha256
    ):
        raise DynamicAuthorityBindingPackageError("binding source identities disagree")
    policy_values: dict[str, set[str]] = {}
    for item in (*policy.filesystem_policies, *policy.network_policies):
        policy_values.setdefault(item.binding_name, set()).add(item.logical_identity)
    plan_policy_names = {
        item.binding_name
        for item in plan.entries
        if item.source_kind
        in {BindingSourceKind.FILESYSTEM_POLICY, BindingSourceKind.NETWORK_POLICY}
    }
    if set(policy_values) != plan_policy_names:
        raise DynamicAuthorityBindingPackageError(
            "resource policy and binding plan coverage disagree"
        )
    dependencies = {
        item.peer_address_binding_name
        for item in policy.network_policies
        if item.peer_address_binding_name is not None
    }
    plan_entries = {item.binding_name: item for item in plan.entries}
    if any(
        name not in plan_entries
        or plan_entries[name].contract_binding
        or plan_entries[name].source_kind
        is not BindingSourceKind.SCHEDULER_ALLOCATION
        for name in dependencies
    ):
        raise DynamicAuthorityBindingPackageError(
            "network policy dependency is not a scheduler allocation binding"
        )
    for entry in plan.entries:
        if entry.binding_name in plan_policy_names and (
            entry.policy_sha256 != policy_sha256
            or set(entry.planned_identities) != policy_values[entry.binding_name]
        ):
            raise DynamicAuthorityBindingPackageError(
                "resource policy and planned binding disagree"
            )
    try:
        result = materialize_dynamic_authority_bindings(
            plan=plan,
            run_id=inputs.run_id,
            contract_sha256=contract_sha256,
            trusted_inputs=inputs.inputs,
            contract_binding_names=_binding_names(contract),
            require_complete=True,
        )
    except DynamicAuthorityBindingError as exc:
        raise DynamicAuthorityBindingPackageError(
            "dynamic binding materialization failed"
        ) from exc
    encoded = encode_dynamic_authority_bindings(result)
    summary: dict[str, object] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "run_id": result.run_id,
        "task_id": result.task_id,
        "plan_sha256": result.plan_sha256,
        "contract_sha256": result.contract_sha256,
        "resolved_binding_count": len(result.bindings.values),
        "resolved_binding_names": [
            item.binding_name for item in result.bindings.values
        ],
        "complete": result.complete,
        "verification": "pass",
    }
    return summary, encoded


def create_dynamic_authority_binding_package(
    *,
    binding_plan: Path,
    resource_policy: Path,
    task_contract: Path,
    trusted_inputs: Path,
    runtime_implementation: Path,
    destination: Path,
    binding_plan_sha256: str,
    resource_policy_sha256: str,
    task_contract_sha256: str,
    trusted_inputs_sha256: str,
    runtime_implementation_sha256: str,
) -> dict[str, object]:
    paths = (binding_plan, resource_policy, task_contract, trusted_inputs)
    expected = (
        binding_plan_sha256,
        resource_policy_sha256,
        task_contract_sha256,
        trusted_inputs_sha256,
    )
    if (
        any(not path.is_absolute() for path in (*paths, runtime_implementation))
        or any(
            _SHA.fullmatch(item) is None
            for item in (*expected, runtime_implementation_sha256)
        )
        or not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
    ):
        raise DynamicAuthorityBindingPackageError("creation request is invalid")
    payloads = tuple(_read(path, name) for name, path in _source_pairs(paths))
    actual = tuple(_sha(payload) for payload in payloads)
    if actual != expected:
        raise DynamicAuthorityBindingPackageError("source selector disagrees")
    implementation_payload = _bound_implementation(runtime_implementation)
    if _sha(implementation_payload) != runtime_implementation_sha256:
        raise DynamicAuthorityBindingPackageError(
            "runtime implementation selector disagrees"
        )
    summary, bindings = _derive(*payloads)
    source_binding = {
        "schema_version": _SOURCE_BINDING_SCHEMA,
        **{name: str(path) for name, path in _source_pairs(paths)},
        **{
            f"{name}_sha256": digest
            for name, digest in _source_pairs(actual)
        },
        "runtime_implementation_sha256": runtime_implementation_sha256,
        "runtime_implementation": str(runtime_implementation),
    }
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise DynamicAuthorityBindingPackageError("partial destination exists")
    try:
        partial.mkdir(mode=0o700)
        for name, payload in _source_pairs(payloads):
            _write(partial / _EMBEDDED[name], payload)
        _write(partial / "source-binding.json", _canonical(source_binding))
        _write(partial / "implementation.py", implementation_payload)
        _write(partial / "dynamic-bindings.json", bindings)
        _write(partial / "qualification.json", _canonical(summary))
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_dynamic_authority_binding_package(partial) != summary:
            raise DynamicAuthorityBindingPackageError("created replay disagrees")
        partial.rename(destination)
    except BaseException:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise
    return summary


def verify_dynamic_authority_binding_package(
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
        raise DynamicAuthorityBindingPackageError("package root is invalid")
    try:
        source = json.loads(_read(root / "source-binding.json", "source binding"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DynamicAuthorityBindingPackageError("source binding is invalid") from exc
    expected_fields = {
        "schema_version",
        "runtime_implementation_sha256",
        "runtime_implementation",
        *_SOURCES,
        *(f"{name}_sha256" for name in _SOURCES),
    }
    if (
        not isinstance(source, dict)
        or set(source) != expected_fields
        or source.get("schema_version") != _SOURCE_BINDING_SCHEMA
        or _canonical(source) != _read(root / "source-binding.json", "source binding")
        or _SHA.fullmatch(str(source.get("runtime_implementation_sha256", ""))) is None
    ):
        raise DynamicAuthorityBindingPackageError("source binding is invalid")
    paths = tuple(Path(str(source[name])) for name in _SOURCES)
    implementation_path = Path(str(source["runtime_implementation"]))
    if any(not path.is_absolute() for path in (*paths, implementation_path)):
        raise DynamicAuthorityBindingPackageError("source binding is invalid")
    payloads = tuple(_read(path, name) for name, path in _source_pairs(paths))
    if any(
        _sha(payloads[index]) != source[f"{name}_sha256"]
        for index, name in enumerate(_SOURCES)
    ):
        raise DynamicAuthorityBindingPackageError("source digest changed")
    if any(
        _read(root / _EMBEDDED[name], f"embedded {name}") != payload
        for name, payload in _source_pairs(payloads)
    ):
        raise DynamicAuthorityBindingPackageError("embedded source disagrees")
    implementation_payload = _bound_implementation(implementation_path)
    if (
        _sha(implementation_payload) != source["runtime_implementation_sha256"]
        or _read(root / "implementation.py", "embedded implementation")
        != implementation_payload
    ):
        raise DynamicAuthorityBindingPackageError(
            "runtime implementation source changed"
        )
    summary, bindings = _derive(*payloads)
    if (
        _read(root / "qualification.json", "qualification") != _canonical(summary)
        or _read(root / "dynamic-bindings.json", "dynamic bindings") != bindings
    ):
        raise DynamicAuthorityBindingPackageError("package replay disagrees")
    return summary
