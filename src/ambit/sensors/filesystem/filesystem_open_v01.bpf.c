#include "vmlinux.h"

#include <bpf/bpf_core_read.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

#include "filesystem_abi_v01.h"
#include "filesystem_device_identity_v01.h"

#define AMBIT_FILESYSTEM_BOOTSTRAP_RING_BYTES_V01 4096U

struct pending_entry_v01 {
    ambit_fs_u64 entry_boot_ns;
    ambit_fs_u64 cgroup_id;
    ambit_fs_u32 entry_cpu;
    ambit_fs_u32 pid;
    ambit_fs_u32 tgid;
    ambit_fs_u32 uid;
    ambit_fs_u32 gid;
    ambit_fs_u32 flags;
    ambit_fs_u32 mode;
    ambit_fs_i32 dirfd;
    ambit_fs_i32 input_path_status;
    ambit_fs_u16 input_path_length;
    ambit_fs_u8 input_path_truncated;
    ambit_fs_u8 comm_length;
    ambit_fs_u8 comm[AMBIT_FILESYSTEM_COMM_CAPACITY_V01];
    ambit_fs_u8 input_path[AMBIT_FILESYSTEM_PATH_CAPACITY_V01];
};

struct pending_object_v01 {
    ambit_fs_u64 object_boot_ns;
    ambit_fs_u64 mount_namespace_inode;
    ambit_fs_u64 inode;
    ambit_fs_u32 object_cpu;
    ambit_fs_u32 mount_id;
    ambit_fs_u32 device_major;
    ambit_fs_u32 device_minor;
    ambit_fs_i32 dpath_status;
    ambit_fs_u16 resolved_path_length;
    ambit_fs_u8 resolved_path_truncated;
    ambit_fs_u8 enriched;
    ambit_fs_u8 resolved_path[AMBIT_FILESYSTEM_PATH_CAPACITY_V01];
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_fs_u32);
    __type(value, struct ambit_filesystem_config_v01);
} ambit_config SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_CGROUP_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_fs_u32);
    __type(value, ambit_fs_u32);
} ambit_scope SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 16384);
    __type(key, ambit_fs_u32);
    __type(value, struct pending_entry_v01);
} ambit_pending_entry SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 16384);
    __type(key, ambit_fs_u32);
    __type(value, struct pending_object_v01);
} ambit_pending_object SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_fs_u32);
    __type(value, struct ambit_filesystem_kernel_counters_v01);
} ambit_counts SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, AMBIT_FILESYSTEM_BOOTSTRAP_RING_BYTES_V01);
} ambit_events SEC(".maps");

static __always_inline struct ambit_filesystem_kernel_counters_v01 *counters(void)
{
    const ambit_fs_u32 key = 0U;
    return bpf_map_lookup_elem(&ambit_counts, &key);
}

static __always_inline int matched_scope(ambit_fs_u64 cgroup_id)
{
    const ambit_fs_u32 key = 0U;
    const struct ambit_filesystem_config_v01 *config =
        bpf_map_lookup_elem(&ambit_config, &key);

    if (config == 0 || config->target_cgroup_id == 0U || config->reserved != 0U)
        return 0;
    if (config->scope_match == AMBIT_FILESYSTEM_SCOPE_EXACT_V01)
        return cgroup_id == config->target_cgroup_id;
    if (config->scope_match == AMBIT_FILESYSTEM_SCOPE_TARGET_AND_DESCENDANTS_V01)
        return bpf_current_task_under_cgroup(&ambit_scope, 0U) == 1;
    return 0;
}

static __always_inline ambit_fs_u8 canonicalize_comm(
    ambit_fs_u8 value[AMBIT_FILESYSTEM_COMM_CAPACITY_V01]
)
{
    ambit_fs_u8 index;
    ambit_fs_u8 length = AMBIT_FILESYSTEM_COMM_CAPACITY_V01;
    int ended = 0;

#pragma unroll
    for (index = 0U; index < AMBIT_FILESYSTEM_COMM_CAPACITY_V01; ++index) {
        if (ended)
            value[index] = 0U;
        else if (value[index] == 0U) {
            length = index;
            ended = 1;
        }
    }
    return length;
}

static __always_inline void canonicalize_resolved_path_tail(
    struct pending_object_v01 *object
)
{
    int index;

#pragma unroll
    for (index = 0; index < AMBIT_FILESYSTEM_PATH_CAPACITY_V01; ++index) {
        if ((ambit_fs_u16)index >= object->resolved_path_length)
            object->resolved_path[index] = 0U;
    }
}

SEC("tracepoint/syscalls/sys_enter_openat")
int on_sys_enter_openat(struct trace_event_raw_sys_enter *context)
{
    struct ambit_filesystem_kernel_counters_v01 *count;
    struct pending_entry_v01 pending = {};
    const ambit_fs_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_fs_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_fs_u64 uid_gid = bpf_get_current_uid_gid();
    const ambit_fs_u32 tid = (ambit_fs_u32)pid_tgid;
    ambit_fs_u8 input_boundary = 0U;
    long path_status;

    if (!matched_scope(cgroup_id))
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    count->syscall_entries_observed++;
    pending.entry_boot_ns = bpf_ktime_get_boot_ns();
    pending.cgroup_id = cgroup_id;
    pending.entry_cpu = bpf_get_smp_processor_id();
    pending.pid = tid;
    pending.tgid = (ambit_fs_u32)(pid_tgid >> 32U);
    pending.uid = (ambit_fs_u32)uid_gid;
    pending.gid = (ambit_fs_u32)(uid_gid >> 32U);
    pending.dirfd = (ambit_fs_i32)context->args[0];
    pending.flags = (ambit_fs_u32)context->args[2];
    pending.mode = (ambit_fs_u32)context->args[3];
    bpf_get_current_comm(pending.comm, sizeof(pending.comm));
    pending.comm_length = canonicalize_comm(pending.comm);
    path_status = bpf_probe_read_user_str(
        pending.input_path,
        sizeof(pending.input_path),
        (const void *)context->args[1]
    );
    pending.input_path_status = (ambit_fs_i32)path_status;
    if (path_status > 0) {
        pending.input_path_length = (ambit_fs_u16)(path_status - 1);
        if (
            path_status == (long)sizeof(pending.input_path)
            && bpf_probe_read_user(
                &input_boundary,
                sizeof(input_boundary),
                (const char *)context->args[1]
                    + AMBIT_FILESYSTEM_PATH_CAPACITY_V01 - 1U
            ) == 0
        )
            pending.input_path_truncated = input_boundary != 0U;
    }
    if (bpf_map_update_elem(&ambit_pending_entry, &tid, &pending, BPF_NOEXIST) != 0)
        count->pending_update_failures++;
    return 0;
}

#if defined(AMBIT_FILESYSTEM_KERNEL_INPUT_PATH_V01)
SEC("fentry/do_filp_open")
int BPF_PROG(on_kernel_open_path, int dirfd, struct filename *filename)
{
    const ambit_fs_u32 tid = (ambit_fs_u32)bpf_get_current_pid_tgid();
    struct pending_entry_v01 *entry = bpf_map_lookup_elem(&ambit_pending_entry, &tid);
    const char *name;
    ambit_fs_u8 boundary = 0U;
    long status;

    if (entry == 0 || entry->input_path_status > 0 || filename == 0
        || entry->dirfd != dirfd || entry->cgroup_id != bpf_get_current_cgroup_id())
        return 0;
    /* do_filp_open receives the kernel copy after getname has read the argument. */
    name = BPF_CORE_READ(filename, name);
    status = bpf_probe_read_kernel_str(entry->input_path, sizeof(entry->input_path), name);
    if (status > 0) {
        entry->input_path_status = (ambit_fs_i32)status;
        entry->input_path_length = (ambit_fs_u16)(status - 1);
        if (status == (long)sizeof(entry->input_path))
            entry->input_path_truncated = bpf_probe_read_kernel(
                &boundary, sizeof(boundary), name + AMBIT_FILESYSTEM_PATH_CAPACITY_V01 - 1U
            ) != 0 || boundary != 0U;
    }
    return 0;
}
#endif

SEC("fentry/security_file_open")
int BPF_PROG(on_security_file_open, struct file *file)
{
    struct ambit_filesystem_kernel_counters_v01 *count;
    struct pending_entry_v01 *entry;
    struct pending_object_v01 object = {};
    const ambit_fs_u32 tid = (ambit_fs_u32)bpf_get_current_pid_tgid();
    struct inode *inode;
    struct super_block *superblock;
    struct vfsmount *vfsmount;
    struct mount *mount;
    struct task_struct *task;
    ambit_fs_u32 device;
    long path_status;
    int previously_enriched = 0;

    entry = bpf_map_lookup_elem(&ambit_pending_entry, &tid);
    if (entry == 0)
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    {
        const struct pending_object_v01 *previous =
            bpf_map_lookup_elem(&ambit_pending_object, &tid);
        if (previous != 0 && previous->enriched)
            previously_enriched = 1;
    }
    path_status = bpf_d_path(
        &file->f_path, (char *)object.resolved_path, sizeof(object.resolved_path)
    );
    object.dpath_status = (ambit_fs_i32)path_status;
    if (path_status > 0) {
        object.resolved_path_length = (ambit_fs_u16)(path_status - 1);
    }
    canonicalize_resolved_path_tail(&object);
    inode = BPF_CORE_READ(file, f_inode);
    superblock = BPF_CORE_READ(inode, i_sb);
    device = (ambit_fs_u32)BPF_CORE_READ(superblock, s_dev);
    object.inode = (ambit_fs_u64)BPF_CORE_READ(inode, i_ino);
    object.device_major = ambit_filesystem_device_major_v01(device);
    object.device_minor = ambit_filesystem_device_minor_v01(device);
    vfsmount = BPF_CORE_READ(file, f_path.mnt);
    mount = (struct mount *)((char *)vfsmount - __builtin_offsetof(struct mount, mnt));
    object.mount_id = (ambit_fs_u32)BPF_CORE_READ(mount, mnt_id);
    task = (struct task_struct *)bpf_get_current_task();
    object.mount_namespace_inode =
        (ambit_fs_u64)BPF_CORE_READ(task, nsproxy, mnt_ns, ns.inum);
    object.object_boot_ns = bpf_ktime_get_boot_ns();
    object.object_cpu = bpf_get_smp_processor_id();
    object.enriched = 1U;
    if (bpf_map_update_elem(&ambit_pending_object, &tid, &object, BPF_ANY) != 0)
        count->pending_update_failures++;
    else if (object.enriched && !previously_enriched)
        count->objects_enriched++;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_openat")
int on_sys_exit_openat(struct trace_event_raw_sys_exit *context)
{
    struct ambit_filesystem_kernel_counters_v01 *count;
    struct pending_entry_v01 *entry;
    struct pending_object_v01 *object;
    struct ambit_filesystem_open_record_v01 *output;
    const ambit_fs_u64 cgroup_id = bpf_get_current_cgroup_id();
    const ambit_fs_u32 tid = (ambit_fs_u32)bpf_get_current_pid_tgid();
    const ambit_fs_i64 result = (ambit_fs_i64)context->ret;

    if (!matched_scope(cgroup_id))
        return 0;
    count = counters();
    if (count == 0)
        return 0;
    count->syscall_exits_observed++;
    entry = bpf_map_lookup_elem(&ambit_pending_entry, &tid);
    if (entry == 0) {
        /* The entry may predate activation or follow admission shutdown.
         * Retain this fact without guessing its cause. Admitted entry/operation
         * equality independently detects a genuinely missing admitted call. */
        count->unadmitted_exits++;
        return 0;
    }
    count->kernel_operations_observed++;
    object = bpf_map_lookup_elem(&ambit_pending_object, &tid);
    output = bpf_ringbuf_reserve(&ambit_events, sizeof(*output), 0U);
    if (output == 0)
        count->ring_reservation_failures++;
    else {
        __builtin_memset(output, 0, sizeof(*output));
        output->abi_version = AMBIT_FILESYSTEM_ABI_VERSION_V01;
        output->record_type = AMBIT_FILESYSTEM_RECORD_OPEN_V01;
        output->record_size = sizeof(*output);
        output->entry_boot_ns = entry->entry_boot_ns;
        output->exit_boot_ns = bpf_ktime_get_boot_ns();
        output->cgroup_id = entry->cgroup_id;
        output->result = result;
        output->entry_cpu = entry->entry_cpu;
        output->exit_cpu = bpf_get_smp_processor_id();
        output->pid = entry->pid;
        output->tgid = entry->tgid;
        output->uid = entry->uid;
        output->gid = entry->gid;
        output->flags = entry->flags;
        output->mode = entry->mode;
        output->dirfd = entry->dirfd;
        output->result_errno = result < 0 ? (ambit_fs_i32)-result : 0;
        output->input_path_status = entry->input_path_status;
        output->input_path_length = entry->input_path_length;
        output->input_path_truncated = entry->input_path_truncated;
        output->comm_length = entry->comm_length;
        __builtin_memcpy(output->comm, entry->comm, sizeof(output->comm));
        __builtin_memcpy(output->input_path, entry->input_path, sizeof(output->input_path));
        if (object != 0) {
            output->object_boot_ns = object->object_boot_ns;
            output->mount_namespace_inode = object->mount_namespace_inode;
            output->inode = object->inode;
            output->object_cpu = object->object_cpu;
            output->mount_id = object->mount_id;
            output->device_major = object->device_major;
            output->device_minor = object->device_minor;
            output->dpath_status = object->dpath_status;
            output->resolved_path_length = object->resolved_path_length;
            output->resolved_path_truncated = object->resolved_path_truncated;
            output->object_enriched = object->enriched;
            __builtin_memcpy(
                output->resolved_path, object->resolved_path, sizeof(output->resolved_path)
            );
        }
        count->ring_events_submitted++;
        bpf_ringbuf_submit(output, 0U);
    }
    bpf_map_delete_elem(&ambit_pending_object, &tid);
    bpf_map_delete_elem(&ambit_pending_entry, &tid);
    return 0;
}

char LICENSE[] SEC("license") = "GPL";
