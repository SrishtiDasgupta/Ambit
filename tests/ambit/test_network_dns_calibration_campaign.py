from __future__ import annotations

import hashlib
import json
import struct
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.network_dns_calibration_campaign import (
    NetworkDnsCalibrationCampaignError,
    verify_network_dns_calibration_campaign_v01,
)
from src.ambit.network_dns_calibration_capture import (
    DNS_RECORD_BYTES_V01,
    build_dns_calibration_stream_v01,
)
from src.ambit.network_dns_calibration_linux_v01 import qualification_cell
from src.ambit.network_dns_calibration_workload_v01 import build_query
from src.ambit.network_sensor_qualification_validator import (
    validate_network_qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationDnsTruth,
    NetworkQualificationProfile,
    NetworkQualificationTopologyEvidence,
    NetworkQualificationWorkloadResult,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from src.ambit.storage.json_network_sensor_qualification import (
    encode_network_qualification_workload,
    write_network_qualification_cell,
    write_network_qualification_result,
    write_network_qualification_topology,
)
from src.ambit.storage.jsonl_network_sensor_records import (
    write_network_sensor_stream,
)


PROFILES = (
    NetworkQualificationProfile.DNS_SUCCESS,
    NetworkQualificationProfile.DNS_NO_ANSWER,
    NetworkQualificationProfile.DNS_FAILURE,
)


def _response(profile: NetworkQualificationProfile, query: bytes) -> bytes:
    code = 3 if profile is NetworkQualificationProfile.DNS_FAILURE else 0
    answer = (
        b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04\xc0\x00\x02\x0a"
        if profile is NetworkQualificationProfile.DNS_SUCCESS
        else b""
    )
    return (
        query[:2]
        + (0x8180 | code).to_bytes(2, "big")
        + b"\x00\x01"
        + (1 if answer else 0).to_bytes(2, "big")
        + b"\x00\x00\x00\x00"
        + query[12:]
        + answer
    )


def _cell(root: Path, profile: NetworkQualificationProfile, ordinal: int) -> None:
    directory = root / f"{profile.value}-r1"
    directory.mkdir()
    name = {
        NetworkQualificationProfile.DNS_SUCCESS: b"success.ambit.test",
        NetworkQualificationProfile.DNS_NO_ANSWER: b"empty.ambit.test",
        NetworkQualificationProfile.DNS_FAILURE: b"failure.ambit.test",
    }[profile]
    query = build_query(0xA101 + ordinal, name)
    response = _response(profile, query)
    comm = b"dns-workload"
    raw = struct.pack(
        "<HHIQQQQIIIIIIHHHHHHHH16s512s512s",
        1, 1, DNS_RECORD_BYTES_V01, 100, 200, 42, 4026531840,
        1, 2, 1001, 1001, 39200065, 39200065,
        len(query), len(response), 0, 0, len(comm), 0, 0, 0,
        comm.ljust(16, b"\0"), query.ljust(512, b"\0"), response.ljust(512, b"\0"),
    )
    terminal = {
        "abi_records_rejected": 0, "disposition": "clean", "events_written": 1,
        "pending_misses": 0, "pending_queries": 0, "pending_update_failures": 0,
        "queries_observed": 1, "responses_observed": 1,
        "ring_events_submitted": 1, "ring_reservation_failures": 0,
        "runtime_status": 0,
        "schema_version": "ambit.network-dns-collector-terminal/v0.1",
        "userspace_events_received": 1, "userspace_write_failures": 0,
    }
    terminal_payload = (json.dumps(terminal, sort_keys=True, separators=(",", ":")) + "\n").encode()
    context = NetworkSensorContext(
        f"network-dns-sensor:{ordinal}", "white-lion", "white-lion-node3", 10, 0,
        "00000000-0000-4000-8000-000000000001",
        "ambit-network-dns-calibration", "0.1", "a" * 64, "5.15.0", "b" * 64,
        "ambit.network-capture/v0.2", NetworkSensorScopeType.CGROUP_V2,
        NetworkSensorScopeMatch.EXACT, 262_144, 1_000, 253, 108, 42,
        "/sys/fs/cgroup/ambit-test", datetime(2026, 1, 1, tzinfo=timezone.utc), 1,
    )
    records = build_dns_calibration_stream_v01(context, raw, terminal_payload)
    answer = (
        (NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"192.0.2.10"),)
        if profile is NetworkQualificationProfile.DNS_SUCCESS else ()
    )
    outcome = (
        NetworkOperationOutcome.FAILED
        if profile is NetworkQualificationProfile.DNS_FAILURE
        else NetworkOperationOutcome.SUCCEEDED
    )
    workload = NetworkQualificationWorkloadResult(
        profile, 1, 1, 0, (),
        (NetworkQualificationDnsTruth(1, 42, 4026531840, 1001, 1001, name,
                                      outcome, 3 if outcome is NetworkOperationOutcome.FAILED else 0,
                                      answer, False, False),),
        1, 2,
    )
    cell = qualification_cell(profile)
    topology = NetworkQualificationTopologyEvidence(
        cell.cell_id, profile, 42, "/sys/fs/cgroup/ambit-test", 42,
        "/sys/fs/cgroup/ambit-test", 4026531840, 4026531840,
    )
    result = validate_network_qualification_cell(cell, records, workload, topology)
    (directory / "network.raw").write_bytes(raw)
    (directory / "collector-terminal.json").write_bytes(terminal_payload)
    write_network_sensor_stream(directory / "network.jsonl", records)
    write_network_qualification_cell(directory / "cell.json", cell)
    (directory / "workload.json").write_bytes(
        encode_network_qualification_workload(workload)
    )
    write_network_qualification_topology(directory / "topology.json", topology)
    write_network_qualification_result(directory / "qualification-result.json", result)


def _campaign(root: Path) -> None:
    root.mkdir()
    for ordinal, profile in enumerate(PROFILES):
        _cell(root, profile, ordinal)
    build_provenance = root / "build-provenance.txt"
    build_provenance.write_text("schema=test\n", encoding="ascii")
    build_digest = hashlib.sha256(build_provenance.read_bytes()).hexdigest()
    (root / "campaign-provenance.txt").write_text(
        "schema=ambit.network-dns-calibration-campaign/v0.1\n"
        "run_id=network-dns-calibration-001\n"
        "node=white-lion-node3\n"
        "profiles=dns-success,dns-no-answer,dns-failure\n"
        + "".join(f"{name}_sha256={'a' * 64}\n" for name in (
            "collector", "bpf_object", "cgroup_probe",
        ))
        + f"build_provenance_sha256={build_digest}\n"
        + "".join(f"{name}_sha256={'a' * 64}\n" for name in (
            "python", "runtime_source_manifest",
        ))
        + "semantic_scope=controlled-ipv4-udp-in-a-query-response\n",
        encoding="ascii",
    )
    files = sorted(path for path in root.rglob("*") if path.is_file())
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.relative_to(root).as_posix()}\n"
            for path in files
        ),
        encoding="ascii",
    )


def test_dns_campaign_recomputes_all_three_cells_from_raw_evidence(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    _campaign(root)

    result = verify_network_dns_calibration_campaign_v01(
        root, expected_run_id="network-dns-calibration-001",
        expected_node="white-lion-node3",
    )

    assert result.profiles == tuple(profile.value for profile in PROFILES)
    assert result.event_counts == (1, 1, 1)
    assert len(result.manifest_sha256) == 64


def test_dns_campaign_rejects_changed_or_unexpected_evidence(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    _campaign(root)
    (root / "dns-success-r1/network.raw").write_bytes(b"changed")
    with pytest.raises(NetworkDnsCalibrationCampaignError, match="checksum"):
        verify_network_dns_calibration_campaign_v01(
            root, expected_run_id="network-dns-calibration-001",
            expected_node="white-lion-node3",
        )

    _campaign(tmp_path / "second")
    second = tmp_path / "second"
    (second / "unexpected").write_bytes(b"x")
    with pytest.raises(NetworkDnsCalibrationCampaignError, match="complete"):
        verify_network_dns_calibration_campaign_v01(
            second, expected_run_id="network-dns-calibration-001",
            expected_node="white-lion-node3",
        )
