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
