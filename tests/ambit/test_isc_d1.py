from collections import Counter

from src.ambit.isc_d1_e2_audit import audit, E2
from src.ambit.isc_d1_report import node_counters
from src.ambit.isc_d1_site import schedule


def test_abba_has_six_pairs_for_each_variant_and_thread_count():
    cells = list(schedule())
    assert len(cells) == 120
    counts = Counter()
    for i in range(0, len(cells), 4):
        a, b, c, d = cells[i:i+4]
        assert a[:3] == b[:3] == c[:3] == d[:3]
        assert a[-1] == d[-1] == ("off" if b[-1] == "default" else "default")
        assert b[-1] == c[-1] == b[2]
        counts[a[0], a[2]] += 2
    assert set(counts.values()) == {6}
    assert len(counts) == 10


def test_e2_audit_replays_all_affected_workers():
    rows = audit(E2)
    assert len(rows) == 16
    assert len({r["slot"] for r in rows}) == 13
    assert len([r for r in rows if r["host"] == "white-lion-login"]) == 9
    worker = [r for r in rows if r["allocated_worker"]]
    assert len(worker) == 5
    assert all(r["channel"] == "network-transfer" for r in worker)
    assert all(r["worker_input_witnesses"] in (1, 8) and r["archive_receipt"] for r in rows)


def test_node_counters_keep_nfs_ops_apart_from_interrupt_classes():
    snapshot = {"nfs": "device server:/export mounted on /nfshome with fstype nfs4\n READ: 20 21 22\n",
                "interrupts": "LOC: 42 17 Local timer\n",
                "softirqs": "NET_RX: 3 6\n"}
    assert node_counters(snapshot) == {
        "nfs:/nfshome:READ": 20, "interrupts:LOC": 59, "softirqs:NET_RX": 9,
    }


def test_network_extension_only_removes_requested_channels():
    from src.ambit.isc_d1_site import NETWORK_VARIANTS
    from src.ambit.slurm_observer_capture import CONTINUOUS_PROFILE, capture_channels

    base = set(capture_channels(dict(schema_version=CONTINUOUS_PROFILE,
                                     source_selection="benchmark-minus-transfer-v1")))
    assert set(NETWORK_VARIANTS) == {"no-dns", "no-dns-connect"}
    for mode, removed in (("no-dns", {"network-dns"}),
                          ("no-dns-connect", {"network-dns", "network-connect"})):
        actual = set(capture_channels(dict(schema_version=CONTINUOUS_PROFILE,
                                           source_selection=NETWORK_VARIANTS[mode])))
        assert actual == base - removed


def test_extension_schedules_fresh_default_controls():
    for series, alternatives in (("dns", {"no-dns"}), ("dns-connect", {"no-dns", "no-dns-connect"})):
        cells = list(schedule(series))
        assert len(cells) == 24 * len(alternatives)
        assert Counter((threads, mode) for threads, _, _, _, mode in cells if mode != "default") == {
            (threads, mode): 6 for threads in (1, 8) for mode in alternatives
        }
        for i in range(0, len(cells), 4):
            a, b, c, d = cells[i:i+4]
            assert a[-1] == d[-1] == "default"
            assert b[-1] == c[-1] == a[2] == d[2]
