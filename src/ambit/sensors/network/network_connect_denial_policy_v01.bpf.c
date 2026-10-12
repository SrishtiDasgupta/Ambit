#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>

#define AMBIT_AF_INET 2U
#define AMBIT_SOCK_STREAM 1U
#define AMBIT_IPPROTO_TCP 6U
#define AMBIT_LOOPBACK_IPV4 0x7f000001U

/*
 * Qualification-only policy.  It is attached to one new transient cgroup and
 * rejects only IPv4 connect attempts whose requested destination is 127.0.0.1.
 * Returning zero from cgroup/connect4 makes connect(2) return EPERM.
 */
SEC("cgroup/connect4")
int deny_ipv4_tcp_loopback_connect_v01(struct bpf_sock_addr *context)
{
    if (context != 0
        && context->user_family == AMBIT_AF_INET
        && context->type == AMBIT_SOCK_STREAM
        && context->protocol == AMBIT_IPPROTO_TCP
        && context->user_ip4 == bpf_htonl(AMBIT_LOOPBACK_IPV4))
        return 0;
    return 1;
}

char LICENSE[] SEC("license") = "GPL";
