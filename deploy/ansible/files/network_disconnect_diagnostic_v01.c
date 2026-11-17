/* Diagnostic harness, not a sensor: real Linux UDP calls plus the extracted
 * production address parser. BPF memory helpers are modeled only for the parser
 * comparison; this does not load/qualify BPF hooks or attribute old failures. */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
#include "network_socket_operation_abi_v03.h"

#undef __always_inline
#define __always_inline inline
#define AF_UNIX_V03 1U
#define AF_INET_V03 2U
#define AF_INET6_V03 10U
#define AF_NETLINK_V03 16U
/* Only raw scratch bytes are accessed by the extracted function. No BPF map,
 * membership, identity or kernel attachment behavior is modeled here. */
struct sockaddr_scratch_v03 { ambit_netop3_u8 raw[110]; };
static int ambit_netop3_lifecycle_scratch;
static struct sockaddr_scratch_v03 scratch;
static int fail_read;
static void *bpf_map_lookup_elem(const void *map, const void *key)
{
    if (map != &ambit_netop3_lifecycle_scratch || *(const uint32_t *)key != 0U)
        return NULL;
    return &scratch;
}
static int bpf_probe_read_user(void *out, unsigned long size, const void *source)
{
    if (fail_read || source == NULL)
        return -1;
    memcpy(out, source, (size_t)size);
    return 0;
}
static long bpf_probe_read_user_str(void *out, unsigned long size, const void *source)
{
    size_t count;
    if (fail_read || source == NULL || size == 0UL)
        return -1;
    count = strnlen(source, (size_t)size - 1U);
    memcpy(out, source, count);
    ((char *)out)[count] = '\0';
    return (long)count + 1L;
}
static uint16_t bpf_ntohs(uint16_t value) { return ntohs(value); }
static uint32_t bpf_htonl(uint32_t value) { return htonl(value); }
static int bpf_probe_read_kernel(void *out, unsigned long size, const void *source)
{ return bpf_probe_read_user(out, size, source); }
static long bpf_probe_read_kernel_str(void *out, unsigned long size, const void *source)
{ return bpf_probe_read_user_str(out, size, source); }

#include "production_endpoint.h"

#if defined(__linux__)
static int bind_receiver(int fd, struct sockaddr_in *address)
{
    socklen_t length = (socklen_t)sizeof(*address);
    struct timeval timeout = { .tv_sec = 1, .tv_usec = 0 };
    memset(address, 0, sizeof(*address));
    address->sin_family = AF_INET;
    address->sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    return bind(fd, (const struct sockaddr *)address, length) == 0
        && getsockname(fd, (struct sockaddr *)address, &length) == 0
        && setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) == 0;
}

static int native_udp(const unsigned char *disconnect, int parser_status, int recovery_status)
{
    const char message[] = "ambit-disconnect-diagnostic";
    struct sockaddr_in first, second, peer;
    socklen_t size;
    int a = -1, b = -1, client = -1;
    int disconnected, disconnect_errno, peer_after, peer_errno;
    int bad_family, bad_errno;
    unsigned char unsupported[16] = {0};
    const uint16_t unsupported_family = UINT16_MAX;
    char received[sizeof(message)];
    int result = 65;

    if (getuid() == 0) {
        (void)fprintf(stderr, "native fixture must run as an unprivileged user\n");
        return 65;
    }
    a = socket(AF_INET, SOCK_DGRAM, 0);
    b = socket(AF_INET, SOCK_DGRAM, 0);
    client = socket(AF_INET, SOCK_DGRAM, 0);
    if (a < 0 || b < 0 || client < 0 || !bind_receiver(a, &first)
        || !bind_receiver(b, &second))
        goto cleanup;
    if (connect(client, (const struct sockaddr *)&first, sizeof(first)) != 0)
        goto cleanup;
    size = (socklen_t)sizeof(peer);
    if (getpeername(client, (struct sockaddr *)&peer, &size) != 0
        || peer.sin_port != first.sin_port)
        goto cleanup;
    errno = 0;
    disconnected = connect(client, (const struct sockaddr *)(const void *)disconnect, 16);
    disconnect_errno = disconnected == 0 ? 0 : errno;
    errno = 0;
    size = (socklen_t)sizeof(peer);
    peer_after = getpeername(client, (struct sockaddr *)&peer, &size);
    peer_errno = peer_after == 0 ? 0 : errno;
    /* Report, rather than silently substitute, unexpected kernel behavior. */
    memcpy(unsupported, &unsupported_family, sizeof(unsupported_family));
    errno = 0;
    bad_family = connect(client, (const struct sockaddr *)(const void *)unsupported, 16);
    bad_errno = bad_family == 0 ? 0 : errno;
    if (connect(client, (const struct sockaddr *)&second, sizeof(second)) != 0)
        goto cleanup;
    size = (socklen_t)sizeof(peer);
    if (getpeername(client, (struct sockaddr *)&peer, &size) != 0
        || peer.sin_port != second.sin_port || first.sin_port == second.sin_port
        || send(client, message, sizeof(message), 0) != (ssize_t)sizeof(message)
        || recv(b, received, sizeof(received), 0) != (ssize_t)sizeof(message)
        || memcmp(received, message, sizeof(message)) != 0)
        goto cleanup;
    (void)printf(",\"native\":{\"disconnect_return\":%d,\"disconnect_errno\":%d,"
        "\"peer_after_return\":%d,\"peer_after_errno\":%d,"
        "\"unsupported_family_return\":%d,\"unsupported_family_errno\":%d,"
        "\"first_peer_port\":%u,\"reconnected_peer_port\":%u,"
        "\"reconnected_udp_exchange\":true,\"kernel_accepts_decoder_rejects\":%s}",
        disconnected, disconnect_errno, peer_after, peer_errno, bad_family, bad_errno,
        (unsigned int)ntohs(first.sin_port), (unsigned int)ntohs(second.sin_port),
        disconnected == 0 && peer_after < 0 && peer_errno == ENOTCONN
            && parser_status < 0 && recovery_status < 0
            ? "true" : "false");
    result = 0;
cleanup:
    if (result != 0)
        (void)fprintf(stderr, "native UDP diagnostic did not complete: errno=%d\n", errno);
    if (client >= 0) (void)close(client);
    if (b >= 0) (void)close(b);
    if (a >= 0) (void)close(a);
    return result;
}
#endif

int main(int argc, char **argv)
{
    struct endpoint_v03 endpoint;
    unsigned char disconnect[16] = {0}, ipv4[16] = {0}, unsupported[16] = {0};
    const uint16_t ipv4_family = 2U, unsupported_family = UINT16_MAX;
    const uint16_t port = htons(12345U);
    int ipv4_status, disconnect_status, recovery_status, kernel_ipv4_status;
    int short_status, read_status, unsupported_status;
    int native;

    if (argc != 2 || (strcmp(argv[1], "--native") != 0
        && strcmp(argv[1], "--decode-only") != 0))
        return 64;
    native = strcmp(argv[1], "--native") == 0;
#if !defined(__linux__)
    if (native) return 69;
#endif
    memcpy(ipv4, &ipv4_family, sizeof(ipv4_family));
    memcpy(ipv4 + 2, &port, sizeof(port));
    ipv4[4] = 127U; ipv4[7] = 1U;
    memcpy(unsupported, &unsupported_family, sizeof(unsupported_family));
    ipv4_status = endpoint_from_user(&endpoint, ipv4, sizeof(ipv4));
    if (ipv4_status != 0 || endpoint.family != 2U || endpoint.length != 4U
        || endpoint.port != 12345U)
        return 65;
    disconnect_status = endpoint_from_user(&endpoint, disconnect, sizeof(disconnect));
    recovery_status = endpoint_from_kernel_address(&endpoint,
        (const struct sockaddr *)(const void *)disconnect, sizeof(disconnect));
    kernel_ipv4_status = endpoint_from_kernel_address(&endpoint,
        (const struct sockaddr *)(const void *)ipv4, sizeof(ipv4));
    if (kernel_ipv4_status != 0 || endpoint.family != 2U || endpoint.port != 12345U)
        return 65;
    short_status = endpoint_from_user(&endpoint, disconnect, 1U);
    unsupported_status = endpoint_from_user(&endpoint, unsupported, sizeof(unsupported));
    fail_read = 1;
    read_status = endpoint_from_user(&endpoint, ipv4, sizeof(ipv4));
    fail_read = 0;
    if (short_status == 0 || read_status == 0 || unsupported_status == 0)
        return 65;
    (void)printf("{\"schema_version\":\"ambit.network-disconnect-diagnostic/v0.1\","
        "\"diagnostic_only\":true,\"bpf_attachment_qualified\":false,"
        "\"scientific_measurement\":false,\"uid\":%lu,"
        "\"sockaddr_hex\":\"00000000000000000000000000000000\","
        "\"sockaddr_length\":16,\"production_decoder_return\":%d,"
        "\"kernel_recovery_decoder_return\":%d,\"kernel_ipv4_control_return\":%d,"
        "\"ipv4_control_return\":%d,\"truncated_control_return\":%d,"
        "\"read_failure_control_return\":%d,\"unsupported_control_return\":%d",
        (unsigned long)getuid(), disconnect_status, recovery_status, kernel_ipv4_status, ipv4_status, short_status,
        read_status, unsupported_status);
#if defined(__linux__)
    if (native && native_udp(disconnect, disconnect_status, recovery_status) != 0)
        return 65;
#else
    (void)native;
#endif
    (void)puts("}");
    return 0;
}
