"""Execute the bounded diagnostic ledger; it does not change source admission."""
from pathlib import Path
import shutil
import subprocess

import pytest

from tests.ambit.test_network_socket_endpoint_replacement import function


def test_peer_failure_ledger_preserves_reason_and_call_shape_without_pointer_identity(tmp_path):
    compiler=shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    path=Path(__file__).resolve().parents[2]/'src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c'
    source=path.read_text()
    code=r'''
#include <stdint.h>
#include <assert.h>
#include <stddef.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <unistd.h>
#undef __always_inline
#define __always_inline inline
#define BPF_NOEXIST 1
typedef uint32_t ambit_netop3_u32;
typedef uint64_t ambit_netop3_u64;
struct pending_v03 {
    unsigned char descriptor_io_candidate;
    uint64_t peer_message,peer_address,peer_length;
    uint16_t operation;
    struct { uint16_t family; } remote;
};
struct user_msghdr_name_v03 {uint64_t name; uint32_t name_length,reserved;};
static int ambit_netop3_lifecycle_peer_read_contexts;
static struct {uint32_t key; uint64_t value;} entries[32];
static unsigned int used;
static void *bpf_map_lookup_elem(const void *map,const void *key) {
    unsigned int i;
    assert(map==&ambit_netop3_lifecycle_peer_read_contexts);
    for (i=0;i<used;i++) if(entries[i].key==*(const uint32_t *)key) return &entries[i].value;
    return NULL;
}
static int bpf_map_update_elem(const void *map,const void *key,const void *value,unsigned int flags) {
    assert(map==&ambit_netop3_lifecycle_peer_read_contexts && flags==BPF_NOEXIST && used<32);
    entries[used].key=*(const uint32_t *)key; entries[used].value=*(const uint64_t *)value; used++;
    return 0;
}
static int bpf_probe_read_user(void *dst,unsigned long size,const void *src) {
    if(src==NULL) return -1;
    memcpy(dst,src,size); return 0;
}
''' + '\n'.join(function(source, name) for name in (
        'peer_failure_context_key', 'note_peer_context', 'note_peer_read_failure',
    )) + '\n' + function(source,'message_name_from_user').replace('= {};','= {0};') + r'''
int main(void) {
    struct pending_v03 p={0};
    struct user_msghdr_name_v03 header={0};
    uint64_t name=0; uint32_t length=0,key;
    p.operation=6; p.remote.family=1; p.descriptor_io_candidate=1;
    p.peer_message=100; p.peer_address=200; p.peer_length=300;
    key=4U|(1U<<8U)|(1U<<9U)|(1U<<10U)|(1U<<11U)|(6U<<12U)|(1U<<16U);
    assert(peer_failure_context_key(4,&p)==key);
    note_peer_read_failure(4,&p); note_peer_read_failure(4,&p);
    assert(used==1 && entries[0].value==2);
    p.peer_message=123456789; note_peer_read_failure(4,&p);
    assert(used==1 && entries[0].value==3); /* pointer value is not an identity */
    note_peer_read_failure(3,&p); assert(used==2 && entries[1].value==1);
    p.peer_message=0; note_peer_read_failure(4,&p); assert(used==3);
    assert(message_name_from_user(NULL,&name,&length)==-1);
    header.name=123; header.name_length=0;
    assert(message_name_from_user(&header,&name,&length)==0 && name==123 && length==0);
    header.name=0; header.name_length=12;
    assert(message_name_from_user(&header,&name,&length)==-2);
    header.name=123;
    header.name_length=12;
    assert(message_name_from_user(&header,&name,&length)==0 && name==123 && length==12);
    {
        int sockets[2]; char byte=0, address[128];
        struct iovec iov={&byte,1};
        struct msghdr message={0};
        assert(socketpair(AF_UNIX,SOCK_STREAM,0,sockets)==0);
        assert(write(sockets[0],"x",1)==1);
        message.msg_name=address; message.msg_namelen=sizeof(address);
        message.msg_iov=&iov; message.msg_iovlen=1;
        assert(recvmsg(sockets[1],&message,0)==1 && byte=='x');
        assert(message.msg_name==address && message.msg_namelen==0);
        /* Exercise the production reader on the actual returned call shape.
         * Construct its Linux wire header explicitly for portable host tests. */
        header.name=(uint64_t)(uintptr_t)message.msg_name;
        header.name_length=message.msg_namelen;
        assert(message_name_from_user(&header,&name,&length)==0);
        assert(name==header.name && length==0);
        assert(close(sockets[0])==0 && close(sockets[1])==0);
    }
    return 0;
}
'''
    unit,binary=tmp_path/'peer.c',tmp_path/'peer'
    unit.write_text(code)
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',str(unit),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
