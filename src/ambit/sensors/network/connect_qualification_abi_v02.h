#ifndef AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V02_H
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V02_H

#if defined(__BPF__)
typedef __u8 ambit_netq2_u8;
typedef __u16 ambit_netq2_u16;
typedef __u32 ambit_netq2_u32;
typedef __u64 ambit_netq2_u64;
typedef __s32 ambit_netq2_i32;
#else
#include <stdint.h>
typedef uint8_t ambit_netq2_u8;
typedef uint16_t ambit_netq2_u16;
typedef uint32_t ambit_netq2_u32;
typedef uint64_t ambit_netq2_u64;
typedef int32_t ambit_netq2_i32;
#endif

#define AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V02 2U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_V02 1U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02 224U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02 108U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02 16U

struct ambit_network_connect_qualification_config_v02 {
    ambit_netq2_u32 abi_version;
    ambit_netq2_u32 reserved;
    ambit_netq2_u64 target_cgroup_id;
};

struct ambit_network_connect_qualification_counters_v02 {
    ambit_netq2_u64 entries_observed;
    ambit_netq2_u64 exits_observed;
    ambit_netq2_u64 ring_events_submitted;
    ambit_netq2_u64 ring_reservation_failures;
    ambit_netq2_u64 pending_misses;
    ambit_netq2_u64 pending_update_failures;
};

struct ambit_network_connect_qualification_record_v02 {
    ambit_netq2_u16 abi_version;
    ambit_netq2_u16 record_type;
    ambit_netq2_u32 record_size;
    ambit_netq2_u64 entry_boot_ns;
    ambit_netq2_u64 exit_boot_ns;
    ambit_netq2_u64 cgroup_id;
    ambit_netq2_u64 network_namespace_inode;
    ambit_netq2_u32 entry_cpu;
    ambit_netq2_u32 exit_cpu;
    ambit_netq2_u32 pid;
    ambit_netq2_u32 tgid;
    ambit_netq2_u32 uid;
    ambit_netq2_u32 gid;
    ambit_netq2_i32 socket_fd;
    ambit_netq2_u32 result_errno;
    ambit_netq2_u64 socket_cookie;
    ambit_netq2_u16 address_family;
    ambit_netq2_u16 transport_protocol;
    ambit_netq2_u16 endpoint_kind;
    ambit_netq2_u16 remote_port;
    ambit_netq2_u16 remote_address_length;
    ambit_netq2_u16 comm_length;
    ambit_netq2_u8 remote_address[AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02];
    ambit_netq2_u8 comm[AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02];
    ambit_netq2_u8 reserved[8];
};

_Static_assert(
    sizeof(struct ambit_network_connect_qualification_record_v02)
        == AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02,
    "network connect qualification v0.2 ABI size changed"
);

#endif
