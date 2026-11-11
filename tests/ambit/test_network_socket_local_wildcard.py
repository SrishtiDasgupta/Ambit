"""Execute the actual native ABI validator for local wildcard bindings."""
from pathlib import Path
import subprocess

import pytest

from src.ambit.network_socket_operation_v03 import (
    decode_network_socket_operation_record_v03,
    encode_network_socket_operation_record_v03,
)


def test_native_validator_distinguishes_local_wildcard_from_remote_peer(tmp_path: Path) -> None:
    sensor = Path(__file__).resolve().parents[2] / 'src/ambit/sensors/network'
    source = (sensor / 'network_connect_qualification_collector_v01.c').read_text()
    validators = source.split('static int zero_tail(', 1)[1].split('static void report_rejected_record(', 1)[0]
    program = r'''
#include <stddef.h>
#include <assert.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
''' + 'static int zero_tail(' + validators + r'''
int main(void) {
    struct AMBIT_COLLECTOR_RECORD r = {0};
    r.abi_version = 3; r.record_type = 1; r.record_size = sizeof(r);
    r.entry_boot_ns = 10; r.exit_boot_ns = 20;
    r.cgroup_id = 30; r.network_namespace_inode = 40;
    r.pid = 100; r.tgid = 100; r.socket_fd = 3; r.socket_cookie = 50;
    r.comm_length = 1; r.comm[0] = 'x';
    for (unsigned int family = 2; family <= 10; family += 8) {
        for (unsigned int protocol = 6; protocol <= 17; protocol += 11) {
            r.operation = 6; r.transport_protocol = protocol;
            r.has_bytes_transferred = 1; r.bytes_transferred = 48;
            r.local_address_family = family; r.local_endpoint_kind = 1;
            r.local_port = 55569; r.local_address_length = family == 2 ? 4 : 16;
            r.remote_address_family = family; r.remote_endpoint_kind = 1;
            r.remote_port = 15353; r.remote_address_length = r.local_address_length;
            r.remote_address[0] = 1;
            assert(valid_record(&r, sizeof(r)));
            r.remote_address[0] = 0;
            assert(!valid_record(&r, sizeof(r))); /* wildcard is not a peer */
            r.remote_address[0] = 1;
            r.local_address[r.local_address_length] = 1;
            assert(!valid_record(&r, sizeof(r))); /* padding remains strict */
            r.local_address[r.local_address_length] = 0;
            r.local_port = 0;
            assert(!valid_record(&r, sizeof(r))); /* transfer needs bound port */
            r.operation = 1; r.has_bytes_transferred = 0; r.bytes_transferred = 0;
            r.remote_address_family = 0; r.remote_endpoint_kind = 0;
            r.remote_port = 0; r.remote_address_length = 0; r.remote_address[0] = 0;
            assert(valid_record(&r, sizeof(r))); /* bind wildcard, ephemeral port */
        }
    }
    return 0;
}
'''
    path = tmp_path / 'validator.c'
    path.write_text(program)
    binary = tmp_path / 'validator'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    '-I', str(sensor), str(path), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)


@pytest.mark.parametrize('family,address', [(2, b'0.0.0.0'), (10, b'::')])
def test_local_wildcard_survives_python_codec(family, address):
    from dataclasses import replace
    from tests.ambit.test_network_socket_operation_v03 import record, ipv4
    from src.ambit.schemas.network_sensor_records import NetworkAddressFamily, NetworkOperation
    endpoint = replace(ipv4(55569), family=NetworkAddressFamily.IPV4 if family == 2 else NetworkAddressFamily.IPV6,
                       address=address)
    peer = replace(endpoint, address=b'127.0.0.1' if family == 2 else b'::1', port=15353)
    value = record(operation=NetworkOperation.RECEIVE, local_endpoint=endpoint,
                   remote_endpoint=peer, bytes_transferred=48)
    assert decode_network_socket_operation_record_v03(encode_network_socket_operation_record_v03(value)) == value
