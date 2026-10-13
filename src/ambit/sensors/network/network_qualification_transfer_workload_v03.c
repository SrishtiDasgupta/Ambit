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

enum address_mode { MODE_IP, MODE_PATHNAME, MODE_ABSTRACT, MODE_UNNAMED };

struct profile {
    int family;
    enum address_mode mode;
    const char *family_name;
    const char *transport;
    const char *unix_type;
};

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

static int namespace_inode(uint64_t *result)
{
    struct stat value;
    if (stat("/proc/self/ns/net", &value) != 0 || value.st_ino == 0) return -1;
    *result = (uint64_t)value.st_ino; return 0;
}

static int socket_cookie(int descriptor, uint64_t *result)
{
    socklen_t size = sizeof(*result);
    return getsockopt(descriptor, SOL_SOCKET, SO_COOKIE, result, &size) == 0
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
    if (strcmp(name, "transfer-ipv4-udp") == 0) {
        *result = (struct profile){AF_INET, MODE_IP, "ipv4", "udp", "null"}; return 0;
    }
    if (strcmp(name, "transfer-ipv6-udp") == 0) {
        *result = (struct profile){AF_INET6, MODE_IP, "ipv6", "udp", "null"}; return 0;
    }
    if (strcmp(name, "transfer-unix-datagram-pathname") == 0) {
        *result = (struct profile){AF_UNIX, MODE_PATHNAME, "unix", "unix-datagram", "\"pathname\""}; return 0;
    }
    if (strcmp(name, "transfer-unix-datagram-abstract") == 0) {
        *result = (struct profile){AF_UNIX, MODE_ABSTRACT, "unix", "unix-datagram", "\"abstract\""}; return 0;
    }
    if (strcmp(name, "transfer-unix-datagram-unnamed") == 0) {
        *result = (struct profile){AF_UNIX, MODE_UNNAMED, "unix", "unix-datagram", "\"unnamed\""}; return 0;
    }
    return -1;
}

static void usage(FILE *stream)
{
    fputs("usage: network-qualification-transfer-workload-v03 PROFILE CGROUP_ID ENDPOINT READY_FD RELEASE_FD ABSOLUTE_RESULT\n", stream);
}

int main(int argc, char **argv)
{
    static const unsigned char message[] = "ambit-transfer-v03";
    struct profile profile = {0};
    struct sockaddr_storage destination = {0}, peer = {0};
    struct sockaddr *destination_address = (struct sockaddr *)&destination;
    socklen_t destination_length = 0U, peer_length = sizeof(peer);
    unsigned char endpoint_bytes[108] = {0};
    size_t endpoint_size = 0U;
    char endpoint_b64[149], peer_text[108] = {0}, peer_b64[149];
    char endpoint_port[16], peer_port[16];
    const char *endpoint_port_json = "null", *peer_port_json = "null";
    const char *peer_unix_type = "null";
    char result_payload[8192], received[64];
    uint64_t cgroup_id, netns, bind_cookie = 0U, send_cookie = 0U, receive_cookie = 0U;
    uint64_t started_ns, finished_ns;
    int ready_fd = -1, release_fd = -1, output = -1;
    int bound = -1, sender = -1, receiver = -1, pair[2] = {-1, -1};
    ssize_t sent, received_count;
    int length, status = 1;
    char release;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) { usage(stdout); return 0; }
    if (argc != 7 || select_profile(argv[1], &profile) != 0
        || parse_u64(argv[2], &cgroup_id) != 0
        || parse_fd(argv[4], &ready_fd) != 0 || ready_fd <= STDERR_FILENO
        || parse_fd(argv[5], &release_fd) != 0 || release_fd <= STDERR_FILENO
        || ready_fd == release_fd || argv[6][0] != '/') { usage(stderr); return 64; }

    if (profile.family == AF_INET || profile.family == AF_INET6) {
        unsigned long port; char *end = NULL;
        errno = 0; port = strtoul(argv[3], &end, 10);
        if (errno != 0 || end == argv[3] || *end != '\0' || port < 1UL || port > 65535UL) return 64;
        if (profile.family == AF_INET) {
            struct sockaddr_in *value = (struct sockaddr_in *)&destination;
            value->sin_family = AF_INET; value->sin_port = htons((uint16_t)port);
            if (inet_pton(AF_INET, "127.0.0.1", &value->sin_addr) != 1) return 70;
            memcpy(endpoint_bytes, "127.0.0.1", 9U); endpoint_size = 9U;
            destination_length = sizeof(*value);
        } else {
            struct sockaddr_in6 *value = (struct sockaddr_in6 *)&destination;
            value->sin6_family = AF_INET6; value->sin6_port = htons((uint16_t)port);
            if (inet_pton(AF_INET6, "::1", &value->sin6_addr) != 1) return 70;
            memcpy(endpoint_bytes, "::1", 3U); endpoint_size = 3U;
            destination_length = sizeof(*value);
        }
        snprintf(endpoint_port, sizeof(endpoint_port), "%lu", port);
        endpoint_port_json = endpoint_port;
    } else {
        struct sockaddr_un *value = (struct sockaddr_un *)&destination;
        size_t name_size = strlen(argv[3]);
        value->sun_family = AF_UNIX;
        if (profile.mode == MODE_PATHNAME) {
            if (argv[3][0] != '/' || name_size >= sizeof(value->sun_path)) return 64;
            memcpy(value->sun_path, argv[3], name_size + 1U);
            memcpy(endpoint_bytes, argv[3], name_size); endpoint_size = name_size;
            destination_length = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + name_size + 1U);
            (void)unlink(argv[3]);
        } else if (profile.mode == MODE_ABSTRACT) {
            if (name_size == 0U || name_size + 1U > sizeof(value->sun_path)) return 64;
            value->sun_path[0] = '\0'; memcpy(value->sun_path + 1, argv[3], name_size);
            endpoint_bytes[0] = '\0'; memcpy(endpoint_bytes + 1, argv[3], name_size);
            endpoint_size = name_size + 1U;
            destination_length = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + endpoint_size);
        } else {
            destination_length = (socklen_t)offsetof(struct sockaddr_un, sun_path);
        }
    }

    if (namespace_inode(&netns) != 0
        || base64(endpoint_bytes, endpoint_size, endpoint_b64, sizeof(endpoint_b64)) != 0)
        return 70;
    output = open(argv[6], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    bound = socket(profile.family, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (profile.mode == MODE_UNNAMED) {
        if (socketpair(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0, pair) != 0) goto cleanup;
        sender = pair[0]; receiver = pair[1];
    } else {
        receiver = bound;
        sender = socket(profile.family, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    }
    if (output < 0 || bound < 0 || sender < 0 || receiver < 0) goto cleanup;
    if (write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0) goto cleanup;
    ready_fd = -1;
    if (read(release_fd, &release, 1U) != 1 || release != 'R' || close(release_fd) != 0) goto cleanup;
    release_fd = -1; started_ns = monotonic_ns();
    if (started_ns == 0U || bind(bound, destination_address, destination_length) != 0
        || socket_cookie(bound, &bind_cookie) != 0
        || socket_cookie(sender, &send_cookie) != 0
        || socket_cookie(receiver, &receive_cookie) != 0) goto cleanup;

    sent = sendto(sender, message, sizeof(message) - 1U, 0,
        profile.mode == MODE_UNNAMED ? NULL : destination_address,
        profile.mode == MODE_UNNAMED ? 0U : destination_length);
    received_count = recvfrom(receiver, received, sizeof(received), 0,
        profile.mode == MODE_UNNAMED ? NULL : (struct sockaddr *)&peer,
        profile.mode == MODE_UNNAMED ? NULL : &peer_length);
    if (sent != (ssize_t)(sizeof(message) - 1U) || received_count != sent
        || memcmp(received, message, (size_t)sent) != 0) goto cleanup;

    if (profile.family == AF_INET) {
        const struct sockaddr_in *value = (const struct sockaddr_in *)&peer;
        if (inet_ntop(AF_INET, &value->sin_addr, peer_text, sizeof(peer_text)) == NULL) goto cleanup;
        snprintf(peer_port, sizeof(peer_port), "%u", (unsigned)ntohs(value->sin_port));
        peer_port_json = peer_port;
    } else if (profile.family == AF_INET6) {
        const struct sockaddr_in6 *value = (const struct sockaddr_in6 *)&peer;
        if (inet_ntop(AF_INET6, &value->sin6_addr, peer_text, sizeof(peer_text)) == NULL) goto cleanup;
        snprintf(peer_port, sizeof(peer_port), "%u", (unsigned)ntohs(value->sin6_port));
        peer_port_json = peer_port;
    } else {
        peer_unix_type = "\"unnamed\"";
    }
    if (base64((const unsigned char *)peer_text, strlen(peer_text), peer_b64, sizeof(peer_b64)) != 0) goto cleanup;
    finished_ns = monotonic_ns(); if (finished_ns < started_ns) goto cleanup;

    length = snprintf(result_payload, sizeof(result_payload),
        "{\"attempts\":1,\"completed\":1,\"dns_truth\":[],\"finished_monotonic_ns\":%" PRIu64
        ",\"mismatched\":0,\"profile\":\"%s\",\"schema_version\":\"ambit.network-sensor-qualification-workload/v0.1\",\"socket_truth\":["
        "{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"bind\",\"ordinal\":1,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":null,\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld},"
        "{\"bytes_transferred\":%zd,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"send\",\"ordinal\":2,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld},"
        "{\"bytes_transferred\":%zd,\"cgroup_id\":%" PRIu64 ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64 ",\"operation\":\"receive\",\"ordinal\":3,\"outcome\":\"succeeded\",\"pid\":%ld,\"remote_endpoint\":{\"address_base64\":\"%s\",\"family\":\"%s\",\"port\":%s,\"transport\":\"%s\",\"truncated\":false,\"unix_address_type\":%s},\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld}],\"started_monotonic_ns\":%" PRIu64 "}\n",
        finished_ns, argv[1],
        cgroup_id, endpoint_b64, profile.family_name, endpoint_port_json, profile.transport, profile.unix_type,
        netns, (long)getpid(), bind_cookie, bound, (long)getpid(),
        sent, cgroup_id, netns, (long)getpid(), endpoint_b64, profile.family_name,
        endpoint_port_json, profile.transport, profile.unix_type, send_cookie, sender, (long)getpid(),
        received_count, cgroup_id, netns, (long)getpid(), peer_b64, profile.family_name,
        peer_port_json, profile.transport, peer_unix_type, receive_cookie, receiver, (long)getpid(), started_ns);
    if (length < 0 || (size_t)length >= sizeof(result_payload)
        || write_all(output, result_payload, (size_t)length) != 0 || fsync(output) != 0) goto cleanup;
    status = 0;

cleanup:
    if (ready_fd >= 0) close(ready_fd);
    if (release_fd >= 0) close(release_fd);
    if (profile.mode == MODE_UNNAMED) {
        if (pair[0] >= 0) close(pair[0]);
        if (pair[1] >= 0) close(pair[1]);
    } else {
        if (sender >= 0) close(sender);
        if (receiver >= 0) close(receiver);
    }
    if (bound >= 0 && bound != receiver) close(bound);
    if (profile.mode == MODE_PATHNAME) (void)unlink(argv[3]);
    if (output >= 0 && close(output) != 0) status = 1;
    return status;
}
