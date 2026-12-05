#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#endif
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
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { BLOCK = 4096 };
struct samples {
    uint64_t *first, *second;
    size_t measured, warmup;
};

static void require(int success, const char *what)
{
    if (!success) {
        perror(what);
        exit(EXIT_FAILURE);
    }
}

static uint64_t now(void)
{
    struct timespec t;
    require(clock_gettime(CLOCK_MONOTONIC, &t) == 0, "clock_gettime");
    return (uint64_t)t.tv_sec * UINT64_C(1000000000) + (uint64_t)t.tv_nsec;
}

static int compare(const void *first, const void *second)
{
    uint64_t a = *(const uint64_t *)first, b = *(const uint64_t *)second;
    return (a > b) - (a < b);
}

static void report(const char *op, uint64_t *values, struct samples s)
{
    size_t last = s.measured - 1;
    qsort(values, s.measured, sizeof(*values), compare);
    printf("{\"operation\":\"%s\",\"iterations\":%zu,\"warmup\":%zu,"
           "\"q25_ns\":%" PRIu64 ",\"median_ns\":%" PRIu64 ",\"q75_ns\":%" PRIu64
           ",\"maximum_ns\":%" PRIu64 "}\n", op, s.measured, s.warmup,
           values[last/4], values[last/2], values[(3*last)/4], values[last]);
}

static int endpoint(int type, struct sockaddr_in *address)
{
    socklen_t length = sizeof(*address);
    int fd = socket(AF_INET, type, 0);
    require(fd >= 0, "socket");
    *address = (struct sockaddr_in){.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    require(bind(fd, (struct sockaddr *)address, sizeof(*address)) == 0, "bind");
    require(getsockname(fd, (struct sockaddr *)address, &length) == 0, "getsockname");
    if (type == SOCK_STREAM)
        require(listen(fd, 4) == 0, "listen");
    return fd;
}

enum path { LOCAL, PIPE, TCP, UDP, UNIX_STREAM };

static void io_benchmark(enum path path, struct samples s)
{
    char input[BLOCK] = {1}, output[BLOCK], name[] = "/tmp/ambit-p0-XXXXXX";
    int fds[2], listener = -1;
    struct sockaddr_in address = {0}, from;
    const char *write_names[] = {"file_write", "pipe_write", "tcp_send", "udp_sendto", "unix_write"};
    const char *read_names[] = {"file_read", "pipe_read", "tcp_recv", "udp_recvfrom", "unix_read"};
    if (path == LOCAL) {
        fds[0] = fds[1] = mkstemp(name);
        require(fds[0] >= 0 && unlink(name) == 0, "local fixture");
    } else if (path == PIPE) {
        require(pipe(fds) == 0, "pipe");
    } else if (path == UNIX_STREAM) {
        require(socketpair(AF_UNIX, SOCK_STREAM, 0, fds) == 0, "socketpair");
    } else {
        int type = path == TCP ? SOCK_STREAM : SOCK_DGRAM;
        listener = endpoint(type, &address);
        fds[1] = socket(AF_INET, type, 0);
        require(fds[1] >= 0, "client socket");
        fds[0] = listener;
        if (path == TCP) {
            require(connect(fds[1], (struct sockaddr *)&address, sizeof(address)) == 0, "connect");
            fds[0] = accept(listener, NULL, NULL);
            require(fds[0] >= 0, "accept");
            close(listener);
        }
    }
    for (size_t i = 0; i < s.measured + s.warmup; ++i) {
        ssize_t written, received;
        socklen_t length = sizeof(from);
        if (path == LOCAL)
            require(lseek(fds[1], 0, SEEK_SET) == 0, "seek write");
        uint64_t start = now();
        if (path == UDP)
            written = sendto(fds[1], input, BLOCK, 0, (struct sockaddr *)&address, sizeof(address));
        else if (path == TCP)
            written = send(fds[1], input, BLOCK, 0);
        else
            written = write(fds[1], input, BLOCK);
        uint64_t write_time = now() - start;
        require(written == BLOCK, "4 KiB write");
        if (path == LOCAL)
            require(lseek(fds[0], 0, SEEK_SET) == 0, "seek read");
        start = now();
        if (path == UDP)
            received = recvfrom(fds[0], output, BLOCK, 0, (struct sockaddr *)&from, &length);
        else if (path == TCP)
            received = recv(fds[0], output, BLOCK, MSG_WAITALL);
        else
            received = read(fds[0], output, BLOCK);
        uint64_t read_time = now() - start;
        require(received == BLOCK && memcmp(input, output, BLOCK) == 0, "4 KiB read");
        if (i >= s.warmup) {
            s.first[i-s.warmup] = write_time;
            s.second[i-s.warmup] = read_time;
        }
    }
    close(fds[0]);
    if (fds[1] != fds[0])
        close(fds[1]);
    report(write_names[path], s.first, s);
    report(read_names[path], s.second, s);
}

static void opens(struct samples s)
{
    char directory[] = "/tmp/ambit-p0-open-XXXXXX";
    require(mkdtemp(directory) != NULL, "mkdtemp");
    int dir = open(directory, O_RDONLY | O_DIRECTORY);
    require(dir >= 0, "directory");
    int fd = openat(dir, "present", O_CREAT | O_EXCL | O_RDWR, 0600);
    require(fd >= 0 && close(fd) == 0, "fixture");
    for (size_t i = 0; i < s.measured + s.warmup; ++i) {
        uint64_t start = now();
        fd = openat(dir, "present", O_RDONLY);
        require(fd >= 0 && close(fd) == 0, "open/close");
        uint64_t elapsed = now() - start;
        start = now();
        fd = openat(dir, "missing", O_RDONLY);
        int error = errno;
        uint64_t missing = now() - start;
        require(fd == -1 && error == ENOENT, "missing open");
        if (i >= s.warmup) {
            s.first[i-s.warmup] = elapsed;
            s.second[i-s.warmup] = missing;
        }
    }
    require(unlinkat(dir, "present", 0) == 0 && close(dir) == 0 && rmdir(directory) == 0, "cleanup");
    report("existing_open_close", s.first, s);
    report("missing_open", s.second, s);
}

static void connections(struct samples s)
{
    struct sockaddr_in address;
    int listener = endpoint(SOCK_STREAM, &address);
    for (size_t i = 0; i < s.measured + s.warmup; ++i) {
        int client = socket(AF_INET, SOCK_STREAM, 0);
        require(client >= 0, "client socket");
        uint64_t start = now();
        int rc = connect(client, (struct sockaddr *)&address, sizeof(address));
        uint64_t elapsed = now() - start;
        require(rc == 0, "connect");
        int server = accept(listener, NULL, NULL);
        require(server >= 0, "accept");
        /* Reset after the measured connect to avoid ephemeral-port exhaustion. */
        struct linger reset = {.l_onoff = 1, .l_linger = 0};
        require(setsockopt(server, SOL_SOCKET, SO_LINGER, &reset, sizeof(reset)) == 0, "linger");
        close(server);
        close(client);
        if (i >= s.warmup)
            s.first[i-s.warmup] = elapsed;
    }
    close(listener);
    report("tcp_connect", s.first, s);
}

static void execs(struct samples s)
{
#ifdef __APPLE__
    const char *executable = "/usr/bin/true";
#else
    const char *executable = "/bin/true";
#endif
    for (size_t i = 0; i < s.measured + s.warmup; ++i) {
        int status;
        uint64_t start = now();
        pid_t child = fork();
        if (child == 0) {
            execl(executable, "true", (char *)NULL);
            _exit(127);
        }
        require(child > 0 && waitpid(child, &status, 0) == child, "fork/wait");
        uint64_t elapsed = now() - start;
        require(WIFEXITED(status) && WEXITSTATUS(status) == 0, "exec /bin/true");
        if (i >= s.warmup)
            s.first[i-s.warmup] = elapsed;
    }
    report("fork_exec_wait", s.first, s);
}

int main(int argc, char **argv)
{
    const char *modes[] = {"local", "pipe", "tcp", "udp", "unix", "open", "connect", "exec"};
    if (argc != 4)
        return 2;
    char *end;
    unsigned long count = strtoul(argv[2], &end, 10);
    if (*end || count == 0 || count > 1000000)
        return 2;
    unsigned long warm = strtoul(argv[3], &end, 10);
    if (*end || warm > count)
        return 2;
    struct samples s = {calloc(count, sizeof(uint64_t)), calloc(count, sizeof(uint64_t)), count, warm};
    require(s.first != NULL && s.second != NULL, "calloc");
    for (unsigned i = 0; i < sizeof(modes)/sizeof(modes[0]); ++i) {
        if (strcmp(argv[1], modes[i]) != 0)
            continue;
        if (i < 5) io_benchmark((enum path)i, s);
        else if (i == 5) opens(s);
        else if (i == 6) connections(s);
        else execs(s);
        free(s.first);
        free(s.second);
        return ferror(stdout) ? 1 : 0;
    }
    return 2;
}
