#define _GNU_SOURCE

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

#ifndef SO_COOKIE
#define SO_COOKIE 57
#endif

struct profile { int family; const char *family_name; const char *transport; };

static int parse_u64(const char *text, uint64_t *result)
{
    char *end = NULL; unsigned long long value;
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

static int write_all(int fd, const char *data, size_t size)
{
    while (size > 0U) {
        ssize_t count = write(fd, data, size);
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

static int namespace_inode(uint64_t *result)
{
    struct stat value;
    if (stat("/proc/self/ns/net", &value) != 0 || value.st_ino == 0) return -1;
    *result = (uint64_t)value.st_ino; return 0;
}

static int cookie(int fd, uint64_t *result)
{
    socklen_t size = sizeof(*result);
    return getsockopt(fd, SOL_SOCKET, SO_COOKIE, result, &size) == 0
        && size == sizeof(*result) && *result != 0U ? 0 : -1;
}

static int base64(const unsigned char *input, size_t size, char *output, size_t capacity)
{
    static const char alphabet[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t source = 0U, target = 0U;
    if (capacity < ((size + 2U) / 3U) * 4U + 1U) return -1;
    while (source < size) {
        size_t remaining = size - source;
        uint32_t value = (uint32_t)input[source++] << 16;
        if (remaining > 1U) value |= (uint32_t)input[source++] << 8;
        if (remaining > 2U) value |= input[source++];
        output[target++] = alphabet[(value >> 18) & 63U];
        output[target++] = alphabet[(value >> 12) & 63U];
        output[target++] = remaining > 1U ? alphabet[(value >> 6) & 63U] : '=';
        output[target++] = remaining > 2U ? alphabet[value & 63U] : '=';
    }
    output[target] = '\0'; return 0;
}

static int select_profile(const char *name, struct profile *result)
{
    if (strcmp(name, "listen-accept-ipv4-tcp-success") == 0) {
        result->family = AF_INET; result->family_name = "ipv4"; result->transport = "tcp"; return 0;
    }
    if (strcmp(name, "listen-accept-ipv6-tcp-success") == 0) {
        result->family = AF_INET6; result->family_name = "ipv6"; result->transport = "tcp"; return 0;
    }
    if (strcmp(name, "listen-accept-unix-pathname-success") == 0) {
        result->family = AF_UNIX; result->family_name = "unix"; result->transport = "unix-stream"; return 0;
    }
    return -1;
}

static void usage(FILE *stream)
{
    fputs("usage: network-qualification-listen-accept-workload-v03 PROFILE CGROUP_ID ENDPOINT READY_FD RELEASE_FD ABSOLUTE_RESULT\n", stream);
}

int main(int argc, char **argv)
{
    struct profile profile = {0};
    struct sockaddr_storage server = {0}, peer = {0};
    struct sockaddr *server_address = (struct sockaddr *)&server;
    socklen_t server_length = 0U, peer_length = sizeof(peer);
    char local_text[108] = {0}, remote_text[108] = {0};
    char local_b64[149], remote_b64[149], payload[8192];
    const char *local_unix_type = "null", *remote_unix_type = "null";
    const char *local_port_text, *remote_port_text;
    char local_port[16], remote_port[16];
    uint64_t cgroup_id, netns, listener_cookie = 0U, accepted_cookie = 0U;
    uint64_t started_ns, finished_ns;
    int ready_fd = -1, release_fd = -1, listener = -1, client = -1, accepted = -1, output = -1;
    int length, status = 1; char release;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) { usage(stdout); return 0; }
    if (argc != 7 || select_profile(argv[1], &profile) != 0
        || parse_u64(argv[2], &cgroup_id) != 0
        || parse_fd(argv[4], &ready_fd) != 0 || ready_fd <= STDERR_FILENO
        || parse_fd(argv[5], &release_fd) != 0 || release_fd <= STDERR_FILENO
        || ready_fd == release_fd || argv[6][0] != '/') { usage(stderr); return 64; }

    if (profile.family == AF_INET) {
        struct sockaddr_in *value = (struct sockaddr_in *)&server;
        unsigned long port; char *end = NULL;
        errno = 0; port = strtoul(argv[3], &end, 10);
        if (errno != 0 || end == argv[3] || *end != '\0' || port < 1UL || port > 65535UL) return 64;
        value->sin_family = AF_INET; value->sin_port = htons((uint16_t)port);
        if (inet_pton(AF_INET, "127.0.0.1", &value->sin_addr) != 1) return 70;
        strcpy(local_text, "127.0.0.1"); server_length = sizeof(*value);
        snprintf(local_port, sizeof(local_port), "%lu", port); local_port_text = local_port;
    } else if (profile.family == AF_INET6) {
        struct sockaddr_in6 *value = (struct sockaddr_in6 *)&server;
        unsigned long port; char *end = NULL;
        errno = 0; port = strtoul(argv[3], &end, 10);
        if (errno != 0 || end == argv[3] || *end != '\0' || port < 1UL || port > 65535UL) return 64;
        value->sin6_family = AF_INET6; value->sin6_port = htons((uint16_t)port);
        if (inet_pton(AF_INET6, "::1", &value->sin6_addr) != 1) return 70;
        strcpy(local_text, "::1"); server_length = sizeof(*value);
        snprintf(local_port, sizeof(local_port), "%lu", port); local_port_text = local_port;
    } else {
        struct sockaddr_un *value = (struct sockaddr_un *)&server;
        size_t size = strlen(argv[3]);
        if (argv[3][0] != '/' || size >= sizeof(value->sun_path)) return 64;
        value->sun_family = AF_UNIX; memcpy(value->sun_path, argv[3], size + 1U);
        memcpy(local_text, argv[3], size + 1U); server_length = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + size + 1U);
        local_unix_type = "\"pathname\""; local_port_text = "null"; (void)unlink(argv[3]);
    }

    if (namespace_inode(&netns) != 0
        || base64((const unsigned char *)local_text, strlen(local_text), local_b64, sizeof(local_b64)) != 0)
        return 70;
    output = open(argv[6], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    listener = socket(profile.family, SOCK_STREAM | SOCK_CLOEXEC, 0);
    client = socket(profile.family, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (output < 0 || listener < 0 || client < 0) goto cleanup;
    if (write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0) goto cleanup;
    ready_fd = -1;
    if (read(release_fd, &release, 1U) != 1 || release != 'R' || close(release_fd) != 0) goto cleanup;
    release_fd = -1; started_ns = monotonic_ns();
    if (started_ns == 0U || bind(listener, server_address, server_length) != 0
        || cookie(listener, &listener_cookie) != 0 || listen(listener, 1) != 0
        || connect(client, server_address, server_length) != 0)
        goto cleanup;
    accepted = accept4(listener, (struct sockaddr *)&peer, &peer_length, SOCK_CLOEXEC);
    if (accepted < 0 || cookie(accepted, &accepted_cookie) != 0) goto cleanup;

    if (profile.family == AF_INET) {
        const struct sockaddr_in *value = (const struct sockaddr_in *)&peer;
        if (inet_ntop(AF_INET, &value->sin_addr, remote_text, sizeof(remote_text)) == NULL) goto cleanup;
        snprintf(remote_port, sizeof(remote_port), "%u", (unsigned)ntohs(value->sin_port));
        remote_port_text = remote_port;
    } else if (profile.family == AF_INET6) {
        const struct sockaddr_in6 *value = (const struct sockaddr_in6 *)&peer;
        if (inet_ntop(AF_INET6, &value->sin6_addr, remote_text, sizeof(remote_text)) == NULL) goto cleanup;
        snprintf(remote_port, sizeof(remote_port), "%u", (unsigned)ntohs(value->sin6_port));
        remote_port_text = remote_port;
    } else {
        remote_unix_type = "\"unnamed\""; remote_port_text = "null";
    }
    if (base64((const unsigned char *)remote_text, strlen(remote_text), remote_b64, sizeof(remote_b64)) != 0) goto cleanup;
    finished_ns = monotonic_ns(); if (finished_ns < started_ns) goto cleanup;

    length = snprintf(payload, sizeof(payload),
        "{\"attempts\":1,\"completed\":1,\"dns_truth\":[],\"finished_monotonic_ns\":%" PRIu64
        ",\"mismatched\":0,\"profile\":\"%s\",\"schema_version\":\"ambit.network-sensor-qualification-workload/v0.1\",\"socket_truth\":["
        "{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"bind\",\"ordinal\":1,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":null,\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld},"
        "{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"listen\",\"ordinal\":2,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":null,\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld},"
        "{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"accept\",\"ordinal\":3,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld}],\"started_monotonic_ns\":%" PRIu64 "}\n",
        finished_ns, argv[1], cgroup_id, local_b64, profile.family_name, local_port_text, profile.transport, local_unix_type,
        netns, (long)getpid(), listener_cookie, listener, (long)getpid(),
        cgroup_id, local_b64, profile.family_name, local_port_text, profile.transport, local_unix_type,
        netns, (long)getpid(), listener_cookie, listener, (long)getpid(),
        cgroup_id, netns, (long)getpid(), remote_b64, profile.family_name, remote_port_text, profile.transport, remote_unix_type,
        accepted_cookie, accepted, (long)getpid(), started_ns);
    if (length < 0 || (size_t)length >= sizeof(payload)
        || write_all(output, payload, (size_t)length) != 0 || fsync(output) != 0) goto cleanup;
    status = 0;
cleanup:
    if (ready_fd >= 0)
        close(ready_fd);
    if (release_fd >= 0)
        close(release_fd);
    if (accepted >= 0)
        close(accepted);
    if (client >= 0)
        close(client);
    if (listener >= 0)
        close(listener);
    if (profile.family == AF_UNIX)
        (void)unlink(argv[3]);
    if (output >= 0 && close(output) != 0)
        status = 1;
    return status;
}
