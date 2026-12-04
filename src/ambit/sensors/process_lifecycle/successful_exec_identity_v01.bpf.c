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
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    long read_result = 0;
#endif

    record->argv_status = AMBIT_SUCCESSFUL_EXEC_ARGV_UNAVAILABLE;
    if (BPF_CORE_READ_INTO(&mm, task, mm) != 0 || mm == NULL
        || BPF_CORE_READ_INTO(&start, mm, arg_start) != 0
        || BPF_CORE_READ_INTO(&end, mm, arg_end) != 0
        || start == 0U || end < start)
        return;
    total = end - start;
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    if (total >= AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY) {
        length = AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY;
        read_result = bpf_probe_read_user(record->argv, AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY, (const void *)start);
    } else {
        length = (ambit_success_u32)total;
        asm volatile ("" : "+r"(length));
        length &= AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY - 1U;
        if (length != 0U)
            read_result = bpf_probe_read_user(record->argv, length, (const void *)start);
    }
    if (read_result != 0)
        return;
#else
    length = total > AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY
        ? AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY : (ambit_success_u32)total;
    if (length > 0U && bpf_probe_read_user(record->argv, length, (const void *)start) != 0)
        return;
#endif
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

#ifdef AMBIT_SUCCESSFUL_EXEC_E1
struct sbatch_task {
    ambit_success_u64 lifetime;
    ambit_success_u64 exec_boot_ns;
    ambit_success_u32 claimed;
    ambit_success_u32 padding;
};

struct sbatch_write {
    ambit_success_u64 exec_boot_ns;
    ambit_success_u64 requested;
    ambit_success_u32 tgid;
    ambit_success_u8 prefix[AMBIT_SBATCH_STDOUT_CAPACITY];
    ambit_success_u32 padding;
};

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_success_u32);
    __type(value, struct sbatch_task);
} ambit_sbatch_tasks SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_success_u32);
    __type(value, struct sbatch_write);
} ambit_sbatch_writes SEC(".maps");

static __always_inline int observe_posix(struct task_struct *task,
                                         struct ambit_successful_exec_record_v01 *record)
{
    struct pid *sid = BPF_CORE_READ(task, signal, pids[PIDTYPE_SID]);
    struct pid_namespace *ns;

    if (sid == NULL)
        return 0;
    ns = BPF_CORE_READ(sid, numbers[0].ns);
    if (ns == NULL || BPF_CORE_READ_INTO(&record->session_id, sid, numbers[0].nr) != 0
        || BPF_CORE_READ_INTO(&record->session_pid_namespace_inode, ns, ns.inum) != 0
        || BPF_CORE_READ_INTO(&record->uid, task, real_cred, uid.val) != 0
        || BPF_CORE_READ_INTO(&record->gid, task, real_cred, gid.val) != 0)
        return 0;
    return record->session_id != 0U && record->session_pid_namespace_inode != 0U;
}

static __always_inline void admit_sbatch(struct task_struct *task,
                                         struct ambit_successful_exec_record_v01 *record,
                                         struct ambit_successful_exec_counters_v01 *counter)
{
    const char path[] = "/usr/bin/sbatch";
    const ambit_success_u32 tgid = record->tgid;
    struct sbatch_task origin = {0};

    if (record->filename_truncated || record->filename_length != sizeof(path) - 1U)
        return;
#pragma unroll
    for (unsigned int index = 0U; index < sizeof(path) - 1U; ++index) {
        if (record->filename[index] != (ambit_success_u8)path[index])
            return;
    }
    origin.lifetime = BPF_CORE_READ(task, group_leader, start_boottime);
    origin.exec_boot_ns = record->boot_ns;
    if (origin.lifetime == 0U || bpf_map_update_elem(&ambit_sbatch_tasks, &tgid, &origin, BPF_ANY) != 0)
        counter->stdout_dropped++;
}

SEC("raw_tracepoint/sys_enter")
int on_sbatch_write_enter(struct bpf_raw_tracepoint_args *context)
{
    struct pt_regs *registers = (struct pt_regs *)context->args[0];
    struct task_struct *task;
    struct sbatch_task *origin;
    struct sbatch_write pending = {0};
    struct ambit_successful_exec_counters_v01 *counter;
    ambit_success_u64 identity;
    ambit_success_u32 tgid, tid;
    const void *buffer;
    long read_result = 0;

    /* Native x86-64 write takes fd, buffer and length in di, si and dx. */
    if (context->args[1] != 1U || BPF_CORE_READ(registers, di) != 1U)
        return 0;
    identity = bpf_get_current_pid_tgid();
    tgid = identity >> 32U;
    tid = (ambit_success_u32)identity;
    origin = bpf_map_lookup_elem(&ambit_sbatch_tasks, &tgid);
    if (origin == NULL || !matched_scope(bpf_get_current_cgroup_id()))
        return 0;
    task = (struct task_struct *)bpf_get_current_task_btf();
    if (origin->lifetime != BPF_CORE_READ(task, group_leader, start_boottime)
        || __sync_val_compare_and_swap(&origin->claimed, 0U, 1U) != 0U)
        return 0;
    pending.exec_boot_ns = origin->exec_boot_ns;
    pending.tgid = tgid;
    pending.requested = BPF_CORE_READ(registers, dx);
    buffer = (const void *)BPF_CORE_READ(registers, si);
    if (pending.requested >= AMBIT_SBATCH_STDOUT_CAPACITY) {
        read_result = bpf_probe_read_user(pending.prefix, AMBIT_SBATCH_STDOUT_CAPACITY, buffer);
    } else if (pending.requested != 0U) {
        ambit_success_u32 length = (ambit_success_u32)pending.requested;
        /* Keep the mask in the BPF program for older verifier range tracking. */
        asm volatile ("" : "+r"(length));
        length &= AMBIT_SBATCH_STDOUT_CAPACITY - 1U;
        read_result = bpf_probe_read_user(pending.prefix, length, buffer);
    }
    if (read_result != 0 || bpf_map_update_elem(&ambit_sbatch_writes, &tid, &pending, BPF_NOEXIST) != 0) {
        counter = counts();
        if (counter != NULL)
            counter->stdout_dropped++;
    }
    return 0;
}

SEC("raw_tracepoint/sys_exit")
int on_sbatch_write_exit(struct bpf_raw_tracepoint_args *context)
{
    const ambit_success_u32 tid = (ambit_success_u32)bpf_get_current_pid_tgid();
    const ambit_success_i64 result = (ambit_success_i64)context->args[1];
    struct sbatch_write *pending = bpf_map_lookup_elem(&ambit_sbatch_writes, &tid);
    struct ambit_successful_exec_counters_v01 *counter;
    struct ambit_sbatch_stdout_record_e1 *output;
    ambit_success_u64 length;

    if (pending == NULL)
        return 0;
    counter = counts();
    if (counter == NULL)
        goto done;
    if (result > 0 && (ambit_success_u64)result > pending->requested) {
        counter->stdout_dropped++;
        goto done;
    }
    output = bpf_ringbuf_reserve(&ambit_events, sizeof(*output), 0U);
    if (output == NULL) {
        counter->stdout_dropped++;
        goto done;
    }
    output->abi_version = AMBIT_SUCCESSFUL_EXEC_ABI_VERSION;
    output->record_size = sizeof(*output);
    output->tgid = pending->tgid;
    output->exec_boot_ns = pending->exec_boot_ns;
    output->boot_ns = bpf_ktime_get_boot_ns();
    output->bytes_written = result > 0 ? (ambit_success_u64)result : 0U;
    length = output->bytes_written;
#pragma unroll
    for (unsigned int index = 0U; index < AMBIT_SBATCH_STDOUT_CAPACITY; ++index)
        output->prefix[index] = index < length ? pending->prefix[index] : 0U;
    counter->stdout_submitted++;
    bpf_ringbuf_submit(output, 0U);
done:
    bpf_map_delete_elem(&ambit_sbatch_writes, &tid);
    return 0;
}

SEC("raw_tracepoint/sched_process_exit")
int on_sbatch_process_exit(struct bpf_raw_tracepoint_args *context)
{
    const ambit_success_u64 identity = bpf_get_current_pid_tgid();
    const ambit_success_u32 tid = (ambit_success_u32)identity;
    (void)context;
    if (bpf_map_delete_elem(&ambit_sbatch_writes, &tid) == 0) {
        struct ambit_successful_exec_counters_v01 *counter = counts();
        if (counter != NULL)
            counter->stdout_dropped++;
    }
    if (tid == (identity >> 32U))
        bpf_map_delete_elem(&ambit_sbatch_tasks, &tid);
    return 0;
}
#endif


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
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    {
        const ambit_success_u32 tgid = bpf_get_current_pid_tgid() >> 32U;
        bpf_map_delete_elem(&ambit_sbatch_tasks, &tgid);
    }
#endif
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
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    if (!observe_posix(task, record)) {
        bpf_ringbuf_discard(record, 0U);
        counter->identity_read_failures++;
        return 0;
    }
    admit_sbatch(task, record, counter);
#endif
    counter->ring_events_submitted++;
    bpf_ringbuf_submit(record, 0U);
    return 0;
}


char LICENSE[] SEC("license") = "GPL";
