#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <bpf/libbpf.h>

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define AMBIT_POLICY_PROGRAM "deny_ipv4_tcp_loopback_connect_v01"

static int parse_fd(const char *text, int *result)
{
    char *end = NULL;
    long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtol(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0'
        || value <= STDERR_FILENO || value > INT_MAX)
        return -1;
    *result = (int)value;
    return 0;
}

static int regular_nonsymlink(const char *path)
{
    struct stat metadata;

    return path != NULL && path[0] == '/'
        && lstat(path, &metadata) == 0
        && S_ISREG(metadata.st_mode) && !S_ISLNK(metadata.st_mode);
}

static int directory_nonsymlink(const char *path)
{
    struct stat metadata;

    return path != NULL && path[0] == '/'
        && lstat(path, &metadata) == 0
        && S_ISDIR(metadata.st_mode) && !S_ISLNK(metadata.st_mode);
}

static int write_all(int descriptor, const char *data, size_t size)
{
    while (size > 0U) {
        ssize_t written = write(descriptor, data, size);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        data += (size_t)written;
        size -= (size_t)written;
    }
    return 0;
}

static int read_stop(int descriptor)
{
    char value;
    ssize_t size;

    do {
        size = read(descriptor, &value, 1U);
    } while (size < 0 && errno == EINTR);
    return size == 1 && value == 'S' ? 0 : -1;
}

static void usage(FILE *stream)
{
    fputs("usage: ambit-network-connect-denial-policy-v01 BPF_OBJECT CGROUP READY_FD STOP_FD\n", stream);
}

int main(int argc, char **argv)
{
    struct bpf_object *object = NULL;
    struct bpf_program *program;
    struct bpf_link *link = NULL;
    int cgroup_fd = -1;
    int ready_fd;
    int stop_fd;
    int status = 1;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
    if (argc != 5 || !regular_nonsymlink(argv[1])
        || !directory_nonsymlink(argv[2])
        || parse_fd(argv[3], &ready_fd) != 0
        || parse_fd(argv[4], &stop_fd) != 0 || ready_fd == stop_fd) {
        usage(stderr);
        return 64;
    }

    object = bpf_object__open_file(argv[1], NULL);
    if (libbpf_get_error(object)) {
        object = NULL;
        goto cleanup;
    }
    program = bpf_object__find_program_by_name(object, AMBIT_POLICY_PROGRAM);
    if (program == NULL || bpf_object__load(object) != 0)
        goto cleanup;
    cgroup_fd = open(argv[2], O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (cgroup_fd < 0)
        goto cleanup;
    link = bpf_program__attach_cgroup(program, cgroup_fd);
    if (libbpf_get_error(link)) {
        link = NULL;
        goto cleanup;
    }
    if (write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0)
        goto cleanup;
    ready_fd = -1;
    if (read_stop(stop_fd) != 0 || close(stop_fd) != 0)
        goto cleanup;
    stop_fd = -1;
    status = 0;

cleanup:
    if (ready_fd >= 0)
        close(ready_fd);
    if (stop_fd >= 0)
        close(stop_fd);
    bpf_link__destroy(link);
    if (cgroup_fd >= 0)
        close(cgroup_fd);
    bpf_object__close(object);
    if (status != 0)
        fputs("ambit-network-connect-denial-policy-v01: policy activation failed\n", stderr);
    return status;
}
