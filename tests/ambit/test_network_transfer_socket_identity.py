"""Exercise peer lookup and callback accounting without a live kernel."""
from pathlib import Path
import shutil
import struct
import subprocess

import pytest

from src.ambit.network_socket_record_decoder import decode_network_socket_record
from tests.ambit.test_network_socket_endpoint_replacement import SENSOR, function


def compile_and_run(tmp_path: Path, source: str) -> None:
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    unit = tmp_path / 'test.c'
    unit.write_text(source)
    executable = tmp_path / 'test'
    subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    str(unit), '-o', str(executable)], check=True)
    subprocess.run([str(executable)], check=True)


def test_reused_descriptor_cannot_restore_the_previous_socket_peer(tmp_path):
    producer = (SENSOR / 'network_socket_listen_accept_v03.bpf.c').read_text()
    assert 'restore_connected_peer(pending, &detail)' in function(producer, 'remember_detail')
    assert 'bpf_map_lookup_elem' not in function(producer, 'emit').split('count->exits_observed++', 1)[1].split(
        'if (pending->operation == OP_ACCEPT_V03) {', 1)[0]
    key = producer.split('struct connected_key_v03 {', 1)[1].split('};', 1)[0]
    compile_and_run(tmp_path, r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#undef __always_inline
#define __always_inline inline
typedef uint64_t ambit_netop3_u64;
struct connected_key_v03 {''' + key + r'''};
struct detail_v03 { uint64_t socket_cookie, network_namespace_inode; };
struct endpoint_v03 { unsigned family; };
struct pending_v03 { struct endpoint_v03 remote; };
static int ambit_netop3_lifecycle_connected;
static struct endpoint_v03 unix_peer = {1};
static void *bpf_map_lookup_elem(int *map, const struct connected_key_v03 *key) {
    assert(map == &ambit_netop3_lifecycle_connected);
    return key->socket_cookie == 17 && key->network_namespace_inode == 25 ? &unix_peer : 0;
}
''' + function(producer, 'restore_connected_peer') + r'''
int main(void) {
    struct pending_v03 pending = {0};
    struct detail_v03 detail = {17, 25};
    restore_connected_peer(&pending, &detail);
    assert(pending.remote.family == 1);
    pending.remote.family = 0;
    detail.socket_cookie = 18;
    restore_connected_peer(&pending, &detail);
    assert(pending.remote.family == 0);
    detail.socket_cookie = 17;
    detail.network_namespace_inode = 26;
    restore_connected_peer(&pending, &detail);
    assert(pending.remote.family == 0);
    return 0;
}
''')


def test_callback_counts_rejected_receive_even_when_poll_fails(tmp_path):
    collector = (SENSOR / 'network_connect_qualification_collector_v01.c').read_text()
    callback = 'static int receive_record(' + collector.split('static int receive_record(', 1)[1].split(
        'static int map_fd(', 1)[0]
    compile_and_run(tmp_path, r'''
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
struct output_state {
    int descriptor;
    uint64_t records_written, abi_records_rejected, write_failures, records_received;
};
struct test_record { int valid; };
#define AMBIT_COLLECTOR_RECORD test_record
static int valid_record(const struct test_record *record, size_t size) {
    return size == sizeof(*record) && record->valid;
}
static void report_rejected_record(const struct test_record *record, size_t size) {
    assert(!record->valid && size == sizeof(*record));
}
static int write_all(int fd, const void *data, size_t size) {
    assert(fd == 1 && data && size == sizeof(struct test_record));
    return 0;
}
''' + callback + r'''
int main(void) {
    struct output_state output = {.descriptor = 1};
    struct test_record good = {1}, bad = {0};
    assert(receive_record(&output, &good, sizeof(good)) == 0);
    assert(receive_record(&output, &bad, sizeof(bad)) < 0);
    assert(output.records_received == 2);
    assert(output.records_written == 1 && output.abi_records_rejected == 1);
    return 0;
}
''')


def test_failed_udp_receive_cannot_carry_a_unix_peer():
    # Shape of the retained block-five record, with synthetic host identifiers.
    linux_eagain = 11
    wire = bytearray(352)
    struct.pack_into('<HHIQQQQIIIIIIiIQQ', wire, 0, 3, 1, 352, 1, 2, 3, 4,
                     0, 0, 5, 5, 7, 7, 11, linux_eagain, 13, 0)
    struct.pack_into('<12H', wire, 88, 6, 17, 2, 1, 42801, 4, 1, 4, 0, 0, 0, 1)
    wire[328] = ord('x')
    with pytest.raises(ValueError):
        decode_network_socket_record(bytes(wire))
    wire[100:104] = b'\0' * 4
    record = decode_network_socket_record(bytes(wire))
    assert record.result_errno == linux_eagain
    assert record.remote_endpoint is None and record.bytes_transferred is None
