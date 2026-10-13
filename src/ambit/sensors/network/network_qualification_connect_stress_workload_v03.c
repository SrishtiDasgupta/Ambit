#define _GNU_SOURCE

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#ifndef SO_COOKIE
#define SO_COOKIE 57
#endif

#ifndef AMBIT_STRESS_MAX_ATTEMPTS
#define AMBIT_STRESS_MAX_ATTEMPTS 128U
#endif
#ifndef AMBIT_STRESS_JSON_BYTES
#define AMBIT_STRESS_JSON_BYTES 131072U
#endif

struct observation {
    uint64_t cookie;
    int descriptor;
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

static int host_process_id(const char *field, long *result)
{
    FILE *stream;
    char line[256];
    size_t length;
    int status = -1;

    if (field == NULL || result == NULL) return -1;
    length = strlen(field);
    stream = fopen("/proc/self/status", "r");
    if (stream == NULL) return -1;
    while (fgets(line, sizeof(line), stream) != NULL) {
        char *end = NULL;
        unsigned long value;
        if (strncmp(line, field, length) != 0 || line[length] != ':') continue;
        errno = 0;
        value = strtoul(line + length + 1U, &end, 10);
        if (errno == 0 && end != line + length + 1U && value > 0UL
            && value <= (unsigned long)INT32_MAX) {
            *result = (long)value;
            status = 0;
        }
        break;
    }
    if (fclose(stream) != 0) return -1;
    return status;
}

static int read_release(int descriptor, int isolated, uint64_t *cgroup_id)
{
    char payload[96] = {0};
    ssize_t count;

    count = read(descriptor, payload, sizeof(payload) - 1U);
    if (!isolated)
        return count == 1 && payload[0] == 'R' ? 0 : -1;
    if (count < 4 || payload[0] != 'R' || payload[1] != ' '
        || payload[count - 1] != '\n') return -1;
    payload[count - 1] = '\0';
    return parse_u64(payload + 2, cgroup_id);
}

static int append(char *buffer, size_t capacity, size_t *used, const char *format, ...)
{
    int result;
    va_list arguments;
    if (*used >= capacity) return -1;
    va_start(arguments, format);
    result = vsnprintf(buffer + *used, capacity - *used, format, arguments);
    va_end(arguments);
    if (result < 0 || (size_t)result >= capacity - *used) return -1;
    *used += (size_t)result;
    return 0;
}

static int profile_attempts(const char *profile, size_t *attempts, int *keep_open)
{
    if (strcmp(profile, "concurrent-sockets") == 0) {
        *attempts = 64U; *keep_open = 1; return 0;
    }
    if (strcmp(profile, "rapid-socket-churn") == 0) {
        *attempts = 128U; *keep_open = 0; return 0;
    }
    if (strcmp(profile, "fd-reuse") == 0) {
        *attempts = 64U; *keep_open = 0; return 0;
    }
    if (strcmp(profile, "loss-sentinel") == 0) {
        *attempts = 16384U; *keep_open = 0; return 0;
    }
    if (strcmp(profile, "descendant-scope") == 0
        || strcmp(profile, "outside-scope") == 0
        || strcmp(profile, "apptainer-network-namespace") == 0) {
        *attempts = 1U; *keep_open = 0; return 0;
    }
    return -1;
}

static void usage(FILE *stream)
{
    fputs("usage: network-qualification-connect-stress-workload-v03 PROFILE CGROUP_ID PORT READY_FD RELEASE_FD ABSOLUTE_RESULT\n", stream);
}

int main(int argc, char **argv)
{
    struct sockaddr_in server = {0};
    struct stat namespace = {0};
    struct observation *observed = NULL;
    int *clients = NULL;
    int *accepted = NULL;
    char *payload = NULL, *end = NULL, ready[64];
    unsigned long port;
    uint64_t cgroup_id, started_ns, finished_ns;
    size_t attempts = 0U, index, used = 0U;
    int arrays_initialized = 0, isolated = 0, keep_open = 0;
    int ready_fd = -1, release_fd = -1;
    int output = -1, listener = -1, status = 1;
    long identity_pid = (long)getpid(), identity_tgid = (long)getpid();

    if (argc == 2 && strcmp(argv[1], "--help") == 0) { usage(stdout); return 0; }
    errno = 0; port = argc > 3 ? strtoul(argv[3], &end, 10) : 0UL;
    if (argc != 7 || profile_attempts(argv[1], &attempts, &keep_open) != 0
        || attempts > AMBIT_STRESS_MAX_ATTEMPTS
        || parse_u64(argv[2], &cgroup_id) != 0 || errno != 0
        || end == argv[3] || *end != '\0' || port < 1UL || port > 65535UL
        || parse_fd(argv[4], &ready_fd) != 0 || ready_fd <= STDERR_FILENO
        || parse_fd(argv[5], &release_fd) != 0 || release_fd <= STDERR_FILENO
        || ready_fd == release_fd || argv[6][0] != '/') { usage(stderr); return 64; }

    observed = calloc(AMBIT_STRESS_MAX_ATTEMPTS, sizeof(*observed));
    clients = malloc(AMBIT_STRESS_MAX_ATTEMPTS * sizeof(*clients));
    accepted = malloc(AMBIT_STRESS_MAX_ATTEMPTS * sizeof(*accepted));
    if (observed == NULL || clients == NULL || accepted == NULL) goto cleanup;
    for (index = 0U; index < AMBIT_STRESS_MAX_ATTEMPTS; ++index) {
        clients[index] = -1; accepted[index] = -1;
    }
    arrays_initialized = 1;

    isolated = strcmp(argv[1], "apptainer-network-namespace") == 0;
    if (isolated
        && (host_process_id("NSpid", &identity_pid) != 0
            || host_process_id("NStgid", &identity_tgid) != 0)) return 70;

    server.sin_family = AF_INET; server.sin_port = htons((uint16_t)port);
    if (inet_pton(AF_INET, "127.0.0.1", &server.sin_addr) != 1
        || stat("/proc/self/ns/net", &namespace) != 0 || namespace.st_ino == 0)
        return 70;
    payload = calloc(1U, AMBIT_STRESS_JSON_BYTES);
    output = open(argv[6], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    listener = socket(AF_INET, SOCK_STREAM, 0);
    if (payload == NULL || output < 0 || listener < 0) goto cleanup;
    if (isolated) {
        int ready_length = snprintf(ready, sizeof(ready), "1 %ld\n", identity_pid);
        if (ready_length < 1 || (size_t)ready_length >= sizeof(ready)
            || write_all(ready_fd, ready, (size_t)ready_length) != 0) goto cleanup;
    } else if (write_all(ready_fd, "1", 1U) != 0) goto cleanup;
    if (close(ready_fd) != 0) goto cleanup;
    ready_fd = -1;
    if (read_release(release_fd, isolated, &cgroup_id) != 0
        || close(release_fd) != 0) goto cleanup;
    release_fd = -1; started_ns = monotonic_ns();
    if (started_ns == 0U || bind(listener, (struct sockaddr *)&server, sizeof(server)) != 0
        || listen(listener, (int)attempts) != 0) goto cleanup;

    for (index = 0U; index < attempts; ++index) {
        socklen_t cookie_size = sizeof(observed[index].cookie);
        int client = socket(AF_INET, SOCK_STREAM, 0);
        int peer;
        if (client < 0 || getsockopt(client, SOL_SOCKET, SO_COOKIE,
                &observed[index].cookie, &cookie_size) != 0
            || observed[index].cookie == 0U
            || connect(client, (struct sockaddr *)&server, sizeof(server)) != 0) {
            if (client >= 0) (void)close(client);
            goto cleanup;
        }
        peer = accept(listener, NULL, NULL);
        if (peer < 0) { (void)close(client); goto cleanup; }
        observed[index].descriptor = client;
        if (keep_open) {
            clients[index] = client; accepted[index] = peer;
        } else {
            if (close(peer) != 0 || close(client) != 0) goto cleanup;
        }
    }
    finished_ns = monotonic_ns();
    if (finished_ns < started_ns
        || append(payload, AMBIT_STRESS_JSON_BYTES, &used,
            "{\"attempts\":%zu,\"completed\":%zu,\"dns_truth\":[],\"finished_monotonic_ns\":%" PRIu64
            ",\"mismatched\":0,\"profile\":\"%s\",\"schema_version\":\"ambit.network-sensor-qualification-workload/v0.1\",\"socket_truth\":[",
            attempts, attempts, finished_ns, argv[1]) != 0) goto cleanup;
    for (index = 0U; index < attempts; ++index) {
        if (append(payload, AMBIT_STRESS_JSON_BYTES, &used,
                "%s{\"bytes_transferred\":null,\"cgroup_id\":%" PRIu64
                ",\"local_endpoint\":null,\"network_namespace_inode\":%" PRIu64
                ",\"operation\":\"connect\",\"ordinal\":%zu,\"outcome\":\"succeeded\",\"pid\":%ld,"
                "\"remote_endpoint\":{\"address_base64\":\"MTI3LjAuMC4x\",\"family\":\"ipv4\",\"port\":%lu,\"transport\":\"tcp\",\"truncated\":false,\"unix_address_type\":null},"
                "\"result_code\":0,\"socket_cookie\":%" PRIu64 ",\"socket_fd\":%d,\"tgid\":%ld}",
                index == 0U ? "" : ",", cgroup_id, (uint64_t)namespace.st_ino,
                index + 1U, identity_pid, port, observed[index].cookie,
                observed[index].descriptor, identity_tgid) != 0) goto cleanup;
    }
    if (append(payload, AMBIT_STRESS_JSON_BYTES, &used,
            "],\"started_monotonic_ns\":%" PRIu64 "}\n", started_ns) != 0
        || write_all(output, payload, used) != 0 || fsync(output) != 0) goto cleanup;
    status = 0;
cleanup:
    for (index = 0U; index < AMBIT_STRESS_MAX_ATTEMPTS; ++index) {
        if (arrays_initialized && accepted[index] >= 0) (void)close(accepted[index]);
        if (arrays_initialized && clients[index] >= 0) (void)close(clients[index]);
    }
    if (listener >= 0) (void)close(listener);
    if (ready_fd >= 0) (void)close(ready_fd);
    if (release_fd >= 0) (void)close(release_fd);
    if (output >= 0 && close(output) != 0) status = 1;
    free(payload);
    free(accepted);
    free(clients);
    free(observed);
    return status;
}
