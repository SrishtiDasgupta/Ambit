#define _GNU_SOURCE

#include <arpa/inet.h>
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>

#ifndef SO_COOKIE
#define SO_COOKIE 57
#endif

static int parse_u64(const char *text, uint64_t *result)
{
    char *end = NULL;
    unsigned long long value;
    if (text == NULL || text[0] == '\0' || text[0] == '-') return -1;
    errno = 0; value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0U) return -1;
    *result = (uint64_t)value; return 0;
}

static int parse_fd(const char *text, int *result)
{
    uint64_t value;
    if (parse_u64(text, &value) != 0 || value > INT32_MAX) return -1;
    *result = (int)value; return 0;
}

static int write_all(int descriptor, const char *data, size_t size)
{
    while (size > 0U) {
        ssize_t count = write(descriptor, data, size);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) return -1;
        data += (size_t)count; size -= (size_t)count;
    }
    return 0;
}

static uint64_t monotonic_ns(void)
{
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0) return 0U;
    return (uint64_t)value.tv_sec * 1000000000ULL + (uint64_t)value.tv_nsec;
}

static void usage(FILE *stream)
{
    fputs("usage: network-qualification-shutdown-workload-v03 shutdown-ipv4-tcp CGROUP_ID PORT READY_FD RELEASE_FD ABSOLUTE_RESULT\n", stream);
}

int main(int argc, char **argv)
{
    struct sockaddr_in server = {0};
    struct stat namespace = {0};
    char payload[4096], release;
    char *end = NULL;
    unsigned long port;
    uint64_t cgroup_id, socket_cookie = 0U, started_ns, finished_ns;
    socklen_t cookie_length = sizeof(socket_cookie);
    int ready_fd = -1, release_fd = -1, output = -1;
    int listener = -1, client = -1, accepted = -1;
    int length, status = 1;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) { usage(stdout); return 0; }
    errno = 0;
    port = argc > 3 ? strtoul(argv[3], &end, 10) : 0UL;
    if (argc != 7 || strcmp(argv[1], "shutdown-ipv4-tcp") != 0
        || parse_u64(argv[2], &cgroup_id) != 0 || errno != 0
        || end == argv[3] || *end != '\0' || port < 1UL || port > 65535UL
        || parse_fd(argv[4], &ready_fd) != 0 || ready_fd <= STDERR_FILENO
        || parse_fd(argv[5], &release_fd) != 0 || release_fd <= STDERR_FILENO
        || ready_fd == release_fd || argv[6][0] != '/') { usage(stderr); return 64; }

    server.sin_family = AF_INET;
    server.sin_port = htons((uint16_t)port);
    if (inet_pton(AF_INET, "127.0.0.1", &server.sin_addr) != 1
        || stat("/proc/self/ns/net", &namespace) != 0 || namespace.st_ino == 0)
        return 70;
    output = open(argv[6], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    listener = socket(AF_INET, SOCK_STREAM, 0);
    client = socket(AF_INET, SOCK_STREAM, 0);
    if (output < 0 || listener < 0 || client < 0
        || getsockopt(client, SOL_SOCKET, SO_COOKIE, &socket_cookie,
            &cookie_length) != 0 || socket_cookie == 0U)
        goto cleanup;
    if (write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0) goto cleanup;
    ready_fd = -1;
    if (read(release_fd, &release, 1U) != 1 || release != 'R'
        || close(release_fd) != 0) goto cleanup;
    release_fd = -1;
    started_ns = monotonic_ns();
    if (started_ns == 0U || bind(listener, (struct sockaddr *)&server, sizeof(server)) != 0
        || listen(listener, 1) != 0
        || connect(client, (struct sockaddr *)&server, sizeof(server)) != 0)
        goto cleanup;
    accepted = accept(listener, NULL, NULL);
    if (accepted < 0 || shutdown(client, SHUT_RDWR) != 0) goto cleanup;
    finished_ns = monotonic_ns();
    if (finished_ns < started_ns) goto cleanup;

    length = snprintf(payload, sizeof(payload),
        "{\"attempts\":1,\"completed\":1,\"dns_truth\":[],\"finished_monotonic_ns\":%" PRIu64
        ",\"mismatched\":0,\"profile\":\"shutdown-ipv4-tcp\",\"schema_version\":\"ambit.network-sensor-qualification-workload/v0.1\",\"socket_truth\":["
        "{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"connect\",\"ordinal\":1,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":{\"address_base64\":\"MTI3LjAuMC4x\",\"family\":\"ipv4\",\"port\":%lu,\"transport\":\"tcp\",\"truncated\":false,\"unix_address_type\":null},\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld},"
        "{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"shutdown\",\"ordinal\":2,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":{\"address_base64\":\"MTI3LjAuMC4x\",\"family\":\"ipv4\",\"port\":%lu,\"transport\":\"tcp\",\"truncated\":false,\"unix_address_type\":null},\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld}],\"started_monotonic_ns\":%" PRIu64 "}\n",
        finished_ns, cgroup_id, (uint64_t)namespace.st_ino, (long)getpid(), port,
        socket_cookie, client, (long)getpid(), cgroup_id, (uint64_t)namespace.st_ino,
        (long)getpid(), port, socket_cookie, client, (long)getpid(), started_ns);
    if (length < 0 || (size_t)length >= sizeof(payload)
        || write_all(output, payload, (size_t)length) != 0 || fsync(output) != 0)
        goto cleanup;
    status = 0;
cleanup:
    if (ready_fd >= 0) (void)close(ready_fd);
    if (release_fd >= 0) (void)close(release_fd);
    if (accepted >= 0) (void)close(accepted);
    if (client >= 0) (void)close(client);
    if (listener >= 0) (void)close(listener);
    if (output >= 0 && close(output) != 0) status = 1;
    return status;
}
