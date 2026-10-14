from __future__ import annotations

import hashlib
import json
from pathlib import Path

import src.ambit.process_network_filesystem_channel_qualification_verifier as verifier
from src.ambit.network_channel_runtime import (
    NETWORK_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
)
from src.ambit.process_network_filesystem_channel_qualification import (
    encode_process_network_filesystem_channel_qualification_result,
    validate_process_network_filesystem_channel_qualification,
)
from src.ambit.process_network_filesystem_channel_qualification_linux import (
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01,
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01,
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01,
)
from src.ambit.storage.json_sensor_bundle import encode_sensor_channel_outcome
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    write_filesystem_sensor_stream,
)
from src.ambit.storage.jsonl_network_sensor_records import write_network_sensor_stream
from src.ambit.storage.jsonl_process_sensor_records import write_process_sensor_stream
from tests.ambit.test_network_channel_qualification import (
    stream as network_stream,
    subject,
    workload,
)
from tests.ambit.test_process_network_channel_qualification import (
    _outcome,
    _process_stream,
)
from tests.ambit.test_process_network_filesystem_channel_qualification import (
    _filesystem_outcome,
    _filesystem_stream,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


RUN_ID = "process-network-filesystem-production-001"
TRUTH_PATH = (
    b"/nfshome/user_srishti/ambit-private-evidence/"
    + RUN_ID.encode()
    + b".partial/workload.json"
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        + "\n"
    ).encode()


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def _workload_payload() -> bytes:
    value = workload()
    return _canonical(
        {
            field: getattr(value, field)
            for field in (
                "schema_version",
                "cgroup_id",
                "dns_bytes_received",
                "dns_bytes_sent",
                "dns_port",
                "dns_socket_cookie",
                "network_namespace_inode",
                "pid",
                "tcp_port",
                "tcp_socket_cookie",
                "tgid",
            )
        }
    )


def _package(tmp_path: Path) -> Path:
    root = tmp_path / "relocated" / RUN_ID
    root.mkdir(parents=True)
    process_records = _process_stream()
    network_records = network_stream()
    filesystem_records = _filesystem_stream(TRUTH_PATH)
    process_outcome = _outcome(SensorChannel.PROCESS_LIFECYCLE, 2)
    network_outcome = _outcome(SensorChannel.NETWORK_SERVICE, 5)
    filesystem_outcome = _filesystem_outcome()
    for channel in ("process", "network", "filesystem"):
        (root / f"{channel}-channel").mkdir()
        (root / f"{channel}-native").mkdir()
    write_process_sensor_stream(
        root / "process-channel" / "process.jsonl", process_records
    )
    write_network_sensor_stream(
        root / "network-channel" / "network.jsonl", network_records
    )
    write_filesystem_sensor_stream(
        root / "filesystem-channel" / "filesystem.jsonl", filesystem_records
    )
    _write(
        root / "process-channel" / "process-channel-outcome.json",
        encode_sensor_channel_outcome(process_outcome),
    )
    _write(
        root / "network-channel" / "network-channel-outcome.json",
        encode_sensor_channel_outcome(network_outcome),
    )
    _write(
        root / "filesystem-channel" / "filesystem-channel-outcome.json",
        encode_sensor_channel_outcome(filesystem_outcome),
    )
    for channel in ("process", "network", "filesystem"):
        _write(root / f"{channel}-native" / "manifest.json", channel.encode())
        _write(root / f"{channel}-channel" / "manifest.json", channel.encode())
    current_subject = subject()
    _write(
        root / "network-native" / "runtime-provenance.json",
        _canonical(
            {
                "schema_version": NETWORK_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
                "run_id": RUN_ID,
                "scope": {},
                "dns_subject": {
                    field: getattr(current_subject, field)
                    for field in (
                        "pid",
                        "tgid",
                        "uid",
                        "gid",
                        "comm",
                        "network_namespace_inode",
                        "server_port",
                        "process_start_ticks",
                    )
                },
                "inputs": [],
            }
        ),
    )
    workload_payload = _workload_payload()
    _write(root / "workload.json", workload_payload)
    admission = _canonical(
        {
            "schema_version": (
                PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01
            ),
            "process_qualification_run_id": "process-qualified",
            "network_qualification_run_id": "network-qualified",
            "filesystem_qualification_run_id": "filesystem-qualified",
            "process_binding_manifest_sha256": "1" * 64,
            "network_binding_manifest_sha256": "2" * 64,
            "filesystem_binding_manifest_sha256": "3" * 64,
            "components": {
                channel: [
                    {
                        "role": "collector",
                        "path": f"/{channel}",
                        "sha256": digest * 64,
                    }
                ]
                for channel, digest in (
                    ("process", "4"),
                    ("network", "5"),
                    ("filesystem", "6"),
                    ("qualification", "a"),
                )
            },
        }
    )
    _write(root / "admission.json", admission)
    result = validate_process_network_filesystem_channel_qualification(
        process_records,
        network_records,
        filesystem_records,
        workload(),
        current_subject,
        TRUTH_PATH,
        process_outcome,
        network_outcome,
        filesystem_outcome,
    )
    _write(
        root / "qualification-result.json",
        encode_process_network_filesystem_channel_qualification_result(result),
    )
    provenance = _canonical(
        {
            "schema_version": (
                PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01
            ),
            "run_id": RUN_ID,
            "cgroup_id": 42,
            "cgroup_path": "/sys/fs/cgroup/ambit-test",
            "filesystem_truth_path": TRUTH_PATH.decode(),
            "workload_sha256": hashlib.sha256(workload_payload).hexdigest(),
            "admission_sha256": hashlib.sha256(admission).hexdigest(),
            "runtime_manifest_sha256": {
                channel: hashlib.sha256(channel.encode()).hexdigest()
                for channel in ("process", "network", "filesystem")
            },
            "channel_manifest_sha256": {
                channel: hashlib.sha256(channel.encode()).hexdigest()
                for channel in ("process", "network", "filesystem")
            },
            "runtime_identity_sha256": "7" * 64,
            "cgroup_probe_sha256": "8" * 64,
            "workload_binary_sha256": "9" * 64,
        }
    )
    _write(root / "provenance.json", provenance)
    manifest = _canonical(
        {
            "schema_version": (
                PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01
            ),
            "run_id": RUN_ID,
            "files": verifier._files(root),
        }
    )
    _write(root / "manifest.json", manifest)
    return root


def test_verifier_replays_relocated_three_channel_evidence(tmp_path: Path) -> None:
    root = _package(tmp_path)

    result = verifier.verify_process_network_filesystem_channel_qualification(
        root, RUN_ID
    )

    assert result.process_events == 2
    assert result.network_events == 5
    assert result.filesystem_events == 1


def test_verifier_rejects_tampered_filesystem_stream(tmp_path: Path) -> None:
    root = _package(tmp_path)
    path = root / "filesystem-channel" / "filesystem.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")

    try:
        verifier.verify_process_network_filesystem_channel_qualification(root, RUN_ID)
    except verifier.ProcessNetworkFilesystemChannelQualificationVerificationError as exc:
        assert "manifest" in str(exc)
    else:
        raise AssertionError("tampered filesystem evidence was accepted")
