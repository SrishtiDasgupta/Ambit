#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

#define __BPF__ 1
#include "connect_qualification_abi_v02.h"

#define AMBIT_AF_UNIX 1U
#define AMBIT_AF_INET 2U
#define AMBIT_AF_INET6 10U
#define AMBIT_TCP 6U
#define AMBIT_UNIX_STREAM 1U
#define AMBIT_ENDPOINT_IP 0U
#define AMBIT_ENDPOINT_PATHNAME 1U
#define AMBIT_ENDPOINT_ABSTRACT 2U

struct pending_connect_v02 {
    ambit_netq2_u64 entry_boot_ns;
    ambit_netq2_u64 cgroup_id;
    ambit_netq2_u32 entry_cpu;
    ambit_netq2_u32 pid;
    ambit_netq2_u32 tgid;
    ambit_netq2_u32 uid;
    ambit_netq2_u32 gid;
    ambit_netq2_i32 socket_fd;
    ambit_netq2_u16 address_family;
    ambit_netq2_u16 transport_protocol;
    ambit_netq2_u16 endpoint_kind;
    ambit_netq2_u16 remote_port;
    ambit_netq2_u16 remote_address_length;
    ambit_netq2_u16 comm_length;
    ambit_netq2_u8 remote_address[AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02];
    ambit_netq2_u8 comm[AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02];
};

struct socket_detail_v02 {
    ambit_netq2_u64 network_namespace_inode;
    ambit_netq2_u64 socket_cookie;
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netq2_u32);
    __type(value, struct ambit_network_connect_qualification_config_v02);
} ambit_netq2_connect_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netq2_u32);
    __type(value, struct pending_connect_v02);
} ambit_netq2_connect_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netq2_u32);
    __type(value, struct socket_detail_v02);
} ambit_netq2_connect_details SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netq2_u32);
    __type(value, struct ambit_network_connect_qualification_counters_v02);
} ambit_netq2_connect_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, 262144);
} ambit_netq2_connect_events SEC(".maps");

static __always_inline struct ambit_network_connect_qualification_counters_v02 *counts(void)
{
    const ambit_netq2_u32 key = 0U;
    return bpf_map_lookup_elem(&ambit_netq2_connect_counts, &key);
}

static __always_inline int matched_target(ambit_netq2_u64 cgroup_id)
{
    const ambit_netq2_u32 key = 0U;
    const struct ambit_network_connect_qualification_config_v02 *config =
        bpf_map_lookup_elem(&ambit_netq2_connect_config, &key);
    return config != 0
        && config->abi_version == AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V02
        && config->reserved == 0U
        && config->target_cgroup_id == cgroup_id;
}

static __always_inline int capture_endpoint(
    struct pending_connect_v02 *pending,
    const void *address,
    ambit_netq2_u32 address_length)
{
    ambit_netq2_u8 raw[110] = {};
    ambit_netq2_u16 family;
    long pathname_size;

    if (address == 0 || address_length > sizeof(raw))
        return -1;
    /*
     * The 5.15 verifier does not retain the non-negative u32 range through
     * Clang's combined bounds-check lowering.  Values above 110 were already
     * rejected, so this mask is identity-preserving for every accepted value
     * and makes the helper size range explicit to the verifier.
     */
    address_length &= 0x7fU;
    if (address_length < 2U
        || bpf_probe_read_user(raw, address_length, address) != 0)
        return -1;
    __builtin_memcpy(&family, raw, sizeof(family));
    pending->address_family = family;
    if (family == AMBIT_AF_INET && address_length >= 16U) {
        ambit_netq2_u16 port;
        __builtin_memcpy(&port, raw + 2, sizeof(port));
        pending->transport_protocol = AMBIT_TCP;
        pending->endpoint_kind = AMBIT_ENDPOINT_IP;
        pending->remote_port = bpf_ntohs(port);
        pending->remote_address_length = 4U;
        __builtin_memcpy(pending->remote_address, raw + 4, 4U);
        return pending->remote_port == 0U ? -1 : 0;
    }
    if (family == AMBIT_AF_INET6 && address_length >= 28U) {
        ambit_netq2_u16 port;
        __builtin_memcpy(&port, raw + 2, sizeof(port));
        pending->transport_protocol = AMBIT_TCP;
        pending->endpoint_kind = AMBIT_ENDPOINT_IP;
        pending->remote_port = bpf_ntohs(port);
        pending->remote_address_length = 16U;
        __builtin_memcpy(pending->remote_address, raw + 8, 16U);
        return pending->remote_port == 0U ? -1 : 0;
    }
    if (family != AMBIT_AF_UNIX || address_length <= 2U)
        return -1;
    pending->transport_protocol = AMBIT_UNIX_STREAM;
    pending->endpoint_kind = raw[2] == 0U
        ? AMBIT_ENDPOINT_ABSTRACT : AMBIT_ENDPOINT_PATHNAME;
    if (pending->endpoint_kind == AMBIT_ENDPOINT_ABSTRACT) {
        pending->remote_address_length = address_length - 2U;
        if (pending->remote_address_length > sizeof(pending->remote_address))
            pending->remote_address_length = sizeof(pending->remote_address);
        __builtin_memcpy(pending->remote_address, raw + 2,
            sizeof(pending->remote_address));
    } else {
        pathname_size = bpf_probe_read_user_str(pending->remote_address,
            sizeof(pending->remote_address), (const char *)address + 2);
        if (pathname_size <= 1)
            return -1;
        pending->remote_address_length = (ambit_netq2_u16)pathname_size - 1U;
    }
    return pending->remote_address_length == 0U ? -1 : 0;
}

SEC("tracepoint/syscalls/sys_enter_connect")
int on_sys_enter_connect_v02(struct trace_event_raw_sys_enter *context)
{
    struct ambit_network_connect_qualification_counters_v02 *count;
    struct pending_connect_v02 pending = {};
    const ambit_netq2_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netq2_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_netq2_u64 uid_gid = bpf_get_current_uid_gid();
    const ambit_netq2_u32 tid = (ambit_netq2_u32)pid_tgid;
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
    pending.tgid = (ambit_netq2_u32)(pid_tgid >> 32U);
    pending.uid = (ambit_netq2_u32)uid_gid;
    pending.gid = (ambit_netq2_u32)(uid_gid >> 32U);
    pending.socket_fd = (ambit_netq2_i32)context->args[0];
    (void)bpf_get_current_comm(pending.comm, sizeof(pending.comm));
#pragma unroll
    for (index = 0; index < AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02; index++) {
        if (pending.comm[index] == 0U)
            break;
        pending.comm_length++;
    }
    if (pending.socket_fd < 0 || pending.comm_length == 0U
        || capture_endpoint(&pending, (const void *)context->args[1],
            (ambit_netq2_u32)context->args[2]) != 0
        || bpf_map_update_elem(&ambit_netq2_connect_pending, &tid, &pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(on_security_socket_connect_v02, struct socket *socket,
    struct sockaddr *address, int address_length)
{
    struct ambit_network_connect_qualification_counters_v02 *count;
    struct socket_detail_v02 detail = {};
    const ambit_netq2_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netq2_u32 tid = (ambit_netq2_u32)bpf_get_current_pid_tgid();
    (void)address;
    (void)address_length;

    if (!matched_target(cgroup_id))
        return 0;
    count = counts();
    if (count == 0 || socket == 0 || socket->sk == 0)
        return 0;
    detail.socket_cookie = bpf_get_socket_cookie(socket->sk);
    detail.network_namespace_inode = socket->sk->__sk_common.skc_net.net->ns.inum;
    if (detail.socket_cookie == 0U || detail.network_namespace_inode == 0U
        || bpf_map_update_elem(&ambit_netq2_connect_details, &tid, &detail, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_sys_exit_connect_v02(struct trace_event_raw_sys_exit *context)
{
    struct ambit_network_connect_qualification_counters_v02 *count;
    struct pending_connect_v02 *pending;
    struct socket_detail_v02 *detail;
    struct ambit_network_connect_qualification_record_v02 *output;
    const ambit_netq2_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netq2_u32 tid = (ambit_netq2_u32)bpf_get_current_pid_tgid();

    if (!matched_target(cgroup_id))
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netq2_connect_pending, &tid);
    detail = bpf_map_lookup_elem(&ambit_netq2_connect_details, &tid);
    if (pending == 0 || detail == 0) {
        count->pending_misses++;
        goto cleanup;
    }
    count->exits_observed++;
    output = bpf_ringbuf_reserve(&ambit_netq2_connect_events, sizeof(*output), 0U);
    if (output == 0) {
        count->ring_reservation_failures++;
        goto cleanup;
    }
    __builtin_memset(output, 0, sizeof(*output));
    output->abi_version = AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V02;
    output->record_type = AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_V02;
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
    output->result_errno = context->ret < 0 ? (ambit_netq2_u32)-context->ret : 0U;
    output->socket_cookie = detail->socket_cookie;
    output->address_family = pending->address_family;
    output->transport_protocol = pending->transport_protocol;
    output->endpoint_kind = pending->endpoint_kind;
    output->remote_port = pending->remote_port;
    output->remote_address_length = pending->remote_address_length;
    output->comm_length = pending->comm_length;
    __builtin_memcpy(output->remote_address, pending->remote_address,
        sizeof(output->remote_address));
    __builtin_memcpy(output->comm, pending->comm, sizeof(output->comm));
    bpf_ringbuf_submit(output, 0U);
    count->ring_events_submitted++;

cleanup:
    (void)bpf_map_delete_elem(&ambit_netq2_connect_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netq2_connect_details, &tid);
    return 0;
}

char LICENSE[] SEC("license") = "GPL";
