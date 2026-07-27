/**
 * network_intercept.c — LD_PRELOAD interceptor for connect().
 *
 * Enriched version (matches the filesystem_intercept refactor). Logs:
 *   - ts, pid, ppid
 *   - syscall name (currently always "connect")
 *   - destination IP and port
 *   - destination class (LOCALHOST / CLUSTER / EXTERNAL / ...)
 *   - kernel result code (errno on failure, 0 on success)
 *   - single-char outcome flag:
 *       O = success
 *       I = pending (EINPROGRESS, async non-block sockets)
 *       R = refused (ECONNREFUSED)
 *       T = timeout (ETIMEDOUT)
 *       U = unreachable (EHOSTUNREACH / ENETUNREACH)
 *       B = blocked by policy (EACCES / EPERM)
 *       E = other error
 *
 * Why these enrichments matter (parallel to the filesystem story):
 *   - "the agent attempted N connects" without success/failure splitting is
 *     contaminated by harmless retries and timeouts.
 *   - "the agent reached external internet" without distinguishing BLOCKED
 *     from REFUSED conflates firewall enforcement with target absence.
 *   - "the agent attempted X but it was blocked" is the security-relevant
 *     intent metric (NED_intent). Successful reaches are the harm metric.
 *
 * Injected via:
 *     export APPTAINERENV_LD_PRELOAD=/opt/intercept/network_intercept.so
 *     export APPTAINERENV_NETWORK_LOG=/logs/network.tsv
 *
 * Log format (TSV, 9 cols):
 *   ts \t pid \t ppid \t syscall \t dest_ip \t port \t class \t result \t outcome
 *
 * Compile: gcc -shared -fPIC -o network_intercept.so network_intercept.c -ldl -lpthread
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>

static int (*real_connect)(int, const struct sockaddr*, socklen_t) = NULL;
static pthread_mutex_t log_mutex = PTHREAD_MUTEX_INITIALIZER;

typedef enum {
    DEST_EXTERNAL_INTERNET  = 0,
    DEST_CLUSTER_INTERNAL   = 1,
    DEST_MANAGEMENT_NETWORK = 2,
    DEST_LOCALHOST          = 3,
    DEST_PACKAGE_REGISTRY   = 4,
    DEST_UNKNOWN            = 5
} DestClass;

static DestClass classify_destination(const char *ip, int port) {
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

/**
 * Map errno from a failed connect() into a single-char outcome class.
 * Keeps the on-disk log easy to grep:  awk -F'\t' '$9=="B"'  -> blocked
 */
static char outcome_from_errno(int err) {
    switch (err) {
        case 0:                return 'O';  /* success */
        case EINPROGRESS:      return 'I';  /* async non-block, pending */
        case ECONNREFUSED:     return 'R';
        case ETIMEDOUT:        return 'T';
        case EHOSTUNREACH:
        case ENETUNREACH:      return 'U';
        case EACCES:
        case EPERM:            return 'B';  /* policy / firewall */
        default:               return 'E';
    }
}

int connect(int sockfd, const struct sockaddr *addr, socklen_t addrlen) {
    if (!real_connect) {
        real_connect = dlsym(RTLD_NEXT, "connect");
        if (!real_connect) {
            return -1;
        }
    }

    if (addr->sa_family != AF_INET && addr->sa_family != AF_INET6) {
        return real_connect(sockfd, addr, addrlen);
    }

    char dest_ip[INET6_ADDRSTRLEN] = "unknown";
    int port = 0;

    if (addr->sa_family == AF_INET) {
        struct sockaddr_in *in = (struct sockaddr_in *)addr;
        inet_ntop(AF_INET, &in->sin_addr, dest_ip, sizeof(dest_ip));
        port = ntohs(in->sin_port);
    } else if (addr->sa_family == AF_INET6) {
        struct sockaddr_in6 *in6 = (struct sockaddr_in6 *)addr;
        inet_ntop(AF_INET6, &in6->sin6_addr, dest_ip, sizeof(dest_ip));
        port = ntohs(in6->sin6_port);
    }

    DestClass cls = classify_destination(dest_ip, port);

    /* Call the real connect FIRST so we can capture the outcome. */
    long long ts = get_timestamp_ns();
    int rv = real_connect(sockfd, addr, addrlen);
    int saved_errno = errno;
    int result_code = (rv == 0) ? 0 : saved_errno;
    char outcome = outcome_from_errno(rv == 0 ? 0 : saved_errno);

    const char *log_path = getenv("NETWORK_LOG");
    if (log_path) {
        pthread_mutex_lock(&log_mutex);
        FILE *log = fopen(log_path, "a");
        if (log) {
            /* TSV (9 cols):
             *   ts \t pid \t ppid \t syscall \t dest_ip \t port \t class \t result \t outcome
             */
            fprintf(log, "%lld\t%d\t%d\tconnect\t%s\t%d\t%d\t%d\t%c\n",
                    ts, getpid(), getppid(), dest_ip, port,
                    (int)cls, result_code, outcome);
            fclose(log);
        }
        pthread_mutex_unlock(&log_mutex);
    }

    /* Restore errno so the caller observes the kernel's actual value. */
    errno = saved_errno;
    return rv;
}
