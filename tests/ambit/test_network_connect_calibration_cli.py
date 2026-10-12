from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from src.ambit.network_connect_calibration import (
    NetworkConnectCalibrationRecord,
    encode_network_connect_calibration_record,
)


ROOT = Path(__file__).resolve().parents[2]


def run(binary: Path, workload: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ambit.network_connect_calibration_cli",
            str(binary),
            str(workload),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def record(port: int = 43210) -> NetworkConnectCalibrationRecord:
    return NetworkConnectCalibrationRecord(
        entry_boot_ns=10,
        exit_boot_ns=20,
        cgroup_id=30,
        result=0,
        entry_cpu=1,
        exit_cpu=2,
        pid=100,
        tgid=100,
        uid=0,
        gid=0,
        socket_fd=3,
        address_length=16,
        result_errno=0,
        address_family=2,
        port=port,
        address=b"127.0.0.1",
        comm=b"net-connect",
    )


def workload(path: Path, *, port: int = 43210) -> None:
    path.write_text(
        json.dumps(
            {
                "address": "127.0.0.1",
                "family": "ipv4",
                "outcome": "succeeded",
                "pid": 100,
                "port": port,
                "schema_version": "ambit.network-connect-calibration-workload/v0.1",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    )


def test_cli_independently_compares_record_with_workload(tmp_path: Path) -> None:
    binary = tmp_path / "connect-record.bin"
    binary.write_bytes(encode_network_connect_calibration_record(record()))
    expected = tmp_path / "workload-result.json"
    workload(expected)
    completed = run(binary, expected)
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["validation"] == "pass"
    assert result["port"] == 43210
    assert result["tgid"] == 100


def test_cli_rejects_endpoint_mismatch_and_noncanonical_workload(tmp_path: Path) -> None:
    binary = tmp_path / "connect-record.bin"
    binary.write_bytes(encode_network_connect_calibration_record(record()))
    expected = tmp_path / "workload-result.json"
    workload(expected, port=43211)
    mismatch = run(binary, expected)
    assert mismatch.returncode == 65
    assert "port-mismatch" in mismatch.stderr
    workload(expected)
    expected.write_bytes(expected.read_bytes().replace(b'":', b'": ', 1))
    noncanonical = run(binary, expected)
    assert noncanonical.returncode == 65
    assert "canonical" in noncanonical.stderr
