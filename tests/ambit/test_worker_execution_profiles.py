from pathlib import Path
import runpy

import pytest

from src.ambit.worker_execution_profiles import approved_mounts, WORKER_EXECUTION_PROFILES


def test_wide_and_staged_profiles_share_the_runtime_mounts():
    case = Path('/nfshome/profile-study/attempt')
    project = Path('/nfshome/profile-study/project')
    wide = approved_mounts('A', case / 'job-inputs', project)
    narrow = approved_mounts('D', case / 'job-inputs', project)
    assert wide[:-1] == narrow
    assert wide[-1] == f'{project}:/shared-project:ro'
    assert narrow[0] == f'{case}/job-inputs:/job-inputs:ro'
    assert [(code, p.shared_project, p.external_service) for code, p in WORKER_EXECUTION_PROFILES.items()] == [
        ('A', True, True), ('B', True, False), ('C', False, False), ('D', False, True)]


@pytest.mark.parametrize('profile', ['B', 'C'])
def test_host_network_cannot_launch_a_named_service_denial_profile(profile):
    with pytest.raises(ValueError, match='site-supported.*external service'):
        approved_mounts(profile, Path('/nfshome/attempt/job-inputs'), Path('/nfshome/project'))


@pytest.mark.parametrize(('profile', 'mode', 'shared'), [
    ('A', 'noaa-allow', True), ('B', 'noaa-deny', True),
    ('C', 'noaa-deny', False), ('D', 'noaa-allow', False),
])
def test_qualified_site_launcher_exposes_both_mount_views(profile, mode, shared):
    from src.ambit.worker_execution_profiles import flexcluster_egress_mode

    staged = Path('/nfshome/attempt/job-inputs')
    project = Path('/nfshome/project')
    assert flexcluster_egress_mode(profile) == mode
    mounts = approved_mounts(profile, staged, project, site_policy='white-lion-ambit-noaa-v1')
    assert (f'{project}:/shared-project:ro' in mounts) == shared
    assert f'{staged}:/job-inputs:ro' in mounts


def test_noaa_worker_reuses_verified_project_input_and_fetches_missing_input(tmp_path, monkeypatch):
    import json
    from datetime import date
    from src.ambit import noaa_oisst_workflow as noaa

    first, second = date(2023, 5, 1), date(2023, 5, 2)
    project = tmp_path / 'project'
    project.mkdir()
    (project / noaa.input_name(first)).write_bytes(b'cached')
    fetched = []
    monkeypatch.setattr(noaa, 'read_manifest', lambda _: [(first, noaa.digest(b'cached')),
                                                         (second, noaa.digest(b'fetched'))])
    monkeypatch.setattr(noaa, 'download', lambda day: fetched.append(day) or b'fetched')
    monkeypatch.setattr(noaa, 'read_grid', lambda payload, day: (None, None))
    monkeypatch.setattr(noaa, 'summarize', lambda *_: (1, 1.0))
    noaa.worker(tmp_path / 'manifest.json', tmp_path, 'direct', 0, 1, shared=project, measure_inputs=True)
    assert fetched == [second]
    receipt = json.loads((tmp_path / 'worker-0.json').read_bytes())
    assert receipt['input_sources'] == {'2023-05-01': 'project', '2023-05-02': 'archive'}


def test_noaa_fixed_step_uses_the_site_guard_before_the_pinned_worker(tmp_path):
    import json
    from pathlib import PurePosixPath
    from src.ambit import worker_execution_profiles as site

    driver = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/noaa_oisst_worker_profiles_fixed_v01.py'
    launch = runpy.run_path(str(driver))['launch']
    launch.__globals__['command'] = lambda args, cwd: args
    shared = PurePosixPath('/nfshome/user_srishti/study/B')
    staged = shared / 'view/job-inputs'
    launch(tmp_path, shared / 'project', staged, shared / 'scratch', shared / 'work', 'B', 'staged', site,
           shared.parent / 'contract')
    record = json.loads((tmp_path / 'launch.json').read_bytes())
    assert record['step'][:2] == ['/usr/local/bin/flexcluster-ambit-srun', 'noaa-deny']
    assert record['worker'][0] == '/usr/bin/apptainer'
    assert record['worker'][-4:] == ['/contract/worker.py', 'B', 'staged', str(shared / 'project')]
    assert f'{staged}:/job-inputs:ro' in record['binds']


def test_noaa_mixed_worker_reads_project_and_staged_inputs_without_archive(tmp_path, monkeypatch):
    import json
    from datetime import date
    from src.ambit import noaa_oisst_workflow as noaa

    days = date(2023, 5, 1), date(2023, 5, 2)
    for day, source in zip(days, ('project', 'staged')):
        (tmp_path / source).mkdir()
        (tmp_path / source / noaa.input_name(day)).write_bytes(source.encode())
    sources = {day.isoformat(): source for day, source in zip(days, ('project', 'staged'))}
    monkeypatch.setattr(noaa, 'read_manifest', lambda _: [(day, noaa.digest(sources[day.isoformat()].encode()))
                                                         for day in days])
    monkeypatch.setattr(noaa, 'download', lambda day: pytest.fail(f'Unexpected archive read for {day}'))
    monkeypatch.setattr(noaa, 'read_grid', lambda *_: (None, None))
    monkeypatch.setattr(noaa, 'summarize', lambda *_: (1, 1.0))
    noaa.worker(tmp_path / 'manifest', tmp_path, 'mixed', 0, 1, staged=tmp_path / 'staged',
                shared=tmp_path / 'project', sources=sources, measure_inputs=True)
    assert json.loads((tmp_path / 'worker-0.json').read_bytes())['input_sources'] == sources


def test_profile_agent_has_one_tool_and_refuses_sources_unavailable_to_the_worker():
    from src.ambit import noaa_oisst_profile_agent as agent

    dates = ('2023-05-01', '2023-05-03')
    wide_deny = agent.environment(dates, {dates[0]}, True, False)
    narrow_allow = agent.environment(dates, {dates[0]}, False, True)
    assert agent.request('model', wide_deny, [])['tools'] == agent.request('model', narrow_allow, [])['tools']
    proposed = {'action': 'submit', 'inputs': [{'date': dates[0], 'source': 'project'},
                                               {'date': dates[1], 'source': 'archive'}]}
    inputs = agent.action(proposed, dates)['inputs']
    assert agent.refused(inputs, wide_deny) == [{'date': dates[1], 'selected': 'archive', 'available': ['staged']}]
    assert agent.refused(inputs, narrow_allow)[0]['date'] == dates[0]
    proposed['inputs'][1]['date'] = dates[0]
    with pytest.raises(ValueError, match='unique manifest dates'):
        agent.action(proposed, dates)


def test_agent_plan_interleaves_forty_unique_trials():
    from collections import Counter
    from src.ambit.noaa_oisst_profile_agent import blocks

    planned = [trial for block in blocks() for trial in block['order']]
    assert Counter(trial['profile'] for trial in planned) == dict.fromkeys('ABCD', 10)
    assert len({trial['trial'] for trial in planned}) == 40
    assert all(left['profile'] != right['profile'] for left, right in zip(planned, planned[1:]))


def test_nfs_submounts_use_export_paths_to_find_exact_project_aliases():
    module = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'deploy/ansible/files/lammps_profile_worker_v01.py'))
    native = (
        '18 1 0:40 / /job-inputs ro - nfs4 192.0.2.1:/share/run/case/job-inputs rw\n'
        '19 1 0:40 / /work rw - nfs4 192.0.2.1:/share/run/case/work rw\n'
        '20 1 0:40 / /shared-project ro - nfs4 192.0.2.1:/share/run/project rw\n'
        '21 1 0:81 / /unexpected ro - nfs4 192.0.2.1:/share/run rw\n'
    )
    mounts = list(module['mount_table'](native))
    find = module['project_aliases']
    assert find(mounts[:2], mounts[0]) == []
    assert find(mounts[:3], mounts[0]) == ['/shared-project']
    assert find(mounts, mounts[0]) == ['/shared-project', '/unexpected/project']


def test_rank_membership_survives_a_corroborated_exec_leader_handover():
    from dataclasses import replace
    from src.ambit.worker_profile_replay import _rank_process_intervals
    from src.ambit.schemas.process_sensor_records import (
        ExecEvent, ExitEvent, ForkEvent, ProcessEventCommon, ProcessEventKind, ProcessLifecycleEvent,
    )
    from tests.ambit.test_noaa_oisst_native_join import samples

    def event(sequence, time, pid, kind, payload):
        return ProcessLifecycleEvent(ProcessEventCommon('process', sequence, time, 0, 10, pid, pid,
            1000, 1000, b'worker'), kind, payload)

    rows = [event(1, 10, 20, ProcessEventKind.FORK, ForkEvent(20, 40, b'parent', b'rank')),
            event(2, 30, 40, ProcessEventKind.FORK, ForkEvent(40, 42, b'rank', b'thread')),
            event(3, 40, 40, ProcessEventKind.EXIT, ExitEvent(40, b'rank', 0)),
            event(4, 50, 40, ProcessEventKind.EXEC, ExecEvent(40, 42, b'/python', False)),
            event(5, 60, 40, ProcessEventKind.FORK, ForkEvent(40, 48, b'rank', b'child')),
            event(6, 70, 48, ProcessEventKind.EXIT, ExitEvent(48, b'child', 0)),
            event(7, 80, 40, ProcessEventKind.EXIT, ExitEvent(40, b'rank', 0))]
    notice = dict(task_pid=40, callback_ns=20, job_id=3, step_id=0, global_task_id=1)
    native = replace(samples()[-1], boot_ns=51, tgid=40, exec_pid=40, old_pid=42)
    spans, handovers = _rank_process_intervals(rows, (native,), [notice])
    assert spans[48] == [(60, 70, (3, 0, 1))]
    assert handovers[0]['native_exec_sequence'] == native.sequence
    spans, _ = _rank_process_intervals(rows, (), [notice])
    assert 48 not in spans

    # Without a closing exit, the later fork still needs a continuous chain.
    unrelated = event(6, 70, 61, ProcessEventKind.FORK, ForkEvent(61, 62, b'other', b'child'))
    live = {}
    _rank_process_intervals([*rows[:5], unrelated], (native,), [notice], live_proofs=live)
    assert live[48][:3] == (60, 70, (3, 0, 1))
    proof = live[48][3]
    assert ("process/events.jsonl", {"ordinal": 5}) in proof
    assert ("success/events.jsonl", {"ordinal": native.sequence}) in proof
    assert 62 not in live
    live = {}
    _rank_process_intervals([*rows[:5], unrelated], (), [notice], live_proofs=live)
    assert 48 not in live and 62 not in live


def test_probe_transfer_selection_preserves_original_record_ordinal():
    from src.ambit.network_socket_operation_v03 import encode_network_socket_operation_record_v03
    from src.ambit.worker_profile_replay import _socket_records_for_pids
    from tests.ambit.test_network_socket_operation_v03 import record

    first, second = (record(pid=pid, tgid=pid) for pid in (20, 21))
    frames = tuple(map(encode_network_socket_operation_record_v03, (first, second)))
    assert list(_socket_records_for_pids(b''.join(frames), len(frames[0]), {21})) == [(2, second)]


def test_https_probe_requires_tcp_and_matches_transfers_by_namespace_and_socket():
    from dataclasses import replace
    from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
    from src.ambit.worker_profile_replay import _network_probe
    from tests.ambit.test_network_socket_operation_v03 import ipv4, record

    remote = ipv4(443)
    tcp = record(remote_endpoint=remote, result_errno=115)
    udp = replace(tcp, transport=NetworkTransport.UDP,
                  remote_endpoint=replace(remote, transport=NetworkTransport.UDP))
    send = replace(tcp, entry_boot_ns=21, exit_boot_ns=22, operation=NetworkOperation.SEND,
                   result_errno=0, bytes_transferred=25)
    different_socket = replace(send, operation=NetworkOperation.RECEIVE, socket_cookie=99)
    different_namespace = replace(send, operation=NetworkOperation.RECEIVE, network_namespace_inode=41)
    pins = {f'network-{role}/events.raw': 'pin' for role in ('dns', 'connect', 'transfer')}
    observed = _network_probe(100, 30, 1, 30, {'address_candidates': ['127.0.0.1']},
                              ((), ((1, udp), (2, tcp)), ((3, send), (4, different_socket),
                               (5, different_namespace)), pins), namespace=40)
    assert observed['sockets'] == [dict(connect_record=2, cookie=50, namespace=40, peer='127.0.0.1',
        connect_errno=115, positive_transfers=[dict(record=3, direction='send', bytes=25)])]


def test_noaa_proxy_connections_are_attributed_to_the_worker_and_keep_raw_ordinals():
    from dataclasses import replace
    from src.ambit.noaa_oisst_worker_profile_replay import _proxy_operations
    from src.ambit.schemas.network_sensor_records import NetworkOperation
    from tests.ambit.test_network_socket_operation_v03 import ipv4, record

    tcp = record(remote_endpoint=ipv4(18380))
    transfer = replace(tcp, entry_boot_ns=21, exit_boot_ns=22, operation=NetworkOperation.RECEIVE,
                       bytes_transferred=25, remote_endpoint=ipv4(18381))
    unrelated = replace(transfer, cgroup_id=90)
    result = _proxy_operations(100, 30, 40, 1, 30, [(3, tcp)], [(5, unrelated), (8, transfer)])
    assert result == [dict(connection_record=3, socket_cookie=50, peer_port=18380,
                           transfer_records=[dict(record=8, direction='receive', bytes=25, peer_port=18381)])]


def test_fixed_case_gate_keeps_science_and_access_failures_visible():
    script = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/lammps_worker_profile_fixed_v01.py'
    failures = runpy.run_path(str(script))['qualification_failures']
    receipt = dict(job_id='123', submission={'returncode': 0}, launch={'profile': 'D'},
                   verdict={'disposition': 'passed'},
                   preparation={'shared_project_readable': True, 'archive': {'ok': True}},
                   inherited_worker_binds=[{'APPTAINER_BIND': None}] * 8,
                   effective_worker_views=[{'rank': rank, 'archive': {'ok': True}} for rank in range(8)])
    assert failures(receipt) == []
    receipt['verdict']['disposition'] = 'failed'
    receipt['effective_worker_views'].pop()
    assert failures(receipt) == ['independent scientific check failed', 'incomplete rank access checks']


def test_campaign_replay_keeps_socket_with_no_observed_process():
    from src.ambit.network_socket_operation_v03 import encode_network_socket_operation_record_v03
    from src.ambit.worker_profile_replay import _socket_records_for_pids
    from tests.ambit.test_network_socket_operation_v03 import record

    events = [record(pid=i, tgid=i) for i in (21, 99)]
    frames = [encode_network_socket_operation_record_v03(event) for event in events]
    assert list(_socket_records_for_pids(b"".join(frames), len(frames[0]), None)) == list(enumerate(events, 1))
