#include "vmlinux.h"

#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>


static __always_inline void probe_user_sockaddr(const void *address)
{
    __u16 family = 0;

    if (address != NULL)
        (void)bpf_probe_read_user(&family, sizeof(family), address);
}


static __always_inline void probe_kernel_sockaddr(const struct sockaddr *address)
{
    __u16 family = 0;

    if (address != NULL)
        (void)bpf_probe_read_kernel(&family, sizeof(family), address);
}


SEC("tracepoint/syscalls/sys_enter_connect")
int ambit_probe_trace_enter_connect_sockaddr(struct trace_event_raw_sys_enter *context)
{
    probe_user_sockaddr((const void *)context->args[1]);
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_connect")
int ambit_probe_trace_exit_connect(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_bind")
int ambit_probe_trace_enter_bind_sockaddr(struct trace_event_raw_sys_enter *context)
{
    probe_user_sockaddr((const void *)context->args[1]);
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_bind")
int ambit_probe_trace_exit_bind(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_listen")
int ambit_probe_trace_enter_listen(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_listen")
int ambit_probe_trace_exit_listen(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_accept4")
int ambit_probe_trace_enter_accept4(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_accept4")
int ambit_probe_trace_exit_accept4(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_sendto")
int ambit_probe_trace_enter_sendto_sockaddr(struct trace_event_raw_sys_enter *context)
{
    probe_user_sockaddr((const void *)context->args[4]);
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_sendto")
int ambit_probe_trace_exit_sendto(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_recvfrom")
int ambit_probe_trace_enter_recvfrom(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_recvfrom")
int ambit_probe_trace_exit_recvfrom(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_enter_shutdown")
int ambit_probe_trace_enter_shutdown(void *context)
{
    (void)context;
    return 0;
}

SEC("tracepoint/syscalls/sys_exit_shutdown")
int ambit_probe_trace_exit_shutdown(void *context)
{
    (void)context;
    return 0;
}

SEC("fentry/security_socket_bind")
int BPF_PROG(
    ambit_probe_fentry_security_socket_bind_sockaddr,
    struct socket *socket,
    struct sockaddr *address,
    int address_length
)
{
    (void)socket;
    (void)address_length;
    probe_kernel_sockaddr(address);
    return 0;
}

SEC("fentry/security_socket_connect")
int BPF_PROG(
    ambit_probe_fentry_security_socket_connect_sockaddr,
    struct socket *socket,
    struct sockaddr *address,
    int address_length
)
{
    (void)socket;
    (void)address_length;
    probe_kernel_sockaddr(address);
    return 0;
}

SEC("fentry/security_socket_accept")
int BPF_PROG(
    ambit_probe_fentry_security_socket_accept,
    struct socket *socket,
    struct socket *accepted
)
{
    (void)socket;
    (void)accepted;
    return 0;
}

SEC("fentry/security_socket_listen")
int BPF_PROG(
    ambit_probe_fentry_security_socket_listen,
    struct socket *socket,
    int backlog
)
{
    (void)socket;
    (void)backlog;
    return 0;
}

SEC("fentry/security_socket_sendmsg")
int BPF_PROG(
    ambit_probe_fentry_security_socket_sendmsg,
    struct socket *socket,
    struct msghdr *message,
    int size
)
{
    (void)socket;
    (void)message;
    (void)size;
    return 0;
}

SEC("fentry/security_socket_recvmsg")
int BPF_PROG(
    ambit_probe_fentry_security_socket_recvmsg,
    struct socket *socket,
    struct msghdr *message,
    int size,
    int flags
)
{
    (void)socket;
    (void)message;
    (void)size;
    (void)flags;
    return 0;
}

SEC("fentry/security_socket_shutdown")
int BPF_PROG(
    ambit_probe_fentry_security_socket_shutdown,
    struct socket *socket,
    int how
)
{
    (void)socket;
    (void)how;
    return 0;
}

SEC("lsm/socket_bind")
int BPF_PROG(
    ambit_probe_lsm_socket_bind_sockaddr,
    struct socket *socket,
    struct sockaddr *address,
    int address_length
)
{
    (void)socket;
    (void)address_length;
    probe_kernel_sockaddr(address);
    return 0;
}

SEC("lsm/socket_connect")
int BPF_PROG(
    ambit_probe_lsm_socket_connect_sockaddr,
    struct socket *socket,
    struct sockaddr *address,
    int address_length
)
{
    (void)socket;
    (void)address_length;
    probe_kernel_sockaddr(address);
    return 0;
}

SEC("lsm/socket_accept")
int BPF_PROG(
    ambit_probe_lsm_socket_accept,
    struct socket *socket,
    struct socket *accepted
)
{
    (void)socket;
    (void)accepted;
    return 0;
}

SEC("lsm/socket_listen")
int BPF_PROG(
    ambit_probe_lsm_socket_listen,
    struct socket *socket,
    int backlog
)
{
    (void)socket;
    (void)backlog;
    return 0;
}

SEC("lsm/socket_sendmsg")
int BPF_PROG(
    ambit_probe_lsm_socket_sendmsg,
    struct socket *socket,
    struct msghdr *message,
    int size
)
{
    (void)socket;
    (void)message;
    (void)size;
    return 0;
}

SEC("lsm/socket_recvmsg")
int BPF_PROG(
    ambit_probe_lsm_socket_recvmsg,
    struct socket *socket,
    struct msghdr *message,
    int size,
    int flags
)
{
    (void)socket;
    (void)message;
    (void)size;
    (void)flags;
    return 0;
}

SEC("lsm/socket_shutdown")
int BPF_PROG(
    ambit_probe_lsm_socket_shutdown,
    struct socket *socket,
    int how
)
{
    (void)socket;
    (void)how;
    return 0;
}


char LICENSE[] SEC("license") = "GPL";
