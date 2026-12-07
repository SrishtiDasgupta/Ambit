"""Optional accept address buffers must not discard a real accepted socket.

The C test executes the production entry handler with modeled BPF maps and
performs a real loopback accept without output buffers. Native attachment and
kernel peer recovery remain separate White Lion gates.
"""
import shutil
import subprocess

import pytest

from tests.ambit.test_network_socket_endpoint_replacement import SENSOR, function


@pytest.mark.environment_dependent
def test_accept_without_address_is_retained_and_requires_actual_accepted_socket(tmp_path):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler required")
    source = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    entry = source.split("int on_enter_accept4_v03(", 1)[1].split(
        "static __always_inline int remember_accept_detail", 1
    )[0]
    entry = "int on_enter_accept4_v03(" + entry
    # The accepted socket, rather than the listening socket or a guessed name,
    # must provide missing peer facts. Keep both hook connections explicit.
    assert source.count("result == 0 ? remember_accept_detail(new_socket) : 0") == 2
    detail = function(source, "remember_detail")
    assert "pending->operation == OP_ACCEPT_V03" in detail
    emit = function(source, "emit")
    assert "context->ret < 0 || (pending->peer_address == 0U" in emit
    assert "&& pending->remote.family == 0U" in emit
    assert "if (pending->peer_address == 0U)" in emit
    program = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <unistd.h>
#define OP_ACCEPT_V03 4U
#define BPF_ANY 0
typedef uint32_t ambit_netop3_u32;
typedef int32_t ambit_netop3_i32;
struct trace_event_raw_sys_enter { uint64_t args[6]; };
struct pending_v03 { int32_t socket_fd; uint64_t peer_address,peer_length; unsigned int comm_length; };
struct sockaddr_scratch_v03 { struct pending_v03 pending; };
struct ambit_network_socket_operation_counters_v03 { unsigned int pending_update_failures; };
static int ambit_netop3_lifecycle_scratch,ambit_netop3_lifecycle_pending;
static struct sockaddr_scratch_v03 scratch;
static struct pending_v03 retained;
static struct ambit_network_socket_operation_counters_v03 counter;
static int updates, fail_update;
static int matched(void) { return 1; }
static uint64_t bpf_get_current_pid_tgid(void) { return 99; }
static struct ambit_network_socket_operation_counters_v03 *counts(void) { return &counter; }
static void *bpf_map_lookup_elem(const void *map,const void *key) {
    assert(map==&ambit_netop3_lifecycle_scratch && *(const uint32_t *)key==0);
    return &scratch;
}
static int bpf_map_update_elem(const void *map,const void *key,const void *value,int flags) {
    assert(map==&ambit_netop3_lifecycle_pending && *(const uint32_t *)key==99 && flags==BPF_ANY);
    if(fail_update) return -1;
    retained=*(const struct pending_v03 *)value; updates++; return 0;
}
static void identity(struct pending_v03 *pending,unsigned int op,int fd) {
    assert(op==OP_ACCEPT_V03); pending->socket_fd=fd; pending->comm_length=1;
}
''' + entry + r'''
int main(void) {
    struct trace_event_raw_sys_enter call={{7,0,0,0,0,0}};
    int listener,client,accepted;
    struct sockaddr_in address={0},peer={0}; socklen_t size;
    assert(on_enter_accept4_v03(&call)==0);
    assert(updates==1 && counter.pending_update_failures==0);
    assert(retained.socket_fd==7 && retained.peer_address==0 && retained.peer_length==0);
    fail_update=1; assert(on_enter_accept4_v03(&call)==0);
    assert(updates==1 && counter.pending_update_failures==1);
    fail_update=0; call.args[0]=(uint64_t)-1;
    assert(on_enter_accept4_v03(&call)==0);
    assert(updates==1 && counter.pending_update_failures==2);
    listener=socket(AF_INET,SOCK_STREAM,0); assert(listener>=0);
#ifdef __APPLE__
    address.sin_len=sizeof(address);
#endif
    address.sin_family=AF_INET; address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    assert(bind(listener,(struct sockaddr *)&address,sizeof(address))==0);
    assert(listen(listener,1)==0);
    size=sizeof(address); assert(getsockname(listener,(struct sockaddr *)&address,&size)==0);
    client=socket(AF_INET,SOCK_STREAM,0); assert(client>=0);
    assert(connect(client,(struct sockaddr *)&address,sizeof(address))==0);
    accepted=accept(listener,NULL,NULL); assert(accepted>=0);
    size=sizeof(peer); assert(getpeername(accepted,(struct sockaddr *)&peer,&size)==0);
    assert(peer.sin_family==AF_INET && peer.sin_port!=0);
    assert(close(accepted)==0 && close(client)==0 && close(listener)==0);
    return 0;
}
'''
    unit, binary = tmp_path / "accept.c", tmp_path / "accept"
    unit.write_text(program)
    subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    str(unit), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=10)
