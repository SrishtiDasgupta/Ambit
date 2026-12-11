import os

import pytest

from src.ambit.isc_campaign_proxy_evidence import copy_window, cursor


def test_proxy_window_is_bounded_by_inode_and_byte_positions(tmp_path):
    log = tmp_path / 'access.log'
    log.write_bytes(b'old line\n')
    with log.open('rb') as source:
        before = cursor(source.fileno(), log.stat().st_size)
        with log.open('ab') as stream:
            stream.write(b'trial line\n')
        output = tmp_path / 'trial.log'
        copy_window(source.fileno(), before, output)
        assert output.read_bytes() == b'trial line\n'


def test_proxy_window_marks_rotation_and_copytruncate(tmp_path):
    log = tmp_path / 'access.log'
    log.write_bytes(b'old line\n')
    with log.open('rb') as source:
        opening = cursor(source.fileno(), log.stat().st_size)
    log.rename(tmp_path / 'stored.log')
    log.write_bytes(b'old line\ntrial line\n')
    with log.open('rb') as source, pytest.raises(ValueError, match='rotated'):
        copy_window(source.fileno(), opening, tmp_path / 'trial.log')
    os.replace(tmp_path / 'stored.log', log)
    log.write_bytes(b'new line\ntrial line\n')
    with log.open('rb') as source, pytest.raises(ValueError, match='truncated'):
        copy_window(source.fileno(), opening, tmp_path / 'trial.log')


def test_proxy_access_parser_keeps_line_references_without_assigning_jobs():
    from src.ambit.isc_campaign_proxy_evidence import access_rows

    result = access_rows(b'1780990000.123 18382 127.0.0.1 TCP_DENIED/403 CONNECT www.ncei.noaa.gov:443 -\npartial')
    row, = result['rows']
    assert row['line'] == 1 and row['http_status'] == 403 and row['listener_port'] == 18382
    assert 'job' not in row
    assert result['unparsed_lines'] == [2] and not result['trailing_line_complete']
