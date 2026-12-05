import pytest

from src.ambit.isc_perf_report import collector_delta, paired


def test_cpu_and_wakeups_require_same_process_and_threads():
    a = dict(pid=4, start_ticks=20, cpu_ticks=11, peak_rss_kib=120, io={"syscw": 3},
             tasks={"4": {"se.statistics.nr_wakeups": 21, "nr_switches": 32}})
    b = dict(a, cpu_ticks=16, io={"syscw": 8}, tasks={"4": {"se.statistics.nr_wakeups": 25, "nr_switches": 39}})
    measured = collector_delta(a, b, 100, 2_000_000_000)
    assert measured["cpu_seconds"] == .05
    assert measured["wakeups_per_second"] == 2
    assert measured["context_switches"] == 7
    assert collector_delta(a, dict(b, tasks={}), 100, 2_000_000_000)["wakeups_per_second"] is None
    with pytest.raises(ValueError):
        collector_delta(a, dict(b, start_ticks=30), 100, 2_000_000_000)


def test_pairs_preserve_a_failed_arm_without_estimating_slowdown():
    off = dict(mode="OFF", id="a", verified=True, elapsed_ns=100, job="1", reason=None)
    on = dict(mode="ON", id="b", verified=True, elapsed_ns=130, job="2", reason=None)
    assert paired([off, on])["slowdown_percent"] == 30
    assert paired([off, dict(on, verified=False, reason="science failed")])["slowdown_percent"] is None
    with pytest.raises(ValueError):
        paired([off, dict(on, job="1")])


def test_off_and_partial_settings_account_for_every_enabled_native_link():
    from src.ambit.isc_perf_report import check_programs

    owned = {"process": {"programs": [{"id": 13, "name": "fork", "tag": "ef"}],
                         "links": [{"prog_id": 13}]}}
    assert check_programs(owned, [{"name": "os", "tag": "ab"}]) == {"process": ["ef"]}
    with pytest.raises(ValueError, match="OFF"):
        check_programs(owned, [{"name": "fork", "tag": "ef"}])
    with pytest.raises(ValueError, match="attached"):
        check_programs({"process": dict(owned["process"], links=[])}, [])


def test_kernel_counter_names_follow_the_source_abi_and_reject_a_changed_layout():
    from src.ambit.isc_perf_report import counters

    sample = {"id": 5, "name": "ambit_counts", "counters": {"0": [8, 7, 1]}, "bytes_value": 24}
    measured = counters({"process": {"maps": [sample]}})["process"]["5"]
    assert measured["counters"]["0"]["ring_reservation_failures"] == 1
    with pytest.raises(ValueError, match="layout"):
        counters({"success": {"maps": [sample]}})


def test_secondary_science_timing_uses_the_same_rank_process_and_boot():
    from src.ambit.isc_perf_report import rank_duration

    identity = dict(host="node4", boot_id="a", start_ticks=7, pid=11)
    row = dict(host="node4", job_id="10", step_id="0", rank=2)
    start = dict(row, process_begin=dict(identity, observed_boottime_ns=20))
    end = dict(row, process_end=dict(identity, observed_boottime_ns=80))
    assert rank_duration("10", start, end) == 60
    with pytest.raises(ValueError):
        rank_duration("10", start, dict(end, process_end=dict(end["process_end"], boot_id="reboot")))
