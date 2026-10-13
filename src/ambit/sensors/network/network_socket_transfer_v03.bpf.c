#include "network_socket_listen_accept_v03.bpf.c"

static __always_inline int begin_transfer(
    struct trace_event_raw_sys_enter *context, ambit_netop3_u16 operation)
{
    const ambit_netop3_u32 zero = 0U;
    const ambit_netop3_u32 tid = (ambit_netop3_u32)bpf_get_current_pid_tgid();
    struct ambit_network_socket_operation_counters_v03 *count;
    struct sockaddr_scratch_v03 *scratch;
    struct pending_v03 *pending;

    if (!matched())
        return 0;
    count = counts();
    if (count == 0)
        return 0;
    count->entries_observed++;
    scratch = bpf_map_lookup_elem(&ambit_netop3_lifecycle_scratch, &zero);
    if (scratch == 0) {
        count->pending_update_failures++;
        return 0;
    }
    pending = &scratch->pending;
    __builtin_memset(pending, 0, sizeof(*pending));
    identity(pending, operation, (ambit_netop3_i32)context->args[0]);
    if (operation == OP_SEND_V03) {
        if (context->args[4] == 0U) {
            pending->remote.family = AF_UNIX_V03;
            pending->remote.kind = AMBIT_NETWORK_SOCKET_ENDPOINT_UNNAMED_V03;
        } else if (endpoint_from_user(&pending->remote,
                (const void *)context->args[4],
                (ambit_netop3_u32)context->args[5]) != 0) {
            count->pending_update_failures++;
            return 0;
        }
    } else {
        pending->peer_address = context->args[4];
        pending->peer_length = context->args[5];
        if ((pending->peer_address == 0U) != (pending->peer_length == 0U)) {
            count->pending_update_failures++;
            return 0;
        }
    }
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid, pending,
            BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_sendto")
int on_enter_sendto_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_transfer(context, OP_SEND_V03);
}

SEC("fentry/security_socket_sendmsg")
int BPF_PROG(on_security_sendmsg_v03, struct socket *socket,
    struct msghdr *message, int size)
{
    (void)message;
    (void)size;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_sendto")
int on_exit_sendto_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}

SEC("tracepoint/syscalls/sys_enter_recvfrom")
int on_enter_recvfrom_v03(struct trace_event_raw_sys_enter *context)
{
    return begin_transfer(context, OP_RECEIVE_V03);
}

SEC("fentry/security_socket_recvmsg")
int BPF_PROG(on_security_recvmsg_v03, struct socket *socket,
    struct msghdr *message, int size, int flags)
{
    (void)message;
    (void)size;
    (void)flags;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_recvfrom")
int on_exit_recvfrom_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}
