"""Execute the production peer reader against explicit kernel-state fixtures."""
from pathlib import Path
import subprocess


def test_inet_peer_reader_retains_closing_tcp_but_rejects_unconnected_states(tmp_path: Path) -> None:
    source = (Path(__file__).resolve().parents[2] /
              'src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c').read_text()
    reader = source.split('static __always_inline int endpoint_from_kernel_inet_peer(', 1)[1]
    reader = 'static inline int endpoint_from_kernel_inet_peer(' + reader.split(
        'static __always_inline int endpoint_from_kernel_netlink_peer(', 1)[0]
    local_reader = source.split('static __always_inline int endpoint_from_kernel_inet_local(', 1)[1]
    reader += 'static inline int endpoint_from_kernel_inet_local(' + local_reader.split(
        'static __always_inline int endpoint_from_kernel_connected_peer(', 1)[0]
    harness = r'''
#include <stdint.h>
#include <string.h>
#include <assert.h>
typedef uint16_t ambit_netop3_u16;
typedef uint8_t ambit_netop3_u8;
#define AF_INET_V03 2U
#define AF_INET6_V03 10U
#define TCP_V03 6U
#define UDP_V03 17U
#define CONNECTED_STATE_V03 1U
#define AMBIT_NETWORK_SOCKET_ENDPOINT_IP_V03 1U
#define bpf_ntohs(value) (value)
struct sock {
    struct { uint16_t skc_family, skc_dport, skc_num; uint8_t skc_state;
             uint32_t skc_daddr, skc_rcv_saddr;
             uint8_t skc_v6_daddr[16], skc_v6_rcv_saddr[16]; } __sk_common;
    uint16_t sk_protocol;
};
struct endpoint_v03 { uint16_t family, kind, port, length; uint8_t address[16]; };
static int read_failure;
static int bpf_probe_read_kernel(void *dst, unsigned int size, const void *src)
{ if (read_failure) return -1; memcpy(dst, src, size); return 0; }
'''
    harness += reader + r'''
int main(void) {
    struct sock socket = {0};
    socket.__sk_common.skc_dport = 15354;
    socket.__sk_common.skc_daddr = 0x0100007f;
    memset(socket.__sk_common.skc_v6_daddr, 0xab, 16);
    socket.__sk_common.skc_num = 15354;
    socket.__sk_common.skc_rcv_saddr = 0x0100007f;
    memset(socket.__sk_common.skc_v6_rcv_saddr, 0xcd, 16);
    for (unsigned int family = 2; family <= 10; family += 8) {
        socket.__sk_common.skc_family = family;
        struct endpoint_v03 local = {0};
        assert(endpoint_from_kernel_inet_local(&local, &socket) == 0);
        assert(local.family == family && local.port == 15354);
        assert(local.length == (family == 2 ? 4 : 16));
        assert(memcmp(local.address, family == 2 ? (void *)&socket.__sk_common.skc_rcv_saddr :
            (void *)socket.__sk_common.skc_v6_rcv_saddr, local.length) == 0);
        for (unsigned int protocol = 6; protocol <= 17; protocol++) {
            socket.sk_protocol = protocol;
            for (unsigned int state = 0; state <= 13; state++) {
                struct endpoint_v03 endpoint = {0};
                socket.__sk_common.skc_state = state;
                int expected = (protocol == 6 && (state == 1 || state == 4 ||
                    state == 5 || state == 8 || state == 9 || state == 11)) ||
                    (protocol == 17 && state == 1);
                assert((endpoint_from_kernel_inet_peer(&endpoint, &socket) == 0) == expected);
                if (expected) {
                    assert(endpoint.family == family && endpoint.port == 15354);
                    assert(endpoint.length == (family == 2 ? 4 : 16));
                    assert(memcmp(endpoint.address, family == 2 ?
                        (void *)&socket.__sk_common.skc_daddr :
                        (void *)socket.__sk_common.skc_v6_daddr, endpoint.length) == 0);
                }
            }
        }
    }
    socket.__sk_common.skc_num = 0;
    struct endpoint_v03 unbound = {0};
    assert(endpoint_from_kernel_inet_local(&unbound, &socket) == 1);
    assert(unbound.family == 0);
    socket.__sk_common.skc_num = 15354;
    read_failure = 1;
    assert(endpoint_from_kernel_inet_local(&unbound, &socket) == -1);
    assert(unbound.family == 0);
    return 0;
}
'''
    path = tmp_path / 'peer.c'
    path.write_text(harness)
    binary = tmp_path / 'peer'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    str(path), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
