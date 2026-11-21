/* Execute production parsing/cache and transfer-connect handlers with modeled
 * BPF memory/maps. Live hooks and kernel facts require separate WL admission. */
#include <assert.h>
#include <arpa/inet.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include "network_socket_operation_abi_v03.h"
#undef __always_inline
#define __always_inline inline
#define BPF_ANY 0
#define BPF_PROG(name, ...) name(__VA_ARGS__)
#define AF_UNIX_V03 1U
#define AF_INET_V03 2U
#define AF_INET6_V03 10U
#define AF_NETLINK_V03 16U
#define OP_CONNECT_V03 3U
#define OP_DISCONNECT_V01 8U
#include "production_endpoint_types.h"
struct pending_v03 {
    uint32_t tgid;
    int32_t socket_fd;
    uint16_t operation, comm_length;
    uint8_t entry_capture_failed;
    struct endpoint_v03 remote;
};
struct sockaddr_scratch_v03 { unsigned char raw[110]; struct pending_v03 pending; };
struct trace_event_raw_sys_enter { uint64_t args[6]; };
struct trace_event_raw_sys_exit { long ret; };
struct test_net { struct { uint32_t inum; } ns; };
struct test_sock {
    struct { struct { struct test_net *net; } skc_net; } __sk_common;
    uint64_t cookie;
};
struct socket { struct test_sock *sk; };
static int ctx;
static int ambit_netop3_lifecycle_scratch, ambit_netop3_lifecycle_connected;
static int ambit_netop3_transfer_connect_pending, ambit_netop3_transfer_connect_verified;
static struct sockaddr_scratch_v03 scratch;
static struct pending_v03 tracked;
static struct endpoint_v03 cached;
static struct connected_key_v03 verified;
static int have_cache, have_tracked, have_verified, fail_read, fail_update, fail_delete;
static struct ambit_network_socket_operation_counters_v03 counter;
static int matched(void) { return 1; }
static uint64_t bpf_get_current_pid_tgid(void) { return ((uint64_t)10 << 32) | 5U; }
static uint64_t bpf_get_socket_cookie(const struct test_sock *socket) { return socket->cookie; }
static struct ambit_network_socket_operation_counters_v03 *counts(void) { return &counter; }
static void *bpf_map_lookup_elem(const void *map, const void *key) {
    if (map==&ambit_netop3_lifecycle_scratch) { assert(*(const uint32_t *)key==0); return &scratch; }
    assert(*(const uint32_t *)key==5);
    if (map==&ambit_netop3_transfer_connect_pending) return have_tracked ? &tracked : NULL;
    assert(map==&ambit_netop3_transfer_connect_verified);
    return have_verified ? &verified : NULL;
}
/* Optimized native map calls can return int errno in the low 32 bits of
 * the helper register. Exercise both encodings, unlike an int-only mock. */
#ifndef MAP_ERROR_ZERO_EXTENDED
#define MAP_ERROR_ZERO_EXTENDED 0
#endif
static long map_error(int value) {
    return MAP_ERROR_ZERO_EXTENDED ? (long)(uint32_t)value : (long)value;
}
static long bpf_map_delete_elem(const void *map, const void *key) {
    if (map==&ambit_netop3_lifecycle_connected) {
        const struct connected_key_v03 *socket=key;
        assert(socket->socket_cookie==22 && socket->network_namespace_inode==18);
        if (fail_delete) return map_error(-5);
        if (!have_cache) return map_error(-2);
        have_cache=0; return 0;
    }
    assert(*(const uint32_t *)key==5);
    if (map==&ambit_netop3_transfer_connect_pending) have_tracked=0;
    else { assert(map==&ambit_netop3_transfer_connect_verified); have_verified=0; }
    return 0;
}
static int bpf_map_update_elem(const void *map,const void *key,const void *value,int flags) {
    assert(flags==BPF_ANY);
    if (map==&ambit_netop3_lifecycle_connected) {
        const struct connected_key_v03 *socket=key;
        assert(socket->socket_cookie==22 && socket->network_namespace_inode==18);
        if (fail_update) return -12;
        cached=*(const struct endpoint_v03 *)value; have_cache=1;
    } else {
        assert(*(const uint32_t *)key==5);
        if (map==&ambit_netop3_transfer_connect_pending) { tracked=*(const struct pending_v03 *)value; have_tracked=1; }
        else {
            assert(map==&ambit_netop3_transfer_connect_verified);
            verified=*(const struct connected_key_v03 *)value;
            have_verified=1;
        }
    }
    return 0;
}
static int bpf_probe_read_user(void *out,unsigned long size,const void *in) {
    if (fail_read || in==NULL) return -1;
    memcpy(out,in,size); return 0;
}
static int bpf_probe_read_kernel(void *out,unsigned long size,const void *in) { return bpf_probe_read_user(out,size,in); }
static long bpf_probe_read_user_str(void *out,unsigned long size,const void *in) {
    size_t n=0;
    if(fail_read || in==NULL || size==0) return -1;
    while(n+1<size && ((const char *)in)[n]) n++;
    memcpy(out,in,n); ((char *)out)[n]=0; return (long)n+1;
}
static long bpf_probe_read_kernel_str(void *out,unsigned long size,const void *in) { return bpf_probe_read_user_str(out,size,in); }
static uint16_t bpf_ntohs(uint16_t value) { return ntohs(value); }
static uint32_t bpf_htonl(uint32_t value) { return htonl(value); }
static struct pending_v03 *new_pending(uint16_t op,int32_t fd) {
    memset(&scratch.pending,0,sizeof(scratch.pending));
    scratch.pending.tgid=10; scratch.pending.socket_fd=fd;
    scratch.pending.operation=op; scratch.pending.comm_length=1;
    return &scratch.pending;
}
#include "production_connect_functions.h"
#include "production_transfer_handlers.h"
int main(void) {
    unsigned char reset[128]={0}, address[16]={0};
    const uint16_t family=2, port=htons(12345);
    const struct connected_key_v03 key={.socket_cookie=22,.network_namespace_inode=18};
    struct pending_v03 p={.tgid=10,.socket_fd=3};
    struct test_net net={.ns={.inum=18}};
    struct test_sock kernel_socket={.__sk_common={.skc_net={.net=&net}},.cookie=22};
    struct socket socket={.sk=&kernel_socket};
    struct trace_event_raw_sys_enter call={{3,0,16,0,0,0}};
    struct trace_event_raw_sys_exit done={.ret=0};
    memcpy(address,&family,2); memcpy(address+2,&port,2); address[4]=127; address[7]=1;
    assert(connect_address_from_user(&p,address,16)==0 && p.operation==3);
    update_connected_peer(&p,&key,0); assert(have_cache && cached.port==12345);
    assert(connect_address_from_kernel(&p,(const struct sockaddr *)(const void *)reset,16)==0 && p.operation==8);
    assert(p.remote.family==0 && p.remote.length==0 && p.remote.port==0);
    update_connected_peer(&p,&key,0); assert(!have_cache);
    assert(connect_address_from_user(&p,reset,2)==0 && p.operation==8);
    assert(connect_address_from_user(&p,reset,1)<0 && connect_address_from_user(&p,reset,129)<0);
    assert(connect_address_from_kernel(&p,(const struct sockaddr *)(const void *)address,16)==0 && p.operation==3);
    update_connected_peer(&p,&key,0); assert(have_cache && cached.port==12345);
    update_connected_peer(&p,&key,-111); assert(!have_cache);
    update_connected_peer(&p,&key,0); assert(have_cache);
    assert(connect_address_from_user(&p,reset,16)==0); update_connected_peer(&p,&key,-13); assert(!have_cache);
    /* User bytes can race: the verified kernel address overrides earlier intent. */
    call.args[1]=(uint64_t)(uintptr_t)address;
    assert(on_enter_connect_for_transfer_v03(&call)==0 && have_tracked);
    assert(on_security_connect_for_transfer_v03(&socket,(struct sockaddr *)(void *)reset,16)==0);
    assert(on_exit_connect_for_transfer_v03(&done)==0 && !have_cache && !have_tracked && !have_verified);
    call.args[1]=(uint64_t)(uintptr_t)reset;
    assert(on_enter_connect_for_transfer_v03(&call)==0);
    assert(on_security_connect_for_transfer_v03(&socket,(struct sockaddr *)(void *)address,16)==0);
    assert(on_exit_connect_for_transfer_v03(&done)==0 && have_cache && cached.port==12345);
    /* Failed verified calls retire old state; unverified non-socket calls cannot install state. */
    done.ret=-13; assert(on_enter_connect_for_transfer_v03(&call)==0);
    assert(on_security_connect_for_transfer_v03(&socket,(struct sockaddr *)(void *)reset,16)==0);
    assert(on_exit_connect_for_transfer_v03(&done)==0 && !have_cache);
    assert(on_enter_connect_for_transfer_v03(&call)==0);
    assert(on_exit_connect_for_transfer_v03(&done)==0 && !have_cache && !have_tracked && !have_verified);
    assert(counter.pending_update_failures==0);
    assert(connect_address_from_user(&p,address,16)==0);
    fail_update=1; update_connected_peer(&p,&key,0); assert(!have_cache && counter.pending_update_failures==1);
    fail_update=0; fail_delete=1; update_connected_peer(&p,&key,-13); assert(counter.pending_update_failures==2);
    return 0;
}
