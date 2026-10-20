from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.production_resource_operation_package import (
    ProductionResourceChannel,
    ProductionResourceOperationPackageError,
    materialize_production_resource_operation_package,
    verify_production_resource_operation_package,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    encode_filesystem_sensor_record,
)
from src.ambit.storage.jsonl_network_sensor_records import (
    encode_network_sensor_record,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)
from tests.ambit.test_filesystem_operation_normalizer import stream as filesystem_stream
from tests.ambit.test_filesystem_process_binding import process_stream, projection


ROOT = Path(__file__).resolve().parents[2]


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _manifest(run_id: str, name: str, payload: bytes, schema: str) -> bytes:
    return _canonical(
        {
            "schema_version": schema,
            "run_id": run_id,
            "files": [
                {
                    "name": name,
                    "sha256": _sha256(payload),
                    "size_bytes": len(payload),
                }
            ],
        }
    )


def _sources(tmp_path: Path, channel: ProductionResourceChannel) -> dict[str, Path]:
    run_id = projection().run_id
    projected = encode_pilot_task_process_projection(projection())
    process = b"".join(
        encode_process_sensor_record(item) for item in process_stream()
    )
    if channel is ProductionResourceChannel.FILESYSTEM:
        stream_name = "filesystem.jsonl"
        channel_payload = b"".join(
            encode_filesystem_sensor_record(item) for item in filesystem_stream()
        )
        channel_schema = "ambit.filesystem-channel-package-manifest/v0.1"
    else:
        stream_name = "network.jsonl"
        # Reuse the exact sensor records that produced the semantic fixture.
        from tests.ambit.test_network_operation_normalizer import (
            _context,
            _health,
            _started,
        )

        from tests.ambit.test_network_process_binding import (
            _common,
            _endpoint,
        )
        from src.ambit.schemas.network_sensor_records import (
            NetworkOperation,
            NetworkOperationOutcome,
            NetworkSocketEvent,
        )

        socket = NetworkSocketEvent(
            replace(_common(1), pid=1001, tgid=1001),
            7,
            99,
            NetworkOperation.CONNECT,
            NetworkOperationOutcome.SUCCEEDED,
            0,
            None,
            _endpoint(b"192.0.2.10", 443),
            None,
            "sys_connect",
        )
        records = (
            replace(_context(), boot_id=projection().boot_id),
            _started(),
            socket,
            _health(1),
        )
        channel_payload = b"".join(
            encode_network_sensor_record(item) for item in records
        )
        channel_schema = "ambit.network-channel-package-manifest/v0.1"

    payloads = {
        "channel_stream": channel_payload,
        "channel_manifest": _manifest(
            run_id, stream_name, channel_payload, channel_schema
        ),
        "process_stream": process,
        "process_manifest": _manifest(
            run_id,
            "process.jsonl",
            process,
            "ambit.process-channel-package-manifest/v0.1",
        ),
        "projection": projected,
        "runtime_manifest": (
            f"{_sha256(projected)}  task-process-projection.json\n".encode()
        ),
    }
    result: dict[str, Path] = {}
    for name, payload in payloads.items():
        path = tmp_path / name
        path.write_bytes(payload)
        result[name] = path
    return result


def _materialize(
    tmp_path: Path,
    channel: ProductionResourceChannel,
    destination: Path,
):
    source = _sources(tmp_path, channel)
    return materialize_production_resource_operation_package(
        channel=channel,
        run_id=projection().run_id,
        channel_stream_path=source["channel_stream"],
        channel_manifest_path=source["channel_manifest"],
        process_stream_path=source["process_stream"],
        process_manifest_path=source["process_manifest"],
        process_projection_path=source["projection"],
        runtime_identity_manifest_path=source["runtime_manifest"],
        expected_channel_manifest_sha256=_sha256(
            source["channel_manifest"].read_bytes()
        ),
        expected_process_manifest_sha256=_sha256(
            source["process_manifest"].read_bytes()
        ),
        expected_runtime_identity_manifest_sha256=_sha256(
            source["runtime_manifest"].read_bytes()
        ),
        normalizer_path=ROOT
        / (
            "src/ambit/filesystem_operation_normalizer.py"
            if channel is ProductionResourceChannel.FILESYSTEM
            else "src/ambit/network_operation_normalizer.py"
        ),
        binder_path=ROOT
        / (
            "src/ambit/filesystem_process_binding.py"
            if channel is ProductionResourceChannel.FILESYSTEM
            else "src/ambit/network_process_binding.py"
        ),
        destination=destination,
    )


@pytest.mark.parametrize("channel", tuple(ProductionResourceChannel))
def test_materializes_and_replays_operations_and_bindings(
    tmp_path: Path, channel: ProductionResourceChannel
) -> None:
    destination = tmp_path / channel.value
    created = _materialize(tmp_path, channel, destination)

    verified = verify_production_resource_operation_package(
        destination,
        normalizer_path=ROOT
        / (
            "src/ambit/filesystem_operation_normalizer.py"
            if channel is ProductionResourceChannel.FILESYSTEM
            else "src/ambit/network_operation_normalizer.py"
        ),
        binder_path=ROOT
        / (
            "src/ambit/filesystem_process_binding.py"
            if channel is ProductionResourceChannel.FILESYSTEM
            else "src/ambit/network_process_binding.py"
        ),
    )

    assert verified == created
    assert created.operation_count == 1
    assert created.binding_count == 1
    assert created.confirmed_process_count == 1
    assert created.unresolved_process_count == 0


def test_resealed_derived_substitution_is_rejected(tmp_path: Path) -> None:
    destination = tmp_path / "filesystem"
    _materialize(tmp_path, ProductionResourceChannel.FILESYSTEM, destination)
    operation = destination / "operations.jsonl"
    operation.write_bytes(operation.read_bytes().replace(b'"succeeded"', b'"failed"'))
    payloads = {
        path.relative_to(destination).as_posix(): path.read_bytes()
        for path in destination.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    (destination / "SHA256SUMS").write_bytes(
        "".join(
            f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
        ).encode()
    )

    with pytest.raises(ProductionResourceOperationPackageError, match="replay"):
        verify_production_resource_operation_package(
            destination,
            normalizer_path=ROOT / "src/ambit/filesystem_operation_normalizer.py",
            binder_path=ROOT / "src/ambit/filesystem_process_binding.py",
        )


def test_manifest_run_disagreement_fails_before_publication(tmp_path: Path) -> None:
    source = _sources(tmp_path, ProductionResourceChannel.FILESYSTEM)
    manifest = json.loads(source["channel_manifest"].read_bytes())
    manifest["run_id"] = "another-run"
    source["channel_manifest"].write_bytes(_canonical(manifest))

    with pytest.raises(
        ProductionResourceOperationPackageError, match="run identities"
    ):
        materialize_production_resource_operation_package(
            channel=ProductionResourceChannel.FILESYSTEM,
            run_id=projection().run_id,
            channel_stream_path=source["channel_stream"],
            channel_manifest_path=source["channel_manifest"],
            process_stream_path=source["process_stream"],
            process_manifest_path=source["process_manifest"],
            process_projection_path=source["projection"],
            runtime_identity_manifest_path=source["runtime_manifest"],
            expected_channel_manifest_sha256=_sha256(
                source["channel_manifest"].read_bytes()
            ),
            expected_process_manifest_sha256=_sha256(
                source["process_manifest"].read_bytes()
            ),
            expected_runtime_identity_manifest_sha256=_sha256(
                source["runtime_manifest"].read_bytes()
            ),
            normalizer_path=ROOT / "src/ambit/filesystem_operation_normalizer.py",
            binder_path=ROOT / "src/ambit/filesystem_process_binding.py",
            destination=tmp_path / "output",
        )
