#ifndef AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V01_H
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V01_H

#if defined(__BPF__)
typedef __u8 ambit_netq_u8;
typedef __u16 ambit_netq_u16;
typedef __u32 ambit_netq_u32;
typedef __u64 ambit_netq_u64;
typedef __s32 ambit_netq_i32;
#else
#include <stdint.h>
typedef uint8_t ambit_netq_u8;
typedef uint16_t ambit_netq_u16;
typedef uint32_t ambit_netq_u32;
typedef uint64_t ambit_netq_u64;
typedef int32_t ambit_netq_i32;
#endif

#define AMBIT_NETWORK_CONNECT_QUALIFICATION_ABI_V01 1U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_V01 1U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01 144U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V01 16U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V01 16U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_AF_INET_V01 2U
#define AMBIT_NETWORK_CONNECT_QUALIFICATION_IPPROTO_TCP_V01 6U

struct ambit_network_connect_qualification_config_v01 {
    ambit_netq_u32 abi_version;
    ambit_netq_u32 reserved;
    ambit_netq_u64 target_cgroup_id;
};

struct ambit_network_connect_qualification_counters_v01 {
    ambit_netq_u64 entries_observed;
    ambit_netq_u64 exits_observed;
    ambit_netq_u64 ring_events_submitted;
    ambit_netq_u64 ring_reservation_failures;
    ambit_netq_u64 pending_misses;
    ambit_netq_u64 pending_update_failures;
};

struct ambit_network_connect_qualification_record_v01 {
    ambit_netq_u16 abi_version;
    ambit_netq_u16 record_type;
    ambit_netq_u32 record_size;
    ambit_netq_u64 entry_boot_ns;
    ambit_netq_u64 exit_boot_ns;
    ambit_netq_u64 cgroup_id;
    ambit_netq_u64 network_namespace_inode;
    ambit_netq_u32 entry_cpu;
    ambit_netq_u32 exit_cpu;
    ambit_netq_u32 pid;
    ambit_netq_u32 tgid;
    ambit_netq_u32 uid;
    ambit_netq_u32 gid;
    ambit_netq_i32 socket_fd;
    ambit_netq_u32 result_errno;
    ambit_netq_u64 socket_cookie;
    ambit_netq_u16 address_family;
    ambit_netq_u16 transport_protocol;
    ambit_netq_u16 local_port;
    ambit_netq_u16 remote_port;
    ambit_netq_u8 local_address[AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V01];
    ambit_netq_u8 remote_address[AMBIT_NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V01];
    ambit_netq_u8 comm[AMBIT_NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V01];
    ambit_netq_u32 reserved;
};

_Static_assert(
    sizeof(struct ambit_network_connect_qualification_record_v01)
        == AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01,
    "network connect qualification ABI size changed"
);

#endif
