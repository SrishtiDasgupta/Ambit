#define _POSIX_C_SOURCE 200809L

#include <bpf/libbpf.h>

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

struct candidate {
    const char *name;
    const char *capability;
};

static const struct candidate candidates[] = {
    {
        "ambit_probe_cgroup_skb_egress_packet_prefix",
        "cgroup-skb-egress-packet-prefix-read"
    },
    {
        "ambit_probe_cgroup_skb_ingress_packet_prefix",
        "cgroup-skb-ingress-packet-prefix-read"
    },
};

static void run(
    const char *object_path,
    int cgroup_fd,
    const struct candidate *candidate,
    int *open_status,
    int *program_status,
    int *load_status,
    int *attach_status)
{
    struct bpf_object *object;
    struct bpf_program *program, *selected;
    struct bpf_link *link;
    long error;

    *open_status = *program_status = *load_status = *attach_status = -ECANCELED;
    object = bpf_object__open_file(object_path, NULL);
    error = libbpf_get_error(object);
    if (error != 0) {
        *open_status = (int)error;
        return;
    }
    *open_status = 0;
    selected = bpf_object__find_program_by_name(object, candidate->name);
    if (selected == NULL) {
        *program_status = -ENOENT;
        bpf_object__close(object);
        return;
    }
    bpf_object__for_each_program(program, object) {
        error = bpf_program__set_autoload(program, program == selected);
        if (error != 0) {
            *program_status = (int)error;
            bpf_object__close(object);
            return;
        }
    }
    *program_status = 0;
    *load_status = bpf_object__load(object);
    if (*load_status != 0) {
        bpf_object__close(object);
        return;
    }
    link = bpf_program__attach_cgroup(selected, cgroup_fd);
    error = libbpf_get_error(link);
    if (error != 0) {
        *attach_status = (int)error;
        bpf_object__close(object);
        return;
    }
    *attach_status = 0;
    bpf_link__destroy(link);
    bpf_object__close(object);
}

int main(int argc, char **argv)
{
    int cgroup_fd;
    size_t index;
    struct stat object_status;

    if (argc != 3 || argv[1][0] != '/' || argv[2][0] != '/' || geteuid() != 0U) {
        fputs("usage: network-dns-capability-probe-v01 BPF_OBJECT CGROUP_PATH\n", stderr);
        return 64;
    }
    if (lstat(argv[1], &object_status) != 0 || !S_ISREG(object_status.st_mode)) {
        fputs("BPF object is missing, non-regular, or a symbolic link\n", stderr);
        return 66;
    }
    cgroup_fd = open(argv[2], O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (cgroup_fd < 0) {
        fputs("cgroup path is unavailable or unsafe\n", stderr);
        return 66;
    }
    fputs("{\"candidates\":[", stdout);
    for (index = 0U; index < sizeof(candidates) / sizeof(candidates[0]); ++index) {
        int opened, program, loaded, attached;
        run(argv[1], cgroup_fd, &candidates[index], &opened, &program, &loaded, &attached);
        printf(
            "%s{\"attach_status\":%d,\"capability\":\"%s\","
            "\"load_status\":%d,\"name\":\"%s\",\"open_status\":%d,"
            "\"program_status\":%d,\"supported\":%s}",
            index == 0U ? "" : ",", attached, candidates[index].capability, loaded,
            candidates[index].name, opened, program,
            opened == 0 && program == 0 && loaded == 0 && attached == 0
                ? "true"
                : "false");
    }
    fputs(
        "],\"dns_semantic_source\":\"not-yet-calibrated\","
        "\"probe_scope\":\"cgroup-v2-load-attach-and-minimal-packet-read\","
        "\"schema_version\":\"ambit.network-dns-capability-probe/v0.1\"}\n",
        stdout);
    if (close(cgroup_fd) != 0 || fflush(stdout) != 0) {
        return 74;
    }
    return 0;
}
