#define _GNU_SOURCE

#include <errno.h>
#include <limits.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>


static int parse_nonnegative_int(const char *text, int *result)
{
    char *end = NULL;
    unsigned long value;

    if (text == NULL || result == NULL || *text == '\0' || *text == '-')
        return -1;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value > (unsigned long)INT_MAX)
        return -1;
    *result = (int)value;
    return 0;
}


static int write_all(int descriptor, const char *data, size_t size)
{
    size_t offset = 0U;

    while (offset < size) {
        ssize_t written = write(descriptor, data + offset, size - offset);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        offset += (size_t)written;
    }
    return 0;
}


int main(int argc, char **argv)
{
    cpu_set_t requested;
    cpu_set_t actual;
    char token[128];
    int cpu;
    int status_fd;
    int token_size;

    if (
        argc < 7
        || strcmp(argv[1], "--cpu") != 0
        || strcmp(argv[3], "--status-fd") != 0
        || strcmp(argv[5], "--") != 0
        || parse_nonnegative_int(argv[2], &cpu) != 0
        || parse_nonnegative_int(argv[4], &status_fd) != 0
        || status_fd < 3
        || cpu >= CPU_SETSIZE
    ) {
        fputs(
            "usage: ambit-calibration-launch-v01 --cpu CPU "
            "--status-fd FD -- COMMAND [ARG ...]\n",
            stderr
        );
        return 2;
    }

    CPU_ZERO(&requested);
    CPU_SET(cpu, &requested);
    if (sched_setaffinity(0, sizeof(requested), &requested) != 0) {
        perror("sched_setaffinity");
        return 3;
    }
    CPU_ZERO(&actual);
    if (sched_getaffinity(0, sizeof(actual), &actual) != 0) {
        perror("sched_getaffinity");
        return 3;
    }
    if (!CPU_ISSET(cpu, &actual) || CPU_COUNT(&actual) != 1) {
        fputs("verified affinity is not the requested singleton CPU\n", stderr);
        return 3;
    }

    token_size = snprintf(
        token,
        sizeof(token),
        "ambit-calibration-launch-ready-v0.1 cpu=%d\n",
        cpu
    );
    if (
        token_size < 0
        || (size_t)token_size >= sizeof(token)
        || write_all(status_fd, token, (size_t)token_size) != 0
        || close(status_fd) != 0
    ) {
        fputs("failed to publish verified launch affinity\n", stderr);
        return 4;
    }

    execvp(argv[6], &argv[6]);
    perror("execvp");
    return 127;
}
