from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.json_trusted_executable_identity import (
    encode_trusted_executable_identity_observations,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)
from src.ambit.trusted_executable_identity_package import (
    TrustedExecutableIdentityPackageError,
    create_trusted_executable_identity_package,
    verify_trusted_executable_identity_package,
)
from src.ambit.trusted_executable_identity_package_cli import _parser
from tests.ambit.test_production_operation_normalizer import (
    process_stream,
    projection,
)
from tests.ambit.test_trusted_executable_identity import observation


ROOT = Path(__file__).resolve().parents[2]
IMPLEMENTATION = ROOT / "src/ambit/trusted_executable_identity_package.py"
OBSERVER = ROOT / "src/ambit/trusted_executable_identity_linux.py"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(root: Path) -> tuple[Path, Path, Path, Path]:
    manifest = root / "source-SHA256SUMS"
    manifest.write_bytes(b"a" * 64 + b"  process.jsonl\n")
    stream = root / "process.jsonl"
    stream.write_bytes(
        b"".join(encode_process_sensor_record(item) for item in process_stream())
    )
    projected = root / "process-projection.json"
    projected.write_bytes(encode_pilot_task_process_projection(projection()))
    observations = root / "trusted-executables.jsonl"
    observations.write_bytes(
        encode_trusted_executable_identity_observations(
            (
                observation(),
            )
        )
    )
    return manifest, stream, projected, observations


def test_creates_and_replays_exact_executable_identity_package(
    tmp_path: Path,
) -> None:
    manifest, stream, projected, observations = _sources(tmp_path)
    destination = tmp_path / "package"

    created = create_trusted_executable_identity_package(
        source_manifest=manifest,
        process_stream=stream,
        process_projection=projected,
        observations=observations,
        observer_implementation=OBSERVER,
        runtime_implementation=IMPLEMENTATION,
        destination=destination,
        source_manifest_sha256=_sha(manifest),
        process_stream_sha256=_sha(stream),
        process_projection_sha256=_sha(projected),
        observations_sha256=_sha(observations),
        observer_implementation_sha256=_sha(OBSERVER),
        runtime_implementation_sha256=_sha(IMPLEMENTATION),
        trust_domain="trusted-host-executable-registry",
    )

    assert verify_trusted_executable_identity_package(destination) == created
    assert created["status"] == "trusted-executable-identities-bound"
    assert created["bound_exec_count"] == 1
    assert created["distinct_executable_count"] == 1


def test_replay_refuses_changed_process_source(tmp_path: Path) -> None:
    manifest, stream, projected, observations = _sources(tmp_path)
    destination = tmp_path / "package"
    create_trusted_executable_identity_package(
        source_manifest=manifest,
        process_stream=stream,
        process_projection=projected,
        observations=observations,
        observer_implementation=OBSERVER,
        runtime_implementation=IMPLEMENTATION,
        destination=destination,
        source_manifest_sha256=_sha(manifest),
        process_stream_sha256=_sha(stream),
        process_projection_sha256=_sha(projected),
        observations_sha256=_sha(observations),
        observer_implementation_sha256=_sha(OBSERVER),
        runtime_implementation_sha256=_sha(IMPLEMENTATION),
        trust_domain="trusted-host-executable-registry",
    )
    stream.write_bytes(stream.read_bytes() + b"\n")

    with pytest.raises(
        TrustedExecutableIdentityPackageError,
        match="source digest changed",
    ):
        verify_trusted_executable_identity_package(destination)


def test_cli_is_workload_neutral() -> None:
    arguments = _parser().parse_args(
        ["verify", "/evidence/trusted-executables/run-001/node-3"]
    )

    assert arguments.destination == Path(
        "/evidence/trusted-executables/run-001/node-3"
    )
