from types import SimpleNamespace as NS

import pytest

from src.ambit.controller_qualification_network_probes import probe_plan, assess_network_probes
from src.ambit.schemas.network_sensor_records import NetworkOperation as Op, NetworkTransport


def fixture():
    plan = probe_plan(15353)
    binding = dict(controller_pid=123, execution_uid=1000, target_cgroup_id=42)
    actor = NS(pid=123, tgid=123, uid=1000, gid=1000, cgroup_id=42,
               boot_ns=150, network_namespace_inode=9)
    endpoint = NS(transport=NetworkTransport.TCP, address=b'127.0.0.1', port=15354)
    events = tuple(NS(event=NS(common=actor, local_endpoint=endpoint, remote_endpoint=None,
                              operation=op, errno=0)) for op in Op)
    query = dict(pid=123, tgid=123, uid=1000, gid=1000, cgroup_id=42,
        network_namespace_inode=9, query_boot_ns=150, response_boot_ns=160,
        query_payload=bytes.fromhex(plan['query_hex']), response_payload=bytes.fromhex(plan['response_hex']),
        server_port=15353, server_address=b'\x7f\0\0\1' + b'\0' * 12,
        socket_cookie=88, result_errno=0, record_type=1)
    response = NS(**query)
    attempt = NS(**{**query, 'record_type': 3})
    captured = NS(source_clean=True, events=events,
        dns=NS(records=(response, attempt), query_attempts=(attempt,)))
    return plan, captured, binding


def test_requires_real_socket_operation_and_exact_dns_wire_coverage():
    plan, capture, binding = fixture()
    result = assess_network_probes(plan, capture, binding=binding, gid=1000, interval=(140, 170))
    assert result['dns_responses'] == 1
    assert set(result['tcp_operations']) == {op.value for op in Op}


def test_frozen_dns_packets_parse_as_the_expected_query_and_answer():
    from src.ambit.network_dns_dynamic_capture import parse_query, parse_response
    plan = probe_plan(15353)
    query = parse_query(bytes.fromhex(plan['query_hex']))
    assert query.query_name == b'controller.ambit.test'
    response = parse_response(query, bytes.fromhex(plan['response_hex']))
    assert response.resolver_code == 0


@pytest.mark.parametrize('change', ['missing-operation', 'wrong-actor', 'wrong-port', 'wrong-query', 'loss', 'late-response', 'missing-query', 'extra-dns'])
def test_missing_or_substituted_probe_evidence_fails_closed(change):
    plan, capture, binding = fixture()
    if change == 'missing-operation': capture.events = capture.events[:-1]
    elif change == 'wrong-actor': capture.dns.records[0].pid = 999
    elif change == 'wrong-port': capture.dns.records[0].server_port = 53
    elif change == 'wrong-query': capture.dns.records[0].query_payload = b'other'
    elif change == 'loss': capture.source_clean = False
    elif change == 'late-response': capture.dns.records[0].response_boot_ns = 180
    elif change == 'extra-dns': capture.dns.records += (capture.dns.records[0],)
    else: capture.dns.query_attempts = ()
    with pytest.raises(ValueError, match='network|DNS|TCP'):
        assess_network_probes(plan, capture, binding=binding, gid=1000, interval=(140, 170))


@pytest.mark.parametrize('port', [True, 53, 65535, -1])
def test_probe_ports_must_be_unprivileged_and_leave_one_tcp_port(port):
    with pytest.raises(ValueError): probe_plan(port)
