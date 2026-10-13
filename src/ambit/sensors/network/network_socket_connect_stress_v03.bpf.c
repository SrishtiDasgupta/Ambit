#define AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS 1
#include "network_socket_listen_accept_v03.bpf.c"

SEC("tracepoint/syscalls/sys_enter_connect")
int on_enter_connect_stress_v03(struct trace_event_raw_sys_enter *context)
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
    identity(pending, OP_CONNECT_V03, (ambit_netop3_i32)context->args[0]);
    if (pending->socket_fd < 0 || pending->comm_length == 0U
        || endpoint_from_user(&pending->remote,
            (const void *)context->args[1],
            (ambit_netop3_u32)context->args[2]) != 0
        || bpf_map_update_elem(&ambit_netop3_lifecycle_pending, &tid,
            pending, BPF_ANY) != 0)
        count->pending_update_failures++;
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(on_security_connect_stress_v03, struct socket *socket,
    struct sockaddr *address, int length)
{
    (void)address;
    (void)length;
    return matched() ? remember_detail(socket) : 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int on_exit_connect_stress_v03(struct trace_event_raw_sys_exit *context)
{
    return matched() ? emit(context) : 0;
}
