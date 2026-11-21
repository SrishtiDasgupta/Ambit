"""Disconnect semantics, explicit wire admission and actual C state transitions."""
from dataclasses import replace
import errno
import json
from pathlib import Path
import struct
import subprocess

import pytest

from src.ambit.network_socket_disconnect_v01 import (
    NetworkSocketDisconnectRecordV01, decode_network_socket_record,
    decode_network_socket_disconnect_record_v01, encode_network_socket_disconnect_record_v01,
)
from src.ambit.network_socket_operation_v03 import (
    NetworkSocketOperationV03ValidationError, decode_network_socket_operation_record_v03,
    encode_network_socket_operation_record_v03,
)
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from src.ambit.storage.jsonl_network_sensor_records import (
    encode_network_sensor_record, decode_network_sensor_record,
)
from tests.ambit.test_network_socket_operation_v03 import record, ipv4


def disconnect(**changes):
    fields = record().__dict__.copy()
    fields.update(operation=NetworkOperation.DISCONNECT, remote_endpoint=None,
                  local_endpoint=replace(ipv4(12345), transport=NetworkTransport.UDP),
                  transport=NetworkTransport.UDP)
    fields.update(changes)
    return NetworkSocketDisconnectRecordV01(**fields)


@pytest.mark.parametrize('code,outcome', [(0, 'succeeded'), (errno.EACCES, 'denied'), (errno.EINVAL, 'failed')])
def test_disconnect_preserves_outcome_socket_identity_transport_and_no_peer(code, outcome):
    value = disconnect(result_errno=code)
    payload = encode_network_socket_disconnect_record_v01(value)
    assert len(payload) == 352
    assert struct.unpack_from('<HHI', payload) == (3, 2, 352)
    assert decode_network_socket_disconnect_record_v01(payload) == value
    assert decode_network_socket_record(payload) == value
    with pytest.raises(NetworkSocketOperationV03ValidationError):
        decode_network_socket_operation_record_v03(payload)
    event = value.to_network_socket_event(sensor_instance_id='network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', sequence=1)
    assert event.operation.value == 'disconnect' and event.outcome.value == outcome
    assert event.errno == code and event.socket_cookie == value.socket_cookie
    assert event.remote_endpoint is None and event.bytes_transferred is None
    assert event.transport is NetworkTransport.UDP
    assert event.schema_version == 'ambit.network-sensor/v0.3'
    encoded = encode_network_sensor_record(event)
    assert json.loads(encoded)['schema_version'] == 'ambit.network-sensor-jsonl/v0.3'
    assert decode_network_sensor_record(encoded) == event
    forged = json.loads(encoded); forged['schema_version'] = 'ambit.network-sensor-jsonl/v0.2'
    with pytest.raises(ValueError):
        decode_network_sensor_record((json.dumps(forged, sort_keys=True, separators=(',', ':')) + '\n').encode())


def test_old_connect_bytes_and_json_remain_on_the_old_version():
    value = record()
    payload = encode_network_socket_operation_record_v03(value)
    assert struct.unpack_from('<HHI', payload) == (3, 1, 352)
    assert decode_network_socket_record(payload) == value
    with pytest.raises(ValueError):
        decode_network_socket_disconnect_record_v01(payload)
    event = value.to_network_socket_event(sensor_instance_id='network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', sequence=1)
    assert 'transport' not in json.loads(encode_network_sensor_record(event))['payload']
    assert json.loads(encode_network_sensor_record(event))['schema_version'] == 'ambit.network-sensor-jsonl/v0.2'


@pytest.mark.parametrize('changes', [dict(remote_endpoint=ipv4(42)), dict(bytes_transferred=0), dict(operation=NetworkOperation.CONNECT)])
def test_disconnect_cannot_claim_a_target_peer_transfer_or_connect(changes):
    with pytest.raises(ValueError):
        disconnect(**changes)


def test_wire_subtype_and_operation_cannot_disagree():
    payload = bytearray(encode_network_socket_disconnect_record_v01(disconnect()))
    struct.pack_into('<H', payload, 88, 3)  # operation is at the fixed ABI offset
    with pytest.raises(ValueError):
        decode_network_socket_record(bytes(payload))


def test_native_validator_accepts_disconnect_only_in_its_versioned_subtype(tmp_path):
    sensor = Path(__file__).resolve().parents[2] / 'src/ambit/sensors/network'
    source = (sensor / 'network_connect_qualification_collector_v01.c').read_text()
    validators = 'static int zero_tail(' + source.split('static int zero_tail(', 1)[1].split('static void report_rejected_record(', 1)[0]
    program = '''#include <stddef.h>
#include <assert.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
''' + validators + '''
int main(void) {
 struct AMBIT_COLLECTOR_RECORD r={0};
 r.abi_version=3; r.record_type=2; r.record_size=sizeof(r);
 r.entry_boot_ns=10; r.exit_boot_ns=20; r.cgroup_id=30;
 r.network_namespace_inode=40; r.pid=100; r.tgid=100;
 r.socket_fd=3; r.socket_cookie=50; r.comm_length=1; r.comm[0]='x';
 r.operation=8; r.transport_protocol=17;
 assert(valid_record(&r,sizeof(r)));
 r.result_errno=13; assert(valid_record(&r,sizeof(r)));
 r.record_type=1; assert(!valid_record(&r,sizeof(r)));
 r.record_type=2; r.operation=3; assert(!valid_record(&r,sizeof(r)));
 r.operation=8; r.remote_address_family=2; r.remote_endpoint_kind=1;
 r.remote_address_length=4; r.remote_port=53; r.remote_address[0]=127;
 assert(!valid_record(&r,sizeof(r)));
 return 0;
}
'''
    path = tmp_path / 'validator.c'; path.write_text(program)
    binary = tmp_path / 'validator'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic', '-I', str(sensor), str(path), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)


@pytest.mark.parametrize('zero_extended', [0, 1])
def test_actual_c_connect_handlers_retire_peer_state_and_preserve_failures(tmp_path, zero_extended):
    from tests.ambit.test_network_socket_endpoint_replacement import function
    sensor = Path(__file__).resolve().parents[2] / 'src/ambit/sensors/network'
    source = (sensor / 'network_socket_listen_accept_v03.bpf.c').read_text()
    transfer = (sensor / 'network_socket_transfer_v03.bpf.c').read_text()
    producer_types = ''.join(
        f'struct {name} {{' + source.split(f'struct {name} {{', 1)[1].split('};', 1)[0] + '};\n'
        for name in ('endpoint_v03', 'connected_key_v03')
    )
    (tmp_path / 'production_endpoint_types.h').write_text(producer_types)
    helpers = '\n'.join(function(source, name) for name in (
        'endpoint_from_user', 'endpoint_from_kernel_address', 'connect_address_from_user',
        'connect_address_from_kernel', 'update_connected_peer'))
    (tmp_path / 'production_connect_functions.h').write_text(helpers)
    def handler(token):
        start = transfer.index(token)
        end = transfer.index('{', start) + 1
        depth = 1
        while depth:
            depth += (transfer[end] == '{') - (transfer[end] == '}')
            end += 1
        return transfer[start:end]
    (tmp_path / 'production_transfer_handlers.h').write_text('\n'.join(handler(token) for token in (
        'int on_enter_connect_for_transfer_v03(', 'int BPF_PROG(on_security_connect_for_transfer_v03,',
        'int on_exit_connect_for_transfer_v03(')))
    fixture = Path(__file__).parent / 'native/network_disconnect_state.c'
    binary = tmp_path / 'state'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    f'-DMAP_ERROR_ZERO_EXTENDED={zero_extended}',
                    '-I', str(tmp_path), '-I', str(sensor), str(fixture), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)


@pytest.mark.parametrize('code,outcome', [(0, 'succeeded'), (errno.EINVAL, 'failed'), (errno.EACCES, 'denied')])
def test_disconnect_survives_stream_finalization_and_canonical_normalization(code, outcome):
    from src.ambit.network_connect_qualification_capture import (
        build_network_socket_operation_stream, build_network_socket_operation_v03_stream,
    )
    from src.ambit.network_operation_normalizer import normalize_network_operations
    from src.ambit.storage.jsonl_network_operations import encode_network_operation_record, decode_network_operation_record
    from tests.ambit.test_network_sensor_records import context
    from tests.ambit.test_network_connect_qualification_capture import terminal
    ctx = replace(context(), target_cgroup_id=30, started_boot_ns=1)
    payload = encode_network_socket_disconnect_record_v01(disconnect(result_errno=code))
    stream = build_network_socket_operation_stream(ctx, payload, terminal())
    with pytest.raises(ValueError):
        build_network_socket_operation_v03_stream(ctx, payload, terminal())
    normalized = normalize_network_operations(run_id='disconnect-regression', artifact_id='network-jsonl', records=stream)
    assert len(normalized) == 1
    value = normalized[0]
    assert value.operation.value == 'network.disconnect' and value.outcome.value == outcome
    assert value.native_errno == code and value.remote_endpoint is None
    assert value.transport is NetworkTransport.UDP
    assert value.envelope.producer_version == '0.2'
    encoded = encode_network_operation_record(value)
    assert decode_network_operation_record(encoded) == value
    forged = json.loads(encoded); forged['envelope']['producer_version'] = '0.1'
    with pytest.raises(ValueError):
        decode_network_operation_record((json.dumps(forged, sort_keys=True, separators=(',', ':')) + '\n').encode())
