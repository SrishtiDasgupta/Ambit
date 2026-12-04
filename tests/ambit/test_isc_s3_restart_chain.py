from pathlib import Path

import pytest

from src.ambit.isc_s3_restart_chain import scheduler_argv


def test_chain_uses_an_absolute_script_and_afterok_only_for_child():
    case = Path("/shared/isc/s3-01")
    parent = scheduler_argv(case, "parent")
    assert parent[-1] == str(case / "parent.sbatch")
    assert not any(arg.startswith("--dependency") for arg in parent)
    child = scheduler_argv(case, "child", "15251")
    assert "--dependency=afterok:15251" in child
    assert "--job-name=isc-s3-01-child" in child
    assert child[-1] == str(case / "child.sbatch")
    with pytest.raises(ValueError):
        scheduler_argv(case, "child")
    with pytest.raises(ValueError):
        scheduler_argv(case, "child", "15251:15252")


def test_chain_generates_the_required_input_and_checker_mounts(tmp_path):
    from src.ambit.isc_s3_restart_chain import IMAGE, prepare_case

    contract = tmp_path / "contract"
    contract.mkdir()
    for name in ("seed.in", "continue.in", "validate.in"):
        (contract / name).write_text("run 0\n")
    folder = tmp_path / "s3-01"
    prepare_case(folder, contract, {"/usr/bin/apptainer": "0"*64, IMAGE: "1"*64})
    parent = (folder / "parent.sbatch").read_text()
    child = (folder / "child.sbatch").read_text()
    assert ":/inputs/seed.in" in parent
    assert ":/inputs/continue.in" in child
    assert ":/checker/validate.in" in parent and ":/checker/validate.in" in child
    assert ":/seed:ro" in child


def test_s3_inventory_projects_successful_application_opens_only():
    from collections import Counter
    from src.ambit.isc_s3_replay import summarize_inventory

    full = Counter({"successful file open": 200, "failed file open": 30, "network transfer": 500_000})
    assert summarize_inventory("AMBIT", full, 9)["total"] == 500_230
    v4 = summarize_inventory("V4", full, 9)
    assert v4["share_of_ambit_witnessed"] == {"numerator": 9, "denominator": 500_230}
    assert v4["counts"]["network transfer"] == 0
    assert summarize_inventory("V3", full, 9)["total"] == 0


def test_s3_fast_transfer_projection_agrees_with_the_wire_codec():
    from dataclasses import replace
    import struct

    from src.ambit.isc_s3_replay import transfer_coordinates
    from src.ambit.network_socket_operation_v03 import (
        NetworkSocketOperationRecordV03,
        encode_network_socket_operation_record_v03,
    )
    from src.ambit.schemas.network_sensor_records import (
        NetworkAddressFamily, NetworkOperation, NetworkSocketEndpoint, NetworkTransport,
    )

    peer = NetworkSocketEndpoint(NetworkAddressFamily.IPV4, NetworkTransport.TCP, b"127.0.0.1",
                                 12345, None, False)
    sample = NetworkSocketOperationRecordV03(
        entry_boot_ns=4001, exit_boot_ns=4005, cgroup_id=17, network_namespace_inode=19,
        entry_cpu=2, exit_cpu=3, pid=301, tgid=300, uid=1000, gid=1000, socket_fd=4,
        result_errno=0, socket_cookie=33, operation=NetworkOperation.SEND,
        transport=NetworkTransport.TCP, local_endpoint=None, remote_endpoint=peer,
        bytes_transferred=4, comm=b"simulation",
    )
    send = encode_network_socket_operation_record_v03(sample)
    connect = encode_network_socket_operation_record_v03(
        replace(sample, operation=NetworkOperation.CONNECT, bytes_transferred=None))
    assert list(transfer_coordinates(connect + send, len(send))) == [(300, 4001)]
    extended_send = struct.pack("<HHI", 4, 1, 400) + send[8:] + bytes(48)
    assert list(transfer_coordinates(extended_send, 400)) == [(300, 4001)]
    with pytest.raises(ValueError):
        list(transfer_coordinates(send[:-1], len(send)))
