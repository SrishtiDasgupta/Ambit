#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define AMBIT_ENDPOINT_BYTES 108U

struct profile {
    int family;
    int expected_errno;
    int alternate_errno;
    int bind_to_loopback;
    int denied;
    const char *family_name;
    const char *transport;
    const char *unix_type;
};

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

static int namespace_inode(uint64_t *result)
{
    struct stat metadata;
    if (stat("/proc/self/ns/net", &metadata) != 0 || metadata.st_ino == 0)
        return -1;
    *result = (uint64_t)metadata.st_ino;
    return 0;
}

static int base64(const unsigned char *input, size_t size, char *output, size_t capacity)
{
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t source = 0U;
    size_t target = 0U;
    if (capacity < ((size + 2U) / 3U) * 4U + 1U)
        return -1;
    while (source < size) {
        size_t remaining = size - source;
        uint32_t value = (uint32_t)input[source++] << 16;
        if (remaining > 1U)
            value |= (uint32_t)input[source++] << 8;
        if (remaining > 2U)
            value |= input[source++];
        output[target++] = alphabet[(value >> 18) & 63U];
        output[target++] = alphabet[(value >> 12) & 63U];
        output[target++] = remaining > 1U ? alphabet[(value >> 6) & 63U] : '=';
        output[target++] = remaining > 2U ? alphabet[value & 63U] : '=';
    }
    output[target] = '\0';
    return 0;
}

static int select_profile(const char *name, struct profile *result)
{
    memset(result, 0, sizeof(*result));
    if (strcmp(name, "connect-ipv4-tcp-success") == 0 ||
        strcmp(name, "connect-ipv4-tcp-refused") == 0 ||
        strcmp(name, "connect-ipv4-tcp-unreachable") == 0 ||
        strcmp(name, "permission-denied") == 0) {
        result->family = AF_INET;
        if (strstr(name, "refused") != NULL)
            result->expected_errno = ECONNREFUSED;
        else if (strstr(name, "unreachable") != NULL) {
            result->expected_errno = ENETUNREACH;
            result->alternate_errno = EHOSTUNREACH;
            result->bind_to_loopback = 1;
        } else if (strcmp(name, "permission-denied") == 0) {
            result->expected_errno = EPERM;
            result->alternate_errno = EACCES;
            result->denied = 1;
        }
        result->family_name = "ipv4";
        result->transport = "tcp";
        result->unix_type = "null";
        return 0;
    }
    if (strcmp(name, "connect-ipv6-tcp-success") == 0 ||
        strcmp(name, "connect-ipv6-tcp-refused") == 0) {
        result->family = AF_INET6;
        result->expected_errno = strstr(name, "refused") == NULL ? 0 : ECONNREFUSED;
        result->family_name = "ipv6";
        result->transport = "tcp";
        result->unix_type = "null";
        return 0;
    }
    if (strcmp(name, "connect-unix-pathname-stream-success") == 0 ||
        strcmp(name, "connect-unix-abstract-stream-success") == 0) {
        result->family = AF_UNIX;
        result->family_name = "unix";
        result->transport = "unix-stream";
        result->unix_type = strstr(name, "pathname") == NULL ? "\"abstract\"" : "\"pathname\"";
        return 0;
    }
    return -1;
}

static void usage(FILE *stream)
{
    fputs("usage: network-qualification-connect-workload-v02 PROFILE CGROUP_ID ENDPOINT READY_FD RELEASE_FD ABSOLUTE_RESULT\n", stream);
}

int main(int argc, char **argv)
{
    struct profile profile;
    struct sockaddr_storage storage;
    struct sockaddr *address = (struct sockaddr *)&storage;
    socklen_t address_length = 0U;
    unsigned char semantic_address[AMBIT_ENDPOINT_BYTES];
    size_t semantic_length = 0U;
    char address_base64[149];
    char payload[4096];
    uint64_t cgroup_id, netns, cookie = 0U, started_ns, finished_ns;
    socklen_t cookie_length = sizeof(cookie);
    int ready_fd, release_fd, descriptor = -1, output = -1, result_errno;
    int length, status = 1, enabled = 1;
    char release;
    unsigned long port = 0UL;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
    if (argc != 7 || select_profile(argv[1], &profile) != 0 ||
        parse_u64(argv[2], &cgroup_id) != 0 ||
        parse_descriptor(argv[4], &ready_fd) != 0 || ready_fd <= STDERR_FILENO ||
        parse_descriptor(argv[5], &release_fd) != 0 || release_fd <= STDERR_FILENO ||
        ready_fd == release_fd || argv[6][0] != '/') {
        usage(stderr);
        return 64;
    }
    memset(&storage, 0, sizeof(storage));
    if (profile.family == AF_INET || profile.family == AF_INET6) {
        char *end = NULL;
        errno = 0;
        port = strtoul(argv[3], &end, 10);
        if (errno != 0 || end == argv[3] || *end != '\0' || port < 1UL || port > 65535UL)
            return 64;
        if (profile.family == AF_INET) {
            struct sockaddr_in *endpoint = (struct sockaddr_in *)&storage;
            endpoint->sin_family = AF_INET;
            endpoint->sin_port = htons((uint16_t)port);
            const char *remote_address = profile.bind_to_loopback
                ? "224.0.0.1" : "127.0.0.1";
            size_t remote_length = strlen(remote_address);
            if (inet_pton(AF_INET, remote_address, &endpoint->sin_addr) != 1)
                return 70;
            memcpy(semantic_address, remote_address, remote_length);
            semantic_length = remote_length;
            address_length = sizeof(*endpoint);
        } else {
            struct sockaddr_in6 *endpoint = (struct sockaddr_in6 *)&storage;
            endpoint->sin6_family = AF_INET6;
            endpoint->sin6_port = htons((uint16_t)port);
            if (inet_pton(AF_INET6, "::1", &endpoint->sin6_addr) != 1)
                return 70;
            memcpy(semantic_address, "::1", 3U);
            semantic_length = 3U;
            address_length = sizeof(*endpoint);
        }
    } else {
        struct sockaddr_un *endpoint = (struct sockaddr_un *)&storage;
        size_t name_length = strlen(argv[3]);
        endpoint->sun_family = AF_UNIX;
        if (strcmp(profile.unix_type, "\"pathname\"") == 0) {
            if (argv[3][0] != '/' || name_length >= sizeof(endpoint->sun_path))
                return 64;
            memcpy(endpoint->sun_path, argv[3], name_length + 1U);
            memcpy(semantic_address, argv[3], name_length);
            semantic_length = name_length;
            address_length = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + name_length + 1U);
        } else {
            if (name_length == 0U || name_length + 1U > sizeof(endpoint->sun_path))
                return 64;
            endpoint->sun_path[0] = '\0';
            memcpy(endpoint->sun_path + 1, argv[3], name_length);
            semantic_address[0] = '\0';
            memcpy(semantic_address + 1, argv[3], name_length);
            semantic_length = name_length + 1U;
            address_length = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + semantic_length);
        }
    }
    if (namespace_inode(&netns) != 0 || base64(semantic_address, semantic_length, address_base64, sizeof(address_base64)) != 0)
        return 70;
    output = open(argv[6], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    descriptor = socket(profile.family, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (output < 0 || descriptor < 0)
        goto cleanup;
    if (profile.bind_to_loopback) {
        if (setsockopt(descriptor, SOL_SOCKET, SO_BINDTODEVICE, "lo", 3U) != 0 ||
            setsockopt(descriptor, SOL_SOCKET, SO_DONTROUTE,
                &enabled, sizeof(enabled)) != 0)
            goto cleanup;
    }
    if (write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0)
        goto cleanup;
    ready_fd = -1;
    if (read(release_fd, &release, 1U) != 1 || release != 'R' || close(release_fd) != 0)
        goto cleanup;
    release_fd = -1;
    started_ns = monotonic_ns();
    if (started_ns == 0U)
        goto cleanup;
    errno = 0;
    if (connect(descriptor, address, address_length) == 0)
        result_errno = 0;
    else
        result_errno = errno;
    finished_ns = monotonic_ns();
    if ((result_errno != profile.expected_errno &&
            (profile.alternate_errno == 0 ||
                result_errno != profile.alternate_errno)) ||
        finished_ns < started_ns ||
        getsockopt(descriptor, SOL_SOCKET, SO_COOKIE, &cookie, &cookie_length) != 0 ||
        cookie == 0U || cookie_length != sizeof(cookie))
        goto cleanup;
    length = snprintf(payload, sizeof(payload),
        "{\"attempts\":1,\"completed\":1,\"dns_truth\":[],\"finished_monotonic_ns\":%" PRIu64
        ",\"mismatched\":0,\"profile\":\"%s\",\"schema_version\":\"ambit.network-sensor-qualification-workload/v0.1\","
        "\"socket_truth\":[{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64
        ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64
        ",\"operation\":\"connect\",\"ordinal\":1,\"outcome\":\"%s\",\"pid\":%ld,"
        "\"remote_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,"
        "\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},"
        "\"result_code\":%d,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld}],"
        "\"started_monotonic_ns\":%" PRIu64 "}\n",
        finished_ns, argv[1], cgroup_id, netns,
        result_errno == 0 ? "succeeded" : (profile.denied ? "denied" : "failed"),
        (long)getpid(), address_base64,
        profile.family_name, profile.family == AF_UNIX ? "null" : argv[3],
        profile.transport, profile.unix_type, result_errno, cookie, descriptor,
        (long)getpid(), started_ns);
    if (length < 0 || (size_t)length >= sizeof(payload) ||
        write_all(output, payload, (size_t)length) != 0 || fsync(output) != 0)
        goto cleanup;
    status = 0;
cleanup:
    if (ready_fd >= 0)
        close(ready_fd);
    if (release_fd >= 0)
        close(release_fd);
    if (descriptor >= 0 && close(descriptor) != 0)
        status = 1;
    if (output >= 0 && close(output) != 0)
        status = 1;
    return status;
}
