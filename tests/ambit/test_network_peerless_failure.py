"""Failed socket calls survive without an invented destination or success."""
from dataclasses import replace
import errno
import json
from pathlib import Path
import struct
import subprocess
import sys

import pytest

from src.ambit.network_socket_peerless_failure_v01 import (
    NetworkSocketPeerlessFailureRecordV01, encode_network_socket_peerless_failure_record_v01,
)
from src.ambit.network_socket_record_decoder import decode_network_socket_record
from src.ambit.network_socket_operation_v03 import decode_network_socket_operation_record_v03
from src.ambit.network_socket_disconnect_v01 import decode_network_socket_disconnect_record_v01
from src.ambit.network_connect_qualification_capture import build_network_socket_operation_stream
from src.ambit.network_operation_normalizer import normalize_network_operations
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record, decode_network_sensor_record
from src.ambit.storage.jsonl_network_operations import encode_network_operation_record, decode_network_operation_record
from tests.ambit.test_network_socket_operation_v03 import record, ipv4
from tests.ambit.test_network_sensor_records import context
from tests.ambit.test_network_connect_qualification_capture import terminal


def failure(**changes):
    fields=record().__dict__.copy()
    fields.update(operation=NetworkOperation.SEND, transport=NetworkTransport.UDP,
                  result_errno=errno.EDESTADDRREQ, remote_endpoint=None)
    fields.update(changes)
    return NetworkSocketPeerlessFailureRecordV01(**fields)


@pytest.mark.parametrize('operation', [NetworkOperation.SEND, NetworkOperation.SHUTDOWN])
@pytest.mark.parametrize('code,outcome', [(errno.EDESTADDRREQ,'failed'), (errno.ENOTCONN,'failed'), (errno.EACCES,'denied')])
def test_failure_preserves_actor_socket_transport_errno_and_missing_destination(operation,code,outcome):
    value=failure(operation=operation,result_errno=code)
    raw=encode_network_socket_peerless_failure_record_v01(value)
    assert len(raw)==352 and struct.unpack_from('<HHI',raw)==(3,3,352)
    assert decode_network_socket_record(raw)==value
    for legacy in (decode_network_socket_operation_record_v03,decode_network_socket_disconnect_record_v01):
        with pytest.raises(ValueError): legacy(raw)
    event=value.to_network_socket_event(sensor_instance_id='network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',sequence=1)
    assert event.outcome.value==outcome and event.errno==code
    assert event.remote_endpoint is None and event.bytes_transferred is None
    assert event.transport is NetworkTransport.UDP and event.socket_cookie==value.socket_cookie
    encoded=encode_network_sensor_record(event)
    assert json.loads(encoded)['schema_version']=='ambit.network-sensor-jsonl/v0.4'
    assert decode_network_sensor_record(encoded)==event
    forged=json.loads(encoded);forged['schema_version']='ambit.network-sensor-jsonl/v0.3'
    with pytest.raises(ValueError): decode_network_sensor_record((json.dumps(forged)+'\n').encode())
    stream=build_network_socket_operation_stream(replace(context(),target_cgroup_id=30,started_boot_ns=1),raw,terminal())
    item,=normalize_network_operations(run_id='peerless-failure',artifact_id='raw',records=stream)
    assert item.envelope.producer_version=='0.3'
    assert item.operation.value=='network.'+operation.value and item.outcome.value==outcome
    assert item.remote_endpoint is None and item.native_errno==code and item.bytes_transferred is None
    assert item.transport is NetworkTransport.UDP
    serialized=encode_network_operation_record(item)
    assert decode_network_operation_record(serialized)==item
    for version in ('0.1','0.2'):
        forged=json.loads(serialized);forged['envelope']['producer_version']=version
        with pytest.raises(ValueError): decode_network_operation_record((json.dumps(forged)+'\n').encode())


@pytest.mark.parametrize('changes', [dict(result_errno=0),dict(bytes_transferred=0),
    dict(remote_endpoint=ipv4(1234)),dict(operation=NetworkOperation.CONNECT),dict(operation=NetworkOperation.RECEIVE)])
def test_peerless_failure_cannot_claim_success_bytes_peer_or_an_unadmitted_operation(changes):
    with pytest.raises(ValueError): failure(**changes)


@pytest.mark.parametrize('operation,role',[(NetworkOperation.SEND,'TRANSFER'),(NetworkOperation.SHUTDOWN,'SHUTDOWN')])
def test_native_validator_accepts_only_the_explicit_failed_peerless_subtype(tmp_path,operation,role):
    sensor=Path(__file__).resolve().parents[2]/'src/ambit/sensors/network'
    source=(sensor/'network_connect_qualification_collector_v01.c').read_text()
    validators='static int zero_tail('+source.split('static int zero_tail(',1)[1].split('static void report_rejected_record(',1)[0]
    raw=encode_network_socket_peerless_failure_record_v01(failure(operation=operation))
    code='''#include <assert.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_NETWORK_SOCKET_'''+role+'''_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
'''+validators+'''
int main(void) {
 const unsigned char bytes[]={'''+','.join(map(str,raw))+'''};
 struct AMBIT_COLLECTOR_RECORD r;
 memcpy(&r,bytes,sizeof(r));assert(valid_record(&r,sizeof(r)));
 r.record_type=1;assert(!valid_record(&r,sizeof(r)));
 r.record_type=2;assert(!valid_record(&r,sizeof(r)));
 r.record_type=3;r.result_errno=0;r.has_bytes_transferred=1;assert(!valid_record(&r,sizeof(r)));
 r.result_errno=89;r.has_bytes_transferred=0;r.remote_address[0]=127;assert(!valid_record(&r,sizeof(r)));
 return 0;
}
'''
    path=tmp_path/'validator.c';path.write_text(code);binary=tmp_path/'validator'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pedantic','-I',str(sensor),str(path),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)


def test_complete_archive_contains_the_generic_dispatcher_and_failure_codec(tmp_path):
    from src.ambit.production_seven_channel_zipapp import build_production_seven_channel_zipapp_v01
    archive=tmp_path/'runtime.pyz'
    build_production_seven_channel_zipapp_v01(Path(__file__).resolve().parents[2],archive)
    raw=encode_network_socket_peerless_failure_record_v01(failure())
    result=subprocess.run([sys.executable,'-I','-S','-c',
        "import sys;sys.path.insert(0,sys.argv[1]);from src.ambit.network_socket_record_decoder import decode_network_socket_record;v=decode_network_socket_record(bytes.fromhex(sys.argv[2]));assert v.remote_endpoint is None and v.result_errno==int(sys.argv[3])",
        str(archive),raw.hex(),str(failure().result_errno)],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr


def test_actual_producer_preserves_only_failed_peerless_calls(tmp_path):
    from tests.ambit.test_network_socket_endpoint_replacement import function
    sensor=Path(__file__).resolve().parents[2]/'src/ambit/sensors/network'
    source=(sensor/'network_socket_listen_accept_v03.bpf.c').read_text()
    helper=function(source,'peerless_failure')
    emit=function(source,'emit')
    assert '!peerless_failure(pending, context->ret)' in emit
    assert 'AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01' in emit
    code='''#include <assert.h>
#undef __always_inline
#define __always_inline inline
#define OP_SEND_V03 5U
#define OP_SHUTDOWN_V03 7U
struct pending_v03 { unsigned operation,peer_absence_verified; struct {unsigned family;} remote; };
'''+helper+'''
int main(void) {
 struct pending_v03 p={.operation=5,.peer_absence_verified=1};
 assert(peerless_failure(&p,-89));
 assert(!peerless_failure(&p,0) && !peerless_failure(&p,1));
 p.operation=7;assert(peerless_failure(&p,-107));
 p.remote.family=2;assert(!peerless_failure(&p,-107));
 p.remote.family=0;p.operation=6;assert(!peerless_failure(&p,-107));
 p.operation=5;p.peer_absence_verified=0;assert(!peerless_failure(&p,-89));
 return 0;
}
'''
    path=tmp_path/'producer.c';path.write_text(code);binary=tmp_path/'producer'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pedantic',str(path),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)


def test_peer_absence_requires_kernel_state_and_does_not_hide_read_failure(tmp_path):
    from tests.ambit.test_network_socket_endpoint_replacement import function
    source=(Path(__file__).resolve().parents[2]/'src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c').read_text()
    helper=function(source,'known_peer_absent')
    code='''#include <assert.h>
#include <stdint.h>
#include <string.h>
#undef __always_inline
#define __always_inline inline
#define AF_INET_V03 2U
#define AF_INET6_V03 10U
#define AF_UNIX_V03 1U
typedef uint16_t ambit_netop3_u16;
struct sock {struct {uint16_t skc_family,skc_dport;uint8_t skc_state;} __sk_common;};
struct unix_sock {struct sock sk;struct sock *peer;};
static int read_failed;
static int bpf_probe_read_kernel(void *dst,unsigned long size,const void *src) {
 if(read_failed) return -1;
 memcpy(dst,src,size);return 0;
}
'''+helper+'''
int main(void) {
 struct sock ip={.__sk_common={.skc_family=2,.skc_state=7}};
 struct unix_sock un={.sk={.__sk_common={.skc_family=1}}};
 assert(known_peer_absent(&ip));
 ip.__sk_common.skc_state=1;assert(!known_peer_absent(&ip));
 ip.__sk_common.skc_state=7;ip.__sk_common.skc_dport=123;assert(!known_peer_absent(&ip));
 assert(known_peer_absent(&un.sk));
 read_failed=1;assert(!known_peer_absent(&un.sk));
 read_failed=0;un.peer=&ip;assert(!known_peer_absent(&un.sk));
 ip.__sk_common.skc_family=16;assert(!known_peer_absent(&ip));
 assert(!known_peer_absent(0));return 0;
}
'''
    path=tmp_path/'absence.c';path.write_text(code);binary=tmp_path/'absence'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pedantic',str(path),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
