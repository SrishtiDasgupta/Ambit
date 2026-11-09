"""Atomic workload-neutral resource-policy resolution and replay package."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
from collections import Counter
from pathlib import Path

from .authority_resource_policy import (
    apply_resource_policy_resolution,
    resolve_filesystem_resource_policy,
    resolve_network_resource_policy,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.authority_resource_policy import ResourcePolicyDisposition
from .storage.json_authority_resource_policy import (
    decode_authority_resource_policy,
    decode_resource_policy_resolution,
    encode_resource_policy_resolution,
)
from .storage.json_dynamic_authority_bindings import (
    decode_dynamic_authority_bindings,
)
from .storage.json_task_authority import (
    decode_authority_observations,
    encode_authority_observations,
)
from .storage.jsonl_filesystem_operations import (
    decode_filesystem_operation_stream,
)
from .storage.jsonl_network_operations import decode_network_operation_stream


SCHEMA = "ambit.authority-resource-policy-package/v0.1"
STATUS = "resource-policy-resolved-federation-pending"
_OPERATION_SET_SCHEMA = "ambit.normalized-resource-operation-set/v0.1"
_MODULE = "src.ambit.authority_resource_policy"
_PACKAGE_MODULE = "src.ambit.authority_resource_policy_package"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_FILES = {
    "SHA256SUMS",
    "authority-observations.jsonl",
    "dynamic-bindings.json",
    "implementation.py",
    "normalized-operation-index.json",
    "provenance.json",
    "resolver.py",
    "resource-policy-resolutions.jsonl",
    "resource-policy.json",
    "source-binding.json",
}
_MAX_BYTES = 2 * 1024 * 1024 * 1024


class AuthorityResourcePolicyPackageError(ValueError):
    """Raised when typed resource policy cannot be replayed exactly."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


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
        raise AuthorityResourcePolicyPackageError(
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
        raise AuthorityResourcePolicyPackageError(f"{field} changed while read")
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


def _file_sha(path: Path, field: str) -> str:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_mode & stat.S_IWOTH:
            raise OSError("unsafe")
        digest = hashlib.sha256()
        size = 0
        while chunk := os.read(descriptor, 1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise AuthorityResourcePolicyPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if (
        (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        )
        != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        )
        or size != before.st_size
    ):
        raise AuthorityResourcePolicyPackageError(f"{field} changed while read")
    return digest.hexdigest()


def _same_files(left: Path, right: Path, field: str) -> bool:
    """Compare large immutable outputs without loading either into memory."""

    left_descriptor = right_descriptor = -1
    try:
        left_descriptor = os.open(left, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        right_descriptor = os.open(right, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        left_stat = os.fstat(left_descriptor)
        right_stat = os.fstat(right_descriptor)
        if (
            not stat.S_ISREG(left_stat.st_mode)
            or not stat.S_ISREG(right_stat.st_mode)
            or left_stat.st_size != right_stat.st_size
        ):
            return False
        while True:
            left_chunk = os.read(left_descriptor, 1024 * 1024)
            right_chunk = os.read(right_descriptor, 1024 * 1024)
            if left_chunk != right_chunk:
                return False
            if not left_chunk:
                return True
    except OSError as exc:
        raise AuthorityResourcePolicyPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if left_descriptor >= 0:
            os.close(left_descriptor)
        if right_descriptor >= 0:
            os.close(right_descriptor)


def _manifest(root: Path) -> bytes:
    return "".join(
        f"{_file_sha(root / name, name)}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode("ascii")


def _verify_operation_set(
    root: Path, expected_manifest_sha256: str
) -> dict[str, object]:
    try:
        root_metadata = root.lstat()
    except OSError as exc:
        raise AuthorityResourcePolicyPackageError(
            "operation set is unavailable or unsafe"
        ) from exc
    if (
        not root.is_absolute()
        or not stat.S_ISDIR(root_metadata.st_mode)
        or stat.S_ISLNK(root_metadata.st_mode)
        or root_metadata.st_mode & stat.S_IWOTH
        or _SHA.fullmatch(expected_manifest_sha256) is None
    ):
        raise AuthorityResourcePolicyPackageError(
            "operation set is unavailable or unsafe"
        )
    manifest = _read(root / "SHA256SUMS", "operation manifest")
    if _sha(manifest) != expected_manifest_sha256:
        raise AuthorityResourcePolicyPackageError("operation manifest disagrees")
    expected = []
    retained_names = set()
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        name = path.relative_to(root).as_posix()
        if stat.S_ISLNK(metadata.st_mode):
            raise AuthorityResourcePolicyPackageError(
                "operation set contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode) and name != "SHA256SUMS":
            retained_names.add(name)
            expected.append(
                f"{_sha(_read(path, name, allow_empty=True))}  {name}\n"
            )
        elif not stat.S_ISREG(metadata.st_mode) and not stat.S_ISDIR(
            metadata.st_mode
        ):
            raise AuthorityResourcePolicyPackageError(
                "operation set contains a special file"
            )
    if manifest != "".join(expected).encode("ascii"):
        raise AuthorityResourcePolicyPackageError("operation set replay disagrees")
    payload = _read(root / "index.json", "operation index")
    try:
        index = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise AuthorityResourcePolicyPackageError("operation index is invalid") from exc
    if (
        not isinstance(index, dict)
        or _canonical(index) != payload
        or set(index) != {"schema_version", "run_id", "task_id", "streams"}
        or index["schema_version"] != _OPERATION_SET_SCHEMA
        or not isinstance(index["run_id"], str)
        or not index["run_id"]
        or not isinstance(index["task_id"], str)
        or not index["task_id"]
        or not isinstance(index["streams"], list)
    ):
        raise AuthorityResourcePolicyPackageError("operation index is invalid")
    declared_names = {"index.json"}
    for entry in index["streams"]:
        fields = {
            "channel",
            "node_name",
            "local_task_id",
            "path",
            "sha256",
            "operation_count",
        }
        if (
            not isinstance(entry, dict)
            or set(entry) != fields
            or entry["channel"] not in {"filesystem", "network"}
            or not isinstance(entry["node_name"], str)
            or not entry["node_name"]
            or (
                entry["local_task_id"] is not None
                and (
                    not isinstance(entry["local_task_id"], int)
                    or isinstance(entry["local_task_id"], bool)
                    or entry["local_task_id"] < 0
                )
            )
            or not isinstance(entry["path"], str)
            or not isinstance(entry["sha256"], str)
            or _SHA.fullmatch(entry["sha256"]) is None
            or not isinstance(entry["operation_count"], int)
            or isinstance(entry["operation_count"], bool)
            or entry["operation_count"] < 0
        ):
            raise AuthorityResourcePolicyPackageError(
                "operation stream entry is invalid"
            )
        relative = Path(entry["path"])
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or relative == Path(".")
        ):
            raise AuthorityResourcePolicyPackageError(
                "operation stream path is invalid"
            )
        declared_names.add(relative.as_posix())
    if len(declared_names) != len(index["streams"]) + 1:
        raise AuthorityResourcePolicyPackageError(
            "operation stream paths are duplicated"
        )
    if declared_names != retained_names:
        raise AuthorityResourcePolicyPackageError(
            "operation set membership disagrees"
        )
    return index


def _resolver(path: Path) -> bytes:
    payload = _read(path, "resource policy resolver")
    try:
        return require_loaded_module_source(
            module_name=_MODULE, declared_payload=payload
        )
    except RuntimeImplementationIdentityError as exc:
        raise AuthorityResourcePolicyPackageError(
            "resource policy resolver disagrees with loaded implementation"
        ) from exc


def _package_implementation(path: Path) -> bytes:
    payload = _read(path, "resource policy package implementation")
    try:
        return require_loaded_module_source(
            module_name=_PACKAGE_MODULE, declared_payload=payload
        )
    except RuntimeImplementationIdentityError as exc:
        raise AuthorityResourcePolicyPackageError(
            "resource policy package implementation disagrees with loaded implementation"
        ) from exc


def _derive(
    *,
    operation_root: Path,
    operation_manifest_sha256: str,
    observations: Path,
    observations_sha256: str,
    policy_payload: bytes,
    bindings_payload: bytes,
    database: Path,
    resolution_output: Path,
    observation_output: Path,
) -> dict[str, object]:
    index = _verify_operation_set(operation_root, operation_manifest_sha256)
    try:
        policy = decode_authority_resource_policy(policy_payload)
        dynamic = decode_dynamic_authority_bindings(bindings_payload)
    except (TypeError, ValueError) as exc:
        raise AuthorityResourcePolicyPackageError("policy inputs are invalid") from exc
    if (
        not dynamic.complete
        or dynamic.run_id != index["run_id"]
        or dynamic.task_id != index["task_id"]
        or policy.task_id != dynamic.task_id
        or policy.contract_sha256 != dynamic.contract_sha256
    ):
        raise AuthorityResourcePolicyPackageError("policy input identities disagree")

    connection = sqlite3.connect(database)
    os.chmod(database, 0o600)
    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    connection.execute(
        "CREATE TABLE resolutions (source_id TEXT PRIMARY KEY, disposition TEXT, payload BLOB, used INTEGER DEFAULT 0)"
    )
    connection.execute(
        "CREATE TABLE outputs (record_id TEXT PRIMARY KEY, source_id TEXT UNIQUE, payload BLOB)"
    )
    counts: Counter[str] = Counter()
    operation_count = 0
    try:
        for entry in index["streams"]:
            fields = {
                "channel",
                "node_name",
                "local_task_id",
                "path",
                "sha256",
                "operation_count",
            }
            if not isinstance(entry, dict) or set(entry) != fields:
                raise AuthorityResourcePolicyPackageError("operation stream entry is invalid")
            relative = Path(str(entry["path"]))
            if relative.is_absolute() or ".." in relative.parts:
                raise AuthorityResourcePolicyPackageError("operation stream path is invalid")
            payload = _read(
                operation_root / relative, "operation stream", allow_empty=True
            )
            if _sha(payload) != entry["sha256"]:
                raise AuthorityResourcePolicyPackageError("operation stream digest disagrees")
            try:
                if entry["channel"] == "filesystem":
                    operations = decode_filesystem_operation_stream(
                        payload, expected_run_id=dynamic.run_id
                    )
                    resolutions = tuple(
                        resolve_filesystem_resource_policy(
                            operation, policy.filesystem_policies
                        )
                        for operation in operations
                    )
                elif entry["channel"] == "network":
                    operations = decode_network_operation_stream(
                        payload, expected_run_id=dynamic.run_id
                    )
                    resolutions = tuple(
                        resolve_network_resource_policy(
                            operation,
                            policy.network_policies,
                            dynamic_bindings=dynamic.bindings,
                        )
                        for operation in operations
                    )
                else:
                    raise AuthorityResourcePolicyPackageError(
                        "operation stream channel is invalid"
                    )
            except (TypeError, ValueError) as exc:
                raise AuthorityResourcePolicyPackageError(
                    "operation stream policy resolution failed"
                ) from exc
            if len(operations) != entry["operation_count"]:
                raise AuthorityResourcePolicyPackageError(
                    "operation stream count disagrees"
                )
            try:
                connection.executemany(
                    "INSERT INTO resolutions(source_id, disposition, payload) VALUES (?, ?, ?)",
                    (
                        (
                            item.source_operation_record_id,
                            item.disposition.value,
                            encode_resource_policy_resolution(item),
                        )
                        for item in resolutions
                    ),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                raise AuthorityResourcePolicyPackageError(
                    "operation identities are duplicated"
                ) from exc
            counts.update(item.disposition.value for item in resolutions)
            operation_count += len(operations)

        try:
            descriptor = os.open(
                observations,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_mode & stat.S_IWOTH
            ):
                raise OSError("unsafe")
        except OSError as exc:
            raise AuthorityResourcePolicyPackageError(
                "authority observations are unavailable or unsafe"
            ) from exc
        digest = hashlib.sha256()
        observed_size = 0
        with os.fdopen(descriptor, "rb") as stream:
            for line in stream:
                digest.update(line)
                observed_size += len(line)
                try:
                    decoded = decode_authority_observations(line)
                except (TypeError, ValueError) as exc:
                    raise AuthorityResourcePolicyPackageError(
                        "authority observation stream is invalid"
                    ) from exc
                if len(decoded) != 1:
                    raise AuthorityResourcePolicyPackageError(
                        "authority observation line is invalid"
                    )
                observation = decoded[0]
                row = connection.execute(
                    "SELECT payload FROM resolutions WHERE source_id = ?",
                    (observation.source_operation_record_id,),
                ).fetchone()
                if row is None:
                    raise AuthorityResourcePolicyPackageError(
                        "authority observation lacks one policy resolution"
                    )
                resolution = decode_resource_policy_resolution(row[0])
                projected = apply_resource_policy_resolution(observation, resolution)
                try:
                    connection.execute(
                        "INSERT INTO outputs VALUES (?, ?, ?)",
                        (
                            projected.record_id,
                            projected.source_operation_record_id,
                            encode_authority_observations((projected,)),
                        ),
                    )
                    connection.execute(
                        "UPDATE resolutions SET used = 1 WHERE source_id = ?",
                        (projected.source_operation_record_id,),
                    )
                except sqlite3.IntegrityError as exc:
                    raise AuthorityResourcePolicyPackageError(
                        "resolved authority observations are duplicated"
                    ) from exc
            after = os.fstat(stream.fileno())
        if (
            digest.hexdigest() != observations_sha256
            or observed_size != before.st_size
            or (
                before.st_dev,
                before.st_ino,
                before.st_mode,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            != (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            )
        ):
            raise AuthorityResourcePolicyPackageError(
                "authority observations changed while read"
            )
        connection.commit()
        unused = connection.execute(
            "SELECT COUNT(*) FROM resolutions WHERE used = 0"
        ).fetchone()[0]
        output_count = connection.execute(
            "SELECT COUNT(*) FROM outputs"
        ).fetchone()[0]
        if unused or output_count != operation_count:
            raise AuthorityResourcePolicyPackageError(
                "operation and observation coverage disagrees"
            )

        for output, query in (
            (resolution_output, "SELECT payload FROM resolutions ORDER BY source_id"),
            (observation_output, "SELECT payload FROM outputs ORDER BY record_id"),
        ):
            descriptor = os.open(
                output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400
            )
            with os.fdopen(descriptor, "wb") as stream:
                for (payload,) in connection.execute(query):
                    stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
    finally:
        connection.close()
    return {
        "schema_version": SCHEMA,
        "status": STATUS,
        "run_id": dynamic.run_id,
        "task_id": dynamic.task_id,
        "contract_sha256": dynamic.contract_sha256,
        "dynamic_binding_plan_sha256": dynamic.plan_sha256,
        "resource_policy_id": policy.policy_id,
        "operation_count": operation_count,
        "observation_count": operation_count,
        "disposition_counts": {
            item.value: counts[item.value] for item in ResourcePolicyDisposition
        },
        "nonmatched_count": sum(
            counts[item.value]
            for item in ResourcePolicyDisposition
            if item is not ResourcePolicyDisposition.MATCHED
        ),
        "verification": "pass",
    }


def create_authority_resource_policy_package(
    *,
    operation_root: Path,
    observations: Path,
    resource_policy: Path,
    dynamic_bindings: Path,
    resolver: Path,
    package_implementation: Path,
    destination: Path,
    operation_manifest_sha256: str,
    observations_sha256: str,
    resource_policy_sha256: str,
    dynamic_bindings_sha256: str,
    resolver_sha256: str,
    package_implementation_sha256: str,
) -> dict[str, object]:
    inputs = (resource_policy, dynamic_bindings, resolver, package_implementation)
    digests = (
        resource_policy_sha256,
        dynamic_bindings_sha256,
        resolver_sha256,
        package_implementation_sha256,
    )
    if (
        any(
            not path.is_absolute()
            for path in (*inputs, operation_root, observations, destination)
        )
        or any(
            _SHA.fullmatch(value) is None
            for value in (
                operation_manifest_sha256,
                observations_sha256,
                *digests,
            )
        )
        or destination.exists()
        or destination.is_symlink()
    ):
        raise AuthorityResourcePolicyPackageError("policy package request is invalid")
    payloads = tuple(_read(path, "policy package input") for path in inputs)
    if tuple(_sha(item) for item in payloads) != digests:
        raise AuthorityResourcePolicyPackageError(
            "policy package input digest disagrees"
        )
    resolver_payload = _resolver(resolver)
    implementation_payload = _package_implementation(package_implementation)
    policy_payload, bindings_payload, _, _ = payloads
    index = _verify_operation_set(operation_root, operation_manifest_sha256)
    index_payload = _canonical(index)
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink() or not destination.parent.is_dir():
        raise AuthorityResourcePolicyPackageError("policy package boundary is invalid")
    try:
        partial.mkdir(mode=0o700)
        with tempfile.TemporaryDirectory(prefix=".policy-", dir=partial) as temporary:
            database = Path(temporary) / "policy.sqlite3"
            summary = _derive(
                operation_root=operation_root,
                operation_manifest_sha256=operation_manifest_sha256,
                observations=observations,
                observations_sha256=observations_sha256,
                policy_payload=policy_payload,
                bindings_payload=bindings_payload,
                database=database,
                resolution_output=partial / "resource-policy-resolutions.jsonl",
                observation_output=partial / "authority-observations.jsonl",
            )
        source_binding = {
            "schema_version": "ambit.authority-resource-policy-source-binding/v0.1",
            "operation_root": str(operation_root),
            "operation_manifest_sha256": operation_manifest_sha256,
            "observations": str(observations),
            "observations_sha256": observations_sha256,
        }
        _write(partial / "source-binding.json", _canonical(source_binding))
        _write(partial / "normalized-operation-index.json", index_payload)
        _write(partial / "resource-policy.json", policy_payload)
        _write(partial / "dynamic-bindings.json", bindings_payload)
        _write(partial / "resolver.py", resolver_payload)
        _write(partial / "implementation.py", implementation_payload)
        _write(partial / "provenance.json", _canonical(summary))
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_authority_resource_policy_package(partial) != summary:
            raise AuthorityResourcePolicyPackageError("created policy replay disagrees")
        partial.rename(destination)
        return summary
    except BaseException:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise


def verify_authority_resource_policy_package(directory: Path) -> dict[str, object]:
    root = Path(directory)
    if (
        not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or {item.name for item in root.iterdir()} != _FILES
        or _read(root / "SHA256SUMS", "SHA256SUMS") != _manifest(root)
    ):
        raise AuthorityResourcePolicyPackageError("policy package is invalid")
    source_payload = _read(root / "source-binding.json", "source binding")
    try:
        source = json.loads(source_payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise AuthorityResourcePolicyPackageError("source binding is invalid") from exc
    fields = {
        "schema_version",
        "operation_root",
        "operation_manifest_sha256",
        "observations",
        "observations_sha256",
    }
    if (
        not isinstance(source, dict)
        or set(source) != fields
        or _canonical(source) != source_payload
        or source["schema_version"] != "ambit.authority-resource-policy-source-binding/v0.1"
        or not isinstance(source["operation_root"], str)
        or not isinstance(source["observations"], str)
        or not isinstance(source["operation_manifest_sha256"], str)
        or _SHA.fullmatch(source["operation_manifest_sha256"]) is None
        or not isinstance(source["observations_sha256"], str)
        or _SHA.fullmatch(source["observations_sha256"]) is None
    ):
        raise AuthorityResourcePolicyPackageError("source binding is invalid")
    operation_root = Path(source["operation_root"])
    observations = Path(source["observations"])
    if not operation_root.is_absolute() or not observations.is_absolute():
        raise AuthorityResourcePolicyPackageError("source binding is invalid")
    policy_payload = _read(root / "resource-policy.json", "resource policy")
    bindings_payload = _read(root / "dynamic-bindings.json", "dynamic bindings")
    _resolver(root / "resolver.py")
    _package_implementation(root / "implementation.py")
    with tempfile.TemporaryDirectory(prefix=f".{root.name}.verify-", dir=root.parent) as temporary:
        temp = Path(temporary)
        summary = _derive(
            operation_root=operation_root,
            operation_manifest_sha256=source["operation_manifest_sha256"],
            observations=observations,
            observations_sha256=source["observations_sha256"],
            policy_payload=policy_payload,
            bindings_payload=bindings_payload,
            database=temp / "policy.sqlite3",
            resolution_output=temp / "resolutions.jsonl",
            observation_output=temp / "observations.jsonl",
        )
        if (
            _read(root / "normalized-operation-index.json", "operation index")
            != _read(operation_root / "index.json", "operation index")
            or _read(root / "provenance.json", "provenance") != _canonical(summary)
            or not _same_files(
                root / "resource-policy-resolutions.jsonl",
                temp / "resolutions.jsonl",
                "resolutions",
            )
            or not _same_files(
                root / "authority-observations.jsonl",
                temp / "observations.jsonl",
                "observations",
            )
        ):
            raise AuthorityResourcePolicyPackageError("policy package replay disagrees")
    return summary
