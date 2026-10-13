#ifndef AMBIT_NETWORK_DNS_CALIBRATION_ABI_V01_H
#define AMBIT_NETWORK_DNS_CALIBRATION_ABI_V01_H

#if defined(__BPF__)
typedef __u8 ambit_dns_u8;
typedef __u16 ambit_dns_u16;
typedef __u32 ambit_dns_u32;
typedef __u64 ambit_dns_u64;
#else
#include <stdint.h>
typedef uint8_t ambit_dns_u8;
typedef uint16_t ambit_dns_u16;
typedef uint32_t ambit_dns_u32;
typedef uint64_t ambit_dns_u64;
#endif

#define AMBIT_NETWORK_DNS_ABI_V01 1U
#define AMBIT_NETWORK_DNS_RECORD_V01 1U
#define AMBIT_NETWORK_DNS_RECORD_BYTES_V01 1120U
#define AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01 512U
#define AMBIT_NETWORK_DNS_COMM_BYTES_V01 16U

struct ambit_network_dns_config_v01 {
    ambit_dns_u16 abi_version;
    ambit_dns_u16 server_port;
    ambit_dns_u32 subject_pid;
    ambit_dns_u32 subject_tgid;
    ambit_dns_u32 subject_uid;
    ambit_dns_u32 subject_gid;
    ambit_dns_u16 subject_comm_length;
    ambit_dns_u16 reserved16;
    ambit_dns_u8 subject_comm[AMBIT_NETWORK_DNS_COMM_BYTES_V01];
    ambit_dns_u64 target_cgroup_id;
    ambit_dns_u64 network_namespace_inode;
    ambit_dns_u64 reserved;
};

struct ambit_network_dns_counters_v01 {
    ambit_dns_u64 queries_observed;
    ambit_dns_u64 responses_observed;
    ambit_dns_u64 ring_events_submitted;
    ambit_dns_u64 ring_reservation_failures;
    ambit_dns_u64 pending_misses;
    ambit_dns_u64 pending_update_failures;
};

struct ambit_network_dns_record_v01 {
    ambit_dns_u16 abi_version;
    ambit_dns_u16 record_type;
    ambit_dns_u32 record_size;
    ambit_dns_u64 query_boot_ns;
    ambit_dns_u64 response_boot_ns;
    ambit_dns_u64 cgroup_id;
    ambit_dns_u64 network_namespace_inode;
    ambit_dns_u32 query_cpu;
    ambit_dns_u32 response_cpu;
    ambit_dns_u32 pid;
    ambit_dns_u32 tgid;
    ambit_dns_u32 uid;
    ambit_dns_u32 gid;
    ambit_dns_u16 query_payload_length;
    ambit_dns_u16 response_payload_length;
    ambit_dns_u16 query_payload_truncated;
    ambit_dns_u16 response_payload_truncated;
    ambit_dns_u16 comm_length;
    ambit_dns_u16 reserved16[3];
    ambit_dns_u8 comm[AMBIT_NETWORK_DNS_COMM_BYTES_V01];
    ambit_dns_u8 query_payload[AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01];
    ambit_dns_u8 response_payload[AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01];
};

_Static_assert(
    sizeof(struct ambit_network_dns_record_v01)
        == AMBIT_NETWORK_DNS_RECORD_BYTES_V01,
    "network DNS calibration v0.1 ABI size changed"
);

#endif
