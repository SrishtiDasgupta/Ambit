#include "network_socket_listen_accept_v03.bpf.c"

/* A generic read/write is not yet a network operation. Keep such candidates
 * outside the verified-call map used by the collector's shutdown drain. */
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct pending_v03);
} ambit_netop3_descriptor_candidates SEC(".maps");

/* This object has its own maps; the connect/shutdown collector cannot supply
 * connected-peer state to it.  These two maps retain only enough verified
 * connect state to resolve later peerless transfer calls.  Connect itself is
 * not emitted by this transfer-only collector. */
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct pending_v03);
} ambit_netop3_transfer_connect_pending SEC(".maps");

struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 4096);
    __type(key, ambit_netop3_u32);
    __type(value, struct connected_key_v03);
} ambit_netop3_transfer_connect_verified SEC(".maps");

static __always_inline int begin_transfer(
    struct trace_event_raw_sys_enter *context, ambit_netop3_u16 operation,
    ambit_netop3_u64 peer_address, ambit_netop3_u64 peer_length,
    const void *message, int receive_message)
{
    const ambit_netop3_u32 zero = 0U;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct ambit_network_socket_operation_counters_v03 *count;
    struct sockaddr_scratch_v03 *scratch;
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    /* A failed new entry must not reuse any older detail on this thread. */
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_details, &tid);
    count = counts();
    if (count == 0)
        return 0;
    if (message != 0) {
        ambit_netop3_u32 message_length;

        if (message_name_from_user(message, &peer_address, &message_length) != 0) {
            count->pending_update_failures++;
            count->entry_capture_failures++;
            return 0;
        }
        peer_length = message_length;
    }
    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &zero);
    if (scratch == 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    pending = &scratch->pending;
    __builtin_memset(pending, 0, sizeof(*pending));
    identity(pending, operation, (ambit_netop3_i32)context->args[0]);
    if (operation == OP_SEND_V03) {
        if (peer_address != 0U && endpoint_from_user(&pending->remote,
                (const void *)peer_address, (ambit_netop3_u32)peer_length) != 0) {
            count->pending_update_failures++;
            count->entry_capture_failures++;
            return 0;
        }
    } else {
        pending->peer_address = peer_address;
        pending->peer_length = peer_length;
        pending->peer_message = receive_message != 0 ? (ambit_netop3_u64)message : 0U;
        if ((pending->peer_address == 0U) != (pending->peer_length == 0U)) {
            count->pending_update_failures++;
            count->entry_capture_failures++;
            return 0;
        }
    }
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid, pending,
            BPF_ANY) != 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
    }
    return 0;
}

/* The transfer object owns a separate map set from the connect/shutdown
 * object.  Remember successful connects here so peerless transfer syscalls
 * can be tied to their real endpoint without emitting duplicate connect
 * records in this transfer-only stream. */
SEC("tracepoint/syscalls/sys_enter_connect")
int on_enter_connect_for_transfer_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    (void)bpf_map_delete_elem(&ambit_netop3_transfer_connect_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_transfer_connect_verified, &tid);
    pending = new_pending(OP_CONNECT_V03, (ambit_netop3_i32)context->args[0]);
    if (pending == 0 || pending->socket_fd < 0 || pending->comm_length == 0U)
        return 0;
    pending->entry_capture_failed = connect_address_from_user(pending,
        (const void *)context->args[1], (ambit_netop3_u32)context->args[2]) != 0 ? 1U : 0U;
    (void)bpf_map_update_elem(&ambit_netop3_transfer_connect_pending, &tid, pending, BPF_ANY);
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(on_security_connect_for_transfer_v03, struct socket *socket,
    struct sockaddr *address, int length)
{
    (void)ctx;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    struct connected_key_v03 key;

    if (!matched() || socket == 0 || socket->sk == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_transfer_connect_pending, &tid);
    if (pending != 0) {
        pending->entry_capture_failed = (length <= 0
            || connect_address_from_kernel(pending, address, (ambit_netop3_u32)length) != 0) ? 1U : 0U;
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
        if (pending->operation == OP_CONNECT_V03)
            remember_lookup_scope(pending);
#endif
        key.socket_cookie = bpf_get_socket_cookie(socket->sk);
        key.network_namespace_inode = socket->sk->__sk_common.skc_net.net->ns.inum;
        (void)bpf_map_update_elem(&ambit_netop3_transfer_connect_verified,
            &tid, &key, BPF_ANY);
    }
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_exit_connect_for_transfer_v03(struct trace_event_raw_sys_exit *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    struct connected_key_v03 *verified;

    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_transfer_connect_pending, &tid);
    verified = bpf_map_lookup_elem(&ambit_netop3_transfer_connect_verified, &tid);
    if (pending != 0 && verified != 0)
        update_connected_peer(pending, verified, context->ret);
    (void)bpf_map_delete_elem(&ambit_netop3_transfer_connect_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_transfer_connect_verified, &tid);
    return 0;
}

#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
SEC("fentry/security_unix_stream_connect")
int BPF_PROG(on_unix_stream_connect_for_transfer_path, struct sock *socket, struct sock *other, struct sock *newsk)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;

    (void)ctx; (void)socket; (void)newsk;
    if (!matched() || bpf_map_lookup_elem(&ambit_netop3_transfer_connect_verified, &tid) == 0)
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_transfer_connect_pending, &tid);
    if (pending != 0 && pending->operation == OP_CONNECT_V03 && !pending->entry_capture_failed)
        remember_unix_path(pending, other);
    return 0;
}
#endif

SEC("tracepoint/syscalls/sys_enter_sendto")
int on_enter_sendto_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_transfer(context, OP_SEND_V03, context->args[4], context->args[5],
        0, 0);
}

static __always_inline int begin_descriptor_transfer(
    struct trace_event_raw_sys_enter *context, ambit_netop3_u16 operation)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    struct ambit_network_socket_operation_counters_v03 *count;

    if (!matched())
        return 0;
    (void)bpf_map_delete_elem(&ambit_netop3_descriptor_candidates, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_pending, &tid);
    (void)bpf_map_delete_elem(&ambit_netop3_lifecycle_details, &tid);
    count = counts();
    if (count == 0)
        return 0;
    pending = new_pending(operation, (ambit_netop3_i32)context->args[0]);
    if (pending == 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    pending->descriptor_io_candidate = 1U;
    /* new_pending clears peer state. The socket file-operation hook, not an
     * earlier use of the same fd, must establish the actual socket identity. */
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || bpf_map_update_elem(&ambit_netop3_descriptor_candidates, &tid, pending, BPF_ANY) != 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
    }
    return 0;
}

static __always_inline int remember_message_socket(struct socket *socket)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_pending, &tid);
    /* A regular NFS read/write can perform kernel socket I/O on this thread.
     * Only sock_read_iter/sock_write_iter may verify descriptor candidates. */
    if (pending == 0 || pending->descriptor_io_candidate != 0U)
        return 0;
    return remember_detail(socket);
}

static __always_inline int remember_descriptor_socket(
    struct kiocb *iocb, ambit_netop3_u16 operation)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;
    struct socket *socket;
    struct ambit_network_socket_operation_counters_v03 *count;

    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_descriptor_candidates, &tid);
    if (pending == 0 || pending->descriptor_io_candidate == 0U
        || pending->operation != operation)
        return 0;
    /* These functions receive the actual file, already resolved by the
     * kernel. The helper returns a verifier-typed socket or NULL; a C cast
     * of the file's opaque data cannot establish a BTF socket pointer. */
    socket = iocb != 0 && iocb->ki_filp != 0
        ? bpf_sock_from_file(iocb->ki_filp) : 0;
    count = counts();
    if (count == 0)
        return 0;
    if (bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid, pending, BPF_ANY) != 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    if (bpf_map_delete_elem(&ambit_netop3_descriptor_candidates, &tid) != 0)
        count->pending_update_failures++;
    return remember_detail(socket);
}

static __always_inline int finish_transfer(struct trace_event_raw_sys_exit *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();

    (void)bpf_map_delete_elem(&ambit_netop3_descriptor_candidates, &tid);
    return matched() ? emit(context) : 0;
}

/* A killed pipe/file read need not have a syscall-return event. Retire only
 * unverified scratch state; a confirmed socket's unfinished call stays visible. */
SEC("tracepoint/sched/sched_process_exit")
int on_descriptor_candidate_exit_v03(void *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();

    (void)context;
    (void)bpf_map_delete_elem(&ambit_netop3_descriptor_candidates, &tid);
    return 0;
}

SEC("fentry/sock_read_iter")
int BPF_PROG(on_socket_read_iter_v03, struct kiocb *iocb, struct iov_iter *iterator)
{
    (void)ctx;
    (void)iterator;
    return remember_descriptor_socket(iocb, OP_RECEIVE_V03);
}

SEC("fentry/sock_write_iter")
int BPF_PROG(on_socket_write_iter_v03, struct kiocb *iocb, struct iov_iter *iterator)
{
    (void)ctx;
    (void)iterator;
    return remember_descriptor_socket(iocb, OP_SEND_V03);
}

/* Descriptor I/O is only a candidate at syscall entry: regular files and
 * pipes use the same syscalls. The socket file-operation hooks supply
 * kernel socket identity before emit() can publish anything. No fd/path/name
 * heuristic or process-local connected-fd cache establishes socket identity.
 * These are separate syscall tracepoints, so libc send/recv is not duplicated.
 * preadv/pwritev, sendmmsg/recvmmsg, splice and io_uring are not admitted here. */
SEC("tracepoint/syscalls/sys_enter_write")
int on_enter_write_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_descriptor_transfer(context, OP_SEND_V03);
}

SEC("tracepoint/syscalls/sys_exit_write")
int on_exit_write_v03(struct trace_event_raw_sys_exit *context)
{
    return finish_transfer(context);
}

SEC("tracepoint/syscalls/sys_enter_writev")
int on_enter_writev_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_descriptor_transfer(context, OP_SEND_V03);
}

SEC("tracepoint/syscalls/sys_exit_writev")
int on_exit_writev_v03(struct trace_event_raw_sys_exit *context)
{
    return finish_transfer(context);
}

SEC("tracepoint/syscalls/sys_enter_read")
int on_enter_read_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_descriptor_transfer(context, OP_RECEIVE_V03);
}

SEC("tracepoint/syscalls/sys_exit_read")
int on_exit_read_v03(struct trace_event_raw_sys_exit *context)
{
    return finish_transfer(context);
}

SEC("tracepoint/syscalls/sys_enter_readv")
int on_enter_readv_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_descriptor_transfer(context, OP_RECEIVE_V03);
}

SEC("tracepoint/syscalls/sys_exit_readv")
int on_exit_readv_v03(struct trace_event_raw_sys_exit *context)
{
    return finish_transfer(context);
}

SEC("tracepoint/syscalls/sys_enter_sendmsg")
int on_enter_sendmsg_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_transfer(context, OP_SEND_V03, 0U, 0U,
        (const void *)context->args[1], 0);
}

SEC("fentry/security_socket_sendmsg")
int BPF_PROG(on_security_sendmsg_v03, struct socket *socket,
    struct msghdr *message, int size)
{
    (void)ctx;
    (void)message;
    (void)size;
    return remember_message_socket(socket);
}

SEC("tracepoint/syscalls/sys_exit_sendto")
int on_exit_sendto_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}

SEC("tracepoint/syscalls/sys_exit_sendmsg")
int on_exit_sendmsg_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}

SEC("tracepoint/syscalls/sys_enter_recvfrom")
int on_enter_recvfrom_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_transfer(context, OP_RECEIVE_V03, context->args[4], context->args[5],
        0, 0);
}

SEC("tracepoint/syscalls/sys_enter_recvmsg")
int on_enter_recvmsg_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_transfer(context, OP_RECEIVE_V03, 0U, 0U,
        (const void *)context->args[1], 1);
}

SEC("fentry/security_socket_recvmsg")
int BPF_PROG(on_security_recvmsg_v03, struct socket *socket,
    struct msghdr *message, int size, int flags)
{
    (void)ctx;
    (void)message;
    (void)size;
    (void)flags;
    return remember_message_socket(socket);
}

SEC("tracepoint/syscalls/sys_exit_recvfrom")
int on_exit_recvfrom_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}

SEC("tracepoint/syscalls/sys_exit_recvmsg")
int on_exit_recvmsg_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}
