#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#ifndef SO_COOKIE
#define SO_COOKIE 57
#endif
#ifndef O_NOFOLLOW
#define O_NOFOLLOW 0
#endif

#define QUERY_BYTES 39U
#define RESPONSE_BYTES 55U

static int parse_u64(const char *text, uint64_t *result, uint64_t maximum)
{
    char *end = NULL;
    unsigned long long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value > maximum)
        return -1;
    *result = (uint64_t)value;
    return 0;
}

static int write_all(int descriptor, const void *data, size_t size)
{
    const unsigned char *cursor = data;

    while (size > 0U) {
        ssize_t written = write(descriptor, cursor, size);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        cursor += (size_t)written;
        size -= (size_t)written;
    }
    return 0;
}

static int socket_cookie(int descriptor, uint64_t *result)
{
    socklen_t length = sizeof(*result);
    return getsockopt(descriptor, SOL_SOCKET, SO_COOKIE, result, &length) == 0
            && length == sizeof(*result) && *result != 0U
        ? 0 : -1;
}

static int publish_truth(
    const char *path,
    uint64_t cgroup_id,
    uint64_t namespace_inode,
    uint16_t dns_port,
    uint16_t tcp_port,
    uint64_t dns_cookie,
    uint64_t tcp_cookie)
{
    char payload[1024];
    int descriptor;
    int length;

    length = snprintf(payload, sizeof(payload),
        "{\"cgroup_id\":%" PRIu64 ",\"dns_bytes_received\":%u,"
        "\"dns_bytes_sent\":%u,\"dns_port\":%u,\"dns_socket_cookie\":%" PRIu64
        ",\"network_namespace_inode\":%" PRIu64 ",\"pid\":%ld,"
        "\"schema_version\":\"ambit.network-channel-qualification-workload/v0.1\","
        "\"tcp_port\":%u,\"tcp_socket_cookie\":%" PRIu64 ",\"tgid\":%ld}\n",
        cgroup_id, RESPONSE_BYTES, QUERY_BYTES, (unsigned int)dns_port,
        dns_cookie, namespace_inode, (long)getpid(), (unsigned int)tcp_port,
        tcp_cookie, (long)getpid());
    if (length <= 0 || (size_t)length >= sizeof(payload))
        return -1;
    descriptor = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0400);
    if (descriptor < 0)
        return -1;
    if (write_all(descriptor, payload, (size_t)length) != 0
        || fsync(descriptor) != 0 || close(descriptor) != 0)
        return -1;
    return 0;
}

int main(int argc, char **argv)
{
    static const unsigned char query[QUERY_BYTES] = {
        0xa1, 0x51, 0x01, 0x00, 0x00, 0x01, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00,
        0x0a, 'p','r','o','d','u','c','t','i','o','n',
        0x05, 'a','m','b','i','t', 0x04, 't','e','s','t', 0x00,
        0x00, 0x01, 0x00, 0x01,
    };
    unsigned char response[RESPONSE_BYTES];
    struct sockaddr_in dns_address = {0};
    struct sockaddr_in dns_peer = {0};
    struct sockaddr_in tcp_address = {0};
    socklen_t dns_peer_length = sizeof(dns_peer);
    struct stat namespace_status;
    uint64_t cgroup_id;
    uint64_t dns_port_value;
    uint64_t tcp_port_value;
    uint64_t ready_fd_value;
    uint64_t release_fd_value;
    uint64_t dns_cookie = 0U;
    uint64_t tcp_cookie = 0U;
    int dns_descriptor = -1;
    int tcp_descriptor = -1;
    unsigned char release;
    ssize_t received;
    int status = 1;

    if (argc != 7
        || parse_u64(argv[1], &cgroup_id, UINT64_MAX) != 0 || cgroup_id == 0U
        || parse_u64(argv[2], &dns_port_value, UINT16_MAX) != 0 || dns_port_value == 0U
        || parse_u64(argv[3], &tcp_port_value, UINT16_MAX) != 0 || tcp_port_value == 0U
        || parse_u64(argv[4], &ready_fd_value, INT32_MAX) != 0 || ready_fd_value <= 2U
        || parse_u64(argv[5], &release_fd_value, INT32_MAX) != 0 || release_fd_value <= 2U
        || argv[6][0] != '/' || stat("/proc/self/ns/net", &namespace_status) != 0) {
        fputs("usage: workload CGROUP_ID DNS_PORT TCP_PORT READY_FD RELEASE_FD TRUTH\n", stderr);
        return 64;
    }
    dns_descriptor = socket(AF_INET, SOCK_DGRAM, 0);
    tcp_descriptor = socket(AF_INET, SOCK_STREAM, 0);
    if (dns_descriptor < 0 || tcp_descriptor < 0
        || fcntl(dns_descriptor, F_SETFD, FD_CLOEXEC) != 0
        || fcntl(tcp_descriptor, F_SETFD, FD_CLOEXEC) != 0
        || socket_cookie(dns_descriptor, &dns_cookie) != 0
        || socket_cookie(tcp_descriptor, &tcp_cookie) != 0)
        goto cleanup;
    dns_address.sin_family = AF_INET;
    dns_address.sin_port = htons((uint16_t)dns_port_value);
    if (inet_pton(AF_INET, "127.0.0.1", &dns_address.sin_addr) != 1)
        goto cleanup;
    tcp_address.sin_family = AF_INET;
    tcp_address.sin_port = htons((uint16_t)tcp_port_value);
    if (inet_pton(AF_INET, "127.0.0.1", &tcp_address.sin_addr) != 1)
        goto cleanup;
    if (write_all((int)ready_fd_value, "1", 1U) != 0
        || close((int)ready_fd_value) != 0)
        goto cleanup;
    if (read((int)release_fd_value, &release, 1U) != 1 || release != 'R'
        || close((int)release_fd_value) != 0)
        goto cleanup;
    if (sendto(dns_descriptor, query, sizeof(query), 0,
            (const struct sockaddr *)&dns_address, sizeof(dns_address))
            != (ssize_t)sizeof(query))
        goto cleanup;
    received = recvfrom(dns_descriptor, response, sizeof(response), 0,
        (struct sockaddr *)&dns_peer, &dns_peer_length);
    if (received != (ssize_t)sizeof(response)
        || memcmp(response, query, 2U) != 0
        || dns_peer_length != sizeof(dns_peer)
        || dns_peer.sin_family != AF_INET
        || dns_peer.sin_port != dns_address.sin_port
        || dns_peer.sin_addr.s_addr != dns_address.sin_addr.s_addr
        || connect(tcp_descriptor, (const struct sockaddr *)&tcp_address,
            sizeof(tcp_address)) != 0
        || shutdown(tcp_descriptor, SHUT_RDWR) != 0
        || publish_truth(argv[6], cgroup_id, (uint64_t)namespace_status.st_ino,
            (uint16_t)dns_port_value, (uint16_t)tcp_port_value,
            dns_cookie, tcp_cookie) != 0)
        goto cleanup;
    status = 0;

cleanup:
    if (dns_descriptor >= 0)
        close(dns_descriptor);
    if (tcp_descriptor >= 0)
        close(tcp_descriptor);
    return status;
}
