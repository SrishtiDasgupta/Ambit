#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

#define __BPF__ 1
#include "network_socket_operation_abi_v03.h"

#define AMBIT_AF_UNIX 1U
#define AMBIT_AF_INET 2U
#define AMBIT_AF_INET6 10U
#define AMBIT_SOCK_STREAM 1U
#define AMBIT_SOCK_DGRAM 2U
#define AMBIT_TCP 6U
#define AMBIT_UDP 17U
#define AMBIT_UNIX_STREAM 1U
#define AMBIT_UNIX_DGRAM 2U
#define AMBIT_OPERATION_BIND 1U

struct pending_bind_v03 {
    ambit_netop3_u64 entry_boot_ns;
    ambit_netop3_u64 cgroup_id;
    ambit_netop3_u32 entry_cpu;
    ambit_netop3_u32 pid;
    ambit_netop3_u32 tgid;
    ambit_netop3_u32 uid;
    ambit_netop3_u32 gid;
    ambit_netop3_i32 socket_fd;
    ambit_netop3_u16 local_address_family;
    ambit_netop3_u16 local_endpoint_kind;
    ambit_netop3_u16 local_port;
    ambit_netop3_u16 local_address_length;
    ambit_netop3_u16 comm_length;
    ambit_netop3_u8 local_address[AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03];
    ambit_netop3_u8 comm[AMBIT_NETWORK_SOCKET_COMM_BYTES_V03];
};

struct socket_detail_v03 {
    ambit_netop3_u64 network_namespace_inode;
    ambit_netop3_u64 socket_cookie;
    ambit_netop3_u16 transport_protocol;
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netop3_u32);
    __type(value, struct ambit_network_socket_operation_config_v03);
} ambit_netop3_bind_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct pending_bind_v03);
} ambit_netop3_bind_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct socket_detail_v03);
} ambit_netop3_bind_details SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netop3_u32);
    __type(value, struct ambit_network_socket_operation_counters_v03);
} ambit_netop3_bind_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, 262144);
} ambit_netop3_bind_events SEC(".maps");

static __always_inline struct ambit_network_socket_operation_counters_v03 *counts(void)
{
    const ambit_netop3_u32 key = 0U;
    return bpf_map_lookup_elem(&ambit_netop3_bind_counts, &key);
}

static __always_inline int matched_target(ambit_netop3_u64 cgroup_id)
{
    const ambit_netop3_u32 key = 0U;
    const struct ambit_network_socket_operation_config_v03 *config =
        bpf_map_lookup_elem(&ambit_netop3_bind_config, &key);

    return config != 0
        && config->abi_version == AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03
        && config->scope_match == 0U
        && config->target_cgroup_id == cgroup_id;
}

static __always_inline int capture_local_endpoint(
    struct pending_bind_v03 *pending,
    const void *address,
    ambit_netop3_u32 address_length)
{
    ambit_netop3_u8 raw[110] = {};
    ambit_netop3_u16 family;
    long pathname_size;

    if (address == 0 || address_length < 2U || address_length > sizeof(raw)
        || bpf_probe_read_user(raw, sizeof(raw), address) != 0)
        return -1;
    __builtin_memcpy(&family, raw, sizeof(family));
    pending->local_address_family = family;
    if (family == AMBIT_AF_INET && address_length >= 16U) {
        ambit_netop3_u16 port;
        __builtin_memcpy(&port, raw + 2, sizeof(port));
        pending->local_endpoint_kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
        pending->local_port = bpf_ntohs(port);
        pending->local_address_length = 4U;
        __builtin_memcpy(pending->local_address, raw + 4, 4U);
        return 0;
    }
    if (family == AMBIT_AF_INET6 && address_length >= 28U) {
        ambit_netop3_u16 port;
        __builtin_memcpy(&port, raw + 2, sizeof(port));
        pending->local_endpoint_kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
        pending->local_port = bpf_ntohs(port);
        pending->local_address_length = 16U;
        __builtin_memcpy(pending->local_address, raw + 8, 16U);
        return 0;
    }
    if (family != AMBIT_AF_UNIX || address_length < 2U)
        return -1;
    if (address_length == 2U) {
        pending->local_endpoint_kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03;
        return 0;
    }
    if (raw[2] == 0U) {
        pending->local_endpoint_kind = AMBIT_NETWORK_SOCKET_ENDPOINT_ABSTRACT_V03;
        pending->local_address_length = address_length - 2U;
        if (pending->local_address_length > sizeof(pending->local_address)) {
            pending->local_address_length = sizeof(pending->local_address);
            pending->local_endpoint_kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
        }
        __builtin_memcpy(pending->local_address, raw + 2,
            sizeof(pending->local_address));
        return 0;
    }
    pending->local_endpoint_kind = AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03;
    pathname_size = bpf_probe_read_user_str(pending->local_address,
        sizeof(pending->local_address), (const char *)address + 2);
    if (pathname_size < 0)
        return -1;
    if (pathname_size == 0 || pathname_size > sizeof(pending->local_address)) {
        pending->local_address_length = sizeof(pending->local_address);
        pending->local_endpoint_kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
    } else {
        pending->local_address_length = (ambit_netop3_u16)pathname_size - 1U;
    }
    return pending->local_address_length == 0U ? -1 : 0;
}

SEC("tracepoint/syscalls/sys_enter_bind")
int on_sys_enter_bind_v03(struct trace_event_raw_sys_enter *context)
{
    struct ambit_network_socket_operation_counters_v03 *count;
    struct pending_bind_v03 pending = {};
    const ambit_netop3_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netop3_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_netop3_u64 uid_gid = bpf_get_current_uid_gid();
    const ambit_netop3_u32 tid = (ambit_netop3_u32)pid_tgid;
    int index;

    if (!matched_target(cgroup_id))
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    count->entries_observed++;
    pending.entry_boot_ns = bpf_ktime_get_boot_ns();
    pending.cgroup_id = cgroup_id;
    pending.entry_cpu = bpf_get_smp_processor_id();
    pending.pid = tid;
    pending.tgid = (ambit_netop3_u32)(pid_tgid >> 32U);
    pending.uid = (ambit_netop3_u32)uid_gid;
    pending.gid = (ambit_netop3_u32)(uid_gid >> 32U);
    pending.socket_fd = (ambit_netop3_i32)context->args[0];
    (void)bpf_get_current_comm(pending.comm, sizeof(pending.comm));
#pragma unroll
    for (index = 0; index < AMBIT_NETWORK_SOCKET_COMM_BYTES_V03; index++) {
        if (pending.comm[index] == 0U)
            break;
        pending.comm_length++;
    }
    if (pending.socket_fd < 0 || pending.comm_length == 0U
        || capture_local_endpoint(&pending, (const void *)context->args[1],
            (ambit_netop3_u32)context->args[2]) != 0
        || bpf_map_update_elem(&ambit_netop3_bind_pending, &tid, &pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("fentry/security_socket_bind")
int BPF_PROG(on_security_socket_bind_v03, struct socket *socket,
    struct sockaddr *address, int address_length)
{
    struct ambit_network_socket_operation_counters_v03 *count;
    struct socket_detail_v03 detail = {};
    const ambit_netop3_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    (void)address;
    (void)address_length;

    if (!matched_target(cgroup_id))
        return 0;
    count = counts();
    if (count == 0 || socket == 0 || socket->sk == 0)
        return 0;
    detail.socket_cookie = bpf_get_socket_cookie(socket->sk);
    detail.network_namespace_inode = socket->sk->__sk_common.skc_net.net->ns.inum;
    if (socket->type == AMBIT_SOCK_STREAM)
        detail.transport_protocol = socket->sk->__sk_common.skc_family == AMBIT_AF_UNIX
            ? AMBIT_UNIX_STREAM : AMBIT_TCP;
    else if (socket->type == AMBIT_SOCK_DGRAM)
        detail.transport_protocol = socket->sk->__sk_common.skc_family == AMBIT_AF_UNIX
            ? AMBIT_UNIX_DGRAM : AMBIT_UDP;
    if (detail.socket_cookie == 0U || detail.network_namespace_inode == 0U
        || detail.transport_protocol == 0U
        || bpf_map_update_elem(&ambit_netop3_bind_details, &tid, &detail, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_bind")
int on_sys_exit_bind_v03(struct trace_event_raw_sys_exit *context)
{
    struct ambit_network_socket_operation_counters_v03 *count;
    struct pending_bind_v03 *pending;
    struct socket_detail_v03 *detail;
    struct ambit_network_socket_operation_record_v03 *output;
    const ambit_netop3_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();

    if (!matched_target(cgroup_id))
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_bind_pending, &tid);
    detail = bpf_map_lookup_elem(&ambit_netop3_bind_details, &tid);
    if (pending == 0 || detail == 0) {
        count->pending_misses++;
        goto cleanup;
    }
    count->exits_observed++;
    output = bpf_ringbuf_reserve(&ambit_netop3_bind_events, sizeof(*output), 0U);
    if (output == 0) {
        count->ring_reservation_failures++;
        goto cleanup;
    }
    __builtin_memset(output, 0, sizeof(*output));
    output->abi_version = AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03;
    output->record_type = AMBIT_NETWORK_SOCKET_OPERATION_RECORD_V03;
    output->record_size = sizeof(*output);
    output->entry_boot_ns = pending->entry_boot_ns;
    output->exit_boot_ns = bpf_ktime_get_boot_ns();
    output->cgroup_id = pending->cgroup_id;
    output->network_namespace_inode = detail->network_namespace_inode;
    output->entry_cpu = pending->entry_cpu;
    output->exit_cpu = bpf_get_smp_processor_id();
    output->pid = pending->pid;
    output->tgid = pending->tgid;
    output->uid = pending->uid;
    output->gid = pending->gid;
    output->socket_fd = pending->socket_fd;
    output->result_errno = context->ret < 0 ? (ambit_netop3_u32)-context->ret : 0U;
    output->socket_cookie = detail->socket_cookie;
    output->operation = AMBIT_OPERATION_BIND;
    output->transport_protocol = detail->transport_protocol;
    output->local_address_family = pending->local_address_family;
    output->local_endpoint_kind = pending->local_endpoint_kind;
    output->local_port = pending->local_port;
    output->local_address_length = pending->local_address_length;
    output->comm_length = pending->comm_length;
    __builtin_memcpy(output->local_address, pending->local_address,
        sizeof(output->local_address));
    __builtin_memcpy(output->comm, pending->comm, sizeof(output->comm));
    bpf_ringbuf_submit(output, 0U);
    count->ring_events_submitted++;

cleanup:
    (void)bpf_map_delete_elem(&ambit_netop3_bind_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_bind_details, &tid);
    return 0;
}

char LICENSE[] SEC("license") = "GPL";
