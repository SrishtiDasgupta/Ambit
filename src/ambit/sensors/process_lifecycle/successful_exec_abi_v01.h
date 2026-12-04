#ifndef AMBIT_SUCCESSFUL_EXEC_ABI_V01_H
#define AMBIT_SUCCESSFUL_EXEC_ABI_V01_H

#ifdef AMBIT_SUCCESSFUL_EXEC_E1
#define AMBIT_SUCCESSFUL_EXEC_ABI_VERSION 3U
#define AMBIT_SBATCH_STDOUT_CAPACITY 64U
#else
#define AMBIT_SUCCESSFUL_EXEC_ABI_VERSION 2U
#endif
#define AMBIT_SUCCESSFUL_EXEC_FILENAME_CAPACITY 512U
#define AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY 1024U
#define AMBIT_SUCCESSFUL_EXEC_ARGV_COMPLETE 1U
#define AMBIT_SUCCESSFUL_EXEC_ARGV_TRUNCATED 2U
#define AMBIT_SUCCESSFUL_EXEC_ARGV_UNAVAILABLE 3U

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
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    ambit_success_u64 stdout_submitted;
    ambit_success_u64 stdout_dropped;
#endif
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
    ambit_success_u64 argv_bytes_total;
    ambit_success_u32 argv_length;
    ambit_success_u32 argv_status;
    ambit_success_u8 argv[AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY];
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    ambit_success_u32 uid;
    ambit_success_u32 gid;
    ambit_success_u32 session_id;
    ambit_success_u32 session_pid_namespace_inode;
#endif
};

#ifdef AMBIT_SUCCESSFUL_EXEC_E1
struct ambit_sbatch_stdout_record_e1 {
    ambit_success_u16 abi_version;
    ambit_success_u16 record_size;
    ambit_success_u32 tgid;
    ambit_success_u64 exec_boot_ns;
    ambit_success_u64 boot_ns;
    ambit_success_u64 bytes_written;
    ambit_success_u8 prefix[AMBIT_SBATCH_STDOUT_CAPACITY];
};
#endif

static inline int ambit_successful_exec_valid_arguments(
    const struct ambit_successful_exec_record_v01 *record)
{
    if (record->argv_length > AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY)
        return 0;
    switch (record->argv_status) {
    case AMBIT_SUCCESSFUL_EXEC_ARGV_COMPLETE:
        if (record->argv_bytes_total != record->argv_length
            || (record->argv_length != 0U && record->argv[record->argv_length - 1U] != 0U))
            return 0;
        break;
    case AMBIT_SUCCESSFUL_EXEC_ARGV_TRUNCATED:
        if (record->argv_length != AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY
            || record->argv_bytes_total <= record->argv_length)
            return 0;
        break;
    case AMBIT_SUCCESSFUL_EXEC_ARGV_UNAVAILABLE:
        if (record->argv_length != 0U || record->argv_bytes_total != 0U)
            return 0;
        break;
    default:
        return 0;
    }
    return 1;
}

#endif /* AMBIT_SUCCESSFUL_EXEC_ABI_V01_H */
