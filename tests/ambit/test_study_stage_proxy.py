from src.ambit.study_stage_proxy import stage_bounds
from src.ambit.study_proxy_transfer import CONNECT, TRANSFER, connection_bounds


def receipt(*cookies, unit="99/2", pid=42, start=10):
    process = dict(pid=pid, host="node4", boot="b", cgroup=11, exec=1, exit=2)
    ops = [dict(network_namespace_inode=3, socket_cookie=cookie, connection_record=cookie, peer_port=18380)
           for cookie in cookies]
    return dict(unit=unit, process=process, start=start, end=50, peer_operations=ops,
                source_sha256={CONNECT: "c"})


def test_missing_stage_zero_or_bounded_by_lifetime():
    empty = stage_bounds("99/2", None, receipt(), None, None, lifetime_complete=True)
    assert (empty["lower"], empty["upper"], empty["stage_entry"]) == (0, 0, "unknown")
    one = stage_bounds("99/2", None, receipt(1), None, None, lifetime_complete=True)
    assert (one["lower"], one["upper"], one["value"]) == (0, 1, None)
    partial = stage_bounds("99/2", None, receipt(), None, None, lifetime_complete=False)
    assert partial["upper"] is None


def test_wrong_rank_or_process_cannot_prove_zero():
    assert stage_bounds("99/3", None, receipt(), None, None, lifetime_complete=True)["upper"] is None
    other = receipt(unit="98/2")
    assert stage_bounds("99/2", None, other, None, None, lifetime_complete=True)["upper"] is None
    stage = connection_bounds(receipt(1, start=20, pid=88), None, connect_complete=True, transfer_complete=False)
    row = stage_bounds("99/2", stage, receipt(1), None, None, lifetime_complete=True)
    assert row["upper"] == 1 and row["value"] is None
    empty = stage_bounds("99/2", stage, receipt(), None, None, lifetime_complete=True)
    assert empty["value"] == 0 and empty["stage_entry"] == "unknown"


def test_witnessed_stage_counts_connection_once():
    plain = receipt(1, start=20)
    joined = dict(plain, source_sha256={CONNECT: "c", TRANSFER: "t"},
                  peer_operations=[dict(plain["peer_operations"][0], transfer_records=[
                      dict(bytes=10, direction="send", record=17), dict(bytes=6, direction="receive", record=18)])])
    basis = connection_bounds(plain, joined, connect_complete=True, transfer_complete=True)
    result = stage_bounds("99/2", basis, receipt(1), None, None, lifetime_complete=True)
    assert result["value"] == 1
