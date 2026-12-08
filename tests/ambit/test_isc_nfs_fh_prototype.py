import hashlib
import importlib.util
from pathlib import Path

import pytest

from src.ambit.filesystem_sensor_abi import _RECORD

ROOT = Path(__file__).resolve().parents[2]
PROTOTYPE = ROOT / "review/isc27_v4/nfs_fh/prototype"
SOURCES = ROOT / "src/ambit/sensors/filesystem"


def load_source(name):
    spec = importlib.util.spec_from_file_location(name, PROTOTYPE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_prototype_reuses_every_existing_attachment():
    generate = load_source("generate")
    original = (SOURCES / "filesystem_open_v01.bpf.c").read_text()
    modified = generate.bpf(original)
    assert [line for line in modified.splitlines() if line.startswith("SEC(")] == [
        line for line in original.splitlines() if line.startswith("SEC(")
    ]
    assert modified.index("read_nfs_handle(&object") > modified.index('SEC("fentry/security_file_open")')
    assert modified.index("read_nfs_handle(&object") < modified.index('SEC("tracepoint/syscalls/sys_exit_openat")')


def test_digest_sidecar_joins_the_unchanged_native_record(tmp_path):
    records = load_source("records")
    raw = tmp_path / "native"
    sidecar = tmp_path / "digests"
    values = list(_RECORD.unpack(bytes(_RECORD.size)))
    values[0:4] = [1, 1, 672, 543]
    values[13] = 123
    values[-4] = b"/nfshome/fixture"
    raw.write_bytes(_RECORD.pack(*values))
    digest = hashlib.sha256(b"fixture handle").digest()
    sidecar.write_bytes(records.HANDLE.pack(543, 0, 42, 579, 44, 37, 123, 1, 14, digest))
    row, = records.opened_paths(raw, sidecar)
    assert row["path"] == "/nfshome/fixture" and row["sha256"] == digest.hex()
    assert row["dev"] == [0, 42] and row["length"] == 14

    sidecar.write_bytes(records.HANDLE.pack(543, 0, 42, 579, 44, 37, 123, 2, 0, bytes(32)))
    row, = records.opened_paths(raw, sidecar)
    assert row["status"] == "module_btf_unavailable" and row["sha256"] is None

    sidecar.write_bytes(records.HANDLE.pack(543, 0, 42, 579, 44, 37, 123, 1, 129, digest))
    with pytest.raises(ValueError, match="invalid NFS handle"):
        list(records.handles(sidecar))


def test_cost_deltas_keep_the_same_direction_in_mirrored_blocks():
    report = load_source("report")
    arms = []
    for block, order in enumerate(("frozen prototype prototype frozen",
                                    "prototype frozen frozen prototype"), 1):
        for position, mode in enumerate(order.split(), 1):
            operation = dict(filesystem="nfs", operation="existing_open_close",
                             median_ns=100 + (12 if mode == "prototype" else 0))
            arms.append(dict(contrast="frozen-prototype", block=block, position=position,
                             mode=mode, measurements=[operation]))
    result = report.summarize_cost(arms)
    assert result["complete_blocks"]["frozen-prototype"] == 2
    assert [row["block_delta_ns"] for row in result["paired_block_deltas"]] == [12, 12]
