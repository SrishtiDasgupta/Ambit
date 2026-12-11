import json
from pathlib import Path

from src.ambit.isc_campaign_shell_index import call_view, read_groups
from src.ambit.isc_campaign_shell_receipts import group_receipts


def test_multiple_executor_receipts_survive_natural_shell_projection(tmp_path):
    root = Path(tmp_path) / 'shell-receipts.json'
    identity = dict(api_request_id='req', tool_call_id='call', host='login', boot_id='boot')
    calls = group_receipts([
        dict(identity, event='dispatch', tool='terminal', boot_ns=1, args={'command': 'cat results'}),
        dict(identity, event='executor', pid=20, spawn_begin_ns=2, boot_ns=4, role='foreground'),
        dict(identity, event='executor', pid=21, spawn_begin_ns=3, boot_ns=5, role='background', session_id='proc_a'),
        dict(identity, event='session-exit', session_id='proc_a', exit_code=0),
        dict(identity, event='hermes-return', tool='terminal', boot_ns=7,
             result='{"output":"finished","exit_code":0}'),
    ])
    root.write_text(json.dumps(calls))
    index, issues = read_groups(root)
    assert not issues and index['call']['status'] == 'success'
    call = call_view(calls, index['call'], 'call')
    assert call['stdout'] == 'finished' and call['returned_ns'] == 7
    assert [(row['pid'], row['begin'], row['end']) for row in call['executor_windows']] == [(20, 2, 4), (21, 3, 5)]
    assert call['transcript']['file'] == 'shell-receipts.json'


def test_duplicate_provider_call_ids_remain_unresolved(tmp_path):
    root = tmp_path / 'shell-receipts.json'
    groups = group_receipts([
        dict(api_request_id=request, tool_call_id='repeat', event='hermes-return', result={'exit_code': 0})
        for request in ('first', 'second')
    ])
    root.write_text(json.dumps(groups))
    index, issues = read_groups(root)
    assert index['repeat']['status'] == 'unresolved'
    assert len(issues) == 1 and not call_view(groups, index['repeat'], 'repeat')['executor_windows']


def test_provider_transport_retains_response_bytes_and_hash(tmp_path, monkeypatch):
    import hashlib
    import pytest

    httpx = pytest.importorskip('httpx')
    from src.ambit import isc_campaign_v4_launcher as launcher
    from src.ambit.noaa_oisst_controller import PROVIDER

    monkeypatch.setattr(launcher, 'clock', lambda: 1)
    raw = b'{"choices":[{"message":{"content":"retained"}}]}'
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=raw))
    with httpx.Client(transport=transport) as client, launcher.provider_wire(tmp_path):
        reply = client.post(f'https://{PROVIDER}/v1/chat/completions', json={'messages': []})
    folder, = tmp_path.glob('wire-*')
    witness = json.loads((folder/'response.json').read_bytes())
    assert (folder/'response').read_bytes() == reply.content == raw
    assert witness['sha256'] == hashlib.sha256(raw).hexdigest() and witness['status'] == 200


def test_background_outcome_requires_every_final_status(tmp_path):
    ident = dict(tool_call_id='call', api_request_id='req')
    groups = tmp_path/'receipts.json'
    for launch, finals, expected in (
        (0, [0, 0], 'success'), (0, [0, 17], 'failed'), (3, [0, 0], 'failed'),
        (0, [0, None], 'unresolved'), (1, [17, None], 'unresolved'),
    ):
        records = [dict(ident, event='hermes-return', tool='terminal',
                        args={'background': True}, result={'session_id':'b','pid':12,'exit_code':launch})]
        for sid,pid,code in zip(('a','b'),(11,12),finals):
            records.append(dict(ident,event='executor',role='background',pid=pid,session_id=sid))
            if code is not None:
                records.append(dict(ident,event='session-exit',session_id=sid,exit_code=code))
        groups.write_text(json.dumps(group_receipts(records)))
        assert read_groups(groups)[0]['call']['status'] == expected


def test_unidentified_second_background_spawn_is_unknown(tmp_path):
    identity = dict(api_request_id='req', tool_call_id='call')
    records = [
        dict(identity, event='executor', role='background', pid=10),
        dict(identity, event='executor', role='background', pid=11),
        dict(identity, event='hermes-return', tool='terminal',
             result=dict(pid=11, session_id='proc_b', exit_code=0)),
        dict(identity, event='session-exit', session_id='proc_b', exit_code=0),
    ]
    path = tmp_path/'receipts.json'
    path.write_text(json.dumps(group_receipts(records)))
    calls, issues = read_groups(path)
    assert calls['call']['status'] == 'unresolved'
    assert issues
