from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.network_channel_capture_run import materialize_network_channel_capture
from src.ambit.network_channel_qualification import (
    NetworkChannelQualificationWorkload,
    encode_network_channel_qualification_result,
    validate_network_channel_qualification,
)
from src.ambit.network_channel_qualification_linux import _QUERY, dns_response
from src.ambit.network_channel_qualification_verifier import (
    NetworkChannelQualificationVerificationError,
    verify_network_channel_qualification,
)
from src.ambit.network_channel_runtime import NetworkChannelDnsSubject
from src.ambit.network_dns_calibration_capture import DNS_RECORD_BYTES_V01
from src.ambit.network_socket_operation_v03 import (
    encode_network_socket_operation_record_v03,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperation,
    NetworkSensorScopeMatch,
    NetworkSocketEndpoint,
    NetworkTransport,
)
from src.ambit.storage.jsonl_network_sensor_records import (
    encode_network_sensor_record,
    read_network_sensor_stream,
)
from tests.ambit.test_network_channel_capture import dns_terminal
from tests.ambit.test_network_connect_qualification_capture import terminal
from tests.ambit.test_network_sensor_records import context
from tests.ambit.test_network_socket_operation_v03 import record


RUN_ID = "network-channel-production-001"


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def endpoint(transport: NetworkTransport, port: int) -> NetworkSocketEndpoint:
    return NetworkSocketEndpoint(
        NetworkAddressFamily.IPV4,
        transport,
        b"127.0.0.1",
        port,
        None,
        False,
    )


def dns_raw() -> bytes:
    response = dns_response(_QUERY)
    comm = b"worker"
    return struct.pack(
        "<HHIQQQQIIIIIIHHHHHHHH16s512s512s",
        1,
        1,
        DNS_RECORD_BYTES_V01,
        90,
        100,
        42,
        4026532000,
        1,
        2,
        1001,
        1001,
        39200065,
        39200065,
        len(_QUERY),
        len(response),
        0,
        0,
        len(comm),
        0,
        0,
        0,
        comm.ljust(16, b"\0"),
        _QUERY.ljust(512, b"\0"),
        response.ljust(512, b"\0"),
    )


def socket_raw() -> tuple[bytes, bytes]:
    common = {
        "cgroup_id": 42,
        "network_namespace_inode": 4026532000,
        "pid": 1001,
        "tgid": 1001,
        "uid": 39200065,
        "gid": 39200065,
        "comm": b"worker",
    }
    udp = endpoint(NetworkTransport.UDP, 5353)
    lifecycle = b"".join(
        encode_network_socket_operation_record_v03(item)
        for item in (
            record(
                **common,
                entry_boot_ns=10,
                exit_boot_ns=20,
                socket_fd=3,
                socket_cookie=9001,
                operation=NetworkOperation.SEND,
                transport=NetworkTransport.UDP,
                local_endpoint=None,
                remote_endpoint=udp,
                bytes_transferred=39,
            ),
            record(
                **common,
                entry_boot_ns=30,
                exit_boot_ns=40,
                socket_fd=3,
                socket_cookie=9001,
                operation=NetworkOperation.RECEIVE,
                transport=NetworkTransport.UDP,
                local_endpoint=None,
                remote_endpoint=udp,
                bytes_transferred=55,
            ),
        )
    )
    tcp = endpoint(NetworkTransport.TCP, 8443)
    connect = b"".join(
        encode_network_socket_operation_record_v03(item)
        for item in (
            record(
                **common,
                entry_boot_ns=50,
                exit_boot_ns=60,
                socket_fd=4,
                socket_cookie=9002,
                operation=NetworkOperation.CONNECT,
                remote_endpoint=tcp,
            ),
            record(
                **common,
                entry_boot_ns=70,
                exit_boot_ns=80,
                socket_fd=4,
                socket_cookie=9002,
                operation=NetworkOperation.SHUTDOWN,
                remote_endpoint=tcp,
            ),
        )
    )
    return lifecycle, connect


def package(tmp_path: Path) -> Path:
    root = tmp_path / "qualification"
    native = root / "native-capture"
    native.mkdir(parents=True)
    source_context = replace(
        context(),
        sensor_name="ambit-network-channel",
        sensor_version="0.1",
        scope_match=NetworkSensorScopeMatch.EXACT,
        target_cgroup_id=42,
        target_cgroup_path="/sys/fs/cgroup/ambit-network-channel-test",
        started_boot_ns=1,
    )
    subject = NetworkChannelDnsSubject(
        1001, 1001, 39200065, 39200065, "worker", 4026532000, 5353, 999
    )
    runtime_provenance = canonical(
        {
            "schema_version": "ambit.network-channel-runtime-provenance/v0.1",
            "run_id": RUN_ID,
            "scope": {
                "match": "exact",
                "target_cgroup_id": 42,
                "target_cgroup_path": source_context.target_cgroup_path,
            },
            "dns_subject": {
                "pid": subject.pid,
                "tgid": subject.tgid,
                "uid": subject.uid,
                "gid": subject.gid,
                "comm": subject.comm,
                "network_namespace_inode": subject.network_namespace_inode,
                "server_port": subject.server_port,
                "process_start_ticks": subject.process_start_ticks,
            },
            "inputs": [
                {
                    "role": role,
                    "path": f"/opt/ambit/{role}",
                    "sha256": "0" * 64,
                }
                for role in (
                    "socket-lifecycle-transfer-collector",
                    "socket-lifecycle-transfer-bpf",
                    "socket-connect-shutdown-collector",
                    "socket-connect-shutdown-bpf",
                    "dns-collector",
                    "dns-bpf",
                )
            ],
        }
    )
    lifecycle, connect = socket_raw()
    payloads = {
        "context.jsonl": encode_network_sensor_record(source_context),
        "runtime-provenance.json": runtime_provenance,
        "socket-lifecycle-transfer.raw": lifecycle,
        "socket-lifecycle-transfer.stderr": b"",
        "socket-lifecycle-transfer.terminal.json": terminal(
            events_written=2,
            kernel_operations_observed=2,
            ring_events_submitted=2,
            syscall_entries_observed=2,
            syscall_exits_observed=2,
            userspace_events_received=2,
        ),
        "socket-connect-shutdown.raw": connect,
        "socket-connect-shutdown.stderr": b"",
        "socket-connect-shutdown.terminal.json": terminal(
            events_written=2,
            kernel_operations_observed=2,
            ring_events_submitted=2,
            syscall_entries_observed=2,
            syscall_exits_observed=2,
            userspace_events_received=2,
        ),
        "dns.raw": dns_raw(),
        "dns.stderr": b"",
        "dns.terminal.json": dns_terminal(),
    }
    for name, payload in payloads.items():
        (native / name).write_bytes(payload)
    native_manifest = canonical(
        {
            "schema_version": "ambit.network-channel-native-capture-manifest/v0.1",
            "run_id": RUN_ID,
            "files": [
                {"name": name, "sha256": digest(payload), "size_bytes": len(payload)}
                for name, payload in sorted(payloads.items())
            ],
        }
    )
    (native / "manifest.json").write_bytes(native_manifest)
    channel = root / "channel-package"
    channel_result = materialize_network_channel_capture(native, channel)
    workload = NetworkChannelQualificationWorkload(
        42, 55, 39, 5353, 9001, 4026532000, 1001, 8443, 9002, 1001
    )
    workload_payload = canonical(
        {
            "schema_version": workload.schema_version,
            "cgroup_id": workload.cgroup_id,
            "dns_bytes_received": workload.dns_bytes_received,
            "dns_bytes_sent": workload.dns_bytes_sent,
            "dns_port": workload.dns_port,
            "dns_socket_cookie": workload.dns_socket_cookie,
            "network_namespace_inode": workload.network_namespace_inode,
            "pid": workload.pid,
            "tcp_port": workload.tcp_port,
            "tcp_socket_cookie": workload.tcp_socket_cookie,
            "tgid": workload.tgid,
        }
    )
    (root / "workload.json").write_bytes(workload_payload)
    (root / "workload.stderr").write_bytes(b"")
    build = b"build provenance\n"
    sources = b"source manifest\n"
    (root / "build-provenance.txt").write_bytes(build)
    (root / "runtime-source-SHA256SUMS").write_bytes(sources)
    result = validate_network_channel_qualification(
        read_network_sensor_stream(channel / "network.jsonl"), workload, subject
    )
    (root / "qualification-result.json").write_bytes(
        encode_network_channel_qualification_result(result)
    )
    (root / "provenance.json").write_bytes(
        canonical(
            {
                "schema_version": "ambit.network-channel-qualification-provenance/v0.1",
                "run_id": RUN_ID,
                "cgroup_id": 42,
                "cgroup_path": source_context.target_cgroup_path,
                "dns_port": 5353,
                "tcp_port": 8443,
                "runtime_manifest_sha256": digest(native_manifest),
                "channel_manifest_sha256": channel_result.manifest_sha256,
                "workload_sha256": digest(workload_payload),
                "build_provenance_sha256": digest(build),
                "runtime_source_manifest_sha256": digest(sources),
                "runtime_identity_sha256": "a" * 64,
                "cgroup_probe_sha256": "b" * 64,
            }
        )
    )
    files = []
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        if path.is_file() and str(path.relative_to(root)) != "manifest.json":
            payload = path.read_bytes()
            files.append(
                {
                    "name": str(path.relative_to(root)),
                    "sha256": digest(payload),
                    "size_bytes": len(payload),
                }
            )
    (root / "manifest.json").write_bytes(
        canonical(
            {
                "schema_version": "ambit.network-channel-qualification-manifest/v0.1",
                "run_id": RUN_ID,
                "files": files,
            }
        )
    )
    return root


def test_read_only_verifier_replays_native_and_workload_truth(tmp_path: Path) -> None:
    result = verify_network_channel_qualification(package(tmp_path))

    assert result.run_id == RUN_ID
    assert result.event_count == 5
    assert result.result.failures == ()


def test_read_only_verifier_rejects_post_seal_tampering(tmp_path: Path) -> None:
    root = package(tmp_path)
    with (root / "workload.json").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(
        NetworkChannelQualificationVerificationError,
        match="artifact disagrees",
    ):
        verify_network_channel_qualification(root)
