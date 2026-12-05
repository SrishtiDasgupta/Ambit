"""A clean rate requires closure for every enabled source, including empty streams."""
from src.ambit.isc_perf_delivery_report import bounds, closure


def test_select_slowest_bin_only_among_fully_closed_instrumented_trials():
    clean = dict(slowest_operations_per_second=900.0, zero_loss=True, offered=1000)
    failed = dict(slowest_operations_per_second=3900.0, zero_loss=False, offered=4000)
    assert bounds([failed, clean]) == {"tested_lower_bound_ops_s": 900.0, "offered": 1000}
    assert bounds([failed]) is None


def test_disabled_and_missing_source_are_distinct():
    on = closure("default", {}, {}, {})
    assert on["channels"]["network-transfer"]["status"] == "disabled"
    assert on["channels"]["success"]["ring_reservation_failures"] is None
    assert on["channels"]["success"]["status"] == "missing"
    assert on["zero_loss"] is False
    assert closure("off", {}, {}, {})["zero_loss"] is None


def test_ring_loss_and_missing_delivery_each_disqualify_a_clean_source():
    from src.ambit.isc_perf_delivery_report import ROLES
    receipts = {r: {"terminal_sha256": r, "stream_id": r} for r in ROLES}
    storage = dict(streams={r: {"storage_terminal_sha256": r, "stream_id": r, "status": "eof",
                                "pending_bytes": 0} for r in ROLES},
                   archive_terminal_receipts=receipts, errors=[], archive_publication_complete_for_closed_streams=True)
    capture = dict(capture_lifecycle_complete=True, raw_sources_finalized=True, stop_reason="requested",
                   storage=storage, collector_exit_codes=dict.fromkeys(ROLES, 0), errors=[])
    terminals = {r: {"disposition": "clean", "ring_reservation_failures": 0} for r in ROLES}
    for r in ("process","success"):
        terminals[r] = {"status": "stopped", "ring_reservation_failures": 0}
    assert closure("full", capture, terminals, {})["zero_loss"]
    terminals["success"]["ring_reservation_failures"] = 1
    assert not closure("full", capture, terminals, {})["zero_loss"]
    terminals["success"]["ring_reservation_failures"] = 0
    receipts.pop("network-dns")
    assert not closure("full", capture, terminals, {})["zero_loss"]


def test_fleet_keeps_node4_scope_and_relocates_only_per_host_storage():
    from src.ambit.isc_perf_delivery_fleet import options
    source = dict(storage=dict(spool="/var/lib/test-white-lion-node4", archive="/shared/test-white-lion-node4"),
                  maximum_seconds=100, filesystem_capture_cgroup="/sys/fs/cgroup/steps",
                  filesystem_ring_capacity_bytes=16777216, recording_policy={"cpu_affinity":[1]})
    for n in range(1,17):
        host = f"white-lion-node{n}"
        config = options(source, host, 3 if n==1 else 1, "default")
        assert config["storage_policy"]["archive"] == "/shared/test-" + host
        assert config["recording_policy"]["cpu_affinity"] == ([3] if n==1 else [1])
        assert config["filesystem_capture_cgroup"] == source["filesystem_capture_cgroup"]
        assert config["source_selection"] == "benchmark-minus-transfer-v1"
