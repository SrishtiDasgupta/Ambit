#define AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS 1
#include "network_socket_listen_accept_v03.bpf.c"

SEC("tracepoint/syscalls/sys_enter_connect")
int on_enter_connect_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct ambit_network_socket_operation_counters_v03 *count;
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    pending = new_pending(OP_CONNECT_V03, (ambit_netop3_i32)context->args[0]);
    if (pending == 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || connect_address_from_user(pending,
            (const void *)context->args[1],
            (ambit_netop3_u32)context->args[2]) != 0)
        pending->entry_capture_failed = 1U;
    /* Preserve a candidate entry failure without charging loss yet.  The
     * security hook performs that accounting only after proving that the
     * syscall addressed a socket. */
    if (bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid,
            pending, BPF_ANY) != 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
    }
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(on_security_connect_v03, struct socket *socket,
    struct sockaddr *address, int length)
{
    (void)ctx;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_pending, &tid);
    if (pending != 0 && (pending->operation == OP_CONNECT_V03
            || pending->operation == OP_DISCONNECT_V01)) {
        /* The kernel copy is authoritative even if a readable userspace
         * buffer changed between syscall entry and the socket hook. */
        pending->entry_capture_failed = (length <= 0
            || connect_address_from_kernel(pending, address, (ambit_netop3_u32)length) != 0) ? 1U : 0U;
#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
        if (pending->operation == OP_CONNECT_V03)
            remember_lookup_scope(pending);
#endif
    }
    if (pending != 0 && pending->entry_capture_failed != 0U && address != 0 && length >= 2) {
        ambit_netop3_u16 family;

        /* Retain the exact family when verified connect endpoint recovery
         * failed. Unsupported families also enter their dedicated ledger.
         * This diagnostic never clears the loss gate. */
        if (bpf_probe_read_kernel(&family, sizeof(family), address) == 0) {
            note_connect_recovery_family(family);
            note_connect_recovery_length((ambit_netop3_u32)length);
            if (family != AF_UNIX_V03 && family != AF_INET_V03
                && family != AF_INET6_V03 && family != AF_NETLINK_V03)
                note_unsupported_family(family);
        }
    }
    return remember_detail(socket);
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_exit_connect_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}

#if defined(AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01)
SEC("fentry/security_unix_stream_connect")
int BPF_PROG(on_unix_stream_connect_path, struct sock *socket, struct sock *other, struct sock *newsk)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct pending_v03 *pending;

    (void)ctx; (void)socket; (void)newsk;
    if (!matched())
        return 0;
    pending = bpf_map_lookup_elem(&ambit_netop3_lifecycle_pending, &tid);
    if (pending != 0 && pending->operation == OP_CONNECT_V03 && !pending->entry_capture_failed)
        remember_unix_path(pending, other);
    return 0;
}
#endif

SEC("tracepoint/syscalls/sys_enter_shutdown")
int on_enter_shutdown_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct ambit_network_socket_operation_counters_v03 *count;
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    pending = new_pending(OP_SHUTDOWN_V03,
        (ambit_netop3_i32)context->args[0]);
    if (pending == 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid,
            pending, BPF_ANY) != 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
    }
    return 0;
}

SEC("fentry/security_socket_shutdown")
int BPF_PROG(on_security_shutdown_v03, struct socket *socket, int how)
{
    (void)ctx;
    (void)how;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_shutdown")
int on_exit_shutdown_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}
