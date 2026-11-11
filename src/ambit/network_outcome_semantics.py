"""Interpret Linux socket returns without changing immutable native observations.

The syscall return and the completion of a connection are different evidence.
These errno values belong to the admitted Linux ABI, never the replay host OS.
No later event is joined here and no application/service outcome is inferred.
"""
from __future__ import annotations

from dataclasses import dataclass

from .schemas.network_operation_records import CanonicalNetworkOperation, NetworkSocketOperationRecord
from .schemas.network_sensor_records import NetworkOperationOutcome

VERSION = 'linux-socket-return/v0.1'


@dataclass(frozen=True)
class SocketReturnInterpretation:
    syscall_outcome: str
    connection_outcome: str
    succeeded: bool | None


def interpret_socket_return(operation: NetworkSocketOperationRecord) -> SocketReturnInterpretation:
    """Keep pending/interrupted connects unknown for authority measurement.

    Other operations retain per-call success/failure, including EAGAIN for a
    transfer that moved no bytes. That is not evidence of scheduler denial.
    EAGAIN connect is conservative across Unix and Internet socket families.
    """
    if not isinstance(operation, NetworkSocketOperationRecord):
        raise ValueError('socket return interpretation requires a socket operation')
    outcome = operation.outcome.value
    succeeded = operation.outcome is NetworkOperationOutcome.SUCCEEDED
    connection = 'not-applicable'
    if operation.operation is CanonicalNetworkOperation.CONNECT:
        if operation.native_errno in (114, 115):  # EALREADY, EINPROGRESS
            connection, succeeded = 'pending', None
        elif operation.native_errno in (4, 11, 512, 513, 514, 516):
            # EINTR, EAGAIN, and Linux internal syscall-restart returns.
            connection, succeeded = 'unknown', None
        else:
            connection = outcome
    return SocketReturnInterpretation(outcome, connection, succeeded)
