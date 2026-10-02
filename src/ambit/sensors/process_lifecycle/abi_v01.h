#ifndef AMBIT_PROCESS_LIFECYCLE_ABI_V01_H
#define AMBIT_PROCESS_LIFECYCLE_ABI_V01_H

/*
 * AMBIT process-lifecycle ring-buffer ABI v0.1.
 *
 * This is a same-host, native-byte-order transport contract between the eBPF
 * producer and its trusted user-space collector. It is not a persistence
 * format. The versioned JSONL stream is the portable evidence boundary.
 *
 * Producers must zero-initialize each complete record before assigning fields.
 * Consumers must reject non-zero reserved bytes, invalid lengths, unknown
 * types or versions, and a record_size that differs from the selected type.
 */

#define AMBIT_PROCESS_ABI_VERSION 1U

#define AMBIT_PROCESS_RECORD_FORK 1U
#define AMBIT_PROCESS_RECORD_EXEC 2U
#define AMBIT_PROCESS_RECORD_EXIT 3U

#define AMBIT_PROCESS_COMM_CAPACITY 16U
#define AMBIT_PROCESS_EXEC_FILENAME_CAPACITY 512U

/* Compiler-provided exact-width types avoid libc dependencies in BPF builds. */
typedef __UINT8_TYPE__ ambit_u8;
typedef __UINT16_TYPE__ ambit_u16;
typedef __UINT32_TYPE__ ambit_u32;
typedef __UINT64_TYPE__ ambit_u64;
typedef __INT32_TYPE__ ambit_i32;

/*
 * Per-CPU BPF map value owned by the kernel producer. Events are counted only
 * after they match the configured cgroup scope. For a stable terminal sample,
 * kernel_events_observed equals submitted plus reservation failures.
 */
struct ambit_process_kernel_counters_v01 {
    ambit_u64 kernel_events_observed;
    ambit_u64 ring_events_submitted;
    ambit_u64 ring_reservation_failures;
};

/* Common observation fields present at the start of every event record. */
struct ambit_process_event_header_v01 {
    ambit_u16 abi_version;
    ambit_u16 record_type;
    ambit_u32 record_size;
    ambit_u64 boot_ns;
    ambit_u64 cgroup_id;
    ambit_u32 cpu;
    ambit_u32 pid;
    ambit_u32 tgid;
    ambit_u32 uid;
    ambit_u32 gid;
    ambit_u8 comm_len;
    ambit_u8 reserved[3];
    ambit_u8 comm[AMBIT_PROCESS_COMM_CAPACITY];
};

/* sched_process_fork fields, in addition to the common observation. */
struct ambit_process_fork_record_v01 {
    struct ambit_process_event_header_v01 header;
    ambit_u32 parent_pid;
    ambit_u32 child_pid;
    ambit_u8 parent_comm_len;
    ambit_u8 child_comm_len;
    ambit_u8 reserved[6];
    ambit_u8 parent_comm[AMBIT_PROCESS_COMM_CAPACITY];
    ambit_u8 child_comm[AMBIT_PROCESS_COMM_CAPACITY];
};

/*
 * sched_process_exec fields. filename_len counts meaningful bytes and excludes
 * any terminating NUL. filename_truncated is exactly 0 or 1. A value of 1
 * means that the source filename contained more meaningful bytes than fit in
 * filename; it does not mean that the executable identity has been resolved.
 */
struct ambit_process_exec_record_v01 {
    struct ambit_process_event_header_v01 header;
    ambit_u32 pid;
    ambit_u32 old_pid;
    ambit_u16 filename_len;
    ambit_u8 filename_truncated;
    ambit_u8 reserved[5];
    ambit_u8 filename[AMBIT_PROCESS_EXEC_FILENAME_CAPACITY];
};

/* sched_process_exit fields. The tracepoint supplies no exit status. */
struct ambit_process_exit_record_v01 {
    struct ambit_process_event_header_v01 header;
    ambit_u32 pid;
    ambit_i32 priority;
    ambit_u8 comm_len;
    ambit_u8 reserved[7];
    ambit_u8 comm[AMBIT_PROCESS_COMM_CAPACITY];
};

#endif /* AMBIT_PROCESS_LIFECYCLE_ABI_V01_H */
