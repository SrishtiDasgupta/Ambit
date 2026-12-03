from types import SimpleNamespace

from src.ambit.ensemble_archive_native import input_window, scoped_input_traffic
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport


def endpoint(port):
    return SimpleNamespace(address=b"127.0.0.1", port=port)


def event(kind, *, start, end, pid=42, cookie=9, byte_count=0, port=18380):
    return SimpleNamespace(tgid=pid, cgroup_id=17, network_namespace_inode=90, socket_cookie=cookie,
                           entry_boot_ns=start, exit_boot_ns=end, transport=NetworkTransport.TCP,
                           remote_endpoint=endpoint(port), operation=kind, result_errno=0,
                           bytes_transferred=byte_count)


def test_archive_window_follows_one_worker_socket_and_counts_directional_returns():
    connect = event(NetworkOperation.CONNECT, start=30, end=31)
    unrelated = event(NetworkOperation.CONNECT, start=32, end=33, pid=43)
    sends = (
        (1, event(NetworkOperation.SEND, start=32, end=33, byte_count=5)),
        (2, event(NetworkOperation.RECEIVE, start=34, end=35, byte_count=23, port=18382)),
        (3, event(NetworkOperation.RECEIVE, start=43, end=44, byte_count=100)),
        (4, event(NetworkOperation.RECEIVE, start=36, end=37, byte_count=200, cookie=12)),
    )
    row = scoped_input_traffic(42, 17, [25, 40], [(5, connect), (6, unrelated)], sends,
                               connect_complete=True, transfer_complete=True)
    assert row["connects"] == {"observed": 1, "exact": 1}
    assert row["send_bytes"] == {"observed": 5, "exact": 5}
    assert row["receive_bytes"] == {"observed": 23, "exact": 23}


def test_incomplete_stream_preserves_subtotal_and_qualified_empty_inventory():
    connect = event(NetworkOperation.CONNECT, start=30, end=31)
    partial = scoped_input_traffic(42, 17, [25, 40], [(5, connect)], [],
                                   connect_complete=True, transfer_complete=False)
    assert partial["connects"]["exact"] == 1
    assert partial["receive_bytes"] == {"observed": 0, "exact": None}
    empty = scoped_input_traffic(42, 17, [25, 40], [], [],
                                 connect_complete=True, transfer_complete=False)
    assert empty["receive_bytes"]["exact"] == 0
    unknown = scoped_input_traffic(42, 17, [25, 40], [], [],
                                   connect_complete=False, transfer_complete=True)
    assert unknown["connects"]["exact"] is None


def test_input_window_needs_the_same_rank_and_process_lifetime():
    process = dict(pid=42, host="white-lion-node4", boot_id="boot", start_ticks=99)
    begin = dict(source="/input", job="100", step="0", rank=0,
                 begin=dict(process, observed_boottime_ns=20))
    result = dict(begin, end=dict(process, observed_boottime_ns=40))
    job = dict(job="100", source="/input", application_input_begin=begin, application_input_result=result,
               native_ranks=[dict(pid=42, process_lifetime={"boot_id": "boot"})], scientific_interval=[10, 50])
    assert input_window(job, "boot") == [20, 40]
    assert input_window(job, "other-boot") is None
    result["end"]["start_ticks"] = 100
    assert input_window(job, "boot") is None
