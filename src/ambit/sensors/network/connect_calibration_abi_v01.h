#ifndef AMBIT_NETWORK_CONNECT_CALIBRATION_ABI_V01_H
#define AMBIT_NETWORK_CONNECT_CALIBRATION_ABI_V01_H

#if defined(__BPF__)
typedef __u8 ambit_net_u8;
typedef __u16 ambit_net_u16;
typedef __u32 ambit_net_u32;
typedef __u64 ambit_net_u64;
typedef __s32 ambit_net_i32;
typedef __s64 ambit_net_i64;
#else
#include <stdint.h>
typedef uint8_t ambit_net_u8;
typedef uint16_t ambit_net_u16;
typedef uint32_t ambit_net_u32;
typedef uint64_t ambit_net_u64;
typedef int32_t ambit_net_i32;
typedef int64_t ambit_net_i64;
#endif

#define AMBIT_NETWORK_CONNECT_CALIBRATION_ABI_V01 1U
#define AMBIT_NETWORK_CONNECT_CALIBRATION_RECORD_V01 1U
#define AMBIT_NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01 120U
#define AMBIT_NETWORK_CONNECT_ADDRESS_BYTES_V01 16U
#define AMBIT_NETWORK_CONNECT_COMM_BYTES_V01 16U

struct ambit_network_connect_calibration_config_v01 {
    ambit_net_u32 abi_version;
    ambit_net_u32 reserved;
    ambit_net_u64 target_cgroup_id;
    ambit_net_u32 target_tgid;
    ambit_net_u32 reserved_2;
};

struct ambit_network_connect_calibration_counters_v01 {
    ambit_net_u64 entries_observed;
    ambit_net_u64 exits_observed;
    ambit_net_u64 ring_events_submitted;
    ambit_net_u64 ring_reservation_failures;
    ambit_net_u64 pending_misses;
    ambit_net_u64 pending_update_failures;
    ambit_net_u64 address_read_failures;
    ambit_net_u64 unsupported_families;
};

struct ambit_network_connect_calibration_record_v01 {
    ambit_net_u16 abi_version;
    ambit_net_u16 record_type;
    ambit_net_u32 record_size;
    ambit_net_u64 entry_boot_ns;
    ambit_net_u64 exit_boot_ns;
    ambit_net_u64 cgroup_id;
    ambit_net_i64 result;
    ambit_net_u32 entry_cpu;
    ambit_net_u32 exit_cpu;
    ambit_net_u32 pid;
    ambit_net_u32 tgid;
    ambit_net_u32 uid;
    ambit_net_u32 gid;
    ambit_net_i32 socket_fd;
    ambit_net_i32 address_length;
    ambit_net_u32 result_errno;
    ambit_net_u16 address_family;
    ambit_net_u16 port;
    ambit_net_u8 address[AMBIT_NETWORK_CONNECT_ADDRESS_BYTES_V01];
    ambit_net_u8 comm[AMBIT_NETWORK_CONNECT_COMM_BYTES_V01];
    ambit_net_u32 reserved;
    ambit_net_u32 reserved_2;
};

_Static_assert(
    sizeof(struct ambit_network_connect_calibration_record_v01)
        == AMBIT_NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01,
    "network connect calibration ABI size changed"
);

#endif
