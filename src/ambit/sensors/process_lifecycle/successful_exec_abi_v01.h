#ifndef AMBIT_SUCCESSFUL_EXEC_ABI_V01_H
#define AMBIT_SUCCESSFUL_EXEC_ABI_V01_H

#define AMBIT_SUCCESSFUL_EXEC_ABI_VERSION 1U
#define AMBIT_SUCCESSFUL_EXEC_FILENAME_CAPACITY 512U

typedef __UINT8_TYPE__ ambit_success_u8;
typedef __UINT16_TYPE__ ambit_success_u16;
typedef __UINT32_TYPE__ ambit_success_u32;
typedef __UINT64_TYPE__ ambit_success_u64;
typedef __INT64_TYPE__ ambit_success_i64;

struct ambit_successful_exec_config_v01 {
    ambit_success_u64 target_cgroup_id;
    ambit_success_u32 scope_match;
    ambit_success_u32 reserved;
};

#define AMBIT_SUCCESSFUL_EXEC_SCOPE_EXACT 1U
#define AMBIT_SUCCESSFUL_EXEC_SCOPE_TARGET_AND_DESCENDANTS 2U

struct ambit_successful_exec_counters_v01 {
    ambit_success_u64 kernel_events_observed;
    ambit_success_u64 ring_events_submitted;
    ambit_success_u64 ring_reservation_failures;
    ambit_success_u64 identity_read_failures;
};

struct ambit_successful_exec_record_v01 {
    ambit_success_u16 abi_version;
    ambit_success_u16 record_size;
    ambit_success_u32 reserved0;
    ambit_success_u64 boot_ns;
    ambit_success_u64 cgroup_id;
    ambit_success_u64 inode;
    ambit_success_u64 file_size;
    ambit_success_i64 ctime_seconds;
    ambit_success_u32 ctime_nanoseconds;
    ambit_success_u32 tgid;
    ambit_success_u32 exec_pid;
    ambit_success_u32 old_pid;
    ambit_success_u32 device_major;
    ambit_success_u32 device_minor;
    ambit_success_u16 file_mode;
    ambit_success_u16 filename_length;
    ambit_success_u8 filename_truncated;
    ambit_success_u8 reserved1[7];
    ambit_success_u8 filename[AMBIT_SUCCESSFUL_EXEC_FILENAME_CAPACITY];
};

#endif /* AMBIT_SUCCESSFUL_EXEC_ABI_V01_H */
