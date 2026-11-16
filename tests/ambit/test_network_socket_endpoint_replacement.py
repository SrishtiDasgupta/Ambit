"""Execute production endpoint construction against reused/dirty memory.

Kernel memory-read helpers are modeled here; BPF verifier and live attachment
still require native qualification. The production ABI validator stays strict.
"""
from pathlib import Path
import re
import shutil
import subprocess

import pytest


SENSOR = Path(__file__).resolve().parents[2] / 'src/ambit/sensors/network'


def function(source, name):
    start = re.search(r'static __always_inline (?:int|void|ambit_netop3_u32) ' + name + r'\(', source)
    assert start, name
    opening = source.index('{', start.start())
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start.start():end].replace('#pragma unroll', '')


def test_replacing_kernel_unix_endpoint_cannot_retain_previous_address_bytes(tmp_path):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    producer = (SENSOR/'network_socket_listen_accept_v03.bpf.c').read_text()
    # Both receive APIs must reach the exercised helper; testing an unused
    # helper alone would miss the original recvfrom/recvmsg integration bug.
    emit = function(producer, 'emit')
    assert emit.count('receive_without_peer_name(') == 2
    assert 'pending->remote.kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03' not in emit
    endpoint = producer.split('struct endpoint_v03 {',1)[1].split('};',1)[0]
    collector = (SENSOR/'network_connect_qualification_collector_v01.c').read_text()
    validator = 'static int zero_tail(' + collector.split('static int zero_tail(',1)[1].split('static void report_rejected_record(',1)[0]
    reporter = 'static void report_rejected_record(' + collector.split('static void report_rejected_record(',1)[1].split('static int receive_record(',1)[0]
    program = r'''
#include <stddef.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
#undef __always_inline
#define __always_inline inline
#define AF_UNIX_V03 1U
#define UNIX_STREAM_V03 1U
#define UNIX_DGRAM_V03 2U
#define AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
#define AMBIT_COLLECTOR_NAME "endpoint-regression"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
struct endpoint_v03 {
''' + endpoint + r'''};
struct sock { struct { unsigned short skc_family; } __sk_common; };
struct unix_address { unsigned int len; unsigned char name[128]; };
struct unix_sock { struct sock sk; struct sock *peer; struct unix_address *addr; };
struct sockaddr_scratch_v03 { unsigned char raw[128]; };
static struct sockaddr_scratch_v03 scratch;
static int ambit_netop3_lifecycle_scratch;
static void *bpf_map_lookup_elem(const void *map, const void *key) {
    (void)map; (void)key; return &scratch;
}
static int bpf_probe_read_kernel(void *dst, unsigned long size, const void *src) {
    if (src == NULL) return -1;
    memcpy(dst,src,size); return 0;
}
static long bpf_probe_read_kernel_str(void *dst, unsigned long size, const void *src) {
    unsigned long i;
    for (i=0; i<size; i++) {
        ((unsigned char *)dst)[i]=((const unsigned char *)src)[i];
        if (((unsigned char *)dst)[i]==0) return (long)i+1;
    }
    ((unsigned char *)dst)[size-1]=0;
    return (long)size;
}
''' + function(producer, 'unnamed_unix_endpoint') + '\n' + function(producer, 'receive_without_peer_name') + '\n' + function(producer, 'endpoint_from_kernel_unix_peer') + '\n' + validator + reporter + r'''
static void canonical(struct endpoint_v03 *endpoint) {
    assert(valid_v03_endpoint(endpoint->family,endpoint->kind,endpoint->port,
        endpoint->length,endpoint->address,1,0,0,0));
}
int main(void) {
    struct endpoint_v03 endpoint, saved;
    struct unix_sock self={0}, peer={0};
    struct unix_address address={0};
    struct AMBIT_COLLECTOR_RECORD record={0};
    self.sk.__sk_common.skc_family=1;
    self.peer=&peer.sk;
    memset(&endpoint,0xa5,sizeof(endpoint));
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==0);
    assert(endpoint.family==1 && endpoint.kind==4 && endpoint.length==0);
    canonical(&endpoint);
    peer.addr=&address; address.len=2;
    memset(&scratch,0xa5,sizeof(scratch));
    memset(&endpoint,0xa5,sizeof(endpoint));
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==0);
    assert(endpoint.kind==4 && endpoint.length==0); canonical(&endpoint);
    address.len=5; address.name[2]=0; address.name[3]='a'; address.name[4]='b';
    memset(&endpoint,0xa5,sizeof(endpoint));
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==0);
    assert(endpoint.kind==3 && endpoint.length==3 && endpoint.address[1]=='a'); canonical(&endpoint);
    address.len=9; memcpy(address.name+2,"/short",7);
    memset(&endpoint,0xa5,sizeof(endpoint));
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==0);
    assert(endpoint.kind==2 && endpoint.length==6); canonical(&endpoint);
    address.len=128; memset(address.name+2,'a',126); address.name[2]='/';
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==0);
    assert((endpoint.kind & AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03)!=0);
    assert(endpoint.length==107); canonical(&endpoint); /* full buffer cannot prove complete name */
    address.len=9; memcpy(address.name+2,"/short",7);
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==0);
    saved=endpoint;
    assert(receive_without_peer_name(&endpoint,1,0)==0);
    assert(memcmp(&endpoint,&saved,sizeof(endpoint))==0); /* no new address, keep verified peer */
    assert(receive_without_peer_name(&endpoint,6,0)==0);
    assert(memcmp(&endpoint,&saved,sizeof(endpoint))==0); /* never manufacture Unix for TCP */
    assert(receive_without_peer_name(&endpoint,6,2)==-1);
    assert(memcmp(&endpoint,&saved,sizeof(endpoint))==0);
    assert(receive_without_peer_name(&endpoint,1,1)==-1);
    assert(receive_without_peer_name(&endpoint,1,2)==0);
    assert(endpoint.kind==4 && endpoint.length==0); canonical(&endpoint);
    self.peer=NULL;
    assert(endpoint_from_kernel_unix_peer(&endpoint,&self.sk)==-1); /* read failure is not unnamed */
    record.abi_version=3; record.record_type=1; record.record_size=sizeof(record);
    record.entry_boot_ns=10; record.exit_boot_ns=20; record.cgroup_id=30;
    record.network_namespace_inode=40; record.pid=100; record.tgid=100;
    record.socket_fd=3; record.socket_cookie=50; record.comm_length=1; record.comm[0]='x';
    record.operation=6; record.transport_protocol=1; record.has_bytes_transferred=1; record.bytes_transferred=1;
    record.remote_address_family=1; record.remote_endpoint_kind=4;
    assert(valid_record(&record,sizeof(record)));
    record.remote_address_length=20; record.remote_address[0]='x';
    assert(!valid_record(&record,sizeof(record))); /* retained net-001 malformed shape stays invalid */
    report_rejected_record(&record,sizeof(record));
    return 0;
}
'''
    unit,binary = tmp_path/'endpoint.c',tmp_path/'endpoint'
    unit.write_text(program)
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',
                    '-I',str(SENSOR),str(unit),'-o',str(binary)],check=True)
    result = subprocess.run([str(binary)],check=True,capture_output=True)
    rejected = re.search(rb'rejected_record_hex=([0-9a-f]+)', result.stderr)
    assert rejected and len(bytes.fromhex(rejected[1].decode())) == 352
