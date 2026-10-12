"""Independently validate one IPv4/TCP connect calibration observation."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from .network_connect_calibration import (
    NetworkConnectCalibrationValidationError,
    decode_network_connect_calibration_record,
)


_WORKLOAD_SCHEMA = "ambit.network-connect-calibration-workload/v0.1"
_WORKLOAD_FIELDS = {
    "address",
    "family",
    "outcome",
    "pid",
    "port",
    "schema_version",
}


def _safe_file(path: Path, label: str) -> None:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be an absolute regular non-symlink file")


def _workload(payload: bytes) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkConnectCalibrationValidationError(
            "workload result JSON is invalid"
        ) from exc
    if not isinstance(value, dict) or set(value) != _WORKLOAD_FIELDS:
        raise NetworkConnectCalibrationValidationError(
            "workload result field set is invalid"
        )
    encoded = (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    if encoded != payload:
        raise NetworkConnectCalibrationValidationError(
            "workload result JSON is not canonical"
        )
    if (
        value["schema_version"] != _WORKLOAD_SCHEMA
        or value["family"] != "ipv4"
        or value["address"] != "127.0.0.1"
        or value["outcome"] != "succeeded"
        or isinstance(value["pid"], bool)
        or not isinstance(value["pid"], int)
        or value["pid"] <= 0
        or isinstance(value["port"], bool)
        or not isinstance(value["port"], int)
        or not 1 <= value["port"] <= 65_535
    ):
        raise NetworkConnectCalibrationValidationError(
            "workload result values are invalid"
        )
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 2:
        print(
            "usage: python -m src.ambit.network_connect_calibration_cli "
            "BINARY_RECORD WORKLOAD_RESULT",
            file=sys.stderr,
        )
        return 64
    binary = Path(arguments[0])
    workload_path = Path(arguments[1])
    try:
        _safe_file(binary, "binary record")
        _safe_file(workload_path, "workload result")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 66
    try:
        payload = binary.read_bytes()
        workload_payload = workload_path.read_bytes()
        record = decode_network_connect_calibration_record(payload)
        expected = _workload(workload_payload)
        failures = []
        if record.pid != expected["pid"] or record.tgid != expected["pid"]:
            failures.append("process-identity-mismatch")
        if record.address.decode("ascii") != expected["address"]:
            failures.append("address-mismatch")
        if record.port != expected["port"]:
            failures.append("port-mismatch")
        if failures:
            raise NetworkConnectCalibrationValidationError(",".join(failures))
    except (OSError, NetworkConnectCalibrationValidationError) as exc:
        print(f"network connect calibration rejected: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "address": record.address.decode("ascii"),
                "binary_sha256": hashlib.sha256(payload).hexdigest(),
                "cgroup_id": record.cgroup_id,
                "pid": record.pid,
                "port": record.port,
                "tgid": record.tgid,
                "validation": "pass",
                "workload_result_sha256": hashlib.sha256(workload_payload).hexdigest(),
            },
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
