from pathlib import Path

import pytest

from src.ambit.service_runtime_diagnostic import (
    assess_views, capture_service_diagnostic, main, parse_process_stat,
    parse_tcp_table, parse_unit, select_owned_listeners, parse_executable_maps,
    select_defined_symbols, summarize_symbols, _mapped_objects,
)


def process_stat(pid=42, start=12345, name='daemon (worker)'):
    fields = ['S'] + ['0'] * 18 + [str(start)] + ['0'] * 3
    return f'{pid} ({name}) ' + ' '.join(fields) + '\n'


def tcp_table(inode=100, state='0A', address='00000000:1AA1'):
    return ('  sl local_address rem_address st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
            f'0: {address} 00000000:0000 {state} 00000000:00000000 00:00000000 00000000 128 0 {inode} 1\n')


def view():
    return dict(boot_id='boot-A', unit=dict(MainPID='42', InvocationID='invocation-A',
                ActiveState='active', SubState='running'),
                process=dict(pid=42, start_ticks=12345), network_namespace='net:[777]',
                executable=dict(sha256='a'*64, device=1, inode=2, size=3, mtime_ns=4, ctime_ns=5),
                owned_listeners=[dict(family='ipv4', local_address_hex='00000000',
                    port=6817, socket_inode=100, fds=[7])])


def test_stat_preserves_process_lifetime_with_spaces_and_parentheses():
    assert parse_process_stat(process_stat(), expected_pid=42) == {'pid': 42, 'start_ticks': 12345}
    with pytest.raises(ValueError):
        parse_process_stat(process_stat(), expected_pid=43)
    with pytest.raises(ValueError):
        parse_process_stat('42 (name) S 0', expected_pid=42)


def test_unit_rejects_duplicate_identity_and_missing_or_inactive_pid():
    assert parse_unit('MainPID=42\nActiveState=active\nSubState=running\nInvocationID=x\n')['MainPID'] == '42'
    for raw in ('MainPID=42\nMainPID=43\n', 'MainPID=0\nActiveState=active\n',
                'MainPID=42\nActiveState=failed\n', 'MainPID=-42\nActiveState=active\n'):
        with pytest.raises(ValueError):
            parse_unit(raw)


def test_listener_requires_exact_owned_socket_inode_not_port_or_uid():
    table = parse_tcp_table(tcp_table(), family='ipv4')
    assert select_owned_listeners(table, {'7': 'socket:[100]', '8': 'socket:[100]'}) == [
        dict(family='ipv4', local_address_hex='00000000', port=6817, socket_inode=100, fds=[7, 8])]
    assert select_owned_listeners(table, {'7': 'socket:[101]'}) == []
    assert select_owned_listeners(parse_tcp_table(tcp_table(state='01'), family='ipv4'), {'7': 'socket:[100]'}) == []


def test_ipv6_is_retained_as_kernel_hex_without_guessing_service_identity():
    raw = tcp_table(address='00000000000000000000000000000000:1AA1')
    rows = parse_tcp_table(raw, family='ipv6')
    assert rows[0]['port'] == 6817
    assert rows[0]['local_address_hex'] == '0' * 32
    with pytest.raises(ValueError):
        parse_tcp_table(raw, family='ipv4')


@pytest.mark.parametrize('raw', ['broken', tcp_table().replace('1AA1', 'ZZZZ'), tcp_table().replace(' 100 ', ' bad ')])
def test_bad_table_never_becomes_empty_clean_inventory(raw):
    with pytest.raises(ValueError):
        parse_tcp_table(raw, family='ipv4')


def test_stable_snapshot_is_not_historical_service_or_rpc_authority():
    result = assess_views(view(), view())
    assert result['snapshot_consistent'] is True
    assert result['service_identity_established'] is False
    assert result['rpc_attribution_established'] is False
    assert result['continuous_coverage_established'] is False
    assert result['historical_contacts_attributed'] is False
    assert result['platform_qualified'] is False


def test_racing_descriptor_inventory_cannot_be_reported_consistent():
    before, after = view(), view()
    before['descriptor_errors'] = [{'fd': '17', 'error': 'descriptor closed'}]
    assert assess_views(before, after)['snapshot_consistent'] is False
    assert assess_views({}, {})['snapshot_consistent'] is False


@pytest.mark.parametrize('unit', ['--all', '../slurmctld.service', 'slurmctld*', 'a.service; reboot'])
def test_invalid_selector_is_rejected_before_any_service_command(unit):
    with pytest.raises(ValueError, match='selector is invalid'):
        capture_service_diagnostic(unit)


def test_cli_refuses_wrong_source_pin_before_reading_service(capsys):
    with pytest.raises(SystemExit) as exc:
        main(['--unit', 'slurmctld.service', '--expected-source-sha256', '0' * 64])
    assert exc.value.code == 2
    assert 'source digest disagrees' in capsys.readouterr().err


def test_mapped_objects_use_device_inode_and_retain_deleted_paths_without_guessing():
    raw = ('1000-2000 r-xp 00001000 fc:01 71616 /usr/sbin/slurmctld\n'
           '2000-3000 r--p 00002000 fc:01 71616 /usr/sbin/slurmctld\n'
           '3000-4000 r-xp 00000000 fc:01 999 /lib/a library.so (deleted)\n'
           '4000-5000 r-xp 00000000 00:00 0 [vdso]\n')
    rows = parse_executable_maps(raw)
    assert len(rows) == 2
    assert rows[0] == dict(start='1000', end='2000', file_offset=4096,
                           device_major=252, device_minor=1, inode=71616,
                           path_hint='/usr/sbin/slurmctld', deleted=False)
    assert rows[1]['deleted'] is True
    assert rows[1]['path_hint'] == '/lib/a library.so (deleted)'
    with pytest.raises(ValueError, match='mapping'):
        parse_executable_maps('bad proc maps')


def test_symbol_selection_rejects_import_as_defined_and_retains_unknown_names():
    raw = ('  1: 0000000000000000 0 FUNC GLOBAL DEFAULT UND reply\n'
           '  2: 0000000000001234 22 FUNC GLOBAL DEFAULT 15 dispatch\n'
           '  3: 0000000000005678 30 FUNC GLOBAL DEFAULT 15 reply@@VERSION\n')
    rows = select_defined_symbols(raw, ['dispatch', 'reply', 'absent'])
    assert [row['symbol'] for row in rows] == ['dispatch', 'reply@@VERSION']
    assert all(row['section'] != 'UND' for row in rows)
    assert rows[0]['value_hex'] == '0000000000001234'


def test_symbol_summary_keeps_missing_definitions_and_tool_failures_explicit():
    item = {'sha256': 'a'*64, 'elf': {
        'notes': {'rc': 0, 'truncated': False}, 'sections': {'rc': 0, 'truncated': False},
        'symbols': {'rc': 0, 'truncated': False, 'selected_definitions': [
            {'symbol': 'dispatch', 'value_hex': '1234', 'section': '15'}]}}}
    result = summarize_symbols([item], [], ['dispatch', 'reply'])
    assert result['metadata_complete'] is True
    assert result['missing_definitions'] == ['reply']
    item['elf']['symbols']['truncated'] = True
    assert summarize_symbols([item], [], ['dispatch'])['metadata_complete'] is False
    assert summarize_symbols([], [], ['dispatch'])['metadata_complete'] is False


def test_missing_mapped_object_or_changed_mapping_cannot_be_consistent():
    before, after = view(), view()
    before['executable_mappings'] = [{'inode': 1}]
    after['executable_mappings'] = [{'inode': 2}]
    assert assess_views(before, after)['snapshot_consistent'] is False
    before = view()
    before['mapped_object_errors'] = [{'error': 'permission denied'}]
    assert assess_views(before, view())['snapshot_consistent'] is False


def test_open_mapped_file_must_match_kernel_mapping_device_and_inode(tmp_path):
    directory = tmp_path / 'map_files'
    directory.mkdir()
    source = directory / '1000-2000'
    source.write_bytes(b'not an executable')
    mapping = dict(start='1000', end='2000', file_offset=0, device_major=0,
                   device_minor=0, inode=source.stat().st_ino + 1,
                   path_hint='/usr/lib/library.so', deleted=False)
    objects, errors = _mapped_objects(tmp_path, [mapping], ['reply'])
    assert objects == []
    assert len(errors) == 1 and 'device/inode disagrees' in errors[0]['error']


def test_deleted_mapping_cannot_fall_back_to_a_new_file_at_its_old_path(tmp_path):
    mapping = dict(start='1000', end='2000', file_offset=0, device_major=0,
                   device_minor=0, inode=1, path_hint='/usr/lib/a.so (deleted)', deleted=True)
    objects, errors = _mapped_objects(tmp_path, [mapping], ['reply'])
    assert objects == []
    assert 'retained identity' in errors[0]['error']


@pytest.mark.parametrize('symbols', [['reply', 'reply'], ['reply; reboot'], 'reply', [None]])
def test_bad_symbol_selection_is_rejected_before_reading_service(symbols):
    with pytest.raises(ValueError, match='symbols are invalid'):
        capture_service_diagnostic('slurmctld.service', requested_symbols=symbols)


@pytest.mark.parametrize('field,value', [
    ('boot_id', 'boot-B'), ('process', {'pid': 42, 'start_ticks': 12346}),
    ('network_namespace', 'net:[888]'), ('executable', {'sha256': 'b'*64}),
    ('unit', dict(MainPID='42', InvocationID='invocation-B', ActiveState='active', SubState='running')),
    ('owned_listeners', []),
])
def test_restarts_pid_reuse_executable_or_listener_changes_remain_inconsistent(field, value):
    before, after = view(), view()
    after[field] = value
    assert assess_views(before, after)['snapshot_consistent'] is False


def test_service_probe_playbook_is_single_target_pinned_and_read_only():
    import yaml
    play = yaml.safe_load(Path('deploy/ansible/scheduler_service_runtime_diagnostic_v01.yml').read_text())[0]
    tasks = play['tasks']
    assert play['hosts'] == '{{ ambit_service_diagnostic_host }}'
    assert any('ansible_play_hosts_all == [ambit_service_diagnostic_host]' in str(t) for t in tasks)
    commands = [t for t in tasks if 'ansible.builtin.command' in t]
    assert len(commands) == 1
    assert commands[0]['changed_when'] is False
    argv = commands[0]['ansible.builtin.command']['argv']
    assert argv[:3] == ['/usr/bin/python3.10', '-I', '-S']
    assert '--unit' in argv and '--expected-source-sha256' in argv
    assert not any(k in t for t in tasks for k in ('ansible.builtin.shell', 'ansible.builtin.service', 'ansible.builtin.systemd'))
    save = next(t for t in tasks if t.get('name') == 'Save private diagnostic on the Mac')
    assert save['delegate_to'] == 'localhost' and save['become'] is False
    assert save['ansible.builtin.copy']['mode'] == '0600'
    assert any('not service_diagnostic_existing.stat.exists' in str(t) for t in tasks)
