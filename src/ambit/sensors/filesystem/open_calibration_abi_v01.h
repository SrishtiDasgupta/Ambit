#ifndef AMBIT_FILESYSTEM_OPEN_CALIBRATION_ABI_V01_H
#define AMBIT_FILESYSTEM_OPEN_CALIBRATION_ABI_V01_H

#define AMBIT_FILESYSTEM_OPEN_CALIBRATION_ABI_V01 1U
#define AMBIT_FILESYSTEM_OPEN_CALIBRATION_RECORD_V01 1U
#define AMBIT_FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01 256U
#define AMBIT_FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01 656U

typedef unsigned char ambit_fs_u8;
typedef unsigned short ambit_fs_u16;
typedef unsigned int ambit_fs_u32;
typedef signed int ambit_fs_i32;
typedef unsigned long long ambit_fs_u64;
typedef signed long long ambit_fs_i64;

struct ambit_filesystem_open_calibration_config_v01 {
    ambit_fs_u64 target_cgroup_id;
    ambit_fs_u32 target_tgid;
    ambit_fs_u32 abi_version;
    ambit_fs_u32 reserved;
};

struct ambit_filesystem_open_calibration_counters_v01 {
    ambit_fs_u64 entries_observed;
    ambit_fs_u64 objects_enriched;
    ambit_fs_u64 exits_observed;
    ambit_fs_u64 ring_events_submitted;
    ambit_fs_u64 ring_reservation_failures;
    ambit_fs_u64 pending_misses;
    ambit_fs_u64 pending_update_failures;
};

struct ambit_filesystem_open_calibration_record_v01 {
    ambit_fs_u16 abi_version;
    ambit_fs_u16 record_type;
    ambit_fs_u32 record_size;
    ambit_fs_u64 entry_boot_ns;
    ambit_fs_u64 object_boot_ns;
    ambit_fs_u64 exit_boot_ns;
    ambit_fs_u64 cgroup_id;
    ambit_fs_i64 result;
    ambit_fs_u64 mount_namespace_inode;
    ambit_fs_u64 inode;
    ambit_fs_u32 entry_cpu;
    ambit_fs_u32 object_cpu;
    ambit_fs_u32 exit_cpu;
    ambit_fs_u32 pid;
    ambit_fs_u32 tgid;
    ambit_fs_u32 uid;
    ambit_fs_u32 gid;
    ambit_fs_u32 flags;
    ambit_fs_u32 mode;
    ambit_fs_u32 mount_id;
    ambit_fs_u32 device_major;
    ambit_fs_u32 device_minor;
    ambit_fs_i32 dirfd;
    ambit_fs_i32 result_errno;
    ambit_fs_i32 dpath_status;
    ambit_fs_i32 input_path_status;
    ambit_fs_u16 input_path_length;
    ambit_fs_u16 resolved_path_length;
    ambit_fs_u8 input_path_truncated;
    ambit_fs_u8 resolved_path_truncated;
    ambit_fs_u8 object_enriched;
    ambit_fs_u8 reserved_byte;
    ambit_fs_u8 input_path[AMBIT_FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01];
    ambit_fs_u8 resolved_path[AMBIT_FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01];
    ambit_fs_u32 reserved_tail[2];
};

_Static_assert(
    sizeof(struct ambit_filesystem_open_calibration_record_v01)
        == AMBIT_FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01,
    "filesystem open calibration ABI size changed"
);

#endif
