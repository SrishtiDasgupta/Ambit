from pathlib import Path

from src.ambit.isc_d3c_campaign import evaluate, plan
from src.ambit.isc_poll100 import collector_launch


def test_collectors_keep_binary_and_change_only_nominal_wait():
    adapter = Path("/operator/poll100.so")
    command = ["/collector", "--drain-interval-us", "1000", "--other", "fixed"]
    env = {"LANG": "C"}
    assert collector_launch(command, "process_collector", env, adapter) == (
        ["/collector", "--drain-interval-us", "100000", "--other", "fixed"], env)
    assert collector_launch(command, "network_dns_collector", env, adapter) == (
        command, {"LANG": "C", "LD_PRELOAD": str(adapter)})
    assert collector_launch(command, "network_connect_shutdown_collector", env, adapter) == (command, env)


def test_d3c_has_six_pairs_and_gate_accounts_for_off_drift():
    cases = plan()
    assert len(cases) == 12
    assert {node for node, *_ in cases} == {"white-lion-node2"}
    def rows(times):
        return [dict(slot=str(i), phase_seconds=t) for i,t in enumerate(times*3)]
    within=evaluate(rows([100., 100.5, 101.5, 101.]))
    assert len(within["pairs"])==6 and within["meets_noise_gate"]
    assert not evaluate(rows([100., 103., 103., 100.]))["meets_noise_gate"]
    assert not evaluate(rows([None, 100., 100., 100.]))["meets_noise_gate"]


def test_e2b_has_ten_alternating_abba_blocks():
    from src.ambit.isc_e2b_campaign import modes

    got=modes()
    assert len(got)==40
    assert {mode: got.count(mode) for mode in set(got)}=={"off":20,"default":10,"full":10}
    for block in range(10):
        on="default" if block%2==0 else "full"
        assert got[block*4:(block+1)*4]==["off",on,on,"off"]


def test_d3d_profiles_admit_only_the_declared_source():
    from types import SimpleNamespace
    from src.ambit.isc_poll100 import SINGLE_CHANNELS, select_capture, source_override

    for short, channel in SINGLE_CHANNELS.items():
        session=f"obs-live-e2-p100-d3d-{short}-m01"
        capture=SimpleNamespace(_SELECTED_CHANNELS={},run_passive_node_capture=lambda profile:profile)
        select_capture(capture, session)
        profile=capture.run_passive_node_capture({"source_selection":"benchmark-minus-transfer-v1"})
        assert capture._SELECTED_CHANNELS[profile["source_selection"]]==(channel,)
        assert source_override(session)==channel
    assert source_override("obs-live-e2-p100-d3d-default-m01") is None


def test_d3d_schedule_does_not_pool_off_arms_across_comparisons():
    from collections import Counter
    from src.ambit.isc_d3d_campaign import schedule
    cells=list(schedule())
    assert len(cells)==48
    assert set(Counter(c[0] for c in cells if c[-1]!="off").values())=={4}
    for i in range(0,len(cells),4):
        a,b,c,d=cells[i:i+4]
        assert a[-1]==d[-1]=="off"
        assert a[:2]==b[:2]==c[:2]==d[:2] and b[-1]==c[-1]==a[0]



def test_perf_parser_preserves_unavailable_counts():
    from src.ambit.isc_d3d_syscalls import perf_counts

    got=perf_counts("42||raw_syscalls:sys_enter|120000|100.00||\n"
                    "17||syscalls:sys_enter_getpid|120000|100.00||\n"
                    "<not counted>||page-faults|0|0.00||")
    assert got["raw_syscalls:sys_enter"]=={"count":42,"running_percent":100.0}
    assert got["syscalls:sys_enter_getpid"]["count"]==17
    assert got["page-faults"]["count"] is None


def test_single_channel_closure_requires_clean_matching_archive():
    from src.ambit.isc_d3d_campaign import selected_closure

    health={"terminal":{"setup_ready":True,"stop_reason":"requested","budget_exceeded":False,
                        "errors":[],"collector_failures":{},"collector_exit_codes":{"process":0},
                        "capture_lifecycle_complete":False,
                        "storage":{"errors":[],"archive_publication_complete_for_closed_streams":True,
                                   "streams":{"process":{"status":"eof","pending_bytes":0,"stream_id":"a",
                                                         "storage_terminal_sha256":"b"}},
                                   "archive_terminal_receipts":{"process":{"stream_id":"a","terminal_sha256":"b"}},
                                   "recording_readers":{"process":{"returncode":0,"forced":False}}}},
            "channels":{"process":{"native_terminal":{"status":"stopped","ring_reservation_failures":0}}}}
    assert selected_closure(health,{"process"})
    assert not selected_closure(health,{"filesystem"})
    health["terminal"]["storage"]["archive_terminal_receipts"]["process"]["terminal_sha256"]="different"
    assert not selected_closure(health,{"process"})
