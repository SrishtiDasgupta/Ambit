#include "vmlinux.h"

#include <bpf/bpf_core_read.h>
#include <bpf/bpf_helpers.h>

#include "abi_v01.h"
#include "bpf_contract_v01.h"

#define AMBIT_PROCESS_BPF_BOOTSTRAP_RING_BYTES 4096U

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_u32);
    __type(value, struct ambit_process_bpf_config_v01);
} ambit_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_CGROUP_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_u32);
    __type(value, ambit_u32);
} ambit_scope SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_u32);
    __type(value, struct ambit_process_kernel_counters_v01);
} ambit_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, AMBIT_PROCESS_BPF_BOOTSTRAP_RING_BYTES);
} ambit_events SEC(".maps");


static __always_inline ambit_u8 canonicalize_comm(
    ambit_u8 value[AMBIT_PROCESS_COMM_CAPACITY]
)
{
    ambit_u8 index;
    ambit_u8 length = AMBIT_PROCESS_COMM_CAPACITY;
    int ended = 0;

#pragma unroll
    for (index = 0U; index < AMBIT_PROCESS_COMM_CAPACITY; ++index) {
        if (ended)
            value[index] = 0U;
        else if (value[index] == 0U) {
            length = index;
            ended = 1;
        }
    }
    return length;
}


static __always_inline int matched_scope(ambit_u64 cgroup_id)
{
    const ambit_u32 key = 0U;
    const struct ambit_process_bpf_config_v01 *config =
        bpf_map_lookup_elem(&ambit_config, &key);

    if (
        config == NULL
        || config->target_cgroup_id == 0U
        || config->reserved != 0U
    )
        return 0;
    if (config->scope_match == AMBIT_PROCESS_BPF_SCOPE_EXACT)
        return cgroup_id == config->target_cgroup_id;
    if (
        config->scope_match
        == AMBIT_PROCESS_BPF_SCOPE_TARGET_AND_DESCENDANTS
    )
        return bpf_current_task_under_cgroup(&ambit_scope, 0U) == 1;
    return 0;
}


static __always_inline struct ambit_process_kernel_counters_v01 *counters(void)
{
    const ambit_u32 key = 0U;

    return bpf_map_lookup_elem(&ambit_counts, &key);
}


static __always_inline void fill_common(
    struct ambit_process_event_header_v01 *header,
    ambit_u16 record_type,
    ambit_u32 record_size,
    ambit_u64 cgroup_id
)
{
    const ambit_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_u64 uid_gid = bpf_get_current_uid_gid();

    header->abi_version = AMBIT_PROCESS_ABI_VERSION;
    header->record_type = record_type;
    header->record_size = record_size;
    header->boot_ns = bpf_ktime_get_boot_ns();
    header->cgroup_id = cgroup_id;
    header->cpu = bpf_get_smp_processor_id();
    header->pid = (ambit_u32)pid_tgid;
    header->tgid = (ambit_u32)(pid_tgid >> 32U);
    header->uid = (ambit_u32)uid_gid;
    header->gid = (ambit_u32)(uid_gid >> 32U);
    bpf_get_current_comm(header->comm, sizeof(header->comm));
    header->comm_len = canonicalize_comm(header->comm);
}


SEC("tracepoint/sched/sched_process_fork")
int on_process_fork(struct trace_event_raw_sched_process_fork *context)
{
    struct ambit_process_kernel_counters_v01 *count;
    struct ambit_process_fork_record_v01 *record;
    const ambit_u64 cgroup_id = bpf_get_current_cgroup_id();

    if (!matched_scope(cgroup_id))
        return 0;
    count = counters();
    if (count == NULL)
        return 0;
    count->kernel_events_observed++;
    record = bpf_ringbuf_reserve(&ambit_events, sizeof(*record), 0U);
    if (record == NULL) {
        count->ring_reservation_failures++;
        return 0;
    }
    __builtin_memset(record, 0, sizeof(*record));
    fill_common(
        &record->header,
        AMBIT_PROCESS_RECORD_FORK,
        sizeof(*record),
        cgroup_id
    );
    record->parent_pid = (ambit_u32)BPF_CORE_READ(context, parent_pid);
    record->child_pid = (ambit_u32)BPF_CORE_READ(context, child_pid);
    bpf_core_read(
        record->parent_comm,
        sizeof(record->parent_comm),
        &context->parent_comm
    );
    bpf_core_read(
        record->child_comm,
        sizeof(record->child_comm),
        &context->child_comm
    );
    record->parent_comm_len = canonicalize_comm(record->parent_comm);
    record->child_comm_len = canonicalize_comm(record->child_comm);
    count->ring_events_submitted++;
    bpf_ringbuf_submit(record, 0U);
    return 0;
}


SEC("tracepoint/sched/sched_process_exec")
int on_process_exec(struct trace_event_raw_sched_process_exec *context)
{
    struct ambit_process_kernel_counters_v01 *count;
    struct ambit_process_exec_record_v01 *record;
    const ambit_u64 cgroup_id = bpf_get_current_cgroup_id();
    ambit_u32 data_location;
    ambit_u32 source_length;
    ambit_u32 filename_length;
    const char *filename;

    if (!matched_scope(cgroup_id))
        return 0;
    count = counters();
    if (count == NULL)
        return 0;
    count->kernel_events_observed++;
    record = bpf_ringbuf_reserve(&ambit_events, sizeof(*record), 0U);
    if (record == NULL) {
        count->ring_reservation_failures++;
        return 0;
    }
    __builtin_memset(record, 0, sizeof(*record));
    fill_common(
        &record->header,
        AMBIT_PROCESS_RECORD_EXEC,
        sizeof(*record),
        cgroup_id
    );
    record->pid = (ambit_u32)BPF_CORE_READ(context, pid);
    record->old_pid = (ambit_u32)BPF_CORE_READ(context, old_pid);
    data_location = BPF_CORE_READ(context, __data_loc_filename);
    source_length = data_location >> 16U;
    filename = (const char *)context + (data_location & 0xffffU);
    if (source_length > 0U)
        source_length--;
    filename_length = source_length;
    if (filename_length > AMBIT_PROCESS_EXEC_FILENAME_CAPACITY)
        filename_length = AMBIT_PROCESS_EXEC_FILENAME_CAPACITY;
    if (filename_length > 0U)
        bpf_probe_read_kernel(record->filename, filename_length, filename);
    record->filename_len = (ambit_u16)filename_length;
    record->filename_truncated =
        source_length > AMBIT_PROCESS_EXEC_FILENAME_CAPACITY;
    count->ring_events_submitted++;
    bpf_ringbuf_submit(record, 0U);
    return 0;
}


SEC("tracepoint/sched/sched_process_exit")
int on_process_exit(struct trace_event_raw_sched_process_template *context)
{
    struct ambit_process_kernel_counters_v01 *count;
    struct ambit_process_exit_record_v01 *record;
    const ambit_u64 cgroup_id = bpf_get_current_cgroup_id();

    if (!matched_scope(cgroup_id))
        return 0;
    count = counters();
    if (count == NULL)
        return 0;
    count->kernel_events_observed++;
    record = bpf_ringbuf_reserve(&ambit_events, sizeof(*record), 0U);
    if (record == NULL) {
        count->ring_reservation_failures++;
        return 0;
    }
    __builtin_memset(record, 0, sizeof(*record));
    fill_common(
        &record->header,
        AMBIT_PROCESS_RECORD_EXIT,
        sizeof(*record),
        cgroup_id
    );
    record->pid = (ambit_u32)BPF_CORE_READ(context, pid);
    record->priority = (ambit_i32)BPF_CORE_READ(context, prio);
    bpf_core_read(record->comm, sizeof(record->comm), &context->comm);
    record->comm_len = canonicalize_comm(record->comm);
    count->ring_events_submitted++;
    bpf_ringbuf_submit(record, 0U);
    return 0;
}


char LICENSE[] SEC("license") = "GPL";
