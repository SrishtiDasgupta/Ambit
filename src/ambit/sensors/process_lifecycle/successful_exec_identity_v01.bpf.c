#include "vmlinux.h"

#include <bpf/bpf_core_read.h>
#include <bpf/bpf_helpers.h>

#include "successful_exec_abi_v01.h"

#define AMBIT_SUCCESSFUL_EXEC_BOOTSTRAP_RING_BYTES 4096U
struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_success_u32);
    __type(value, struct ambit_successful_exec_config_v01);
} ambit_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_CGROUP_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_success_u32);
    __type(value, ambit_success_u32);
} ambit_scope SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_success_u32);
    __type(value, struct ambit_successful_exec_counters_v01);
} ambit_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, AMBIT_SUCCESSFUL_EXEC_BOOTSTRAP_RING_BYTES);
} ambit_events SEC(".maps");

static const struct ambit_successful_exec_record_v01 empty_record = {0};

static __always_inline void observe_arguments(
    struct task_struct *task, struct ambit_successful_exec_record_v01 *record)
{
    struct mm_struct *mm = NULL;
    unsigned long start = 0U;
    unsigned long end = 0U;
    ambit_success_u64 total;
    ambit_success_u32 length;

    record->argv_status = AMBIT_SUCCESSFUL_EXEC_ARGV_UNAVAILABLE;
    if (BPF_CORE_READ_INTO(&mm, task, mm) != 0 || mm == NULL
        || BPF_CORE_READ_INTO(&start, mm, arg_start) != 0
        || BPF_CORE_READ_INTO(&end, mm, arg_end) != 0
        || start == 0U || end < start)
        return;
    total = end - start;
    length = total > AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY
        ? AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY : (ambit_success_u32)total;
    if (length > 0U && bpf_probe_read_user(record->argv, length, (const void *)start) != 0)
        return;
    record->argv_bytes_total = total;
    record->argv_length = length;
    record->argv_status = total > AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY
        ? AMBIT_SUCCESSFUL_EXEC_ARGV_TRUNCATED : AMBIT_SUCCESSFUL_EXEC_ARGV_COMPLETE;
}


static __always_inline int matched_scope(ambit_success_u64 cgroup_id)
{
    const ambit_success_u32 key = 0U;
    const struct ambit_successful_exec_config_v01 *config =
        bpf_map_lookup_elem(&ambit_config, &key);

    if (
        config == NULL
        || config->target_cgroup_id == 0U
        || config->reserved != 0U
    )
        return 0;
    if (config->scope_match == AMBIT_SUCCESSFUL_EXEC_SCOPE_EXACT)
        return cgroup_id == config->target_cgroup_id;
    if (
        config->scope_match
        == AMBIT_SUCCESSFUL_EXEC_SCOPE_TARGET_AND_DESCENDANTS
    )
        return bpf_current_task_under_cgroup(&ambit_scope, 0U) == 1;
    return 0;
}


static __always_inline struct ambit_successful_exec_counters_v01 *counts(void)
{
    const ambit_success_u32 key = 0U;

    return bpf_map_lookup_elem(&ambit_counts, &key);
}


static __always_inline ambit_success_u32 device_major(ambit_success_u32 device)
{
    return device >> 20U;
}


static __always_inline ambit_success_u32 device_minor(ambit_success_u32 device)
{
    return device & ((1U << 20U) - 1U);
}


SEC("raw_tracepoint/sched_process_exec")
int on_successful_process_exec(struct bpf_raw_tracepoint_args *context)
{
    struct ambit_successful_exec_counters_v01 *counter;
    struct ambit_successful_exec_record_v01 *record;
    struct task_struct *task = (struct task_struct *)context->args[0];
    const ambit_success_u32 old_pid =
        (ambit_success_u32)context->args[1];
    struct linux_binprm *binary =
        (struct linux_binprm *)context->args[2];
    struct file *file;
    struct inode *inode;
    struct super_block *superblock;
    const char *filename;
    ambit_success_u64 cgroup_id;
    ambit_success_u32 device;
    long filename_result;

    cgroup_id = bpf_get_current_cgroup_id();
    if (!matched_scope(cgroup_id))
        return 0;
    counter = counts();
    if (counter == NULL)
        return 0;
    counter->kernel_events_observed++;
    if (task == NULL || binary == NULL) {
        counter->identity_read_failures++;
        return 0;
    }
    file = BPF_CORE_READ(binary, file);
    if (file == NULL) {
        counter->identity_read_failures++;
        return 0;
    }
    inode = BPF_CORE_READ(file, f_inode);
    if (inode == NULL) {
        counter->identity_read_failures++;
        return 0;
    }
    superblock = BPF_CORE_READ(inode, i_sb);
    filename = BPF_CORE_READ(binary, filename);
    if (superblock == NULL || filename == NULL) {
        counter->identity_read_failures++;
        return 0;
    }
    record = bpf_ringbuf_reserve(
        &ambit_events, sizeof(*record), 0U
    );
    if (record == NULL) {
        counter->ring_reservation_failures++;
        return 0;
    }
    /* Large memset may compile to an unsupported BPF library call. */
    if (bpf_probe_read_kernel(record, sizeof(*record), &empty_record) != 0) {
        bpf_ringbuf_discard(record, 0U);
        counter->identity_read_failures++;
        return 0;
    }
    record->abi_version = AMBIT_SUCCESSFUL_EXEC_ABI_VERSION;
    record->record_size = sizeof(*record);
    record->boot_ns = bpf_ktime_get_boot_ns();
    record->cgroup_id = cgroup_id;
    record->inode = BPF_CORE_READ(inode, i_ino);
    record->file_size = BPF_CORE_READ(inode, i_size);
    record->ctime_seconds = BPF_CORE_READ(inode, i_ctime.tv_sec);
    record->ctime_nanoseconds = BPF_CORE_READ(inode, i_ctime.tv_nsec);
    record->tgid = BPF_CORE_READ(task, tgid);
    record->exec_pid = BPF_CORE_READ(task, pid);
    record->old_pid = old_pid;
    device = BPF_CORE_READ(superblock, s_dev);
    record->device_major = device_major(device);
    record->device_minor = device_minor(device);
    record->file_mode = BPF_CORE_READ(inode, i_mode);
    filename_result = bpf_probe_read_kernel_str(
        record->filename,
        sizeof(record->filename),
        filename
    );
    if (filename_result <= 1) {
        bpf_ringbuf_discard(record, 0U);
        counter->identity_read_failures++;
        return 0;
    }
    if (filename_result >= (long)sizeof(record->filename)) {
        record->filename_length = sizeof(record->filename) - 1U;
        record->filename_truncated = 1U;
    } else {
        record->filename_length = (ambit_success_u16)filename_result - 1U;
    }
    observe_arguments(task, record);
    counter->ring_events_submitted++;
    bpf_ringbuf_submit(record, 0U);
    return 0;
}


char LICENSE[] SEC("license") = "GPL";
