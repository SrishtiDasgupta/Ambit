"""Materialize one canonical network stream from narrow collector artifacts."""

from __future__ import annotations

import sys
from pathlib import Path

from .network_connect_qualification_capture import (
    NetworkConnectQualificationCaptureError,
    build_network_connect_qualification_stream_from_files,
)
from .schemas.network_sensor_records import NetworkSensorContext
from .storage.jsonl_network_sensor_records import (
    NetworkSensorRecordDecodeError,
    decode_network_sensor_record,
    write_network_sensor_stream,
)


def _context(path: Path) -> NetworkSensorContext:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise NetworkConnectQualificationCaptureError(
            "context must be an absolute regular non-symlink file"
        )
    try:
        value = decode_network_sensor_record(path.read_bytes())
    except (OSError, NetworkSensorRecordDecodeError) as exc:
        raise NetworkConnectQualificationCaptureError("context record is invalid") from exc
    if not isinstance(value, NetworkSensorContext):
        raise NetworkConnectQualificationCaptureError("context record must be a context")
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 4:
        print(
            "usage: python -m src.ambit.network_connect_qualification_capture_cli "
            "CONTEXT_RECORD RAW_RECORDS TERMINAL_RECORD OUTPUT_JSONL",
            file=sys.stderr,
        )
        return 64
    context_path, raw_path, terminal_path, output_path = map(Path, arguments)
    if (
        not output_path.is_absolute()
        or output_path.exists()
        or output_path.is_symlink()
        or not output_path.parent.is_dir()
    ):
        print("output must be a new path in an existing directory", file=sys.stderr)
        return 66
    try:
        stream = build_network_connect_qualification_stream_from_files(
            _context(context_path), raw_path, terminal_path
        )
        write_network_sensor_stream(output_path, stream)
    except (OSError, NetworkConnectQualificationCaptureError, ValueError) as exc:
        print(f"network connect qualification finalization rejected: {exc}", file=sys.stderr)
        return 65
    print(f"records={len(stream)} disposition={stream[-1].status.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
