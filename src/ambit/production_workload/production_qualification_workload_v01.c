#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/magic.h>
#include <limits.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/vfs.h>
#include <unistd.h>

#ifndef SO_COOKIE
#define SO_COOKIE 57
#endif
#ifndef O_NOFOLLOW
#define O_NOFOLLOW 0
#endif
#ifndef AT_EMPTY_PATH
#define AT_EMPTY_PATH 0x1000
#endif

#define AMBIT_CGROUP_HANDLE_BYTES 8U
#define QUERY_BYTES 39U
#define RESPONSE_BYTES 55U
#define DNS_BUFFER_BYTES 512U
#define SOCKET_TIMEOUT_SECONDS 5

static const unsigned char query[QUERY_BYTES] = {
    0xa1, 0x51, 0x01, 0x00, 0x00, 0x01, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00,
    0x0a, 'p', 'r', 'o', 'd', 'u', 'c', 't', 'i', 'o', 'n',
    0x05, 'a', 'm', 'b', 'i', 't', 0x04, 't', 'e', 's', 't', 0x00,
    0x00, 0x01, 0x00, 0x01,
};

static const unsigned char response[RESPONSE_BYTES] = {
    0xa1, 0x51, 0x81, 0x80, 0x00, 0x01, 0x00, 0x01,
    0x00, 0x00, 0x00, 0x00,
    0x0a, 'p', 'r', 'o', 'd', 'u', 'c', 't', 'i', 'o', 'n',
    0x05, 'a', 'm', 'b', 'i', 't', 0x04, 't', 'e', 's', 't', 0x00,
    0x00, 0x01, 0x00, 0x01,
    0xc0, 0x0c, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
    0x00, 0x3c, 0x00, 0x04, 0x7f, 0x00, 0x00, 0x01,
};

static int parse_port(const char *text, uint16_t *result)
{
    char *end = NULL;
    unsigned long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0U
        || value > UINT16_MAX)
        return -1;
    *result = (uint16_t)value;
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

static int current_cgroup_path(char *result, size_t capacity)
{
    static const char root[] = "/sys/fs/cgroup";
    FILE *stream = NULL;
    char *line = NULL;
    size_t line_capacity = 0U;
    size_t path_length;
    const char *path;
    int found = 0;
    int status = -1;

    stream = fopen("/proc/self/cgroup", "re");
    if (stream == NULL)
        return -1;
    while (getline(&line, &line_capacity, stream) >= 0) {
        if (strncmp(line, "0::", 3U) != 0)
            continue;
        if (found != 0)
            goto cleanup;
        found = 1;
        path = line + 3;
        path_length = strlen(path);
        while (path_length > 0U
            && (path[path_length - 1U] == '\n'
                || path[path_length - 1U] == '\r'))
            path_length--;
        if (path_length == 0U || path[0] != '/'
            || strstr(path, "/../") != NULL
            || (path_length >= 3U
                && memcmp(path + path_length - 3U, "/..", 3U) == 0)
            || strstr(path, "//") != NULL
            || sizeof(root) - 1U + path_length + 1U > capacity)
            goto cleanup;
        memcpy(result, root, sizeof(root) - 1U);
        memcpy(result + sizeof(root) - 1U, path, path_length);
        result[sizeof(root) - 1U + path_length] = '\0';
    }
    if (found == 1 && ferror(stream) == 0)
        status = 0;

cleanup:
    free(line);
    if (fclose(stream) != 0)
        status = -1;
    return status;
}

static int cgroup_id_from_path(const char *path, uint64_t *result)
{
    struct file_handle *handle = NULL;
    struct statfs filesystem;
    int descriptor = -1;
    int mount_id = 0;
    int status = -1;

    descriptor = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0 || fstatfs(descriptor, &filesystem) != 0
        || (unsigned long)filesystem.f_type
            != (unsigned long)CGROUP2_SUPER_MAGIC)
        goto cleanup;
    handle = calloc(1U, sizeof(*handle) + AMBIT_CGROUP_HANDLE_BYTES);
    if (handle == NULL)
        goto cleanup;
    handle->handle_bytes = AMBIT_CGROUP_HANDLE_BYTES;
    if (name_to_handle_at(descriptor, "", handle, &mount_id, AT_EMPTY_PATH) != 0
        || handle->handle_bytes != AMBIT_CGROUP_HANDLE_BYTES)
        goto cleanup;
    memcpy(result, handle->f_handle, sizeof(*result));
    status = *result == 0U ? -1 : 0;

cleanup:
    free(handle);
    if (descriptor >= 0)
        close(descriptor);
    return status;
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
    int status = -1;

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
    descriptor = open(
        path,
        O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW,
        0400
    );
    if (descriptor < 0)
        return -1;
    if (write_all(descriptor, payload, (size_t)length) == 0
        && fsync(descriptor) == 0 && close(descriptor) == 0)
        status = 0;
    else
        close(descriptor);
    return status;
}

int main(int argc, char **argv)
{
    unsigned char received[DNS_BUFFER_BYTES];
    struct sockaddr_in dns_address = {0};
    struct sockaddr_in dns_peer = {0};
    struct sockaddr_in tcp_address = {0};
    struct stat namespace_status;
    struct timeval timeout = {SOCKET_TIMEOUT_SECONDS, 0};
    socklen_t dns_peer_length = sizeof(dns_peer);
    char cgroup_path[PATH_MAX];
    uint64_t cgroup_id = 0U;
    uint64_t dns_cookie = 0U;
    uint64_t tcp_cookie = 0U;
    uint16_t dns_port;
    uint16_t tcp_port;
    int dns_descriptor = -1;
    int tcp_descriptor = -1;
    int hold_after_truth = 0;
    ssize_t received_size;
    int status = 1;

    if ((argc != 4 && argc != 5) || parse_port(argv[1], &dns_port) != 0
        || parse_port(argv[2], &tcp_port) != 0 || argv[3][0] != '/'
        || (argc == 5 && strcmp(argv[4], "--hold-after-truth") != 0)
        || current_cgroup_path(cgroup_path, sizeof(cgroup_path)) != 0
        || cgroup_id_from_path(cgroup_path, &cgroup_id) != 0
        || stat("/proc/self/ns/net", &namespace_status) != 0) {
        fputs("usage: workload DNS_PORT TCP_PORT ABSOLUTE_TRUTH [--hold-after-truth]\n", stderr);
        return 64;
    }
    hold_after_truth = argc == 5;
    dns_descriptor = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    tcp_descriptor = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (dns_descriptor < 0 || tcp_descriptor < 0
        || setsockopt(dns_descriptor, SOL_SOCKET, SO_RCVTIMEO,
            &timeout, sizeof(timeout)) != 0
        || setsockopt(dns_descriptor, SOL_SOCKET, SO_SNDTIMEO,
            &timeout, sizeof(timeout)) != 0
        || socket_cookie(dns_descriptor, &dns_cookie) != 0
        || socket_cookie(tcp_descriptor, &tcp_cookie) != 0)
        goto cleanup;
    dns_address.sin_family = AF_INET;
    dns_address.sin_port = htons(dns_port);
    tcp_address.sin_family = AF_INET;
    tcp_address.sin_port = htons(tcp_port);
    if (inet_pton(AF_INET, "127.0.0.1", &dns_address.sin_addr) != 1
        || inet_pton(AF_INET, "127.0.0.1", &tcp_address.sin_addr) != 1)
        goto cleanup;
    if (sendto(dns_descriptor, query, sizeof(query), 0,
            (const struct sockaddr *)&dns_address, sizeof(dns_address))
            != (ssize_t)sizeof(query))
        goto cleanup;
    received_size = recvfrom(dns_descriptor, received, sizeof(received), 0,
        (struct sockaddr *)&dns_peer, &dns_peer_length);
    if (received_size != (ssize_t)sizeof(response)
        || memcmp(received, response, sizeof(response)) != 0
        || dns_peer_length != sizeof(dns_peer)
        || dns_peer.sin_family != AF_INET
        || dns_peer.sin_port != dns_address.sin_port
        || dns_peer.sin_addr.s_addr != dns_address.sin_addr.s_addr
        || connect(tcp_descriptor, (const struct sockaddr *)&tcp_address,
            sizeof(tcp_address)) != 0
        || shutdown(tcp_descriptor, SHUT_RDWR) != 0
        || publish_truth(argv[3], cgroup_id,
            (uint64_t)namespace_status.st_ino, dns_port, tcp_port,
            dns_cookie, tcp_cookie) != 0)
        goto cleanup;
    status = 0;
    if (hold_after_truth != 0) {
        if (dns_descriptor >= 0) {
            close(dns_descriptor);
            dns_descriptor = -1;
        }
        if (tcp_descriptor >= 0) {
            close(tcp_descriptor);
            tcp_descriptor = -1;
        }
        for (;;)
            pause();
    }

cleanup:
    if (dns_descriptor >= 0)
        close(dns_descriptor);
    if (tcp_descriptor >= 0)
        close(tcp_descriptor);
    return status;
}
