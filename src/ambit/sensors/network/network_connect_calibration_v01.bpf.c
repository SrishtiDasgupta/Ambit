#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_helpers.h>

#define __BPF__ 1
#include "connect_calibration_abi_v01.h"

#define AMBIT_AF_INET_V01 2U

struct ambit_sockaddr_in_v01 {
    ambit_net_u16 family;
    ambit_net_u16 port;
    ambit_net_u32 address;
    ambit_net_u8 zero[8];
};

struct pending_connect_v01 {
    ambit_net_u64 entry_boot_ns;
    ambit_net_u64 cgroup_id;
    ambit_net_u32 entry_cpu;
    ambit_net_u32 pid;
    ambit_net_u32 tgid;
    ambit_net_u32 uid;
    ambit_net_u32 gid;
    ambit_net_i32 socket_fd;
    ambit_net_i32 address_length;
    ambit_net_u16 address_family;
    ambit_net_u16 port;
    ambit_net_u8 address[AMBIT_NETWORK_CONNECT_ADDRESS_BYTES_V01];
    ambit_net_u8 comm[AMBIT_NETWORK_CONNECT_COMM_BYTES_V01];
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_net_u32);
    __type(value, struct ambit_network_connect_calibration_config_v01);
} ambit_net_connect_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 64);
    __type(key, ambit_net_u32);
    __type(value, struct pending_connect_v01);
} ambit_net_connect_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_net_u32);
    __type(value, struct ambit_network_connect_calibration_counters_v01);
} ambit_net_connect_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, 65536);
} ambit_net_connect_events SEC(".maps");

static __always_inline struct ambit_network_connect_calibration_counters_v01 *
counters(void)
{
    const ambit_net_u32 key = 0U;

    return bpf_map_lookup_elem(&ambit_net_connect_counts, &key);
}

static __always_inline int matched_target(
    ambit_net_u64 cgroup_id,
    ambit_net_u32 tgid
)
{
    const ambit_net_u32 key = 0U;
    const struct ambit_network_connect_calibration_config_v01 *config =
        bpf_map_lookup_elem(&ambit_net_connect_config, &key);

    return config != 0
        && config->abi_version == AMBIT_NETWORK_CONNECT_CALIBRATION_ABI_V01
        && config->reserved == 0U
        && config->reserved_2 == 0U
        && config->target_cgroup_id != 0U
        && config->target_tgid != 0U
        && config->target_cgroup_id == cgroup_id
        && config->target_tgid == tgid;
}

SEC("tracepoint/syscalls/sys_enter_connect")
int on_sys_enter_connect(struct trace_event_raw_sys_enter *context)
{
    struct ambit_network_connect_calibration_counters_v01 *count;
    struct pending_connect_v01 pending = {};
    struct ambit_sockaddr_in_v01 socket_address = {};
    const ambit_net_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_net_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_net_u64 uid_gid = bpf_get_current_uid_gid();
    const ambit_net_u32 tid = (ambit_net_u32)pid_tgid;

    if (!matched_target(cgroup_id, (ambit_net_u32)(pid_tgid >> 32U)))
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    count->entries_observed++;
    if ((ambit_net_i32)context->args[2]
            < (ambit_net_i32)sizeof(socket_address)
        || bpf_probe_read_user(
            &socket_address,
            sizeof(socket_address),
            (const void *)context->args[1]
        ) != 0) {
        count->address_read_failures++;
        return 0;
    }
    if (socket_address.family != AMBIT_AF_INET_V01) {
        count->unsupported_families++;
        return 0;
    }
    pending.entry_boot_ns = bpf_ktime_get_boot_ns();
    pending.cgroup_id = cgroup_id;
    pending.entry_cpu = bpf_get_smp_processor_id();
    pending.pid = tid;
    pending.tgid = (ambit_net_u32)(pid_tgid >> 32U);
    pending.uid = (ambit_net_u32)uid_gid;
    pending.gid = (ambit_net_u32)(uid_gid >> 32U);
    pending.socket_fd = (ambit_net_i32)context->args[0];
    pending.address_length = (ambit_net_i32)context->args[2];
    pending.address_family = socket_address.family;
    pending.port = bpf_ntohs(socket_address.port);
    __builtin_memcpy(pending.address, &socket_address.address, sizeof(socket_address.address));
    (void)bpf_get_current_comm(pending.comm, sizeof(pending.comm));
    if (bpf_map_update_elem(&ambit_net_connect_pending, &tid, &pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_sys_exit_connect(struct trace_event_raw_sys_exit *context)
{
    struct ambit_network_connect_calibration_counters_v01 *count;
    struct pending_connect_v01 *pending;
    struct ambit_network_connect_calibration_record_v01 *output;
    const ambit_net_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_net_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_net_u32 tid = (ambit_net_u32)pid_tgid;
    const ambit_net_i64 result = (ambit_net_i64)context->ret;

    if (!matched_target(cgroup_id, (ambit_net_u32)(pid_tgid >> 32U)))
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_net_connect_pending, &tid);
    if (pending == 0) {
        count->pending_misses++;
        return 0;
    }
    count->exits_observed++;
    output = bpf_ringbuf_reserve(&ambit_net_connect_events, sizeof(*output), 0U);
    if (output == 0)
        count->ring_reservation_failures++;
    else {
        __builtin_memset(output, 0, sizeof(*output));
        output->abi_version = AMBIT_NETWORK_CONNECT_CALIBRATION_ABI_V01;
        output->record_type = AMBIT_NETWORK_CONNECT_CALIBRATION_RECORD_V01;
        output->record_size = sizeof(*output);
        output->entry_boot_ns = pending->entry_boot_ns;
        output->exit_boot_ns = bpf_ktime_get_boot_ns();
        output->cgroup_id = pending->cgroup_id;
        output->result = result;
        output->entry_cpu = pending->entry_cpu;
        output->exit_cpu = bpf_get_smp_processor_id();
        output->pid = pending->pid;
        output->tgid = pending->tgid;
        output->uid = pending->uid;
        output->gid = pending->gid;
        output->socket_fd = pending->socket_fd;
        output->address_length = pending->address_length;
        output->result_errno = result < 0 ? (ambit_net_u32)(-result) : 0U;
        output->address_family = pending->address_family;
        output->port = pending->port;
        __builtin_memcpy(output->address, pending->address, sizeof(output->address));
        __builtin_memcpy(output->comm, pending->comm, sizeof(output->comm));
        bpf_ringbuf_submit(output, 0U);
        count->ring_events_submitted++;
    }
    (void)bpf_map_delete_elem(&ambit_net_connect_pending, &tid);
    return 0;
}

char LICENSE[] SEC("license") = "GPL";
