from collections import Counter
import pytest

from src.ambit.isc_perf_p3b import abba, platform_record, steal, operating_point


def test_two_balanced_comparisons():
    arms = abba()
    assert Counter(arms) == {'full': 6, 'default': 6, 'off': 12}
    for i in range(0, len(arms), 4):
        assert arms[i:i+4] == ['off', arms[i+1], arms[i+1], 'off']
    assert [arms[i] for i in (1,5,9,13,17,21)] == ['default','full','full','default','default','full']


def test_steal_excludes_guest_and_has_strict_threshold():
    base = [50] * 10
    for lost in (5,6):
        end = [a+b for a,b in zip(base, [95,0,0,0,0,0,0,lost,80,40])]
        result = steal(base,end)
        assert result['above_five_percent'] == (lost == 6)
        assert result['percent'] == pytest.approx(100*lost/(95+lost))
    with pytest.raises(ValueError):
        steal(base,base)


def test_platform_requires_exact_vm_and_vcpu_count():
    guest = dict(host='white-lion-node1', metadata=dict(uuid='vm'), vcpus=8, kernel='k',cpu_model='m')
    cloud = dict(id='vm',name=guest['host'],hostId='a'*56,flavor=dict(id='type',vcpus=8))
    assert platform_record(guest,cloud)['hostId'] == cloud['hostId']
    for change in (dict(id='somewhere'),dict(hostId=''),dict(flavor=dict(id='type',vcpus=2))):
        with pytest.raises(ValueError):
            platform_record(guest,dict(cloud,**change))


def test_policy_is_independent_of_ring_size():
    for ring in (64,128):
        p = operating_point(8,ring,'shared','default')
        assert p['filesystem_ring_capacity_bytes'] == ring << 20
        assert p['recording_policy']['cpu_affinity'] == list(range(8))
        assert p['source_selection'] == 'benchmark-minus-transfer-v1'
        assert operating_point(8,ring,'reserved','full')['recording_policy']['cpu_affinity'] == [7]


def test_rate_summary_keeps_first_failure_and_later_lossless_bound():
    from src.ambit.isc_perf_p3b_report import rate_summary
    base = dict(host='white-lion-node1', placement='shared', mode='default', ring_mib=64,
                phase='rate', channels={},error=None)
    rows = [dict(base,index=i,offered=target,slowest_open_rate=actual,qualified=ok)
            for i,(target,actual,ok) in enumerate([(1000,998,True),(4000,3990,False),(16000,14000,True)])]
    result = rate_summary(rows)[0]
    assert result['highest_tested_lossless']['achieved_opens_s'] == 14000
    assert result['first_failed_setting']['offered_opens_s'] == 4000
    assert result['clean_at_higher_setting_after_failure']
    assert not result['grid_complete']


def test_micro_paired_differences_respect_abba_order_and_live_sources():
    from src.ambit.isc_perf_p3b_report import micro_summary
    base = dict(host='white-lion-login',placement='shared',phase='micro',ring_mib=128,
                steal={'above_five_percent':False},capture_clean=True,qualified=True)
    ops = lambda ns,live: {'file_read':dict(median_ns=ns,profile_present=live)}
    rows = [dict(base,index=i,mode=mode,operations=ops(ns,i!=2)) for i,(mode,ns) in
            enumerate(zip(['off','default','default','off'],[10,12,16,15]))]
    result = next(r for r in micro_summary(rows) if r['profile']=='default')
    assert result['paired_delta_ns']['median']==2
    assert result['paired_delta_ns']['n']==1
    assert result['run_median_ns']['n']==1


def test_rate_generator_checks_positive_and_negative_opens(tmp_path):
    import json
    from pathlib import Path
    import shutil
    import subprocess
    cc = shutil.which('cc')
    if not cc:
        pytest.skip('native C compiler unavailable')
    source = Path(__file__).resolve().parents[2] / 'src/ambit/isc_perf_open_rate.c'
    exe = tmp_path / 'opens'
    subprocess.run([cc,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',source,'-o',exe],check=True)
    (tmp_path/'p3b-present').touch()
    run = subprocess.run([exe,'4000','20'],cwd=tmp_path,capture_output=True,check=True)
    bins = [json.loads(line) for line in run.stdout.splitlines()]
    assert len(bins)==3 and len({b['pid'] for b in bins})==1
    assert all(b['elapsed_ns']>=20_000_000 and b['present']>0 and b['missing']>0 for b in bins)
    (tmp_path/'p3b-missing').touch()
    assert subprocess.run([exe,'1000','20'],cwd=tmp_path).returncode!=0


def test_p3b_harness_uses_its_own_work_deadline_with_legacy_defaults():
    from src.ambit.isc_perf_probe import block_deadlines, STOP
    assert block_deadlines(None) == (STOP-600, STOP-180)
    assert block_deadlines(STOP-180) == (STOP-180, STOP-180)
    with pytest.raises(ValueError):
        block_deadlines(float('nan'))


def test_p3b_replay_validates_family_samples_and_count():
    from src.ambit.isc_perf_p3b_report import check_timing_samples
    valid = dict(operation='tcp_connect', iterations=100000, warmup=1000,
                 q25_ns=10, median_ns=20, q75_ns=30, maximum_ns=40)
    check_timing_samples('connect', [valid])
    for changed in (dict(warmup=0), dict(iterations=99999), dict(q75_ns=19),
                    dict(operation='fork_exec_wait')):
        with pytest.raises(ValueError):
            check_timing_samples('connect', [dict(valid, **changed)])
    with pytest.raises(ValueError):
        check_timing_samples('connect', [valid, valid])


def test_p3b_open_witness_binds_bins_counts_and_filesystem_terminal():
    from src.ambit.isc_perf_p3b_report import check_open_witness
    counts = dict(missing=6, present=6)
    bins = [dict(pid=8, elapsed_ns=2000000000, missing=2, present=2)] * 3
    witness = dict(matched=True, expected=counts, observed=counts, terminal_sha256='aa')
    receipt = dict(terminal_sha256='aa')
    check_open_witness('rate', bins, witness, receipt)
    for changed in (dict(terminal_sha256='bb'), dict(observed=dict(missing=4,present=6)),
                    dict(expected=dict(missing=4,present=6))):
        with pytest.raises(ValueError):
            check_open_witness('rate', bins, dict(witness, **changed), receipt)
    check_open_witness('rate', bins, dict(witness, matched=False, observed=dict(missing=4,present=6)), receipt)


def test_p3b_final_receipt_requires_complete_grid_and_scheduler_restoration():
    from src.ambit.isc_perf_p3b_review import check_final_state
    valid = dict(unattempted=0, missing_minimal_qualifications=[],
                 scheduler={'placement-reserve-a3': dict(exact_configuration_restored=True)})
    check_final_state(valid)
    for changed in (dict(unattempted=1), dict(scheduler={}),
                    dict(scheduler={'placement-reserve-a3': dict(exact_configuration_restored=False)}),
                    dict(missing_minimal_qualifications=[['white-lion-node3', 64]])):
        with pytest.raises(ValueError):
            check_final_state(dict(valid, **changed))


def test_p3b_followup_uses_original_cells_and_reports_separately():
    from src.ambit.isc_perf_p3b import FOLLOWUP_FAMILIES
    from src.ambit.isc_perf_p3b_report import micro_summary
    from src.ambit.isc_perf_probe import benchmark_families
    assert benchmark_families(None, FOLLOWUP_FAMILIES) == ('connect', 'exec', 'open')
    with pytest.raises(ValueError):
        benchmark_families(1000, FOLLOWUP_FAMILIES)
    with pytest.raises(ValueError):
        benchmark_families(None, ('open', 'open'))
    base = dict(host='white-lion-node1', placement='reserved', mode='off', index=0, qualified=True,
                steal=None)
    rows = [dict(base,phase=phase, operations={'tcp_connect':dict(median_ns=n,profile_present=True)})
            for phase,n in [('micro',17),('followup',23)]]
    def off(samples): return next(r['run_median_ns']['median'] for r in samples if r['profile']=='off')
    assert off(micro_summary(rows)) == 17
    assert off(micro_summary(rows, phase='followup')) == 23


def test_p3b_detached_program_during_a_timed_operation_is_ineligible():
    from src.ambit.isc_perf_p3b_report import snapshot_issue
    before = {'filesystem': dict(programs=[dict(id=12,tag='fs')],links=[dict(prog_id=12)])}
    after = {'filesystem': dict(programs=[dict(id=12,tag='fs')],links=[])}
    assert snapshot_issue(before, [], {'filesystem':['fs']}) is None
    assert 'filesystem' in snapshot_issue(after, [], {'filesystem':['fs']})
    assert snapshot_issue({}, [], {'filesystem':['fs']})


def test_outside_scope_is_its_own_balanced_arm():
    from src.ambit.isc_perf_p3b import abba

    arms = abba(include_outside=True)
    blocks = [arms[index:index + 4] for index in range(0, len(arms), 4)]
    for mode in ("default", "full", "default-outside"):
        assert blocks.count(["off", mode, mode, "off"]) == 3
    assert len(abba()) == 24


def test_outside_scope_counts_native_events_separately_from_archive_metadata():
    from src.ambit.isc_perf_p3b_report import outside_scope_event_counts

    channels = {
        "process": {"records_archived": 3, "native_terminal": {"events_written": 0}},
        "success": {"records_archived": 2, "native_terminal": {"observations_written": 0, "stdout_captured": 0}},
        "filesystem": {"records_archived": 0, "native_terminal": {"events_written": 0}},
        "network-connect": {"records_archived": 0, "native_terminal": {"events_written": 0}},
        "network-dns": {"records_archived": 0, "native_terminal": {"events_written": 0}},
        "network-transfer": {"status": "disabled"},
    }
    assert set(outside_scope_event_counts(channels).values()) == {0}
    channels["success"]["native_terminal"]["stdout_captured"] = 1
    assert outside_scope_event_counts(channels)["success"] == 1
    del channels["success"]["native_terminal"]["stdout_captured"]
    assert outside_scope_event_counts(channels)["success"] is None


def test_isolated_default_channels_have_four_complete_abba_blocks():
    from collections import Counter
    from src.ambit.isc_perf_p3b import ISOLATED_CHANNELS, isolation_blocks

    blocks = isolation_blocks()
    assert Counter(channel for channel, _ in blocks) == dict.fromkeys(ISOLATED_CHANNELS, 4)
    assert all(arms == ("off", channel, channel, "off") for channel, arms in blocks)


def test_paired_block_keeps_the_two_different_off_baselines():
    from src.ambit.isc_scope_f3_timing import paired_blocks

    rows = [dict(host="node1", index=i, mode=mode, qualified=True, steal=None,
                 operations={"pipe_read": {"median_ns": value}})
            for i, (mode, value) in enumerate(zip(("off", "success", "success", "off"), (100, 220, 210, 180)))]
    block, = paired_blocks(rows, ("pipe_read",))
    assert block["pairs_ns"] == [120, 30]
    assert block["delta_ns"] == 75
    rows[3]["qualified"] = False
    block, = paired_blocks(rows, ("pipe_read",))
    assert block["delta_ns"] is None


def test_isolated_closure_requires_clean_reader_for_the_selected_source():
    from src.ambit.isc_perf_p3b_report import isolation_finalization

    capture = dict(setup_ready=True, collector_failures=[], errors=[], budget_exceeded=False,
                   collector_exit_codes={"success": 0}, stop_reason="requested",
                   storage=dict(streams={"success": {}},
                                recording_readers={"success": {"returncode": 0, "forced": False}}))
    assert isolation_finalization(capture, {"success"}, native_sidecars_present=True) == {
        "raw_sources_finalized": True, "capture_lifecycle_complete": True,
    }
    assert not isolation_finalization(capture, {"success"}, native_sidecars_present=False)["capture_lifecycle_complete"]
    capture["storage"]["recording_readers"]["success"]["forced"] = True
    assert not isolation_finalization(capture, {"success"}, native_sidecars_present=True)["capture_lifecycle_complete"]
