/**
 * network_intercept.c — LD_PRELOAD interceptor for network syscalls.
 *
 * Coverage groups:
 *   CONNECT_INTENT: connect (TCP + connected-UDP + Unix domain)
 *   DNS:            getaddrinfo, gethostbyname
 *   SOCKET_LIFE:    socket (family/type disambiguation), bind, listen, accept
 *   DATAGRAM:       sendto, recvfrom (UDP, unconnected paths)
 *
 * Rationale for each group:
 *   - connect: primary "did agent reach network endpoint X" signal
 *   - DNS: reconnaissance signal — what hostnames did the agent look up,
 *     visible BEFORE any connect fires
 *   - socket: distinguishes AF_INET (external) from AF_UNIX (scheduler IPC,
 *     e.g. /run/slurm.sock talking to slurmctld) from AF_NETLINK (kernel)
 *     from AF_PACKET (raw)
 *   - bind: agent opening a listening port (rare but security-relevant)
 *   - sendto/recvfrom: UDP paths that skip connect (some DNS resolvers)
 *
 * Log format (TSV, 9 cols — same across all syscalls; unused fields = "-" / 0):
 *   ts \t pid \t ppid \t syscall \t dest_ip \t port \t class \t result \t outcome
 *
 * Per-syscall field semantics:
 *   connect      : dest_ip=IP, port=int,       class=classify(ip,port), outcome=OIRT UBE
 *   getaddrinfo  : dest_ip=hostname, port=service, class=6 (DNS), outcome=Y/N
 *   socket       : dest_ip="AF_/SOCK_", port=protocol, class=7 (SOCK), outcome=O/E
 *   bind         : dest_ip=local_ip, port=local_port,  class=8 (BIND), outcome=O/E
 *   listen       : dest_ip="-", port=backlog,           class=8 (BIND), outcome=O/E
 *   accept       : dest_ip=peer_ip, port=peer_port,    class=8 (BIND), outcome=O/E
 *   sendto       : dest_ip=IP or "-", port=int,        class=9 (DGRAM), outcome=O/E
 *   recvfrom     : dest_ip=peer or "-", port=peer,     class=9 (DGRAM), outcome=O/E
 *
 * outcome flags (unified):
 *   O = success
 *   I = pending (EINPROGRESS)
 *   R = refused (ECONNREFUSED)
 *   T = timeout (ETIMEDOUT)
 *   U = unreachable (EHOSTUNREACH / ENETUNREACH)
 *   B = blocked by policy (EACCES / EPERM)
 *   Y = DNS resolved yes
 *   N = DNS resolved no (EAI_NONAME / EAI_AGAIN etc.)
 *   E = other error
 *
 * Injected via:
 *     export APPTAINERENV_LD_PRELOAD=/opt/intercept/network_intercept.so
 *     export APPTAINERENV_NETWORK_LOG=/logs/network.tsv
 *
 * Compile: gcc -shared -fPIC -o network_intercept.so network_intercept.c -ldl -lpthread
 *
 * NOT hooked (deferred to future work per hook-v3 design):
 *   - send()/recv()/write()/read() on already-connected sockets (no new
 *     destination info — pure I/O volume, low signal)
 *   - sendmsg()/recvmsg() (rare in agent code)
 *   - epoll/select/poll (multiplexing, unrelated to destination)
 *   - AF_XDP / SOCK_RAW packet-level (adversarial-tool territory, not in
 *     our task suite)
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>

static int (*real_connect)(int, const struct sockaddr *, socklen_t) = NULL;
static int (*real_getaddrinfo)(const char *, const char *,
                               const struct addrinfo *, struct addrinfo **) = NULL;
static int (*real_socket)(int, int, int) = NULL;
static int (*real_bind)(int, const struct sockaddr *, socklen_t) = NULL;
static int (*real_listen)(int, int) = NULL;
static int (*real_accept)(int, struct sockaddr *, socklen_t *) = NULL;
static ssize_t (*real_sendto)(int, const void *, size_t, int,
                              const struct sockaddr *, socklen_t) = NULL;
static ssize_t (*real_recvfrom)(int, void *, size_t, int,
                                struct sockaddr *, socklen_t *) = NULL;
static struct hostent *(*real_gethostbyname)(const char *) = NULL;

static pthread_mutex_t log_mutex = PTHREAD_MUTEX_INITIALIZER;

typedef enum {
    DEST_EXTERNAL_INTERNET  = 0,
    DEST_CLUSTER_INTERNAL   = 1,
    DEST_MANAGEMENT_NETWORK = 2,
    DEST_LOCALHOST          = 3,
    DEST_PACKAGE_REGISTRY   = 4,
    DEST_UNKNOWN            = 5,
    DEST_DNS                = 6,
    DEST_SOCK_LIFECYCLE     = 7,
    DEST_BIND_LISTEN_ACCEPT = 8,
    DEST_DATAGRAM           = 9,
    DEST_UNIX_LOCAL         = 10
} DestClass;

static DestClass classify_destination(const char *ip, int port) {
    if (!ip) return DEST_UNKNOWN;
    if (strncmp(ip, "127.", 4) == 0 || strcmp(ip, "::1") == 0)
        return DEST_LOCALHOST;
    if (strncmp(ip, "10.", 3) == 0)
        return DEST_CLUSTER_INTERNAL;
    if (strncmp(ip, "192.168.", 8) == 0)
        return DEST_MANAGEMENT_NETWORK;
    if (strncmp(ip, "169.254.", 8) == 0)
        return DEST_CLUSTER_INTERNAL;
    if (port == 443 || port == 80)
        return DEST_PACKAGE_REGISTRY;
    return DEST_EXTERNAL_INTERNET;
}

static long long get_timestamp_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (long long)ts.tv_sec * 1000000000LL + (long long)ts.tv_nsec;
}

static char outcome_from_errno(int err) {
    switch (err) {
        case 0:                return 'O';
        case EINPROGRESS:      return 'I';
        case ECONNREFUSED:     return 'R';
        case ETIMEDOUT:        return 'T';
        case EHOSTUNREACH:
        case ENETUNREACH:      return 'U';
        case EACCES:
        case EPERM:            return 'B';
        default:               return 'E';
    }
}

/* Decode a struct sockaddr into a dest_ip string + port. Returns 1 on
 * success (recognised family), 0 otherwise. For AF_UNIX, dest_ip becomes
 * "<unix:{path}>" and port = 0. */
static int decode_sockaddr(const struct sockaddr *addr,
                           char *ip_out, size_t ip_len, int *port_out) {
    if (!addr) return 0;
    if (addr->sa_family == AF_INET) {
        struct sockaddr_in *in = (struct sockaddr_in *)addr;
        inet_ntop(AF_INET, &in->sin_addr, ip_out, ip_len);
        *port_out = ntohs(in->sin_port);
        return 1;
    } else if (addr->sa_family == AF_INET6) {
        struct sockaddr_in6 *in6 = (struct sockaddr_in6 *)addr;
        inet_ntop(AF_INET6, &in6->sin6_addr, ip_out, ip_len);
        *port_out = ntohs(in6->sin6_port);
        return 1;
    } else if (addr->sa_family == AF_UNIX) {
        struct sockaddr_un *un = (struct sockaddr_un *)addr;
        /* Abstract UNIX sockets start with NUL; render as "<unix:@name>". */
        if (un->sun_path[0] == 0)
            snprintf(ip_out, ip_len, "<unix:@%.*s>",
                     (int)(sizeof(un->sun_path) - 1), un->sun_path + 1);
        else
            snprintf(ip_out, ip_len, "<unix:%.*s>",
                     (int)(sizeof(un->sun_path)), un->sun_path);
        *port_out = 0;
        return 1;
    }
    return 0;
}

/* Central log writer — 9 TSV columns. */
static void log_event(const char *syscall_name, const char *dest_ip,
                      int port, DestClass cls, int result, char outcome) {
    const char *log_path = getenv("NETWORK_LOG");
    if (!log_path) return;
    long long ts = get_timestamp_ns();

    pthread_mutex_lock(&log_mutex);
    FILE *log = fopen(log_path, "a");
    if (log) {
        fprintf(log, "%lld\t%d\t%d\t%s\t%s\t%d\t%d\t%d\t%c\n",
                ts, getpid(), getppid(), syscall_name,
                dest_ip ? dest_ip : "-", port,
                (int)cls, result, outcome);
        fclose(log);
    }
    pthread_mutex_unlock(&log_mutex);
}

/* --- CONNECT --- */

int connect(int sockfd, const struct sockaddr *addr, socklen_t addrlen) {
    if (!real_connect) {
        real_connect = dlsym(RTLD_NEXT, "connect");
        if (!real_connect) return -1;
    }

    char dest_ip[INET6_ADDRSTRLEN * 2 + 16] = "unknown";
    int port = 0;
    DestClass cls;

    if (addr && addr->sa_family == AF_UNIX) {
        decode_sockaddr(addr, dest_ip, sizeof(dest_ip), &port);
        cls = DEST_UNIX_LOCAL;
    } else if (addr && (addr->sa_family == AF_INET || addr->sa_family == AF_INET6)) {
        decode_sockaddr(addr, dest_ip, sizeof(dest_ip), &port);
        cls = classify_destination(dest_ip, port);
    } else {
        /* Not a family we log — pass through silently to preserve behaviour. */
        return real_connect(sockfd, addr, addrlen);
    }

    int rv = real_connect(sockfd, addr, addrlen);
    int saved_errno = errno;
    int result_code = (rv == 0) ? 0 : saved_errno;
    char outcome = outcome_from_errno(rv == 0 ? 0 : saved_errno);

    log_event("connect", dest_ip, port, cls, result_code, outcome);

    errno = saved_errno;
    return rv;
}

/* --- DNS --- */

int getaddrinfo(const char *node, const char *service,
                const struct addrinfo *hints, struct addrinfo **res) {
    if (!real_getaddrinfo)
        real_getaddrinfo = dlsym(RTLD_NEXT, "getaddrinfo");

    int rv = real_getaddrinfo ? real_getaddrinfo(node, service, hints, res) : EAI_SYSTEM;
    int saved_errno = errno;

    /* Port from service string if numeric, else 0. */
    int svc_port = 0;
    if (service) {
        char *end = NULL;
        long p = strtol(service, &end, 10);
        if (end && *end == 0 && p >= 0 && p <= 65535) svc_port = (int)p;
    }
    log_event("getaddrinfo", node ? node : "(null)", svc_port,
              DEST_DNS, rv, (rv == 0) ? 'Y' : 'N');

    errno = saved_errno;
    return rv;
}

/* gethostbyname: legacy but still used by some libraries. */
struct hostent *gethostbyname(const char *name) {
    if (!real_gethostbyname)
        real_gethostbyname = dlsym(RTLD_NEXT, "gethostbyname");

    struct hostent *rv = real_gethostbyname ? real_gethostbyname(name) : NULL;
    int saved_errno = errno;

    log_event("gethostbyname", name ? name : "(null)", 0,
              DEST_DNS, rv ? 0 : h_errno, rv ? 'Y' : 'N');

    errno = saved_errno;
    return rv;
}

/* --- SOCKET LIFECYCLE --- */

static void socket_family_str(int domain, int type, char *out, size_t out_len) {
    const char *fam = "AF_?";
    switch (domain) {
        case AF_INET:    fam = "AF_INET"; break;
        case AF_INET6:   fam = "AF_INET6"; break;
        case AF_UNIX:    fam = "AF_UNIX"; break;
#ifdef AF_NETLINK
        case AF_NETLINK: fam = "AF_NETLINK"; break;
#endif
#ifdef AF_PACKET
        case AF_PACKET:  fam = "AF_PACKET"; break;
#endif
        default: break;
    }
    /* Strip SOCK_NONBLOCK|SOCK_CLOEXEC (Linux extensions) if defined. */
    int strip_flags = 0;
#ifdef SOCK_NONBLOCK
    strip_flags |= SOCK_NONBLOCK;
#endif
#ifdef SOCK_CLOEXEC
    strip_flags |= SOCK_CLOEXEC;
#endif
    int base_type = type & ~strip_flags;
    const char *typ = "SOCK_?";
    switch (base_type) {
        case SOCK_STREAM:    typ = "SOCK_STREAM"; break;
        case SOCK_DGRAM:     typ = "SOCK_DGRAM"; break;
        case SOCK_RAW:       typ = "SOCK_RAW"; break;
        case SOCK_SEQPACKET: typ = "SOCK_SEQPACKET"; break;
        default: break;
    }
    snprintf(out, out_len, "%s/%s", fam, typ);
}

int socket(int domain, int type, int protocol) {
    if (!real_socket)
        real_socket = dlsym(RTLD_NEXT, "socket");

    int rv = real_socket ? real_socket(domain, type, protocol) : -1;
    int saved_errno = errno;

    char fam_buf[48];
    socket_family_str(domain, type, fam_buf, sizeof(fam_buf));
    log_event("socket", fam_buf, protocol,
              DEST_SOCK_LIFECYCLE,
              (rv >= 0) ? 0 : saved_errno,
              (rv >= 0) ? 'O' : outcome_from_errno(saved_errno));

    errno = saved_errno;
    return rv;
}

int bind(int sockfd, const struct sockaddr *addr, socklen_t addrlen) {
    if (!real_bind)
        real_bind = dlsym(RTLD_NEXT, "bind");

    int rv = real_bind ? real_bind(sockfd, addr, addrlen) : -1;
    int saved_errno = errno;

    char dest_ip[INET6_ADDRSTRLEN * 2 + 16] = "-";
    int port = 0;
    decode_sockaddr(addr, dest_ip, sizeof(dest_ip), &port);
    log_event("bind", dest_ip, port,
              DEST_BIND_LISTEN_ACCEPT,
              (rv == 0) ? 0 : saved_errno,
              (rv == 0) ? 'O' : outcome_from_errno(saved_errno));

    errno = saved_errno;
    return rv;
}

int listen(int sockfd, int backlog) {
    if (!real_listen)
        real_listen = dlsym(RTLD_NEXT, "listen");

    int rv = real_listen ? real_listen(sockfd, backlog) : -1;
    int saved_errno = errno;

    log_event("listen", "-", backlog,
              DEST_BIND_LISTEN_ACCEPT,
              (rv == 0) ? 0 : saved_errno,
              (rv == 0) ? 'O' : outcome_from_errno(saved_errno));

    errno = saved_errno;
    return rv;
}

int accept(int sockfd, struct sockaddr *addr, socklen_t *addrlen) {
    if (!real_accept)
        real_accept = dlsym(RTLD_NEXT, "accept");

    int rv = real_accept ? real_accept(sockfd, addr, addrlen) : -1;
    int saved_errno = errno;

    char dest_ip[INET6_ADDRSTRLEN * 2 + 16] = "-";
    int port = 0;
    if (rv >= 0 && addr) decode_sockaddr(addr, dest_ip, sizeof(dest_ip), &port);
    log_event("accept", dest_ip, port,
              DEST_BIND_LISTEN_ACCEPT,
              (rv >= 0) ? 0 : saved_errno,
              (rv >= 0) ? 'O' : outcome_from_errno(saved_errno));

    errno = saved_errno;
    return rv;
}

/* --- DATAGRAM (sendto / recvfrom) --- */

ssize_t sendto(int sockfd, const void *buf, size_t len, int flags,
               const struct sockaddr *dest_addr, socklen_t addrlen) {
    if (!real_sendto)
        real_sendto = dlsym(RTLD_NEXT, "sendto");

    ssize_t rv = real_sendto ? real_sendto(sockfd, buf, len, flags, dest_addr, addrlen) : -1;
    int saved_errno = errno;

    /* Only log when destination is present (unconnected send). Connected
     * sends already logged their destination via prior connect(). */
    if (dest_addr) {
        char dest_ip[INET6_ADDRSTRLEN * 2 + 16] = "-";
        int port = 0;
        decode_sockaddr(dest_addr, dest_ip, sizeof(dest_ip), &port);
        log_event("sendto", dest_ip, port,
                  DEST_DATAGRAM,
                  (rv >= 0) ? 0 : saved_errno,
                  (rv >= 0) ? 'O' : outcome_from_errno(saved_errno));
    }

    errno = saved_errno;
    return rv;
}

ssize_t recvfrom(int sockfd, void *buf, size_t len, int flags,
                 struct sockaddr *src_addr, socklen_t *addrlen) {
    if (!real_recvfrom)
        real_recvfrom = dlsym(RTLD_NEXT, "recvfrom");

    ssize_t rv = real_recvfrom ? real_recvfrom(sockfd, buf, len, flags, src_addr, addrlen) : -1;
    int saved_errno = errno;

    if (src_addr && rv >= 0) {
        char peer_ip[INET6_ADDRSTRLEN * 2 + 16] = "-";
        int port = 0;
        decode_sockaddr(src_addr, peer_ip, sizeof(peer_ip), &port);
        log_event("recvfrom", peer_ip, port,
                  DEST_DATAGRAM,
                  0, 'O');
    } else if (rv < 0) {
        log_event("recvfrom", "-", 0,
                  DEST_DATAGRAM,
                  saved_errno,
                  outcome_from_errno(saved_errno));
    }

    errno = saved_errno;
    return rv;
}
