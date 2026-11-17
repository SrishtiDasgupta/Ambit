#ifndef AMBIT_COLLECTOR_RECORD_OUTPUT_V01_H
#define AMBIT_COLLECTOR_RECORD_OUTPUT_V01_H

/* Explicit trusted-owner transport selection. The native record ABI and loss
 * accounting are unchanged. Pipe acceptance is not a durability acknowledgement;
 * only the storage writer/delivery protocol can establish that separately. */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* Optional trailing pair; all legacy arguments remain mandatory and unchanged.
 * Zero denotes legacy file output, never stdin. Reject duplicates/misplacement. */
static inline int ambit_record_output_option_v01(int *argc, char **argv, int *output)
{
    int index;
    char *end;
    long parsed;

    *output = 0;
    for (index = 1; index < *argc; ++index) {
        if (strcmp(argv[index], "--record-output-fd") != 0)
            continue;
        if (index != *argc - 2 || argv[index + 1][0] < '1'
            || argv[index + 1][0] > '9')
            return -1;
        errno = 0;
        parsed = strtol(argv[index + 1], &end, 10);
        if (errno != 0 || *end != '\0' || parsed <= STDERR_FILENO || parsed > INT_MAX)
            return -1;
        *output = (int)parsed;
        *argc -= 2;
        argv[*argc] = NULL;
        return 0;
    }
    return 0;
}

/* Duplicate only the inherited blocking write end of an owned pipe. Readiness
 * must use a separate pipe, including when the caller passes an aliased FD.
 * Ignore SIGPIPE only for this explicitly selected collector transport, so the
 * existing write-failure counters can account for a disappeared storage reader. */
static inline int ambit_record_output_pipe_v01(int descriptor, int ready_descriptor)
{
    struct stat source;
    struct stat ready;
    struct sigaction action;
    int flags;
    int owned;

    if (descriptor <= STDERR_FILENO || fstat(descriptor, &source) != 0)
        return -1;
    flags = fcntl(descriptor, F_GETFL);
    if (flags < 0 || !S_ISFIFO(source.st_mode) || source.st_uid != geteuid()
        || (flags & O_ACCMODE) != O_WRONLY || (flags & O_NONBLOCK) != 0)
        return -1;
    if (ready_descriptor > STDERR_FILENO) {
        if (fstat(ready_descriptor, &ready) != 0
            || (source.st_dev == ready.st_dev && source.st_ino == ready.st_ino))
            return -1;
    }
    owned = fcntl(descriptor, F_DUPFD_CLOEXEC, STDERR_FILENO + 1);
    if (owned < 0)
        return -1;
    memset(&action, 0, sizeof(action));
    action.sa_handler = SIG_IGN;
    if (sigemptyset(&action.sa_mask) != 0 || sigaction(SIGPIPE, &action, NULL) != 0) {
        (void)close(owned);
        return -1;
    }
    return owned;
}

static inline int ambit_record_output_sync_v01(int descriptor, int pipe_output)
{
    /* fsync on a pipe is invalid. The receiver owns segment durability. */
    return pipe_output ? 0 : fsync(descriptor);
}

#endif /* AMBIT_COLLECTOR_RECORD_OUTPUT_V01_H */
