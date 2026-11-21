"""Exercise the actual native validator with the DNS connect record shape."""
from dataclasses import replace
from pathlib import Path
import subprocess

from src.ambit.network_socket_operation_v03 import (
    decode_network_socket_operation_record_v03,
    encode_network_socket_operation_record_v03,
)
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from tests.ambit.test_network_socket_operation_v03 import ipv4, record


def test_native_udp_connect_accepts_absent_local_and_rejects_malformed_peer(tmp_path: Path) -> None:
    sensor = Path(__file__).resolve().parents[2] / "src/ambit/sensors/network"
    source = (sensor / "network_connect_qualification_collector_v01.c").read_text()
    validators = source.split("static int zero_tail(", 1)[1].split("static void report_rejected_record(", 1)[0]
    program = r'''
#include <stddef.h>
#include <assert.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
''' + "static int zero_tail(" + validators + r'''
int main(void) {
    struct AMBIT_COLLECTOR_RECORD r = {0};
    r.abi_version = 3; r.record_type = 1; r.record_size = sizeof(r);
    r.entry_boot_ns = 10; r.exit_boot_ns = 20;
    r.cgroup_id = 30; r.network_namespace_inode = 40;
    r.pid = 100; r.tgid = 100; r.socket_fd = 3; r.socket_cookie = 50;
    r.comm_length = 1; r.comm[0] = 'x';
    r.operation = 3; r.transport_protocol = 17;
    r.remote_address_family = 2; r.remote_endpoint_kind = 1;
    r.remote_port = 53; r.remote_address_length = 4; r.remote_address[0] = 127;
    assert(valid_record(&r, sizeof(r))); /* UDP peer selected before local capture. */
    r.result_errno = 111;
    assert(valid_record(&r, sizeof(r))); /* Failed attempt is still an observation. */
    r.remote_address[4] = 1;
    assert(!valid_record(&r, sizeof(r))); /* Nonzero padding is corrupt. */
    r.remote_address[4] = 0; r.remote_address[0] = 0;
    assert(!valid_record(&r, sizeof(r))); /* An unspecified address is not a peer. */
    r.remote_address[0] = 127; r.remote_port = 0;
    assert(valid_record(&r, sizeof(r))); /* Preserve a failed attempt to port zero. */
    r.result_errno = 0;
    assert(!valid_record(&r, sizeof(r)));
    r.remote_port = 53; r.socket_cookie = 0;
    assert(!valid_record(&r, sizeof(r)));
    return 0;
}
'''
    path, binary = tmp_path / "validator.c", tmp_path / "validator"
    path.write_text(program)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-I", str(sensor), str(path), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)


def test_udp_connect_round_trip_keeps_missing_local_and_exact_peer() -> None:
    peer = replace(ipv4(53), transport=NetworkTransport.UDP)
    value = record(operation=NetworkOperation.CONNECT, transport=NetworkTransport.UDP,
                   local_endpoint=None, remote_endpoint=peer)
    decoded = decode_network_socket_operation_record_v03(encode_network_socket_operation_record_v03(value))
    assert decoded == value
    assert decoded.local_endpoint is None
    assert decoded.remote_endpoint == peer
