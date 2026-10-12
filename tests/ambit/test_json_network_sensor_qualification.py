from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationDisposition,
    NetworkQualificationDnsTruth,
    NetworkQualificationProfile,
    NetworkQualificationResult,
    NetworkQualificationSocketTruth,
    NetworkQualificationTopologyEvidence,
    NetworkQualificationWorkloadResult,
    build_network_qualification_matrix,
)
from src.ambit.storage.json_network_sensor_qualification import (
    NetworkQualificationDecodeError,
    decode_network_qualification_cell,
    decode_network_qualification_result,
    decode_network_qualification_topology,
    decode_network_qualification_workload,
    encode_network_qualification_cell,
    encode_network_qualification_result,
    encode_network_qualification_topology,
    encode_network_qualification_workload,
    network_qualification_cell_sha256,
    read_network_qualification_cell,
    read_network_qualification_result,
    read_network_qualification_topology,
    read_network_qualification_workload,
    write_network_qualification_cell,
    write_network_qualification_result,
    write_network_qualification_topology,
)
from tests.ambit.test_network_sensor_records import connect_event
from tests.ambit.test_jsonl_network_sensor_records import resolution_event


def workload() -> NetworkQualificationWorkloadResult:
    event = connect_event()
    return NetworkQualificationWorkloadResult(
        profile=NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
        attempts=1,
        completed=1,
        mismatched=0,
        socket_truth=(
            NetworkQualificationSocketTruth(
                ordinal=1,
                cgroup_id=event.common.cgroup_id,
                network_namespace_inode=event.common.network_namespace_inode,
                pid=event.common.pid,
                tgid=event.common.tgid,
                socket_fd=event.socket_fd,
                socket_cookie=event.socket_cookie,
                operation=event.operation,
                outcome=event.outcome,
                result_code=event.errno,
                local_endpoint=event.local_endpoint,
                remote_endpoint=event.remote_endpoint,
                bytes_transferred=event.bytes_transferred,
            ),
        ),
        dns_truth=(),
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )


def topology() -> NetworkQualificationTopologyEvidence:
    event = connect_event()
    return NetworkQualificationTopologyEvidence(
        cell_id="connect-ipv4-tcp-success-r1",
        profile=NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
        target_cgroup_id=event.common.cgroup_id,
        target_cgroup_path="/system.slice/ambit-qualification.scope",
        workload_cgroup_id=event.common.cgroup_id,
        workload_cgroup_path="/system.slice/ambit-qualification.scope",
        host_network_namespace_inode=event.common.network_namespace_inode,
        workload_network_namespace_inode=event.common.network_namespace_inode,
    )


def test_network_qualification_cell_round_trips_canonically() -> None:
    for cell in build_network_qualification_matrix():
        payload = encode_network_qualification_cell(cell)
        assert decode_network_qualification_cell(payload) == cell
        assert len(network_qualification_cell_sha256(cell)) == 64

    result = NetworkQualificationResult(
        cell_id="connect-ipv4-tcp-success-r1",
        profile=NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
        disposition=NetworkQualificationDisposition.PASS,
        observed_events=1,
        terminal_status="stopped",
        failures=(),
    )
    assert decode_network_qualification_workload(
        encode_network_qualification_workload(workload())
    ) == workload()
    assert decode_network_qualification_result(
        encode_network_qualification_result(result)
    ) == result
    assert decode_network_qualification_topology(
        encode_network_qualification_topology(topology())
    ) == topology()

    dns = resolution_event()
    dns_workload = NetworkQualificationWorkloadResult(
        profile=NetworkQualificationProfile.DNS_SUCCESS,
        attempts=1,
        completed=1,
        mismatched=0,
        socket_truth=(),
        dns_truth=(
            NetworkQualificationDnsTruth(
                ordinal=1,
                cgroup_id=dns.common.cgroup_id,
                network_namespace_inode=dns.common.network_namespace_inode,
                pid=dns.common.pid,
                tgid=dns.common.tgid,
                query_name=dns.query_name,
                outcome=dns.outcome,
                resolver_code=dns.resolver_code,
                answers=dns.answers,
                query_truncated=dns.query_truncated,
                answers_truncated=dns.answers_truncated,
            ),
        ),
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )
    assert decode_network_qualification_workload(
        encode_network_qualification_workload(dns_workload)
    ) == dns_workload


def test_unknown_fields_and_noncanonical_bytes_are_rejected() -> None:
    payload = encode_network_qualification_cell(build_network_qualification_matrix()[0])
    value = json.loads(payload)
    value["unknown"] = True
    with pytest.raises(NetworkQualificationDecodeError, match="fields"):
        decode_network_qualification_cell(
            (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(NetworkQualificationDecodeError, match="noncanonical"):
        decode_network_qualification_cell(payload.rstrip(b"\n"))


def test_cell_storage_is_private_write_once_and_rejects_symlinks(tmp_path: Path) -> None:
    cell = build_network_qualification_matrix()[0]
    destination = tmp_path / "cell.json"
    write_network_qualification_cell(destination, cell)

    assert read_network_qualification_cell(destination) == cell
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_network_qualification_cell(destination, cell)

    link = tmp_path / "link.json"
    os.symlink(destination, link)
    with pytest.raises(NetworkQualificationDecodeError, match="regular file"):
        read_network_qualification_cell(link)


def test_workload_and_result_storage_preserve_the_evidence_boundary(
    tmp_path: Path,
) -> None:
    workload_path = tmp_path / "workload.json"
    workload_path.write_bytes(encode_network_qualification_workload(workload()))
    assert read_network_qualification_workload(workload_path) == workload()

    result = NetworkQualificationResult(
        cell_id="connect-ipv4-tcp-success-r1",
        profile=NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
        disposition=NetworkQualificationDisposition.PASS,
        observed_events=1,
        terminal_status="stopped",
        failures=(),
    )
    result_path = tmp_path / "qualification-result.json"
    write_network_qualification_result(result_path, result)
    assert read_network_qualification_result(result_path) == result
    with pytest.raises(FileExistsError):
        write_network_qualification_result(result_path, result)

    topology_path = tmp_path / "topology.json"
    write_network_qualification_topology(topology_path, topology())
    assert read_network_qualification_topology(topology_path) == topology()
