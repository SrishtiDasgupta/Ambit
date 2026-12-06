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
