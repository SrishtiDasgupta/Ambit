#define _POSIX_C_SOURCE 200809L

#include <bpf/libbpf.h>

#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <unistd.h>


struct probe_candidate {
    const char *program_name;
    const char *capability;
};


static const struct probe_candidate candidates[] = {
    {"ambit_probe_trace_enter_connect_sockaddr", "trace-enter-connect-sockaddr"},
    {"ambit_probe_trace_exit_connect", "trace-exit-connect"},
    {"ambit_probe_trace_enter_bind_sockaddr", "trace-enter-bind-sockaddr"},
    {"ambit_probe_trace_exit_bind", "trace-exit-bind"},
    {"ambit_probe_trace_enter_listen", "trace-enter-listen"},
    {"ambit_probe_trace_exit_listen", "trace-exit-listen"},
    {"ambit_probe_trace_enter_accept4", "trace-enter-accept4"},
    {"ambit_probe_trace_exit_accept4", "trace-exit-accept4"},
    {"ambit_probe_trace_enter_sendto_sockaddr", "trace-enter-sendto-sockaddr"},
    {"ambit_probe_trace_exit_sendto", "trace-exit-sendto"},
    {"ambit_probe_trace_enter_recvfrom", "trace-enter-recvfrom"},
    {"ambit_probe_trace_exit_recvfrom", "trace-exit-recvfrom"},
    {"ambit_probe_trace_enter_shutdown", "trace-enter-shutdown"},
    {"ambit_probe_trace_exit_shutdown", "trace-exit-shutdown"},
    {"ambit_probe_fentry_security_socket_bind_sockaddr", "fentry-security-socket-bind-sockaddr"},
    {"ambit_probe_fentry_security_socket_connect_sockaddr", "fentry-security-socket-connect-sockaddr"},
    {"ambit_probe_fentry_security_socket_listen", "fentry-security-socket-listen"},
    {"ambit_probe_fentry_security_socket_accept", "fentry-security-socket-accept"},
    {"ambit_probe_fentry_security_socket_sendmsg", "fentry-security-socket-sendmsg"},
    {"ambit_probe_fentry_security_socket_recvmsg", "fentry-security-socket-recvmsg"},
    {"ambit_probe_fentry_security_socket_shutdown", "fentry-security-socket-shutdown"},
    {"ambit_probe_lsm_socket_bind_sockaddr", "lsm-socket-bind-sockaddr"},
    {"ambit_probe_lsm_socket_connect_sockaddr", "lsm-socket-connect-sockaddr"},
    {"ambit_probe_lsm_socket_listen", "lsm-socket-listen"},
    {"ambit_probe_lsm_socket_accept", "lsm-socket-accept"},
    {"ambit_probe_lsm_socket_sendmsg", "lsm-socket-sendmsg"},
    {"ambit_probe_lsm_socket_recvmsg", "lsm-socket-recvmsg"},
    {"ambit_probe_lsm_socket_shutdown", "lsm-socket-shutdown"},
};


struct probe_result {
    int open_status;
    int program_status;
    int load_status;
    int attach_status;
    bool supported;
};


static struct probe_result run_candidate(
    const char *object_path,
    const struct probe_candidate *candidate
)
{
    struct probe_result result = {-ECANCELED, -ECANCELED, -ECANCELED,
                                  -ECANCELED, false};
    struct bpf_object *object;
    struct bpf_program *program;
    struct bpf_program *selected;
    struct bpf_link *link;
    long error;

    object = bpf_object__open_file(object_path, NULL);
    error = libbpf_get_error(object);
    if (error != 0) {
        result.open_status = (int)error;
        return result;
    }
    result.open_status = 0;
    selected = bpf_object__find_program_by_name(object, candidate->program_name);
    if (selected == NULL) {
        result.program_status = -ENOENT;
        bpf_object__close(object);
        return result;
    }
    bpf_object__for_each_program(program, object) {
        error = bpf_program__set_autoload(program, false);
        if (error != 0) {
            result.program_status = (int)error;
            bpf_object__close(object);
            return result;
        }
    }
    error = bpf_program__set_autoload(selected, true);
    if (error != 0) {
        result.program_status = (int)error;
        bpf_object__close(object);
        return result;
    }
    result.program_status = 0;
    result.load_status = bpf_object__load(object);
    if (result.load_status != 0) {
        bpf_object__close(object);
        return result;
    }
    link = bpf_program__attach(selected);
    error = libbpf_get_error(link);
    if (error != 0) {
        result.attach_status = (int)error;
        bpf_object__close(object);
        return result;
    }
    result.attach_status = 0;
    result.supported = true;
    bpf_link__destroy(link);
    bpf_object__close(object);
    return result;
}


int main(int argc, char **argv)
{
    size_t index;

    if (argc != 2 || argv[1] == NULL || argv[1][0] == '\0') {
        fprintf(stderr, "usage: network-capability-probe-v01 BPF_OBJECT\n");
        return 64;
    }
    if (geteuid() != 0) {
        fprintf(stderr, "network-capability-probe-v01 requires root\n");
        return 77;
    }
    fputs("{\"candidates\":[", stdout);
    for (index = 0; index < sizeof(candidates) / sizeof(candidates[0]); ++index) {
        const struct probe_candidate *candidate = &candidates[index];
        struct probe_result result = run_candidate(argv[1], candidate);

        if (index != 0)
            fputc(',', stdout);
        fprintf(
            stdout,
            "{\"attach_status\":%d,\"capability\":\"%s\"," 
            "\"load_status\":%d,\"name\":\"%s\"," 
            "\"open_status\":%d,\"program_status\":%d," 
            "\"supported\":%s}",
            result.attach_status,
            candidate->capability,
            result.load_status,
            candidate->program_name,
            result.open_status,
            result.program_status,
            result.supported ? "true" : "false"
        );
    }
    fputs(
        "],\"dns_semantic_source\":\"not-tested-by-kernel-hook-probe\"," 
        "\"probe_scope\":\"load-attach-and-minimal-sockaddr-read\"," 
        "\"schema_version\":\"ambit.network-capability-probe/v0.1\"}\n",
        stdout
    );
    if (fflush(stdout) != 0)
        return 74;
    return 0;
}
