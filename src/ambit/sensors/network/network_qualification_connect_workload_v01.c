#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int write_all(int descriptor, const char *buffer, size_t size)
{
    while (size > 0U) {
        ssize_t written = write(descriptor, buffer, size);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        buffer += (size_t)written;
        size -= (size_t)written;
    }
    return 0;
}

static int parse_u64(const char *text, uint64_t *result)
{
    char *end = NULL;
    unsigned long long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0U)
        return -1;
    *result = (uint64_t)value;
    return 0;
}

static int parse_port(const char *text, uint16_t *result)
{
    uint64_t value;

    if (parse_u64(text, &value) != 0 || value > UINT16_MAX)
        return -1;
    *result = (uint16_t)value;
    return 0;
}

static int parse_descriptor(const char *text, int *result)
{
    uint64_t value;

    if (parse_u64(text, &value) != 0 || value > INT32_MAX)
        return -1;
    *result = (int)value;
    return 0;
}

static uint64_t monotonic_ns(void)
{
    struct timespec value;

    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0)
        return 0U;
    return (uint64_t)value.tv_sec * 1000000000ULL + (uint64_t)value.tv_nsec;
}

static int network_namespace_inode(uint64_t *result)
{
    struct stat metadata;

    if (stat("/proc/self/ns/net", &metadata) != 0 || metadata.st_ino == 0)
        return -1;
    *result = (uint64_t)metadata.st_ino;
    return 0;
}

static int absolute_path(const char *value)
{
    return value != NULL && value[0] == '/' && value[1] != '\0';
}

static void usage(FILE *stream)
{
    fputs(
        "usage: network-qualification-connect-workload-v01 "
        "connect-ipv4-tcp-success CGROUP_ID SERVER_PORT READY_FD ABSOLUTE_RESULT\n",
        stream
    );
}

int main(int argc, char **argv)
{
    static const char address_base64[] = "MTI3LjAuMC4x";
    struct sockaddr_in endpoint;
    struct sockaddr_in local;
    char payload[2048];
    uint64_t cgroup_id;
    uint64_t namespace_inode;
    uint64_t cookie = 0U;
    uint64_t started_ns;
    uint64_t finished_ns;
    uint16_t remote_port;
    socklen_t local_length = sizeof(local);
    socklen_t cookie_length = sizeof(cookie);
    int output = -1;
    int descriptor = -1;
    int ready_fd;
    int length;
    int status = 1;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
    if (
        argc != 6 || strcmp(argv[1], "connect-ipv4-tcp-success") != 0
        || parse_u64(argv[2], &cgroup_id) != 0
        || parse_port(argv[3], &remote_port) != 0
        || parse_descriptor(argv[4], &ready_fd) != 0 || ready_fd <= STDERR_FILENO
        || !absolute_path(argv[5])
    ) {
        usage(stderr);
        return 64;
    }
    if (network_namespace_inode(&namespace_inode) != 0)
        return 70;
    output = open(argv[5], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (output < 0)
        return 74;
    memset(&endpoint, 0, sizeof(endpoint));
    endpoint.sin_family = AF_INET;
    endpoint.sin_port = htons(remote_port);
    if (inet_pton(AF_INET, "127.0.0.1", &endpoint.sin_addr) != 1)
        goto cleanup;
    descriptor = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (descriptor < 0 || write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0)
        goto cleanup;
    ready_fd = -1;
    started_ns = monotonic_ns();
    if (started_ns == 0U
        || connect(descriptor, (const struct sockaddr *)&endpoint, sizeof(endpoint)) != 0
        || getsockname(descriptor, (struct sockaddr *)&local, &local_length) != 0
        || local_length != sizeof(local) || local.sin_family != AF_INET
        || getsockopt(descriptor, SOL_SOCKET, SO_COOKIE, &cookie, &cookie_length) != 0
        || cookie == 0U || cookie_length != sizeof(cookie)) {
        goto cleanup;
    }
    finished_ns = monotonic_ns();
    if (finished_ns < started_ns)
        goto cleanup;
    length = snprintf(
        payload,
        sizeof(payload),
        "{\"attempts\":1,\"completed\":1,\"dns_truth\":[],"
        "\"finished_monotonic_ns\":%" PRIu64 ",\"mismatched\":0,"
        "\"profile\":\"connect-ipv4-tcp-success\","
        "\"schema_version\":\"ambit.network-sensor-qualification-workload/v0.1\","
        "\"socket_truth\":[{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ","
        "\"local_endpoint\":{\"address_base64\":\"%s\",\"family\":\"ipv4\","
        "\"port\":%u,\"transport\":\"tcp\",\"truncated\":false,"
        "\"unix_address_type\":null},\"network_namespace_inode\":%" PRIu64 ","
        "\"operation\":\"connect\",\"ordinal\":1,\"outcome\":\"succeeded\","
        "\"pid\":%ld,\"remote_endpoint\":{\"address_base64\":\"%s\","
        "\"family\":\"ipv4\",\"port\":%u,\"transport\":\"tcp\","
        "\"truncated\":false,\"unix_address_type\":null},\"result_code\":0,"
        "\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld}],"
        "\"started_monotonic_ns\":%" PRIu64 "}\n",
        finished_ns,
        cgroup_id,
        address_base64,
        (unsigned int)ntohs(local.sin_port),
        namespace_inode,
        (long)getpid(),
        address_base64,
        (unsigned int)remote_port,
        cookie,
        descriptor,
        (long)getpid(),
        started_ns
    );
    if (length < 0 || (size_t)length >= sizeof(payload)
        || write_all(output, payload, (size_t)length) != 0 || fsync(output) != 0)
        goto cleanup;
    status = 0;

cleanup:
    if (ready_fd >= 0)
        close(ready_fd);
    if (descriptor >= 0 && close(descriptor) != 0)
        status = 1;
    if (output >= 0 && close(output) != 0)
        status = 1;
    return status;
}
