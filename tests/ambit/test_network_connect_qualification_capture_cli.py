from __future__ import annotations

from dataclasses import replace

from src.ambit.network_connect_qualification import (
    encode_network_connect_qualification_record,
)
from src.ambit.network_connect_qualification_capture_cli import main
from src.ambit.storage.jsonl_network_sensor_records import (
    encode_network_sensor_record,
    read_network_sensor_stream,
)
from tests.ambit.test_network_connect_qualification_capture import terminal
from tests.ambit.test_network_connect_qualification_records import record
from tests.ambit.test_network_sensor_records import context


def test_cli_materializes_one_private_canonical_stream(tmp_path) -> None:
    context_path = tmp_path / "context.jsonl"
    raw_path = tmp_path / "raw.bin"
    terminal_path = tmp_path / "terminal.json"
    output_path = tmp_path / "stream.jsonl"
    context_path.write_bytes(
        encode_network_sensor_record(
            replace(context(), target_cgroup_id=30, started_boot_ns=1)
        )
    )
    raw_path.write_bytes(encode_network_connect_qualification_record(record()))
    terminal_path.write_bytes(terminal())

    assert main([str(context_path), str(raw_path), str(terminal_path), str(output_path)]) == 0
    assert len(read_network_sensor_stream(output_path)) == 4
