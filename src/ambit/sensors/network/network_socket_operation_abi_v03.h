#ifndef AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03_H
#define AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03_H

#if defined(__BPF__)
typedef __u8 ambit_netop3_u8;
typedef __u16 ambit_netop3_u16;
typedef __u32 ambit_netop3_u32;
typedef __u64 ambit_netop3_u64;
typedef __s32 ambit_netop3_i32;
#else
#include <stdint.h>
typedef uint8_t ambit_netop3_u8;
typedef uint16_t ambit_netop3_u16;
typedef uint32_t ambit_netop3_u32;
typedef uint64_t ambit_netop3_u64;
typedef int32_t ambit_netop3_i32;
#endif

#define AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03 3U
#define AMBIT_NETWORK_SOCKET_OPERATION_RECORD_V03 1U
/* Explicit extension: legacy subtype1 never represents disassociation. */
#define AMBIT_NETWORK_SOCKET_DISCONNECT_RECORD_V01 2U
#define AMBIT_NETWORK_SOCKET_DISCONNECT_OPERATION_V01 8U
/* Failed send/shutdown with known socket identity but no peer; never success. */
#define AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01 3U
/* Successful TCP listener shutdown with a kernel-witnessed local binding. */
#define AMBIT_NETWORK_SOCKET_LISTENER_SHUTDOWN_RECORD_V01 4U
#define AMBIT_NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03 352U
#define AMBIT_NETWORK_SOCKET_OPERATION_ABI_V04 4U
#define AMBIT_NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04 400U
#define AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03 108U
#define AMBIT_NETWORK_SOCKET_COMM_BYTES_V03 16U
/* Additive transport code for connection-oriented local message sockets. */
#define AMBIT_UNIX_SEQPACKET_TRANSPORT_V01 5U

#define AMBIT_NETWORK_SOCKET_ENDPOINT_ABSENT_V03 0U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03 1U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03 2U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_ABSTRACT_V03 3U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03 4U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_NETLINK_RAW_V03 5U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_NETLINK_DATAGRAM_V03 6U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03 0x8000U

struct ambit_network_socket_operation_config_v03 {
    ambit_netop3_u32 abi_version;
    ambit_netop3_u32 scope_match;
    ambit_netop3_u64 target_cgroup_id;
};

/* Diagnostic map key only. It is never emitted as an operation record. */
struct ambit_unsupported_socket_type_v01 {
    ambit_netop3_u64 entry_boot_ns;
    ambit_netop3_u64 cgroup_id;
    ambit_netop3_u32 pid;
    ambit_netop3_u32 tgid;
    ambit_netop3_u16 family;
    ambit_netop3_u16 socket_type;
    ambit_netop3_u16 protocol;
    ambit_netop3_u16 operation;
};

#define AMBIT_UNSUPPORTED_TYPE_EXAMPLES 64U
_Static_assert(sizeof(struct ambit_unsupported_socket_type_v01) == 32U,
    "unsupported socket diagnostic key layout");

struct ambit_network_socket_operation_counters_v03 {
    ambit_netop3_u64 entries_observed;
    ambit_netop3_u64 exits_observed;
    ambit_netop3_u64 ring_events_submitted;
    ambit_netop3_u64 ring_reservation_failures;
    ambit_netop3_u64 pending_misses;
    ambit_netop3_u64 pending_update_failures;
    /* Diagnostic subdivisions.  They never relax the aggregate loss gates. */
    ambit_netop3_u64 detail_capture_failures;
    ambit_netop3_u64 entry_capture_failures;
    ambit_netop3_u64 join_misses;
    ambit_netop3_u64 peer_resolution_misses;
    ambit_netop3_u64 detail_missing_socket;
    ambit_netop3_u64 detail_missing_cookie;
    ambit_netop3_u64 detail_missing_namespace;
    ambit_netop3_u64 detail_unsupported_family;
    ambit_netop3_u64 detail_unsupported_socket_type;
    ambit_netop3_u64 detail_map_update_failures;
    ambit_netop3_u64 peer_connected_state_misses;
    ambit_netop3_u64 peer_user_read_failures;
    ambit_netop3_u64 peer_endpoint_parse_failures;
};

struct ambit_network_socket_operation_record_v03 {
    ambit_netop3_u16 abi_version;
    ambit_netop3_u16 record_type;
    ambit_netop3_u32 record_size;
    ambit_netop3_u64 entry_boot_ns;
    ambit_netop3_u64 exit_boot_ns;
    ambit_netop3_u64 cgroup_id;
    ambit_netop3_u64 network_namespace_inode;
    ambit_netop3_u32 entry_cpu;
    ambit_netop3_u32 exit_cpu;
    ambit_netop3_u32 pid;
    ambit_netop3_u32 tgid;
    ambit_netop3_u32 uid;
    ambit_netop3_u32 gid;
    ambit_netop3_i32 socket_fd;
    ambit_netop3_u32 result_errno;
    ambit_netop3_u64 socket_cookie;
    ambit_netop3_u64 bytes_transferred;
    ambit_netop3_u16 operation;
    ambit_netop3_u16 transport_protocol;
    ambit_netop3_u16 local_address_family;
    ambit_netop3_u16 local_endpoint_kind;
    ambit_netop3_u16 local_port;
    ambit_netop3_u16 local_address_length;
    ambit_netop3_u16 remote_address_family;
    ambit_netop3_u16 remote_endpoint_kind;
    ambit_netop3_u16 remote_port;
    ambit_netop3_u16 remote_address_length;
    ambit_netop3_u16 has_bytes_transferred;
    ambit_netop3_u16 comm_length;
    ambit_netop3_u8 local_address[AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03];
    ambit_netop3_u8 remote_address[AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03];
    ambit_netop3_u8 comm[AMBIT_NETWORK_SOCKET_COMM_BYTES_V03];
    ambit_netop3_u8 reserved[8];
};

_Static_assert(
    sizeof(struct ambit_network_socket_operation_record_v03)
        == AMBIT_NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
    "network socket operation v0.3 ABI size changed"
);

struct ambit_unix_socket_path_context_v01 {
    ambit_netop3_u64 mount_namespace_inode;
    ambit_netop3_u64 socket_inode;
    ambit_netop3_u64 directory_inode;
    ambit_netop3_u32 socket_mount_id;
    ambit_netop3_u32 socket_device;
    ambit_netop3_u32 directory_mount_id;
    ambit_netop3_u32 directory_device;
    ambit_netop3_u64 lookup_boot_ns;
};

struct ambit_network_socket_operation_record_v04 {
    struct ambit_network_socket_operation_record_v03 operation;
    struct ambit_unix_socket_path_context_v01 remote_path;
};

_Static_assert(sizeof(struct ambit_network_socket_operation_record_v04)
    == AMBIT_NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04, "network socket operation v0.4 ABI size changed");

#endif
