#include "vmlinux.h"

#include <bpf/bpf_endian.h>
#include <bpf/bpf_core_read.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

#define __BPF__ 1
#include "network_socket_operation_abi_v03.h"

#define AF_UNIX_V03 1U
#define AF_INET_V03 2U
#define AF_INET6_V03 10U
#define AF_NETLINK_V03 16U
#define SOCK_STREAM_V03 1U
#define SOCK_DGRAM_V03 2U
#define SOCK_RAW_V03 3U
#define SOCK_SEQPACKET_V03 5U
#define TCP_V03 6U
#define UDP_V03 17U
#define UNIX_STREAM_V03 1U
#define UNIX_DGRAM_V03 2U
#define NETLINK_RAW_V03 3U
#define NETLINK_DGRAM_V03 4U
#define CONNECTED_STATE_V03 1U
#define TCP_LISTEN_STATE_V03 10U
#define NETLINK_CONNECTED_V03 1U
#define EISCONN_V03 106
#define OP_BIND_V03 1U
#define OP_LISTEN_V03 2U
#define OP_CONNECT_V03 3U
#define OP_ACCEPT_V03 4U
#define OP_SEND_V03 5U
#define OP_RECEIVE_V03 6U
#define OP_SHUTDOWN_V03 7U
#define OP_DISCONNECT_V01 AMBIT_NETWORK_SOCKET_DISCONNECT_OPERATION_V01

#ifndef AMBIT_NETOP3_RING_BYTES
#define AMBIT_NETOP3_RING_BYTES 262144U
#endif

struct endpoint_v03 {
    ambit_netop3_u16 family;
    ambit_netop3_u16 kind;
    ambit_netop3_u16 port;
    ambit_netop3_u16 length;
    ambit_netop3_u8 address[AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03];
};

struct pending_v03 {
    ambit_netop3_u64 entry_boot_ns;
    ambit_netop3_u64 cgroup_id;
    ambit_netop3_u64 peer_address;
    ambit_netop3_u64 peer_length;
    /* Nonzero only for recvmsg(2), whose result updates msg_namelen in the
     * user msghdr rather than a separate socklen_t pointer. */
    ambit_netop3_u64 peer_message;
    ambit_netop3_u32 entry_cpu;
    ambit_netop3_u32 pid;
    ambit_netop3_u32 tgid;
    ambit_netop3_u32 uid;
    ambit_netop3_u32 gid;
    ambit_netop3_i32 socket_fd;
    ambit_netop3_u16 operation;
    ambit_netop3_u16 comm_length;
    /* Syscall entry data was incomplete. Charge the loss only if a later
     * socket hook proves that this candidate was a network operation. */
    ambit_netop3_u8 entry_capture_failed;
    /* Generic descriptor I/O needs a socket file-operation witness; an LSM
     * socket hook during a regular NFS file operation is not that witness. */
    ambit_netop3_u8 descriptor_io_candidate;
    /* Do not turn a failed kernel peer read into an apparently clean absence. */
    ambit_netop3_u8 peer_absence_verified;
    struct endpoint_v03 local;
    struct endpoint_v03 remote;
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
    struct ambit_unix_socket_path_context_v01 remote_path;
    ambit_netop3_u64 lookup_mount_namespace;
    ambit_netop3_u32 lookup_fs_sequence;
#endif
    ambit_netop3_u8 comm[AMBIT_NETWORK_SOCKET_COMM_BYTES_V03];
};

struct detail_v03 {
    ambit_netop3_u64 network_namespace_inode;
    ambit_netop3_u64 socket_cookie;
    ambit_netop3_u16 transport;
    ambit_netop3_u16 netlink_protocol;
    ambit_netop3_u16 family;
    ambit_netop3_u8 sock_state;
    ambit_netop3_u8 destination_port_present;
};

struct socket_key_v03 {
    ambit_netop3_u32 tgid;
    ambit_netop3_i32 fd;
};

struct connected_key_v03 {
    ambit_netop3_u64 socket_cookie;
    ambit_netop3_u64 network_namespace_inode;
};

struct bound_v03 {
    struct endpoint_v03 local;
    struct detail_v03 detail;
};

struct sockaddr_scratch_v03 {
    ambit_netop3_u8 raw[110];
    struct pending_v03 pending;
};

struct socketpair_pending_v03 {
    ambit_netop3_u64 descriptors_address;
    struct connected_key_v03 first;
    struct connected_key_v03 second;
};

/* The first 16 bytes of the Linux userspace msghdr ABI on the supported
 * 64-bit White Lion platform.  Only its peer-address fields are read. */
struct user_msghdr_name_v03 {
    ambit_netop3_u64 name;
    ambit_netop3_u32 name_length;
    ambit_netop3_u32 reserved;
};

struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netop3_u32);
    __type(value, struct ambit_network_socket_operation_config_v03);
} ambit_netop3_lifecycle_config SEC(".maps");

#if defined(AMBIT_NETOP3_SUBTREE) && defined(AMBIT_NETOP3_SCOPE_SET)
#error "subtree and frozen scope-set builds are mutually exclusive"
#endif
#if defined(AMBIT_NETOP3_SUBTREE)
struct {
    __uint(type, BPF_MAP_TYPE_CGROUP_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netop3_u32);
    __type(value, ambit_netop3_u32);
} ambit_net_tree SEC(".maps");
#endif
#if defined(AMBIT_NETOP3_SCOPE_SET)
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 2);
    __type(key, ambit_netop3_u64);
    __type(value, ambit_netop3_u8);
} ambit_netop3_lifecycle_scope SEC(".maps");
#endif

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct pending_v03);
} ambit_netop3_lifecycle_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct detail_v03);
} ambit_netop3_lifecycle_details SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, struct socket_key_v03);
    __type(value, struct bound_v03);
} ambit_netop3_lifecycle_bound SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_LRU_HASH);
    __uint(max_entries, 4096);
    __type(key, struct connected_key_v03);
    __type(value, struct endpoint_v03);
} ambit_netop3_lifecycle_connected SEC(".maps");

#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
struct {
    __uint(type, BPF_MAP_TYPE_LRU_HASH);
    __uint(max_entries, 4096);
    __type(key, struct connected_key_v03);
    __type(value, struct ambit_unix_socket_path_context_v01);
} ambit_netop3_unix_path_peers SEC(".maps");

static __always_inline int pathname_peer(const struct pending_v03 *pending)
{
    return pending->remote.family == AF_UNIX_V03 && pending->remote.length != 0U
        && pending->remote.kind == AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03;
}

static __always_inline void remember_lookup_scope(struct pending_v03 *pending)
{
    struct task_struct *task = (struct task_struct *)bpf_get_current_task();

    if (pending->entry_capture_failed || !pathname_peer(pending) || pending->remote.address[0] == '/')
        return;
    if (BPF_CORE_READ_INTO(&pending->lookup_fs_sequence, task, fs, seq.seqcount.sequence) != 0
        || (pending->lookup_fs_sequence & 1U) != 0U)
        return;
    pending->lookup_mount_namespace = BPF_CORE_READ(task, nsproxy, mnt_ns, ns.inum);
}

static __always_inline void remember_unix_path(struct pending_v03 *pending, struct sock *peer)
{
    struct task_struct *task = (struct task_struct *)bpf_get_current_task();
    struct path socket_path = {}, directory = {};
    struct inode *socket_inode, *directory_inode;
    struct mount *socket_mount, *directory_mount;
    ambit_netop3_u32 sequence;
    /* Ubuntu's build headers predate bpf_core_field_offset(). Kind 0 is
     * the CO-RE byte-offset relocation for the embedded vfsmount. */
    const unsigned long mount_offset = __builtin_preserve_field_info(((struct mount *)0)->mnt, 0);
    struct ambit_unix_socket_path_context_v01 *witness = &pending->remote_path;

    /* Capture the selected peer under the stream-connect hook while the kernel
     * holds it. The address string may name a symlink or an alias. */
    if (pending->lookup_mount_namespace == 0U || peer == 0
        || BPF_CORE_READ(peer, __sk_common.skc_family) != AF_UNIX_V03)
        return;
    /* A task sharing fs_struct may change cwd/root during lookup. Keep the
     * operation unresolved if those inputs cannot be proved stable. */
    if (BPF_CORE_READ_INTO(&sequence, task, fs, seq.seqcount.sequence) != 0
        || sequence != pending->lookup_fs_sequence
        || BPF_CORE_READ(task, nsproxy, mnt_ns, ns.inum) != pending->lookup_mount_namespace)
        return;
    if (BPF_CORE_READ_INTO(&socket_path, (struct unix_sock *)peer, path) != 0
        || BPF_CORE_READ_INTO(&directory, task, fs, pwd) != 0
        || socket_path.dentry == 0 || socket_path.mnt == 0
        || directory.dentry == 0 || directory.mnt == 0)
        return;
    socket_inode = BPF_CORE_READ(socket_path.dentry, d_inode);
    directory_inode = BPF_CORE_READ(directory.dentry, d_inode);
    if (socket_inode == 0 || directory_inode == 0)
        return;
    socket_mount = (struct mount *)((char *)socket_path.mnt - mount_offset);
    directory_mount = (struct mount *)((char *)directory.mnt - mount_offset);
    witness->mount_namespace_inode = pending->lookup_mount_namespace;
    witness->socket_inode = BPF_CORE_READ(socket_inode, i_ino);
    witness->directory_inode = BPF_CORE_READ(directory_inode, i_ino);
    witness->socket_mount_id = BPF_CORE_READ(socket_mount, mnt_id);
    witness->directory_mount_id = BPF_CORE_READ(directory_mount, mnt_id);
    if (BPF_CORE_READ_INTO(&witness->socket_device, socket_inode, i_sb, s_dev) != 0
        || BPF_CORE_READ_INTO(&witness->directory_device, directory_inode, i_sb, s_dev) != 0
        || BPF_CORE_READ_INTO(&sequence, task, fs, seq.seqcount.sequence) != 0
        || sequence != pending->lookup_fs_sequence || witness->socket_inode == 0U
        || witness->directory_inode == 0U || witness->socket_mount_id == 0U
        || witness->directory_mount_id == 0U) {
        __builtin_memset(witness, 0, sizeof(*witness));
        return;
    }
    witness->lookup_boot_ns = bpf_ktime_get_boot_ns();
}
#endif

/* socketpair(2) creates an already-connected pair without calling
 * connect(2).  Keep a short-lived, hook-verified descriptor pointer until
 * syscall exit can safely read the two installed descriptors. */
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct socketpair_pending_v03);
} ambit_netop3_lifecycle_socketpair_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, ambit_netop3_u8);
} ambit_netop3_lifecycle_socketpair_verified SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netop3_u32);
    __type(value, struct sockaddr_scratch_v03);
} ambit_netop3_lifecycle_scratch SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 1);
    __type(key, ambit_netop3_u32);
    __type(value, struct ambit_network_socket_operation_counters_v03);
} ambit_netop3_lifecycle_counts SEC(".maps");

/* Retain a bounded, per-family loss ledger.  Unsupported families remain
 * fail-closed; this map only identifies what must be modelled next. */
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_HASH);
    __uint(max_entries, 16);
    __type(key, ambit_netop3_u16);
    __type(value, ambit_netop3_u64);
} ambit_netop3_lifecycle_unsupported_families SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, AMBIT_UNSUPPORTED_TYPE_EXAMPLES);
    __type(key, struct ambit_unsupported_socket_type_v01);
    __type(value, ambit_netop3_u32);
} ambit_netop3_unsupported_types SEC(".maps");

/* Keep supported sockaddr families whose canonical connect recovery failed
 * separate from genuinely unsupported socket families. */
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_HASH);
    __uint(max_entries, 16);
    __type(key, ambit_netop3_u16);
    __type(value, ambit_netop3_u64);
} ambit_netop3_lifecycle_connect_recovery_families SEC(".maps");

/* Family alone cannot distinguish a short address, an oversized logical
 * sockaddr_storage length, or a failed fixed-width body read.  Retain the
 * exact hook length separately without weakening endpoint validation. */
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_HASH);
    __uint(max_entries, 32);
    __type(key, ambit_netop3_u32);
    __type(value, ambit_netop3_u64);
} ambit_netop3_lifecycle_connect_recovery_lengths SEC(".maps");

/* Diagnostic only: preserve which peer metadata read failed and its syscall
 * shape. Aggregate loss accounting and admission remain unchanged. */
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_HASH);
    __uint(max_entries, 32);
    __type(key, ambit_netop3_u32);
    __type(value, ambit_netop3_u64);
} ambit_netop3_lifecycle_peer_read_contexts SEC(".maps");

static __always_inline ambit_netop3_u32 peer_failure_context_key(
    ambit_netop3_u32 reason, const struct pending_v03 *pending)
{
    return reason | (pending->descriptor_io_candidate != 0U ? 1U << 8U : 0U)
        | (pending->peer_message != 0U ? 1U << 9U : 0U)
        | (pending->peer_address != 0U ? 1U << 10U : 0U)
        | (pending->peer_length != 0U ? 1U << 11U : 0U)
        | ((ambit_netop3_u32)pending->operation << 12U)
        | ((ambit_netop3_u32)pending->remote.family << 16U);
}

static __always_inline void note_peer_context(ambit_netop3_u32 key)
{
    ambit_netop3_u64 *observed = bpf_map_lookup_elem(
        &ambit_netop3_lifecycle_peer_read_contexts, &key);
    if (observed != 0) {
        (*observed)++;
    } else {
        const ambit_netop3_u64 initial = 1U;
        (void)bpf_map_update_elem(&ambit_netop3_lifecycle_peer_read_contexts,
            &key, &initial, BPF_NOEXIST);
    }
}

static __always_inline void note_peer_read_failure(
    ambit_netop3_u32 reason, const struct pending_v03 *pending)
{
    note_peer_context(peer_failure_context_key(reason, pending));
}

/* High bit distinguishes shutdown snapshots from transfer read diagnostics.
 * Store kernel state from the verified socket hook, plus the actual syscall
 * result from the exit. This evidence does not relax the loss gate. */
static __always_inline ambit_netop3_u32 shutdown_peer_context_key(
    const struct pending_v03 *pending, const struct detail_v03 *detail, long result)
{
    const ambit_netop3_u32 error = result < 0 ? (ambit_netop3_u32)-result : 0U;

    return (1U << 31U) | (pending->peer_absence_verified != 0U ? 1U << 30U : 0U)
        | (detail->destination_port_present != 0U ? 1U << 29U : 0U)
        | (((ambit_netop3_u32)detail->family & 0xffU) << 20U)
        | ((ambit_netop3_u32)detail->sock_state << 12U) | (error & 0xfffU);
}

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, AMBIT_NETOP3_RING_BYTES);
} ambit_netop3_lifecycle_events SEC(".maps");

static __always_inline struct ambit_network_socket_operation_counters_v03 *counts(void)
{
    const ambit_netop3_u32 key = 0U;
    return bpf_map_lookup_elem(&ambit_netop3_lifecycle_counts, &key);
}

static __always_inline void note_unsupported_socket_type(const struct pending_v03 *pending,
    ambit_netop3_u16 family, ambit_netop3_u16 socket_type, ambit_netop3_u16 protocol)
{
    const struct ambit_unsupported_socket_type_v01 event = {
        .entry_boot_ns = pending->entry_boot_ns, .cgroup_id = pending->cgroup_id,
        .pid = pending->pid, .tgid = pending->tgid, .family = family,
        .socket_type = socket_type, .protocol = protocol, .operation = pending->operation
    };
    const ambit_netop3_u32 present = 1U;

    (void)bpf_map_update_elem(&ambit_netop3_unsupported_types, &event, &present, BPF_NOEXIST);
}

static __always_inline void note_unsupported_family(ambit_netop3_u16 family)
{
    ambit_netop3_u64 *observed = bpf_map_lookup_elem(
        &ambit_netop3_lifecycle_unsupported_families, &family);

    if (observed != 0) {
        (*observed)++;
    } else {
        const ambit_netop3_u64 initial = 1U;

        (void)bpf_map_update_elem(&ambit_netop3_lifecycle_unsupported_families,
            &family, &initial, BPF_NOEXIST);
    }
}

static __always_inline void note_connect_recovery_family(ambit_netop3_u16 family)
{
    ambit_netop3_u64 *observed = bpf_map_lookup_elem(
        &ambit_netop3_lifecycle_connect_recovery_families, &family);

    if (observed != 0) {
        (*observed)++;
    } else {
        const ambit_netop3_u64 initial = 1U;

        (void)bpf_map_update_elem(
            &ambit_netop3_lifecycle_connect_recovery_families,
            &family, &initial, BPF_NOEXIST);
    }
}

static __always_inline void note_connect_recovery_length(ambit_netop3_u32 length)
{
    ambit_netop3_u64 *observed = bpf_map_lookup_elem(
        &ambit_netop3_lifecycle_connect_recovery_lengths, &length);

    if (observed != 0) {
        (*observed)++;
    } else {
        const ambit_netop3_u64 initial = 1U;

        (void)bpf_map_update_elem(
            &ambit_netop3_lifecycle_connect_recovery_lengths,
            &length, &initial, BPF_NOEXIST);
    }
}

static __always_inline int matched(void)
{
    const ambit_netop3_u32 key = 0U;
    const struct ambit_network_socket_operation_config_v03 *config =
        bpf_map_lookup_elem(&ambit_netop3_lifecycle_config, &key);
    const ambit_netop3_u64 current = bpf_get_current_cgroup_id();

    if (config == 0
        || config->abi_version != AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03)
        return 0;
    if (config->scope_match == 0U)
        return config->target_cgroup_id == current;
#if defined(AMBIT_NETOP3_SUBTREE)
    if (config->scope_match == 2U)
        return bpf_current_task_under_cgroup(&ambit_net_tree, 0U) == 1;
#endif
#if defined(AMBIT_NETOP3_SCOPE_SET)
    if (config->scope_match == 1U)
        return bpf_map_lookup_elem(&ambit_netop3_lifecycle_scope, &current) != 0;
#endif
    return 0;
}

static __always_inline int endpoint_from_user(
    struct endpoint_v03 *endpoint, const void *address, ambit_netop3_u32 size)
{
    const ambit_netop3_u32 key = 0U;
    struct sockaddr_scratch_v03 *scratch;
    ambit_netop3_u16 family;
    long result;
    ambit_netop3_u32 index;

    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &key);
    if (scratch == 0 || address == 0 || size < 2U
        || bpf_probe_read_user(&family, sizeof(family), address) != 0)
        return -1;
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    endpoint->family = family;
    if (family == AF_INET_V03 && size >= 16U) {
        ambit_netop3_u16 port;
        if (bpf_probe_read_user(scratch->raw, 16U, address) != 0)
            return -1;
        __builtin_memcpy(&port, scratch->raw + 2, sizeof(port));
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
        endpoint->port = bpf_ntohs(port);
        endpoint->length = 4U;
        __builtin_memcpy(endpoint->address, scratch->raw + 4, 4U);
        return 0;
    }
    if (family == AF_INET6_V03 && size >= 28U) {
        ambit_netop3_u16 port;
        if (bpf_probe_read_user(scratch->raw, 28U, address) != 0)
            return -1;
        __builtin_memcpy(&port, scratch->raw + 2, sizeof(port));
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
        endpoint->port = bpf_ntohs(port);
        endpoint->length = 16U;
        __builtin_memcpy(endpoint->address, scratch->raw + 8, 16U);
        return 0;
    }
    if (family == AF_NETLINK_V03 && size >= 12U) {
        ambit_netop3_u32 port_id;
        ambit_netop3_u32 groups;

        if (bpf_probe_read_user(scratch->raw, 12U, address) != 0)
            return -1;
        __builtin_memcpy(&port_id, scratch->raw + 4, sizeof(port_id));
        __builtin_memcpy(&groups, scratch->raw + 8, sizeof(groups));
        endpoint->length = 10U;
        port_id = bpf_htonl(port_id);
        groups = bpf_htonl(groups);
        __builtin_memcpy(endpoint->address + 2, &port_id, sizeof(port_id));
        __builtin_memcpy(endpoint->address + 6, &groups, sizeof(groups));
        return 0;
    }
    if (family != AF_UNIX_V03)
        return -1;
    if (size > sizeof(scratch->raw))
        return -1;
    if (size == 2U) {
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03;
        return 0;
    }
    if (bpf_probe_read_user(scratch->raw + 2, 1U,
            (const char *)address + 2) != 0)
        return -1;
    if (scratch->raw[2] == 0U) {
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_ABSTRACT_V03;
        endpoint->length = size - 2U;
        if (endpoint->length > sizeof(endpoint->address)) {
            endpoint->length = sizeof(endpoint->address);
            endpoint->kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
        }
#pragma unroll
        for (index = 0; index < AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03; index++) {
            if ((ambit_netop3_u16)index < endpoint->length
                && bpf_probe_read_user(&endpoint->address[index], 1U,
                    (const char *)address + 2 + index) != 0)
                return -1;
        }
        return 0;
    }
    endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03;
    result = bpf_probe_read_user_str(endpoint->address, sizeof(endpoint->address),
        (const char *)address + 2);
    if (result <= 1)
        return -1;
    endpoint->length = result > (long)sizeof(endpoint->address)
        ? sizeof(endpoint->address) : (ambit_netop3_u16)result - 1U;
    if (result >= (long)sizeof(endpoint->address))
        endpoint->kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
    return 0;
}

static __always_inline int endpoint_from_kernel_address(
    struct endpoint_v03 *endpoint, const struct sockaddr *address,
    ambit_netop3_u32 size)
{
    const ambit_netop3_u32 key = 0U;
    struct sockaddr_scratch_v03 *scratch;
    ambit_netop3_u16 family;
    long result;
    ambit_netop3_u32 index;

    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &key);
    if (scratch == 0 || address == 0 || size < 2U
        || bpf_probe_read_kernel(&family, sizeof(family), address) != 0)
        return -1;
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    endpoint->family = family;
    if (family == AF_INET_V03 && size >= 16U) {
        ambit_netop3_u16 port;
        if (bpf_probe_read_kernel(scratch->raw, 16U, address) != 0)
            return -1;
        __builtin_memcpy(&port, scratch->raw + 2, sizeof(port));
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
        endpoint->port = bpf_ntohs(port);
        endpoint->length = 4U;
        __builtin_memcpy(endpoint->address, scratch->raw + 4, 4U);
        return 0;
    }
    if (family == AF_INET6_V03 && size >= 28U) {
        ambit_netop3_u16 port;
        if (bpf_probe_read_kernel(scratch->raw, 28U, address) != 0)
            return -1;
        __builtin_memcpy(&port, scratch->raw + 2, sizeof(port));
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
        endpoint->port = bpf_ntohs(port);
        endpoint->length = 16U;
        __builtin_memcpy(endpoint->address, scratch->raw + 8, 16U);
        return 0;
    }
    if (family == AF_NETLINK_V03 && size >= 12U) {
        ambit_netop3_u32 port_id;
        ambit_netop3_u32 groups;

        if (bpf_probe_read_kernel(scratch->raw, 12U, address) != 0)
            return -1;
        __builtin_memcpy(&port_id, scratch->raw + 4, sizeof(port_id));
        __builtin_memcpy(&groups, scratch->raw + 8, sizeof(groups));
        endpoint->length = 10U;
        port_id = bpf_htonl(port_id);
        groups = bpf_htonl(groups);
        __builtin_memcpy(endpoint->address + 2, &port_id, sizeof(port_id));
        __builtin_memcpy(endpoint->address + 6, &groups, sizeof(groups));
        return 0;
    }
    if (family != AF_UNIX_V03)
        return -1;
    if (size > sizeof(scratch->raw))
        return -1;
    if (size == 2U) {
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03;
        return 0;
    }
    if (bpf_probe_read_kernel(scratch->raw + 2, 1U,
            (const char *)address + 2) != 0)
        return -1;
    if (scratch->raw[2] == 0U) {
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_ABSTRACT_V03;
        endpoint->length = size - 2U;
        if (endpoint->length > sizeof(endpoint->address)) {
            endpoint->length = sizeof(endpoint->address);
            endpoint->kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
        }
#pragma unroll
        for (index = 0; index < AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03; index++) {
            if ((ambit_netop3_u16)index < endpoint->length
                && bpf_probe_read_kernel(&endpoint->address[index], 1U,
                    (const char *)address + 2 + index) != 0)
                return -1;
        }
        return 0;
    }
    endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03;
    result = bpf_probe_read_kernel_str(endpoint->address,
        sizeof(endpoint->address), (const char *)address + 2);
    if (result <= 1)
        return -1;
    endpoint->length = result > (long)sizeof(endpoint->address)
        ? sizeof(endpoint->address) : (ambit_netop3_u16)result - 1U;
    if (result >= (long)sizeof(endpoint->address))
        endpoint->kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
    return 0;
}

/* Only connect(2) gives AF_UNSPEC disassociation semantics. Do not weaken the
 * endpoint parser used by bind/send/receive or turn zero bytes into a peer. */
static __always_inline int connect_address_from_user(
    struct pending_v03 *pending, const void *address, ambit_netop3_u32 size)
{
    ambit_netop3_u16 family;

    if (address == 0 || size < 2U || size > 128U
        || bpf_probe_read_user(&family, sizeof(family), address) != 0)
        return -1;
    pending->operation = family == 0U ? OP_DISCONNECT_V01 : OP_CONNECT_V03;
    __builtin_memset(&pending->remote, 0, sizeof(pending->remote));
    return family == 0U ? 0 : endpoint_from_user(&pending->remote, address, size);
}

static __always_inline int connect_address_from_kernel(
    struct pending_v03 *pending, const struct sockaddr *address, ambit_netop3_u32 size)
{
    ambit_netop3_u16 family;

    if (address == 0 || size < 2U || size > 128U
        || bpf_probe_read_kernel(&family, sizeof(family), address) != 0)
        return -1;
    pending->operation = family == 0U ? OP_DISCONNECT_V01 : OP_CONNECT_V03;
    __builtin_memset(&pending->remote, 0, sizeof(pending->remote));
    return family == 0U ? 0 : endpoint_from_kernel_address(&pending->remote, address, size);
}

static __always_inline void restore_connected_peer(struct pending_v03 *pending,
    const struct detail_v03 *detail)
{
    const struct connected_key_v03 key = {
        .socket_cookie = detail->socket_cookie,
        .network_namespace_inode = detail->network_namespace_inode,
    };
    const struct endpoint_v03 *connected =
        bpf_map_lookup_elem(&ambit_netop3_lifecycle_connected, &key);

    if (connected != 0)
        __builtin_memcpy(&pending->remote, connected, sizeof(*connected));
}

static __always_inline void update_connected_peer(struct pending_v03 *pending,
    const struct connected_key_v03 *key, long result)
{
    struct ambit_network_socket_operation_counters_v03 *count = counts();
    ambit_netop3_i32 removed;

    if ((pending->operation != OP_CONNECT_V03 && pending->operation != OP_DISCONNECT_V01)
        || key->socket_cookie == 0U || key->network_namespace_inode == 0U)
        return;
    /* A disconnect has no target peer; a failed connect leaves current state
     * unestablished. Never keep a prior association as fresh evidence. */
    /* The verifier can replace the helper by the map's int-returning native
     * operation. Read errno at its signed 32-bit width: a zero-extended
     * -ENOENT register value is ordinary absence, not an update failure. */
    removed = (ambit_netop3_i32)bpf_map_delete_elem(&ambit_netop3_lifecycle_connected, key);
    if (removed != 0 && removed != -2 && count != 0) /* -ENOENT is ordinary absence. */
        count->pending_update_failures++;
    if (pending->operation == OP_CONNECT_V03 && result == 0
        && pending->entry_capture_failed == 0U
        && bpf_map_update_elem(&ambit_netop3_lifecycle_connected, key,
            &pending->remote, BPF_ANY) != 0 && count != 0)
        count->pending_update_failures++;
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
    /* EISCONN leaves the already-established stream on the same kernel socket. */
    if (pending->operation == OP_CONNECT_V03 && result == -EISCONN_V03)
        return;
    removed = (ambit_netop3_i32)bpf_map_delete_elem(&ambit_netop3_unix_path_peers, key);
    if (removed != 0 && removed != -2 && count != 0)
        count->pending_update_failures++;
    if (pending->operation == OP_CONNECT_V03 && result == 0
        && pending->entry_capture_failed == 0U && pending->remote_path.lookup_boot_ns != 0U
        && bpf_map_update_elem(&ambit_netop3_unix_path_peers, key,
            &pending->remote_path, BPF_ANY) != 0 && count != 0)
        count->pending_update_failures++;
#endif
}

static __always_inline void unnamed_unix_endpoint(struct endpoint_v03 *endpoint)
{
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    endpoint->family = AF_UNIX_V03;
    endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03;
}

static __always_inline int receive_without_peer_name(
    struct endpoint_v03 *endpoint, ambit_netop3_u16 transport, ambit_netop3_u32 size)
{
    /* A zero-length result supplies no new address. Preserve independently
     * captured peer state, including absence; it does not prove unnamed Unix. */
    if (size == 0U)
        return 0;
    if (size == 2U && (transport == UNIX_STREAM_V03 || transport == UNIX_DGRAM_V03
        || transport == AMBIT_UNIX_SEQPACKET_TRANSPORT_V01)) {
        unnamed_unix_endpoint(endpoint);
        return 0;
    }
    return -1;
}

static __always_inline int endpoint_from_kernel_unix_peer(
    struct endpoint_v03 *endpoint, struct sock *socket)
{
    const ambit_netop3_u32 key = 0U;
    struct sockaddr_scratch_v03 *scratch;
    struct unix_sock *unix_socket;
    struct unix_sock *unix_peer;
    struct sock *peer;
    struct unix_address *address;
    ambit_netop3_u32 size;
    ambit_netop3_u32 index;
    long result;

    if (socket == 0 || socket->__sk_common.skc_family != AF_UNIX_V03)
        return -1;
    unix_socket = (struct unix_sock *)socket;
    /* A cast does not change the verifier's PTR_TO_BTF_ID type: the peer
     * value originates as struct sock *.  Read both Unix-only pointers with
     * the kernel helper so the 5.15 verifier does not reject unix_sock.addr
     * as an out-of-bounds struct-sock access. */
    if (bpf_probe_read_kernel(&peer, sizeof(peer), &unix_socket->peer) != 0
        || peer == 0)
        return -1;
    unix_peer = (struct unix_sock *)peer;
    if (bpf_probe_read_kernel(&address, sizeof(address), &unix_peer->addr) != 0)
        return -1;
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    endpoint->family = AF_UNIX_V03;
    if (address == 0) {
        unnamed_unix_endpoint(endpoint);
        return 0;
    }
    /* Helper-loaded pointers are scalar values to the verifier.  Every
     * Unix-only field read below must therefore use a probe helper too. */
    if (bpf_probe_read_kernel(&size, sizeof(size), &address->len) != 0
        || size < 2U)
        return -1;
    if (size == 2U) {
        unnamed_unix_endpoint(endpoint);
        return 0;
    }
    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &key);
    if (scratch == 0)
        return -1;
    if (size > sizeof(scratch->raw))
        size = sizeof(scratch->raw);
    if (bpf_probe_read_kernel(scratch->raw, size, &address->name) != 0)
        return -1;
    if (scratch->raw[2] == 0U) {
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_ABSTRACT_V03;
        endpoint->length = size - 2U;
        if (endpoint->length > sizeof(endpoint->address)) {
            endpoint->length = sizeof(endpoint->address);
            endpoint->kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
        }
#pragma unroll
        for (index = 0U; index < AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03; index++) {
            if (index < endpoint->length)
                endpoint->address[index] = scratch->raw[index + 2U];
        }
        return 0;
    }
    endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_PATHNAME_V03;
    result = bpf_probe_read_kernel_str(endpoint->address, sizeof(endpoint->address),
        (const char *)&address->name + 2);
    if (result <= 1)
        return -1;
    endpoint->length = result > (long)sizeof(endpoint->address)
        ? sizeof(endpoint->address) : (ambit_netop3_u16)result - 1U;
    if (result >= (long)sizeof(endpoint->address))
        endpoint->kind |= AMBIT_NETWORK_SOCKET_ENDPOINT_TRUNCATED_V03;
    return 0;
}

static __always_inline int endpoint_from_kernel_inet_peer(
    struct endpoint_v03 *endpoint, struct sock *socket)
{
    ambit_netop3_u16 family;
    ambit_netop3_u16 port;
    ambit_netop3_u8 state;

    if (socket == 0)
        return -1;
    family = socket->__sk_common.skc_family;
    state = socket->__sk_common.skc_state;
    if (family != AF_INET_V03 && family != AF_INET6_V03)
        return -1;
    /* A TCP peer remains identified during FIN_WAIT1 (4), FIN_WAIT2 (5),
     * CLOSE_WAIT (8), LAST_ACK (9), and CLOSING (11). In particular, the
     * accepted endpoint can enter CLOSE_WAIT before its own shutdown hook.
     * These states describe identity, not syscall success. Exclude LISTEN,
     * handshake, CLOSED and TIME_WAIT; connected UDP still requires state 1.
     * Read the tuple from this socket, never infer it from a prior fd/name. */
    if (socket->sk_protocol == TCP_V03) {
        if (state != CONNECTED_STATE_V03 && state != 4U && state != 5U
            && state != 8U && state != 9U && state != 11U)
            return -1;
    } else if (socket->sk_protocol != UDP_V03 || state != CONNECTED_STATE_V03)
        return -1;
    port = bpf_ntohs(socket->__sk_common.skc_dport);
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    endpoint->family = family;
    endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
    endpoint->port = port;
    if (family == AF_INET_V03) {
        endpoint->length = 4U;
        if (bpf_probe_read_kernel(endpoint->address, endpoint->length,
                &socket->__sk_common.skc_daddr) != 0)
            return -1;
    } else {
        endpoint->length = 16U;
        if (bpf_probe_read_kernel(endpoint->address, endpoint->length,
                &socket->__sk_common.skc_v6_daddr) != 0)
            return -1;
    }
    return 0;
}

static __always_inline int endpoint_from_kernel_netlink_peer(
    struct endpoint_v03 *endpoint, struct sock *socket)
{
    struct netlink_sock *netlink_socket;
    ambit_netop3_u32 port_id;
    ambit_netop3_u32 group_index;
    ambit_netop3_u32 group_mask;

    if (socket == 0 || socket->__sk_common.skc_family != AF_NETLINK_V03
        || socket->__sk_common.skc_state != NETLINK_CONNECTED_V03)
        return -1;
    netlink_socket = (struct netlink_sock *)socket;
    if (bpf_probe_read_kernel(&port_id, sizeof(port_id),
            &netlink_socket->dst_portid) != 0
        || bpf_probe_read_kernel(&group_index, sizeof(group_index),
            &netlink_socket->dst_group) != 0)
        return -1;
    /* Linux stores the connected Netlink destination as a one-based group
     * index. The sockaddr_nl and AMBIT endpoint ABIs use its 32-bit mask. */
    if (group_index > 32U)
        return -1;
    group_mask = group_index == 0U ? 0U : 1U << (group_index - 1U);
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    endpoint->family = AF_NETLINK_V03;
    endpoint->length = 10U;
    port_id = bpf_htonl(port_id);
    group_mask = bpf_htonl(group_mask);
    __builtin_memcpy(endpoint->address + 2, &port_id, sizeof(port_id));
    __builtin_memcpy(endpoint->address + 6, &group_mask, sizeof(group_mask));
    return 0;
}

/* Read the actual local tuple, including accepted sockets whose binding was
 * inherited from a listener rather than created by an in-scope bind syscall.
 * Return 1 for an unbound socket (connect's security hook can precede autobind),
 * and -1 for a failed read. Never manufacture a local endpoint from a peer. */
static __always_inline int endpoint_from_kernel_inet_local(
    struct endpoint_v03 *endpoint, struct sock *socket)
{
    ambit_netop3_u16 family = socket->__sk_common.skc_family;
    ambit_netop3_u16 port = socket->__sk_common.skc_num;

    if (family != AF_INET_V03 && family != AF_INET6_V03)
        return -1;
    if (port == 0U)
        return 1;
    __builtin_memset(endpoint, 0, sizeof(*endpoint));
    if (family == AF_INET_V03) {
        if (bpf_probe_read_kernel(endpoint->address, 4U,
                &socket->__sk_common.skc_rcv_saddr) != 0)
            return -1;
        endpoint->length = 4U;
    } else {
        if (bpf_probe_read_kernel(endpoint->address, 16U,
                &socket->__sk_common.skc_v6_rcv_saddr) != 0)
            return -1;
        endpoint->length = 16U;
    }
    endpoint->family = family;
    endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03;
    endpoint->port = port;
    return 0;
}

static __always_inline int endpoint_from_kernel_connected_peer(
    struct endpoint_v03 *endpoint, struct sock *socket)
{
    if (socket == 0)
        return -1;
    if (socket->__sk_common.skc_family == AF_UNIX_V03)
        return endpoint_from_kernel_unix_peer(endpoint, socket);
    if (socket->__sk_common.skc_family == AF_INET_V03
        || socket->__sk_common.skc_family == AF_INET6_V03)
        return endpoint_from_kernel_inet_peer(endpoint, socket);
    if (socket->__sk_common.skc_family == AF_NETLINK_V03)
        return endpoint_from_kernel_netlink_peer(endpoint, socket);
    return -1;
}

static __always_inline int message_name_from_user(const void *message,
    ambit_netop3_u64 *name, ambit_netop3_u32 *name_length)
{
    struct user_msghdr_name_v03 header = {};

    if (message == 0
        || bpf_probe_read_user(&header, sizeof(header), message) != 0)
        return -1;
    /* A successful recvmsg can leave msg_name unchanged while returning
     * msg_namelen == 0: no source address was supplied by this receive.
     * Preserve the pointer for the exit race check; never invent an endpoint. */
    if (header.name == 0U && header.name_length != 0U)
        return -2;
    *name = header.name;
    *name_length = header.name_length;
    return 0;
}

static __always_inline int decorate_netlink_endpoint(
    struct endpoint_v03 *endpoint, const struct detail_v03 *detail)
{
    ambit_netop3_u16 protocol;

    if (endpoint->family != AF_NETLINK_V03)
        return 0;
    if (detail->transport == NETLINK_RAW_V03)
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_NETLINK_RAW_V03;
    else if (detail->transport == NETLINK_DGRAM_V03)
        endpoint->kind = AMBIT_NETWORK_SOCKET_ENDPOINT_NETLINK_DATAGRAM_V03;
    else
        return -1;
    if (endpoint->length != 10U)
        return -1;
    protocol = bpf_htons(detail->netlink_protocol);
    __builtin_memcpy(endpoint->address, &protocol, sizeof(protocol));
    return 0;
}

static __always_inline void identity(
    struct pending_v03 *pending, ambit_netop3_u16 operation, ambit_netop3_i32 fd)
{
    const ambit_netop3_u64 pid_tgid = bpf_get_current_pid_tgid();
    const ambit_netop3_u64 uid_gid = bpf_get_current_uid_gid();
    ambit_netop3_u32 index;
    pending->entry_boot_ns = bpf_ktime_get_boot_ns();
    pending->cgroup_id = bpf_get_current_cgroup_id();
    pending->entry_cpu = bpf_get_smp_processor_id();
    pending->pid = (ambit_netop3_u32)pid_tgid;
    pending->tgid = (ambit_netop3_u32)(pid_tgid >> 32U);
    pending->uid = (ambit_netop3_u32)uid_gid;
    pending->gid = (ambit_netop3_u32)(uid_gid >> 32U);
    pending->socket_fd = fd;
    pending->operation = operation;
    (void)bpf_get_current_comm(pending->comm, sizeof(pending->comm));
#pragma unroll
    for (index = 0; index < AMBIT_NETWORK_SOCKET_COMM_BYTES_V03; index++) {
        if (pending->comm[index] == 0U)
            break;
        pending->comm_length++;
    }
}

static __always_inline struct pending_v03 *new_pending(
    ambit_netop3_u16 operation, ambit_netop3_i32 fd)
{
    const ambit_netop3_u32 zero = 0U;
    struct sockaddr_scratch_v03 *scratch =
        bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &zero);
    struct pending_v03 *pending;

    if (scratch == 0)
        return 0;
    pending = &scratch->pending;
    __builtin_memset(pending, 0, sizeof(*pending));
    identity(pending, operation, fd);
    return pending;
}

static __always_inline int known_peer_absent(struct sock *socket)
{
    ambit_netop3_u16 family;

    if (socket == 0)
        return 0;
    family = socket->__sk_common.skc_family;
    if (family == AF_INET_V03 || family == AF_INET6_V03)
        return socket->__sk_common.skc_state == 7U /* TCP_CLOSE, also unconnected UDP */
            && socket->__sk_common.skc_dport == 0U;
    if (family == AF_UNIX_V03) {
        struct unix_sock *unix_socket = (struct unix_sock *)socket;
        struct sock *peer;

        return bpf_probe_read_kernel(&peer, sizeof(peer), &unix_socket->peer) == 0
            && peer == 0;
    }
    return 0; /* Unestablished topology remains a loss, not guessed absence. */
}

static __always_inline int remember_detail(struct socket *socket)
{
    struct detail_v03 detail = {};
    struct ambit_network_socket_operation_counters_v03 *count = counts();
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    ambit_netop3_u16 family;

    if (count == 0)
        return 0;
    /* The security hooks also run for syscall forms that this object does not
     * own.  Never let those hooks create a detail record that could be joined
     * to a later, unrelated transfer on the same thread. */
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_pending, &tid);
    if (pending == 0)
        return 0;
    if (pending->entry_capture_failed != 0U) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    if (socket == 0 || socket->sk == 0) {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        count->detail_missing_socket++;
        return 0;
    }
    detail.socket_cookie = bpf_get_socket_cookie(socket->sk);
    detail.network_namespace_inode = socket->sk->__sk_common.skc_net.net->ns.inum;
    family = socket->sk->__sk_common.skc_family;
    if (pending->operation == OP_SHUTDOWN_V03) {
        detail.family = family;
        detail.sock_state = socket->sk->__sk_common.skc_state;
        detail.destination_port_present = (family == AF_INET_V03 || family == AF_INET6_V03)
            && socket->sk->__sk_common.skc_dport != 0U;
    }
    if (detail.socket_cookie == 0U) {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        count->detail_missing_cookie++;
        return 0;
    }
    if (detail.network_namespace_inode == 0U) {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        count->detail_missing_namespace++;
        return 0;
    }
    if (family != AF_UNIX_V03 && family != AF_INET_V03 && family != AF_INET6_V03
        && family != AF_NETLINK_V03) {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        count->detail_unsupported_family++;
        note_unsupported_family(family);
        return 0;
    }
    if (family == AF_NETLINK_V03) {
        detail.netlink_protocol = socket->sk->sk_protocol;
        if (socket->type == SOCK_RAW_V03)
            detail.transport = NETLINK_RAW_V03;
        else if (socket->type == SOCK_DGRAM_V03)
            detail.transport = NETLINK_DGRAM_V03;
        else {
            count->pending_update_failures++;
            count->detail_capture_failures++;
            count->detail_unsupported_socket_type++;
            note_unsupported_socket_type(pending, family, socket->type, socket->sk->sk_protocol);
            return 0;
        }
    } else if (family == AF_UNIX_V03 && socket->type == SOCK_SEQPACKET_V03
        && pending->operation != OP_DISCONNECT_V01)
        detail.transport = AMBIT_UNIX_SEQPACKET_TRANSPORT_V01;
    else if (socket->type == SOCK_STREAM_V03)
        detail.transport = family == AF_UNIX_V03 ? UNIX_STREAM_V03 : TCP_V03;
    else if (socket->type == SOCK_DGRAM_V03)
        detail.transport = family == AF_UNIX_V03 ? UNIX_DGRAM_V03 : UDP_V03;
    else {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        count->detail_unsupported_socket_type++;
        note_unsupported_socket_type(pending, family, socket->type, socket->sk->sk_protocol);
        return 0;
    }
    if (pending->local.family == 0U
        && (family == AF_INET_V03 || family == AF_INET6_V03)
        && endpoint_from_kernel_inet_local(&pending->local, socket->sk) < 0) {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        return 0;
    }
    if (pending->remote.family == 0U
        && (pending->operation == OP_SEND_V03 || pending->operation == OP_RECEIVE_V03
            || pending->operation == OP_SHUTDOWN_V03 || pending->operation == OP_ACCEPT_V03)) {
        /* The live socket is authoritative. Only a cache entry for the same
         * kernel socket can fill a missing peer. Descriptor numbers can be
         * reused by the same process for unrelated socket families. */
        if (endpoint_from_kernel_connected_peer(&pending->remote, socket->sk) != 0) {
            __builtin_memset(&pending->remote, 0, sizeof(pending->remote));
            restore_connected_peer(pending, &detail);
        }
        if (pending->remote.family == 0U
            && (pending->operation == OP_SEND_V03 || pending->operation == OP_SHUTDOWN_V03))
            pending->peer_absence_verified = known_peer_absent(socket->sk) != 0 ? 1U : 0U;
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
        if ((detail.transport == UNIX_STREAM_V03 || detail.transport == AMBIT_UNIX_SEQPACKET_TRANSPORT_V01)
            && pathname_peer(pending)
            && (pending->operation == OP_SEND_V03 || pending->operation == OP_RECEIVE_V03)) {
            const struct connected_key_v03 key = {
                .socket_cookie = detail.socket_cookie,
                .network_namespace_inode = detail.network_namespace_inode,
            };
            const struct ambit_unix_socket_path_context_v01 *path =
                bpf_map_lookup_elem(&ambit_netop3_unix_path_peers, &key);
            if (path != 0)
                __builtin_memcpy(&pending->remote_path, path, sizeof(*path));
        }
#endif
    }
    if (bpf_map_update_elem(&ambit_netop3_lifecycle_details, &tid, &detail, BPF_ANY) != 0) {
        count->pending_update_failures++;
        count->detail_capture_failures++;
        count->detail_map_update_failures++;
    } else {
        /* A syscall entry is only a candidate.  Count it after the LSM hook
         * has proved that it addressed a socket; sendto(2)/recvfrom(2) may
         * otherwise be invoked on an ordinary descriptor and never reach a
         * socket hook. */
        count->entries_observed++;
    }
    return 0;
}

static __always_inline int peerless_failure(
    const struct pending_v03 *pending, long result)
{
    return result < 0 && pending->remote.family == 0U && pending->peer_absence_verified != 0U
        && (pending->operation == OP_SEND_V03 || pending->operation == OP_SHUTDOWN_V03);
}

static __always_inline int listener_shutdown(
    const struct pending_v03 *pending, const struct detail_v03 *detail, long result)
{
    return pending->operation == OP_SHUTDOWN_V03 && result == 0
        && pending->remote.family == 0U && detail->transport == TCP_V03
        && detail->sock_state == TCP_LISTEN_STATE_V03 && !detail->destination_port_present
        && (detail->family == AF_INET_V03 || detail->family == AF_INET6_V03)
        && pending->local.family == detail->family && pending->local.port != 0U;
}

static __always_inline int emit(struct trace_event_raw_sys_exit *context)
{
    struct ambit_network_socket_operation_counters_v03 *count = counts();
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    struct detail_v03 *detail;
    struct ambit_network_socket_operation_record_v03 *output;
    int listener_closed;
    if (count == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_pending, &tid);
    detail = bpf_map_lookup_elem(&ambit_netop3_lifecycle_details, &tid);
    /* A syscall exit without socket-hook detail is not an observed operation.
     * Count a join loss only when the hook proved the operation and its detail
     * survived while the corresponding pending entry did not. */
    if (pending == 0 && detail != 0) {
        count->pending_misses++;
        count->join_misses++;
        goto cleanup;
    }
    if (pending == 0 || detail == 0)
        goto cleanup;
    count->exits_observed++;
    listener_closed = listener_shutdown(pending, detail, context->ret);
    /* State must retire even if later event publication loses a ring slot.
     * Such loss remains visible; it must not also create a stale peer. */
    if (pending->operation == OP_CONNECT_V03 || pending->operation == OP_DISCONNECT_V01) {
        const struct connected_key_v03 key = {
            .socket_cookie = detail->socket_cookie,
            .network_namespace_inode = detail->network_namespace_inode,
        };
        update_connected_peer(pending, &key, context->ret);
    }
    if (pending->operation == OP_ACCEPT_V03
        || pending->operation == OP_RECEIVE_V03) {
        ambit_netop3_u32 peer_size = 0U;
        if (pending->operation == OP_ACCEPT_V03
            && (context->ret < 0 || (pending->peer_address == 0U
                && pending->remote.family == 0U))) {
            count->pending_misses++;
            count->peer_resolution_misses++;
            goto cleanup;
        }
        if (pending->peer_address == 0U) {
            /* The hook supplied any known connected peer. A receive can be
             * complete without a remote endpoint when no buffer was supplied. */
        } else if (pending->operation == OP_RECEIVE_V03 && context->ret < 0) {
            /* A failed receive has no trustworthy user peer buffer. */
        } else if (pending->peer_message != 0U) {
            ambit_netop3_u64 peer_address;
            int name_status;

            /* recvmsg(2) reports the received peer length by updating the
             * userspace msghdr.  Re-read it at exit and reject a changed
             * name pointer rather than attributing a raced user buffer. */
            name_status = message_name_from_user((const void *)pending->peer_message,
                &peer_address, &peer_size);
            if (name_status != 0) {
                if (pending->remote.family == 0U) {
                    note_peer_read_failure(name_status == -2 ? 2U : 1U, pending);
                    count->pending_misses++;
                    count->peer_resolution_misses++;
                    count->peer_user_read_failures++;
                    goto cleanup;
                }
            } else if (peer_address != pending->peer_address) {
                note_peer_read_failure(3U, pending);
                count->pending_misses++;
                count->peer_resolution_misses++;
                count->peer_user_read_failures++;
                goto cleanup;
            } else if (peer_size <= 2U) {
                if (receive_without_peer_name(&pending->remote, detail->transport, peer_size) != 0) {
                    count->pending_misses++;
                    count->peer_resolution_misses++;
                    count->peer_endpoint_parse_failures++;
                    goto cleanup;
                }
            } else if (endpoint_from_user(&pending->remote,
                    (const void *)pending->peer_address, peer_size) != 0) {
                count->pending_misses++;
                count->peer_resolution_misses++;
                count->peer_endpoint_parse_failures++;
                goto cleanup;
            }
        } else if (bpf_probe_read_user(&peer_size, sizeof(peer_size),
                (const void *)pending->peer_length) != 0) {
            if (pending->remote.family == 0U) {
                note_peer_read_failure(4U, pending);
                count->pending_misses++;
                count->peer_resolution_misses++;
                count->peer_user_read_failures++;
                goto cleanup;
            }
        } else if (pending->operation == OP_RECEIVE_V03 && peer_size <= 2U) {
            if (receive_without_peer_name(&pending->remote, detail->transport, peer_size) != 0) {
                count->pending_misses++;
                count->peer_resolution_misses++;
                count->peer_endpoint_parse_failures++;
                goto cleanup;
            }
        } else if (endpoint_from_user(&pending->remote,
                (const void *)pending->peer_address, peer_size) != 0) {
            count->pending_misses++;
            count->peer_resolution_misses++;
            count->peer_endpoint_parse_failures++;
            goto cleanup;
        }
        if (pending->operation == OP_ACCEPT_V03) {
            const struct connected_key_v03 accepted_key = {
                .socket_cookie = detail->socket_cookie,
                .network_namespace_inode = detail->network_namespace_inode,
            };
            pending->socket_fd = (ambit_netop3_i32)context->ret;
            /* An accepted TCP socket is connected even though this process
             * did not issue connect(2).  Preserve its peer endpoint so later
             * sendto(NULL, 0) and recvfrom(NULL, NULL) are attributed to the
             * real client rather than treated as incomplete. */
            if (bpf_map_update_elem(&ambit_netop3_lifecycle_connected,
                    &accepted_key, &pending->remote, BPF_ANY) != 0)
                count->pending_update_failures++;
        }
    }
    if ((pending->operation == OP_SEND_V03 || pending->operation == OP_SHUTDOWN_V03
        || (detail->transport == AMBIT_UNIX_SEQPACKET_TRANSPORT_V01 && pending->operation == OP_RECEIVE_V03))
        && pending->remote.family == 0U && !peerless_failure(pending, context->ret) && !listener_closed) {
        if (pending->operation == OP_SHUTDOWN_V03)
            note_peer_context(shutdown_peer_context_key(pending, detail, context->ret));
        count->pending_misses++;
        count->peer_resolution_misses++;
        count->peer_connected_state_misses++;
        goto cleanup;
    }
    if (decorate_netlink_endpoint(&pending->local, detail) != 0
        || decorate_netlink_endpoint(&pending->remote, detail) != 0) {
        count->pending_misses++;
        count->peer_resolution_misses++;
        count->peer_endpoint_parse_failures++;
        goto cleanup;
    }
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
    struct ambit_network_socket_operation_record_v04 *frame =
        bpf_ringbuf_reserve(&ambit_netop3_lifecycle_events, sizeof(*frame), 0U);
    output = frame == 0 ? 0 : &frame->operation;
#else
    output = bpf_ringbuf_reserve(&ambit_netop3_lifecycle_events, sizeof(*output), 0U);
#endif
    if (output == 0) {
        count->ring_reservation_failures++;
        goto cleanup;
    }
    __builtin_memset(output, 0, sizeof(*output));
    output->abi_version = AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03;
    output->record_type = pending->operation == OP_DISCONNECT_V01
        ? AMBIT_NETWORK_SOCKET_DISCONNECT_RECORD_V01
        : listener_closed ? AMBIT_NETWORK_SOCKET_LISTENER_SHUTDOWN_RECORD_V01
        : peerless_failure(pending, context->ret) ? AMBIT_NETWORK_SOCKET_PEERLESS_FAILURE_RECORD_V01
        : AMBIT_NETWORK_SOCKET_OPERATION_RECORD_V03;
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
    __builtin_memset(&frame->remote_path, 0, sizeof(frame->remote_path));
    if ((detail->transport == UNIX_STREAM_V03 || detail->transport == AMBIT_UNIX_SEQPACKET_TRANSPORT_V01)
        && pathname_peer(pending)
        && (((pending->operation == OP_SEND_V03 || pending->operation == OP_RECEIVE_V03)
                && pending->remote_path.lookup_boot_ns <= pending->entry_boot_ns)
            || (pending->operation == OP_CONNECT_V03 && context->ret == 0)))
        __builtin_memcpy(&frame->remote_path, &pending->remote_path, sizeof(frame->remote_path));
    output->abi_version = AMBIT_NETWORK_SOCKET_OPERATION_ABI_V04;
    output->record_size = sizeof(*frame);
#else
    output->record_size = sizeof(*output);
#endif
    output->entry_boot_ns = pending->entry_boot_ns;
    output->exit_boot_ns = bpf_ktime_get_boot_ns();
    output->cgroup_id = pending->cgroup_id;
    output->network_namespace_inode = detail->network_namespace_inode;
    output->entry_cpu = pending->entry_cpu;
    output->exit_cpu = bpf_get_smp_processor_id();
    output->pid = pending->pid;
    output->tgid = pending->tgid;
    output->uid = pending->uid;
    output->gid = pending->gid;
    output->socket_fd = pending->socket_fd;
    output->result_errno = context->ret < 0 ? (ambit_netop3_u32)-context->ret : 0U;
    output->socket_cookie = detail->socket_cookie;
    if ((pending->operation == OP_SEND_V03
            || pending->operation == OP_RECEIVE_V03)
        && context->ret >= 0) {
        output->bytes_transferred = (ambit_netop3_u64)context->ret;
        output->has_bytes_transferred = 1U;
    }
    output->operation = pending->operation;
    output->transport_protocol = detail->transport;
    output->local_address_family = pending->local.family;
    output->local_endpoint_kind = pending->local.kind;
    output->local_port = pending->local.port;
    output->local_address_length = pending->local.length;
    output->remote_address_family = pending->remote.family;
    output->remote_endpoint_kind = pending->remote.kind;
    output->remote_port = pending->remote.port;
    output->remote_address_length = pending->remote.length;
    output->comm_length = pending->comm_length;
    __builtin_memcpy(output->local_address, pending->local.address, sizeof(output->local_address));
    __builtin_memcpy(output->remote_address, pending->remote.address, sizeof(output->remote_address));
    __builtin_memcpy(output->comm, pending->comm, sizeof(output->comm));
    bpf_ringbuf_submit(output, 0U);
    count->ring_events_submitted++;
    if (pending->operation == OP_BIND_V03 && context->ret == 0) {
        struct socket_key_v03 key = {.tgid = pending->tgid, .fd = pending->socket_fd};
        struct bound_v03 bound = {};
        __builtin_memcpy(&bound.local, &pending->local, sizeof(bound.local));
        __builtin_memcpy(&bound.detail, detail, sizeof(bound.detail));
        if (bpf_map_update_elem(&ambit_netop3_lifecycle_bound, &key, &bound, BPF_ANY) != 0)
            count->pending_update_failures++;
    }
cleanup:
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_details, &tid);
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_socketpair")
int on_enter_socketpair_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct socketpair_pending_v03 pending = {
        .descriptors_address = context->args[3],
    };

    if (!matched() || pending.descriptors_address == 0U)
        return 0;
    if (bpf_map_update_elem(&ambit_netop3_lifecycle_socketpair_pending, &tid,
            &pending, BPF_ANY) != 0) {
        struct ambit_network_socket_operation_counters_v03 *count = counts();
        if (count != 0)
            count->pending_update_failures++;
    }
    return 0;
}

SEC("fentry/security_socket_socketpair")
int BPF_PROG(on_security_socketpair_v03, struct socket *first,
    struct socket *second)
{
    (void)ctx;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    const ambit_netop3_u8 verified = 1U;
    struct socketpair_pending_v03 *pending;

    if (!matched() || first == 0 || second == 0 || first->sk == 0 || second->sk == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_socketpair_pending, &tid);
    if (pending == 0 || first->sk->__sk_common.skc_family != AF_UNIX_V03
        || second->sk->__sk_common.skc_family != AF_UNIX_V03)
        return 0;
    pending->first.socket_cookie = bpf_get_socket_cookie(first->sk);
    pending->first.network_namespace_inode = first->sk->__sk_common.skc_net.net->ns.inum;
    pending->second.socket_cookie = bpf_get_socket_cookie(second->sk);
    pending->second.network_namespace_inode = second->sk->__sk_common.skc_net.net->ns.inum;
    if (pending->first.socket_cookie == 0U || pending->second.socket_cookie == 0U
        || pending->first.network_namespace_inode == 0U
        || pending->second.network_namespace_inode == 0U)
        return 0;
    /* socketpair is represented only after the LSM hook has verified two
     * AF_UNIX sockets; other families remain unrepresented and fail closed. */
    (void)bpf_map_update_elem(&ambit_netop3_lifecycle_socketpair_verified, &tid,
        &verified, BPF_ANY);
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_socketpair")
int on_exit_socketpair_v03(struct trace_event_raw_sys_exit *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct socketpair_pending_v03 *pending;
    ambit_netop3_u8 *verified;
    ambit_netop3_i32 descriptors[2] = {};
    struct endpoint_v03 peer = {
        .family = AF_UNIX_V03,
        .kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03,
    };
    struct ambit_network_socket_operation_counters_v03 *count;

    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_socketpair_pending, &tid);
    verified = bpf_map_lookup_elem(&ambit_netop3_lifecycle_socketpair_verified, &tid);
    count = counts();
    if (context->ret == 0 && pending != 0 && verified != 0
        && bpf_probe_read_user(descriptors, sizeof(descriptors),
            (const void *)pending->descriptors_address) == 0
        && descriptors[0] >= 0 && descriptors[1] >= 0) {
        if (bpf_map_update_elem(&ambit_netop3_lifecycle_connected, &pending->first,
                &peer, BPF_ANY) != 0
            || bpf_map_update_elem(&ambit_netop3_lifecycle_connected, &pending->second,
                &peer, BPF_ANY) != 0) {
            if (count != 0)
                count->pending_update_failures++;
        }
    }
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_socketpair_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_socketpair_verified, &tid);
    return 0;
}

#ifndef AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS
SEC("tracepoint/syscalls/sys_enter_bind")
int on_enter_bind_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 zero = 0U;
    struct sockaddr_scratch_v03 *scratch;
    struct pending_v03 *pending;
    struct ambit_network_socket_operation_counters_v03 *count;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    if (!matched()) return 0;
    count = counts(); if (count == 0) return 0;
    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &zero);
    if (scratch == 0) { count->pending_update_failures++; return 0; }
    pending = &scratch->pending;
    __builtin_memset(pending, 0, sizeof(*pending));
    identity(pending, OP_BIND_V03, (ambit_netop3_i32)context->args[0]);
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || endpoint_from_user(&pending->local, (const void *)context->args[1],
            (ambit_netop3_u32)context->args[2]) != 0
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid, pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("fentry/security_socket_bind")
int BPF_PROG(on_security_bind_v03, struct socket *socket, struct sockaddr *address, int length)
{
    (void)ctx; (void)address; (void)length;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_bind")
int on_exit_bind_v03(struct trace_event_raw_sys_exit *context)
{ return matched() ? emit(context) : 0; }

SEC("tracepoint/syscalls/sys_enter_listen")
int on_enter_listen_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 zero = 0U;
    struct sockaddr_scratch_v03 *scratch;
    struct pending_v03 *pending;
    struct socket_key_v03 key;
    struct bound_v03 *bound;
    struct ambit_network_socket_operation_counters_v03 *count;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    if (!matched()) return 0;
    count = counts(); if (count == 0) return 0;
    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &zero);
    if (scratch == 0) { count->pending_update_failures++; return 0; }
    pending = &scratch->pending;
    __builtin_memset(pending, 0, sizeof(*pending));
    identity(pending, OP_LISTEN_V03, (ambit_netop3_i32)context->args[0]);
    key.tgid = pending->tgid; key.fd = pending->socket_fd;
    bound = bpf_map_lookup_elem(&ambit_netop3_lifecycle_bound, &key);
    if (bound == 0) { count->pending_misses++; return 0; }
    __builtin_memcpy(&pending->local, &bound->local, sizeof(pending->local));
    if (bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid, pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("fentry/security_socket_listen")
int BPF_PROG(on_security_listen_v03, struct socket *socket, int backlog)
{
    (void)ctx; (void)backlog;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_listen")
int on_exit_listen_v03(struct trace_event_raw_sys_exit *context)
{ return matched() ? emit(context) : 0; }

SEC("tracepoint/syscalls/sys_enter_accept4")
int on_enter_accept4_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 zero = 0U;
    struct sockaddr_scratch_v03 *scratch;
    struct pending_v03 *pending;
    struct ambit_network_socket_operation_counters_v03 *count;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    if (!matched()) return 0;
    count = counts(); if (count == 0) return 0;
    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &zero);
    if (scratch == 0) { count->pending_update_failures++; return 0; }
    pending = &scratch->pending;
    __builtin_memset(pending, 0, sizeof(*pending));
    identity(pending, OP_ACCEPT_V03, (ambit_netop3_i32)context->args[0]);
    pending->peer_address = context->args[1];
    pending->peer_length = context->args[2];
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid, pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

static __always_inline int remember_accept_detail(struct socket *socket)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_pending, &tid);
    if (pending == 0 || pending->operation != OP_ACCEPT_V03)
        return 0;
    return remember_detail(socket);
}

SEC("fexit/inet_accept")
int BPF_PROG(on_inet_accept_exit_v03, struct socket *socket,
    struct socket *new_socket, int flags, bool kernel, int result)
{
    (void)ctx;
    (void)socket;
    (void)flags;
    (void)kernel;
    return result == 0 ? remember_accept_detail(new_socket) : 0;
}

SEC("fexit/unix_accept")
int BPF_PROG(on_unix_accept_exit_v03, struct socket *socket,
    struct socket *new_socket, int flags, bool kernel, int result)
{
    (void)ctx;
    (void)socket;
    (void)flags;
    (void)kernel;
    return result == 0 ? remember_accept_detail(new_socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_accept4")
int on_exit_accept4_v03(struct trace_event_raw_sys_exit *context)
{ return matched() ? emit(context) : 0; }
#endif

char LICENSE[] SEC("license") = "GPL";
