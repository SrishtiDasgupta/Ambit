#ifndef AMBIT_PROCESS_LIFECYCLE_DECODER_V01_H
#define AMBIT_PROCESS_LIFECYCLE_DECODER_V01_H

#include <stddef.h>

#include "abi_v01.h"

enum ambit_process_decode_status_v01 {
    AMBIT_PROCESS_DECODE_OK = 0,
    AMBIT_PROCESS_DECODE_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_DECODE_TOO_SHORT = 2,
    AMBIT_PROCESS_DECODE_VERSION = 3,
    AMBIT_PROCESS_DECODE_RECORD_TYPE = 4,
    AMBIT_PROCESS_DECODE_RECORD_SIZE = 5,
    AMBIT_PROCESS_DECODE_RESERVED = 6,
    AMBIT_PROCESS_DECODE_LENGTH = 7,
    AMBIT_PROCESS_DECODE_VALUE = 8,
    AMBIT_PROCESS_DECODE_UNUSED_BYTES = 9
};

struct ambit_process_decoded_common_v01 {
    ambit_u64 boot_ns;
    ambit_u64 cgroup_id;
    ambit_u32 cpu;
    ambit_u32 pid;
    ambit_u32 tgid;
    ambit_u32 uid;
    ambit_u32 gid;
    ambit_u8 comm_len;
    ambit_u8 comm[AMBIT_PROCESS_COMM_CAPACITY];
};

struct ambit_process_decoded_fork_v01 {
    ambit_u32 parent_pid;
    ambit_u32 child_pid;
    ambit_u8 parent_comm_len;
    ambit_u8 child_comm_len;
    ambit_u8 parent_comm[AMBIT_PROCESS_COMM_CAPACITY];
    ambit_u8 child_comm[AMBIT_PROCESS_COMM_CAPACITY];
};

struct ambit_process_decoded_exec_v01 {
    ambit_u32 pid;
    ambit_u32 old_pid;
    ambit_u16 filename_len;
    ambit_u8 filename_truncated;
    ambit_u8 filename[AMBIT_PROCESS_EXEC_FILENAME_CAPACITY];
};

struct ambit_process_decoded_exit_v01 {
    ambit_u32 pid;
    ambit_i32 priority;
    ambit_u8 comm_len;
    ambit_u8 comm[AMBIT_PROCESS_COMM_CAPACITY];
};

struct ambit_process_decoded_event_v01 {
    ambit_u16 record_type;
    struct ambit_process_decoded_common_v01 common;
    union {
        struct ambit_process_decoded_fork_v01 fork;
        struct ambit_process_decoded_exec_v01 exec;
        struct ambit_process_decoded_exit_v01 exit;
    } event;
};

/*
 * Validate and copy one complete ABI v0.1 record.
 *
 * The input need not be naturally aligned. On every failure for which output is
 * non-NULL, output is cleared to all zero bytes. No decoded field aliases input.
 */
enum ambit_process_decode_status_v01 ambit_process_decode_v01(
    const void *data,
    size_t data_size,
    struct ambit_process_decoded_event_v01 *output
);

#endif /* AMBIT_PROCESS_LIFECYCLE_DECODER_V01_H */
