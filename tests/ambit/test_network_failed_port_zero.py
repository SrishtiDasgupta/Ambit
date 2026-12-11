"""A rejected destination is still a real attempted send, with actual errno."""
from dataclasses import replace
import errno
from pathlib import Path
import subprocess

import pytest

from src.ambit.network_socket_operation_v03 import (
    encode_network_socket_operation_record_v03, decode_network_socket_operation_record_v03,
)
from src.ambit.network_operation_normalizer import normalize_network_operations
from src.ambit.network_connect_qualification_capture import build_network_socket_operation_stream
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from src.ambit.storage.jsonl_network_operations import encode_network_operation_record, decode_network_operation_record
from tests.ambit.test_network_socket_operation_v03 import record, ipv4
from tests.ambit.test_network_sensor_records import context
from tests.ambit.test_network_connect_qualification_capture import terminal


def failed_destination(operation=NetworkOperation.SEND):
    return record(operation=operation, transport=NetworkTransport.UDP,
        result_errno=errno.EINVAL, remote_endpoint=replace(ipv4(0), transport=NetworkTransport.UDP))


@pytest.mark.parametrize('operation', [NetworkOperation.CONNECT, NetworkOperation.SEND])
def test_failed_zero_port_attempt_survives_raw_and_canonical_replay(operation):
    value = failed_destination(operation)
    payload = encode_network_socket_operation_record_v03(value)
    assert decode_network_socket_operation_record_v03(payload) == value
    stream = build_network_socket_operation_stream(
        replace(context(), target_cgroup_id=30, started_boot_ns=1), payload, terminal())
    normalized = normalize_network_operations(run_id='failed-destination-control', artifact_id='raw', records=stream)
    item, = normalized
    assert item.operation.value == 'network.' + operation.value
    assert item.outcome.value == 'failed' and item.native_errno == errno.EINVAL
    assert item.bytes_transferred is None
    assert item.remote_endpoint.endpoint.port == 0
    assert decode_network_operation_record(encode_network_operation_record(item)) == item


@pytest.mark.parametrize('operation,role', [(NetworkOperation.SEND, 'TRANSFER'), (NetworkOperation.CONNECT, 'SHUTDOWN')])
def test_actual_native_validator_preserves_failed_zero_port_but_rejects_success(tmp_path, operation, role):
    sensor = Path(__file__).resolve().parents[2]/'src/ambit/sensors/network'
    source = (sensor/'network_connect_qualification_collector_v01.c').read_text()
    validators = 'static int zero_tail(' + source.split('static int zero_tail(', 1)[1].split('static void report_rejected_record(', 1)[0]
    payload = encode_network_socket_operation_record_v03(failed_destination(operation))
    values = ','.join(str(b) for b in payload)
    program = '''#include <assert.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_NETWORK_SOCKET_''' + role + '''_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
''' + validators + '''
int main(void) {
    const unsigned char bytes[] = {''' + values + '''};
    struct AMBIT_COLLECTOR_RECORD value;
    memcpy(&value,bytes,sizeof(value));
    assert(valid_record(&value,sizeof(value)));
    value.result_errno=0; value.has_bytes_transferred=value.operation==5U ? 1U : 0U;
    assert(valid_record(&value,sizeof(value)) == (value.operation == 3U));
    value.remote_port=1234;
    assert(valid_record(&value,sizeof(value)));
    value.result_errno=22; value.has_bytes_transferred=0;
    value.remote_address_length=3;
    assert(!valid_record(&value,sizeof(value)));
    return 0;
}
'''
    code=tmp_path/'validator.c'; code.write_text(program)
    binary=tmp_path/'validator'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pedantic',
                    '-I',str(sensor),str(code),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
