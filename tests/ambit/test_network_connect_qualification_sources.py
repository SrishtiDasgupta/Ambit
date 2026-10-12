from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ABI = ROOT / "src/ambit/sensors/network/connect_qualification_abi_v01.h"


def test_connect_qualification_abi_freezes_the_first_real_collector_slice() -> None:
    source = ABI.read_text(encoding="utf-8")

    assert "AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01 144U" in source
    assert "target_cgroup_id" in source
    assert "network_namespace_inode" in source
    assert "socket_cookie" in source
    assert "local_address" in source
    assert "remote_address" in source
    assert "_Static_assert" in source
