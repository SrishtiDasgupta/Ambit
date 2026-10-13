#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifndef O_NOFOLLOW
#define O_NOFOLLOW 0
#endif

static volatile sig_atomic_t stopping;

static void request_stop(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static int parse_fd(const char *text)
{
    char *end = NULL;
    unsigned long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value > INT32_MAX)
        return -1;
    return (int)value;
}

static int enter_cgroup(const char *path)
{
    char payload[32];
    int descriptor;
    int length;

    if (path == NULL || path[0] != '/')
        return -1;
    length = snprintf(payload, sizeof(payload), "%ld\n", (long)getpid());
    if (length <= 0 || (size_t)length >= sizeof(payload))
        return -1;
    descriptor = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0)
        return -1;
    if (write(descriptor, payload, (size_t)length) != length
        || close(descriptor) != 0)
        return -1;
    return 0;
}

int main(int argc, char **argv)
{
    struct sigaction action = {0};
    int ready_fd;

    if (argc != 3 || (ready_fd = parse_fd(argv[2])) < 3
        || enter_cgroup(argv[1]) != 0)
        return 64;
    action.sa_handler = request_stop;
    if (sigemptyset(&action.sa_mask) != 0
        || sigaction(SIGTERM, &action, NULL) != 0
        || write(ready_fd, "1", 1U) != 1
        || close(ready_fd) != 0)
        return 74;
    while (!stopping)
        pause();
    return 0;
}
