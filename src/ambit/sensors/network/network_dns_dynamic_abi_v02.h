#ifndef AMBIT_NETWORK_DNS_DYNAMIC_ABI_V02_H
#define AMBIT_NETWORK_DNS_DYNAMIC_ABI_V02_H

#if defined(__BPF__)
typedef __u8 ambit_dns2_u8;
typedef __u16 ambit_dns2_u16;
typedef __u32 ambit_dns2_u32;
typedef __u64 ambit_dns2_u64;
#else
#include <stdint.h>
typedef uint8_t ambit_dns2_u8;
typedef uint16_t ambit_dns2_u16;
typedef uint32_t ambit_dns2_u32;
typedef uint64_t ambit_dns2_u64;
#endif

#define AMBIT_DNS2_RECORD_BYTES 1184U
#define AMBIT_DNS2_PAYLOAD_BYTES 512U
#define AMBIT_DNS2_RING_BYTES 4194304U
#define AMBIT_DNS2_QUERY_RESPONSE 1U
#define AMBIT_DNS2_FAILED_SEND 2U
#define AMBIT_DNS2_WIRE_QUERY 3U
#define AMBIT_DNS2_EXACT 1U
#define AMBIT_DNS2_DESCENDANTS 2U

struct ambit_dns2_config {
    ambit_dns2_u64 target_cgroup_id;
    ambit_dns2_u32 scope_match;
    ambit_dns2_u16 server_port;
    ambit_dns2_u16 abi_version;
};

/* Socket cookies, unlike file descriptors, cannot alias across caller processes.
 * A duplicate outstanding transaction on one socket poisons that key for the
 * capture instead of selecting an arbitrary caller or closest timestamp. */
struct ambit_dns2_key {
    ambit_dns2_u64 socket_cookie;
    ambit_dns2_u16 transaction_id;
    ambit_dns2_u16 reserved16;
    ambit_dns2_u32 reserved32;
};

struct ambit_dns2_record {
    ambit_dns2_u16 abi_version;
    ambit_dns2_u16 record_type;
    ambit_dns2_u32 record_size;
    ambit_dns2_u64 query_boot_ns;
    ambit_dns2_u64 response_boot_ns;
    ambit_dns2_u64 cgroup_id;
    ambit_dns2_u64 network_namespace_inode;
    ambit_dns2_u64 socket_cookie;
    ambit_dns2_u64 task_start_boot_ns;
    ambit_dns2_u64 process_start_boot_ns;
    ambit_dns2_u32 query_cpu;
    ambit_dns2_u32 response_cpu;
    ambit_dns2_u32 pid;
    ambit_dns2_u32 tgid;
    ambit_dns2_u32 uid;
    ambit_dns2_u32 gid;
    ambit_dns2_u16 query_payload_length;
    ambit_dns2_u16 response_payload_length;
    ambit_dns2_u16 query_payload_truncated;
    ambit_dns2_u16 response_payload_truncated;
    ambit_dns2_u16 comm_length;
    ambit_dns2_u16 address_family;
    ambit_dns2_u16 local_port;
    ambit_dns2_u16 server_port;
    ambit_dns2_u16 transaction_id;
    ambit_dns2_u16 result_errno;
    ambit_dns2_u16 reserved16[2];
    ambit_dns2_u8 local_address[16];
    ambit_dns2_u8 server_address[16];
    ambit_dns2_u8 comm[16];
    ambit_dns2_u8 query_payload[AMBIT_DNS2_PAYLOAD_BYTES];
    ambit_dns2_u8 response_payload[AMBIT_DNS2_PAYLOAD_BYTES];
};

#define AMBIT_DNS2_COUNTERS(X) \
    X(sender_calls_observed) X(sender_witnesses_created) X(sender_calls_failed) \
    X(sender_witness_misses) X(sender_witness_conflicts) X(sender_payload_mismatches) \
    X(unsupported_topology) X(identity_read_failures) X(queries_observed) \
    X(responses_observed) X(ring_events_submitted) X(ring_reservation_failures) \
    X(pending_misses) X(pending_update_failures)

struct ambit_dns2_counters {
#define AMBIT_DNS2_FIELD(name) ambit_dns2_u64 name;
    AMBIT_DNS2_COUNTERS(AMBIT_DNS2_FIELD)
#undef AMBIT_DNS2_FIELD
};

_Static_assert(sizeof(struct ambit_dns2_record) == AMBIT_DNS2_RECORD_BYTES,
    "dynamic DNS v0.2 record ABI changed");
_Static_assert(sizeof(struct ambit_dns2_key) == 16U, "dynamic DNS key ABI changed");
_Static_assert(sizeof(struct ambit_dns2_config) == 16U, "dynamic DNS config ABI changed");
#endif
