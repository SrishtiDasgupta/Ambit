from dataclasses import replace

import pytest

from src.ambit.network_outcome_semantics import interpret_socket_return
from src.ambit.schemas.network_operation_records import CanonicalNetworkOperation as Op
from src.ambit.schemas.network_sensor_records import NetworkOperationOutcome as Outcome
from tests.ambit.test_network_process_binding import operations


@pytest.mark.parametrize('op,code,state,succeeded', [
    (Op.CONNECT, 115, 'pending', None), (Op.CONNECT, 114, 'pending', None),
    (Op.CONNECT, 4, 'unknown', None), (Op.CONNECT, 0, 'succeeded', True),
    (Op.CONNECT, 512, 'unknown', None), (Op.CONNECT, 516, 'unknown', None),
    (Op.CONNECT, 111, 'failed', False), (Op.CONNECT, 13, 'denied', False),
    (Op.RECEIVE, 11, 'not-applicable', False),
    (Op.SEND, 11, 'not-applicable', False),
])
def test_linux_errno_is_interpreted_without_host_errno_or_service_inference(op, code, state, succeeded):
    source = replace(operations()[0], operation=op, native_errno=code,
        outcome=Outcome.SUCCEEDED if code == 0 else Outcome.DENIED if code == 13 else Outcome.FAILED)
    result = interpret_socket_return(source)
    assert result.succeeded is succeeded
    assert result.connection_outcome == state
    assert result.syscall_outcome == source.outcome.value


def test_eagain_connect_is_conservatively_unknown_without_endpoint_family_claim():
    # No family-independent claim of completed connection or denial from EAGAIN.
    source = replace(operations()[0], native_errno=11, outcome=Outcome.FAILED)
    assert interpret_socket_return(source).succeeded is None
    assert interpret_socket_return(source).connection_outcome == 'unknown'
