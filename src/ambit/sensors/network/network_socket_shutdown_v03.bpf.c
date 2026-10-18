#define AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS 1
#include "network_socket_listen_accept_v03.bpf.c"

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
    count->entries_observed++;
    pending = new_pending(OP_CONNECT_V03, (ambit_netop3_i32)context->args[0]);
    if (pending == 0 || pending->socket_fd < 0 || pending->comm_length == 0U
        || endpoint_from_user(&pending->remote,
            (const void *)context->args[1],
            (ambit_netop3_u32)context->args[2]) != 0
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid,
            pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    if (pending == 0 || pending->socket_fd < 0 || pending->comm_length == 0U)
        count->entry_capture_failures++;
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(on_security_connect_v03, struct socket *socket,
    struct sockaddr *address, int length)
{
    (void)address;
    (void)length;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_exit_connect_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}

SEC("tracepoint/syscalls/sys_enter_shutdown")
int on_enter_shutdown_v03(struct trace_event_raw_sys_enter *context)
{
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct ambit_network_socket_operation_counters_v03 *count;
    struct socket_key_v03 key;
    struct endpoint_v03 *remote;
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    count->entries_observed++;
    pending = new_pending(OP_SHUTDOWN_V03,
        (ambit_netop3_i32)context->args[0]);
    if (pending == 0) {
        count->pending_update_failures++;
        count->entry_capture_failures++;
        return 0;
    }
    key.tgid = pending->tgid;
    key.fd = pending->socket_fd;
    remote = bpf_map_lookup_elem(&ambit_netop3_lifecycle_connected, &key);
    if (remote == 0) {
        count->pending_misses++;
        count->peer_resolution_misses++;
        count->peer_connected_state_misses++;
        return 0;
    }
    __builtin_memcpy(&pending->remote, remote, sizeof(pending->remote));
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
    (void)how;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_shutdown")
int on_exit_shutdown_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}
