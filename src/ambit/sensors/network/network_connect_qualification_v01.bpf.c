#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

#define __BPF__ 1
#include "connect_qualification_abi_v01.h"

struct ambit_sockaddr_in_v01 {
    ambit_netq_u16 family;
    ambit_netq_u16 port;
    ambit_netq_u32 address;
    ambit_netq_u8 zero[8];
};

struct pending_connect_v01 {
    ambit_netq_u64 entry_boot_ns;
    ambit_netq_u64 cgroup_id;
    ambit_netq_u32 entry_cpu;
    ambit_netq_u32 pid;
    ambit_netq_u32 tgid;
    ambit_netq_u32 uid;
    ambit_netq_u32 gid;
    ambit_netq_i32 socket_fd;
    ambit_netq_u8 comm[AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V01];
};

struct socket_detail_v01 {
    ambit_netq_u64 network_namespace_inode;
    ambit_netq_u64 socket_cookie;
    ambit_netq_u16 remote_port;
    ambit_netq_u8 remote_address[AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V01];
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netq_u32);
    __type(value, struct ambit_network_connect_qualification_config_v01);
} ambit_netq_connect_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netq_u32);
    __type(value, struct pending_connect_v01);
} ambit_netq_connect_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netq_u32);
    __type(value, struct socket_detail_v01);
} ambit_netq_connect_details SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netq_u32);
    __type(value, struct ambit_network_connect_qualification_counters_v01);
} ambit_netq_connect_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, 262144);
} ambit_netq_connect_events SEC(".maps");

static __always_inline struct ambit_network_connect_qualification_counters_v01 *
counters(void)
{
    const ambit_netq_u32 key = 0U;

    return bpf_map_lookup_elem(&ambit_netq_connect_counts, &key);
}

static __always_inline int matched_target(ambit_netq_u64 cgroup_id)
{
    const ambit_netq_u32 key = 0U;
    const struct ambit_network_connect_qualification_config_v01 *config =
        bpf_map_lookup_elem(&ambit_netq_connect_config, &key);

    return config != 0
        && config->abi_version == AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V01
        && config->reserved == 0U
        && config->target_cgroup_id != 0U
        && config->target_cgroup_id == cgroup_id;
}

SEC("tracepoint/syscalls/sys_enter_connect")
int on_sys_enter_connect(struct trace_event_raw_sys_enter *context)
{
    struct ambit_network_connect_qualification_counters_v01 *count;
    struct pending_connect_v01 pending = {};
    const ambit_netq_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netq_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_netq_u64 uid_gid = bpf_get_current_uid_gid();
    const ambit_netq_u32 tid = (ambit_netq_u32)pid_tgid;

    if (!matched_target(cgroup_id))
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    count->entries_observed++;
    pending.entry_boot_ns = bpf_ktime_get_boot_ns();
    pending.cgroup_id = cgroup_id;
    pending.entry_cpu = bpf_get_smp_processor_id();
    pending.pid = tid;
    pending.tgid = (ambit_netq_u32)(pid_tgid >> 32U);
    pending.uid = (ambit_netq_u32)uid_gid;
    pending.gid = (ambit_netq_u32)(uid_gid >> 32U);
    pending.socket_fd = (ambit_netq_i32)context->args[0];
    (void)bpf_get_current_comm(pending.comm, sizeof(pending.comm));
    if (bpf_map_update_elem(&ambit_netq_connect_pending, &tid, &pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(
    on_security_socket_connect,
    struct socket *socket,
    struct sockaddr *address,
    int address_length
)
{
    struct ambit_network_connect_qualification_counters_v01 *count;
    struct ambit_sockaddr_in_v01 endpoint = {};
    struct socket_detail_v01 detail = {};
    const ambit_netq_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netq_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_netq_u32 tid = (ambit_netq_u32)pid_tgid;

    if (!matched_target(cgroup_id))
        return 0;
    count = counters();
    if (count == 0 || socket == 0 || socket->sk == 0)
        return 0;
    if (address_length < (int)sizeof(endpoint)
        || bpf_probe_read_kernel(&endpoint, sizeof(endpoint), address) != 0
        || endpoint.family != AMBIT_NETWORK_CONNECT_QUALIFICATION_AF_INET_V01) {
        count->pending_misses++;
        return 0;
    }
    detail.socket_cookie = bpf_get_socket_cookie(socket->sk);
    detail.network_namespace_inode = socket->sk->__sk_common.skc_net.net->ns.inum;
    detail.remote_port = bpf_ntohs(endpoint.port);
    __builtin_memcpy(
        detail.remote_address,
        &endpoint.address,
        sizeof(endpoint.address)
    );
    if (detail.socket_cookie == 0U || detail.network_namespace_inode == 0U
        || detail.remote_port == 0U
        || bpf_map_update_elem(&ambit_netq_connect_details, &tid, &detail, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_sys_exit_connect(struct trace_event_raw_sys_exit *context)
{
    struct ambit_network_connect_qualification_counters_v01 *count;
    struct pending_connect_v01 *pending;
    struct socket_detail_v01 *detail;
    struct ambit_network_connect_qualification_record_v01 *output;
    const ambit_netq_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_netq_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_netq_u32 tid = (ambit_netq_u32)pid_tgid;

    if (!matched_target(cgroup_id))
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netq_connect_pending, &tid);
    detail = bpf_map_lookup_elem(&ambit_netq_connect_details, &tid);
    if (pending == 0 || detail == 0 || context->ret != 0) {
        count->pending_misses++;
        goto cleanup;
    }
    count->exits_observed++;
    output = bpf_ringbuf_reserve(&ambit_netq_connect_events, sizeof(*output), 0U);
    if (output == 0) {
        count->ring_reservation_failures++;
        goto cleanup;
    }
    __builtin_memset(output, 0, sizeof(*output));
    output->abi_version = AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V01;
    output->record_type = AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_V01;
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
    output->result_errno = 0U;
    output->socket_cookie = detail->socket_cookie;
    output->address_family = AMBIT_NETWORK_CONNECT_QUALIFICATION_AF_INET_V01;
    output->transport_protocol = AMBIT_NETWORK_CONNECT_QUALIFICATION_IPPROTO_TCP_V01;
    output->remote_port = detail->remote_port;
    __builtin_memcpy(
        output->remote_address,
        detail->remote_address,
        sizeof(output->remote_address)
    );
    __builtin_memcpy(output->comm, pending->comm, sizeof(output->comm));
    bpf_ringbuf_submit(output, 0U);
    count->ring_events_submitted++;

cleanup:
    (void)bpf_map_delete_elem(&ambit_netq_connect_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netq_connect_details, &tid);
    return 0;
}

char LICENSE[] SEC("license") = "GPL";
