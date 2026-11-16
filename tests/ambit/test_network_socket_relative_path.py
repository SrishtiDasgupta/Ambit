"""Relative Unix selectors are observations, not canonical filesystem identities."""
from pathlib import Path
import shutil
import subprocess

import pytest

from src.ambit.schemas.network_sensor_records import NetworkAddressFamily, NetworkSocketEndpoint, NetworkTransport, NetworkUnixAddressType
from src.ambit.schemas.network_operation_records import derive_network_endpoint_identity
from src.ambit.network_socket_operation_v03 import encode_network_socket_operation_record_v03, decode_network_socket_operation_record_v03
from tests.ambit.test_network_socket_operation_v03 import record
from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record, decode_network_sensor_record


def test_normalization_cannot_resolve_relative_name_from_network_namespace_alone():
    from src.ambit.network_operation_normalizer import normalize_network_operations
    from src.ambit.schemas.network_sensor_records import NetworkSocketEvent, NetworkOperation, NetworkOperationOutcome
    from tests.ambit.test_network_operation_normalizer import _context, _common, _started, _health
    endpoint=NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_STREAM,
        b'public/pickup', None, NetworkUnixAddressType.PATHNAME, False)
    event=NetworkSocketEvent(_common(1),7,99,NetworkOperation.CONNECT,NetworkOperationOutcome.SUCCEEDED,
        0,None,endpoint,None,'relative-unix-native-shape')
    with pytest.raises(ValueError,match='relative Unix'):
        normalize_network_operations(run_id='run-relative',artifact_id='raw-relative',
            records=(_context(),_started(),event,_health(1)))


@pytest.mark.parametrize('path', [b'public/pickup', b'public/qmgr', b'../peer.sock'])
def test_relative_socket_name_round_trips_without_becoming_absolute_identity(path):
    endpoint = NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_STREAM,
        path, None, NetworkUnixAddressType.PATHNAME, False)
    value = record(transport=NetworkTransport.UNIX_STREAM, remote_endpoint=endpoint)
    decoded = decode_network_socket_operation_record_v03(encode_network_socket_operation_record_v03(value))
    assert decoded == value
    assert decoded.remote_endpoint.address == path
    event = decoded.to_network_socket_event(sensor_instance_id='network-relative-fixture', sequence=1)
    assert decode_network_sensor_record(encode_network_sensor_record(event)) == event
    with pytest.raises(ValueError, match='relative Unix'):
        derive_network_endpoint_identity(40, decoded.remote_endpoint)


@pytest.mark.parametrize('path', [b'a\0b', b'\0not-a-path'])
def test_pathname_endpoint_cannot_hide_embedded_nul(path):
    with pytest.raises(ValueError):
        NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_STREAM,
            path, None, NetworkUnixAddressType.PATHNAME, False)


@pytest.mark.parametrize('mode', ['transfer','shutdown'])
def test_real_relative_unix_connection_is_accepted_by_native_validator(tmp_path, mode):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    sensor = Path(__file__).resolve().parents[2]/'src/ambit/sensors/network'
    source = (sensor/'network_connect_qualification_collector_v01.c').read_text()
    validator = 'static int zero_tail(' + source.split('static int zero_tail(',1)[1].split('static void report_rejected_record(',1)[0]
    program = r'''
#include <stddef.h>
#include <assert.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
''' + ('#define AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03 1\n' if mode=='transfer' else
        '#define AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03 1\n') + validator + r'''
int main(void) {
    struct sockaddr_un address={0};
    struct AMBIT_COLLECTOR_RECORD r={0};
    char byte=0;
    int listener=socket(AF_UNIX,SOCK_STREAM,0), client, peer;
    address.sun_family=AF_UNIX; strcpy(address.sun_path,"relative/peer.sock");
#if defined(__APPLE__)
    address.sun_len=(unsigned char)sizeof(address);
#endif
    assert(listener>=0);
    assert(bind(listener,(struct sockaddr *)&address,sizeof(address))==0);
    assert(listen(listener,1)==0);
    client=socket(AF_UNIX,SOCK_STREAM,0); assert(client>=0);
    assert(connect(client,(struct sockaddr *)&address,sizeof(address))==0);
    peer=accept(listener,NULL,NULL); assert(peer>=0);
    assert(write(client,"x",1)==1 && read(peer,&byte,1)==1 && byte=='x');
    r.abi_version=3; r.record_type=1; r.record_size=sizeof(r);
    r.entry_boot_ns=10; r.exit_boot_ns=20; r.cgroup_id=30; r.network_namespace_inode=40;
    r.pid=100; r.tgid=100; r.socket_fd=3; r.socket_cookie=50; r.comm_length=1; r.comm[0]='x';
    r.transport_protocol=1; r.remote_address_family=1; r.remote_endpoint_kind=2;
    r.remote_address_length=(uint16_t)strlen(address.sun_path);
    memcpy(r.remote_address,address.sun_path,r.remote_address_length);
#if defined(AMBIT_NETWORK_SOCKET_TRANSFER_COLLECTOR_V03)
    r.operation=5; r.has_bytes_transferred=1; r.bytes_transferred=1;
#else
    r.operation=3;
#endif
    assert(valid_record(&r,sizeof(r)));
    r.remote_address[2]=0; assert(!valid_record(&r,sizeof(r))); /* embedded NUL is not pathname data */
    r.remote_address[2]='l'; r.remote_address[r.remote_address_length]=1;
    assert(!valid_record(&r,sizeof(r))); /* padding remains strict */
    close(peer); close(client); close(listener);
    return 0;
}
'''
    (tmp_path/'relative').mkdir()
    unit,binary=tmp_path/'relative.c',tmp_path/'relative-test'
    unit.write_text(program)
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic','-I',str(sensor),
                    str(unit),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],cwd=tmp_path,check=True)
