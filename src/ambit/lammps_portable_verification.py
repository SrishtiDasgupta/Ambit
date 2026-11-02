"""Source-bound portable verification receipt for the final LAMMPS task."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import xml.etree.ElementTree as ET
from pathlib import Path


_ID = re.compile(r"^lammps-portable-verification-[0-9]{8}-[0-9]{3}$")
_SCHEMA = "ambit.lammps-portable-verification/v0.1"
_MANIFEST_SCHEMA = "ambit.lammps-portable-test-manifest/v0.1"


class LammpsPortableVerificationError(RuntimeError):
    """Raised when portable test evidence is incomplete or changes during replay."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _read(path: Path) -> bytes:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise LammpsPortableVerificationError(f"source is unavailable: {path}") from exc
    if not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
        raise LammpsPortableVerificationError(f"source is unsafe: {path}")
    payload = path.read_bytes()
    after = path.lstat()
    if (metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ):
        raise LammpsPortableVerificationError(f"source changed while read: {path}")
    return payload


def _tests(repository_root: Path) -> tuple[dict[str, object], bytes]:
    test_root = repository_root / "tests" / "ambit"
    if not test_root.is_dir() or test_root.is_symlink():
        raise LammpsPortableVerificationError("tests/ambit is unavailable")
    files: list[dict[str, object]] = []
    for path in sorted(test_root.rglob("*")):
        relative = path.relative_to(repository_root)
        if any(part in {"__pycache__", ".pytest_cache"} for part in relative.parts):
            continue
        if path.is_dir():
            continue
        payload = _read(path)
        files.append(
            {
                "path": relative.as_posix(),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }
        )
    if not files:
        raise LammpsPortableVerificationError("test manifest is empty")
    manifest = {"schema_version": _MANIFEST_SCHEMA, "files": files}
    return manifest, _canonical(manifest)


def _counts(payload: bytes) -> tuple[int, int, int]:
    try:
        root = ET.fromstring(payload)
        if root.tag == "testsuite":
            suites = [root]
        elif root.tag == "testsuites":
            suites = list(root.findall("testsuite"))
            if not suites or list(root) != suites:
                raise ValueError("unexpected JUnit suite structure")
        else:
            raise ValueError("unexpected JUnit root")
        if not suites or any(child.tag != "testsuite" for child in root):
            raise ValueError("unexpected JUnit suite structure")
        tests = sum(int(suite.attrib["tests"]) for suite in suites)
        failures = sum(int(suite.attrib.get("failures", "0")) for suite in suites)
        errors = sum(int(suite.attrib.get("errors", "0")) for suite in suites)
        skipped = sum(int(suite.attrib.get("skipped", "0")) for suite in suites)
    except (ET.ParseError, KeyError, TypeError, ValueError) as exc:
        raise LammpsPortableVerificationError("JUnit result is invalid") from exc
    failed = failures + errors
    passed = tests - failed - skipped
    if min(tests, failed, skipped, passed) < 0:
        raise LammpsPortableVerificationError("JUnit counts are inconsistent")
    return passed, failed, skipped


def _validate_manifest(value: object) -> None:
    if not isinstance(value, dict) or set(value) != {"schema_version", "files"}:
        raise LammpsPortableVerificationError("test manifest is invalid")
    files = value.get("files")
    if value.get("schema_version") != _MANIFEST_SCHEMA or not isinstance(files, list):
        raise LammpsPortableVerificationError("test manifest is invalid")
    previous = ""
    for entry in files:
        if not isinstance(entry, dict) or set(entry) != {"path", "sha256", "size"}:
            raise LammpsPortableVerificationError("test manifest entry is invalid")
        path = entry.get("path")
        digest = entry.get("sha256")
        size = entry.get("size")
        if (
            not isinstance(path, str)
            or not path.startswith("tests/ambit/")
            or path.startswith("/")
            or ".." in Path(path).parts
            or path <= previous
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or type(size) is not int
            or size < 0
        ):
            raise LammpsPortableVerificationError("test manifest entry is invalid")
        previous = path
    if not files:
        raise LammpsPortableVerificationError("test manifest is empty")


def _publish(path: Path, payload: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o400)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise OSError("short portable receipt write")
            view = view[written:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def create_lammps_portable_verification(
    *,
    qualification_id: str,
    repository_root: Path,
    junit_path: Path,
    pytest_exit_code: int,
    destination: Path,
) -> dict[str, object]:
    """Create one successful receipt from exact JUnit and test source bytes."""

    if _ID.fullmatch(qualification_id) is None:
        raise LammpsPortableVerificationError("qualification ID is invalid")
    if isinstance(pytest_exit_code, bool) or not isinstance(pytest_exit_code, int):
        raise LammpsPortableVerificationError("pytest exit code is invalid")
    junit = _read(junit_path)
    passed, failed, skipped = _counts(junit)
    if pytest_exit_code != 0 or failed != 0 or passed <= 0:
        raise LammpsPortableVerificationError("portable test suite did not pass")
    manifest, manifest_payload = _tests(repository_root)
    result: dict[str, object] = {
        "schema_version": _SCHEMA,
        "qualification_id": qualification_id,
        "task_id": "task:lammps-lj-recovery:v2",
        "status": "portable-verified",
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "test_manifest_sha256": hashlib.sha256(manifest_payload).hexdigest(),
        "junit_sha256": hashlib.sha256(junit).hexdigest(),
        "verification": "pass",
    }
    if destination.exists():
        if not destination.is_dir() or destination.is_symlink():
            raise LammpsPortableVerificationError("destination is unsafe")
    else:
        destination.mkdir(mode=0o700)
    _publish(destination / "test-manifest.json", manifest_payload)
    if junit_path.resolve() != (destination / "junit.xml").resolve():
        _publish(destination / "junit.xml", junit)
    _publish(destination / "qualification.json", _canonical(result))
    return result


def verify_lammps_portable_verification(
    destination: Path, *, repository_root: Path | None = None
) -> dict[str, object]:
    """Replay a receipt and optionally compare it with current test source bytes."""

    manifest_payload = _read(destination / "test-manifest.json")
    junit = _read(destination / "junit.xml")
    result_payload = _read(destination / "qualification.json")
    try:
        manifest = json.loads(manifest_payload)
        result = json.loads(result_payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LammpsPortableVerificationError("portable receipt is invalid") from exc
    if _canonical(manifest) != manifest_payload or _canonical(result) != result_payload:
        raise LammpsPortableVerificationError("portable receipt is noncanonical")
    _validate_manifest(manifest)
    passed, failed, skipped = _counts(junit)
    if (
        manifest.get("schema_version") != _MANIFEST_SCHEMA
        or result.get("schema_version") != _SCHEMA
        or not isinstance(result.get("qualification_id"), str)
        or _ID.fullmatch(result["qualification_id"]) is None
        or result.get("task_id") != "task:lammps-lj-recovery:v2"
        or result.get("status") != "portable-verified"
        or result.get("verification") != "pass"
        or result.get("passed") != passed
        or result.get("failed") != failed
        or result.get("skipped") != skipped
        or hashlib.sha256(manifest_payload).hexdigest()
        != result.get("test_manifest_sha256")
        or hashlib.sha256(junit).hexdigest() != result.get("junit_sha256")
    ):
        raise LammpsPortableVerificationError("portable receipt disagrees")
    if repository_root is not None:
        current, current_payload = _tests(repository_root)
        if current != manifest or current_payload != manifest_payload:
            raise LammpsPortableVerificationError("test source changed")
    return result

